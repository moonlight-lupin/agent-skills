"""Non-blocking, persistent skill-retrieval index runtime.

This module is the production retrieval backend for the plugin.  Every
expensive operation (catalog discovery, frontmatter parsing, manifest walking,
BM25 construction, disk cache I/O and optional external reranking) runs on a
background worker.  ``pre_llm_call`` only reads an immutable published index
and performs arithmetic over already-built posting lists.

Design constraints:
- Python standard library only.
- No pickle: disk cache is versioned JSON with strict validation.
- Atomic replacement on Windows (temp file in the same directory + os.replace).
- Single-flight builds per Hermes home; duplicate requests coalesce.
- Immutable publications: readers keep a reference to the old index while a
  new one is built, then the pointer swaps under a lock held for microseconds.
"""

from __future__ import annotations

import hashlib
import heapq
import json
import logging
import math
import os
import re
import tempfile
import threading
import time
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

try:  # package import (tests, normal plugin package)
    from . import bm25_retriever as br
except ImportError:  # plugin loader uses spec_from_file_location / sys.path
    import bm25_retriever as br  # type: ignore[no-redef]

logger = logging.getLogger(__name__)

SCHEMA_NAME = "skill-retrieval-index"
SCHEMA_VERSION = 1
DEFAULT_REFRESH_INTERVAL_S = 30.0
DEFAULT_TOP_K = 6
MAX_CACHE_BYTES = 128 * 1024 * 1024
MAX_VIEWS = 32
MAX_RESULT_CACHE = 128
MAX_RERANK_CACHE = 64
RERANK_CACHE_TTL_S = 300.0
PLATFORMS = (
    "cli", "telegram", "discord", "slack", "web", "desktop", "gateway",
    "whatsapp", "email",
)

# Generic, domain-independent Windows security / reverse engineering aliases.
# Users can extend or replace these with SKILL_RETRIEVAL_SYNONYMS_FILE or
# SKILL_RETRIEVAL_SYNONYMS (JSON object mapping a term or phrase to a list).
DEFAULT_SYNONYMS: dict[str, tuple[str, ...]] = {
    "eop": ("privilege escalation", "lpe", "local privilege escalation", "token integrity uac"),
    "lpe": ("eop", "privilege escalation", "local privilege escalation"),
    "privilege escalation": ("eop", "lpe", "access token", "integrity level", "uac"),
    "escalation": ("privilege escalation", "eop", "lpe", "elevation"),
    "uac": ("privilege escalation", "elevation", "integrity level", "windows"),
    "byovd": ("driver", "kernel driver", "vulnerable driver", "privilege escalation"),
    "dos": ("denial of service", "crash", "hang", "resource exhaustion", "bugcheck", "unresponsive"),
    "denial of service": ("dos", "crash", "hang", "resource exhaustion", "exhaustion"),
    "crash": ("dos", "bugcheck", "exception", "hang", "crash analysis"),
    "hang": ("dos", "deadlock", "resource exhaustion", "crash", "unresponsive"),
    "resource exhaustion": ("dos", "memory exhaustion", "handle exhaustion", "hang", "crash"),
    "kernel": ("kernel driver", "driver", "ioctl", "irp", "windows internals", "ring0"),
    "driver": ("kernel driver", "ioctl", "irp", "device object", "kernel"),
    "ioctl": ("kernel driver", "irp", "device control", "driver", "kernel"),
    "irp": ("ioctl", "kernel driver", "driver", "named pipe", "kernel"),
    "named pipe": ("named pipes", "ipc", "pipe server", "impersonation", "windows"),
    "named pipes": ("named pipe", "ipc", "impersonation", "windows"),
    "ipc": ("named pipe", "named pipes", "impersonation", "windows interprocess"),
    "impersonation": ("access token", "privilege escalation", "named pipe", "token"),
    "access token": ("token", "privilege", "impersonation", "security descriptor", "windows"),
    "token": ("access token", "privilege", "impersonation", "integrity"),
    "object security": ("security descriptor", "access check", "token", "windows internals"),
    "security descriptor": ("object security", "access check", "dacl", "sac"),
    "windows internals": ("object security", "access token", "kernel", "native api", "driver"),
    "reverse engineering": ("disassembly", "decompilation", "binary analysis", "ghidra", "ida"),
    "reverse engineer": ("reverse engineering", "disassembly", "decompilation", "binary analysis"),
    "disassembly": ("reverse engineering", "decompilation", "binary analysis", "binary"),
    "decompilation": ("reverse engineering", "disassembly", "binary analysis", "binary"),
    "reversing": ("reverse engineering", "disassembly", "decompilation", "binary analysis"),
    "fuzzing": ("fuzzer", "differential testing", "fuzz testing", "crash triage", "root cause analysis"),
    "fuzzer": ("fuzzing", "differential testing", "crash triage"),
    "differential testing": ("fuzzing", "comparison testing", "root cause analysis", "crash"),
    "root cause": ("root cause analysis", "crash triage", "debugging", "crash analysis"),
    "root cause analysis": ("root cause", "crash triage", "debugging", "differential testing"),
    "crash analysis": ("crash triage", "root cause analysis", "windbg", "dump analysis"),
}


def _norm_home(home: str | os.PathLike | None) -> str:
    """Resolve a home/profile path to the canonical string used as a key."""
    if home is None:
        try:
            home = br.get_hermes_home()
        except Exception:
            home = Path(os.environ.get("HERMES_HOME") or (
                Path(os.environ.get("LOCALAPPDATA", "")) / "hermes"
                if os.environ.get("LOCALAPPDATA") else Path.home() / ".hermes"
            ))
    try:
        return str(Path(home).expanduser().resolve(strict=False))
    except Exception:
        return str(home)


def _ms(seconds: float) -> float:
    return round(seconds * 1000.0, 3)


def _load_synonyms() -> dict[str, tuple[str, ...]]:
    """Return default aliases merged with optional user mappings."""
    merged: dict[str, tuple[str, ...]] = {k: tuple(v) for k, v in DEFAULT_SYNONYMS.items()}
    raw_obj = None
    raw = os.environ.get("SKILL_RETRIEVAL_SYNONYMS", "").strip()
    if raw:
        try:
            raw_obj = json.loads(raw)
        except Exception as exc:
            logger.warning("Ignoring invalid SKILL_RETRIEVAL_SYNONYMS JSON: %s", exc)
    path_env = os.environ.get("SKILL_RETRIEVAL_SYNONYMS_FILE", "").strip()
    if path_env:
        try:
            with open(path_env, "r", encoding="utf-8") as fh:
                raw_obj = json.load(fh)
        except Exception as exc:
            logger.warning("Ignoring unreadable SKILL_RETRIEVAL_SYNONYMS_FILE: %s", exc)
    if isinstance(raw_obj, dict):
        for key, value in raw_obj.items():
            k = str(key).strip().lower()
            if not k:
                continue
            if isinstance(value, str):
                values = [p.strip() for p in value.split(",") if p.strip()]
            elif isinstance(value, list):
                values = [str(v).strip() for v in value if str(v).strip()]
            else:
                continue
            merged[k] = tuple(values)
    return merged


def _identifier_parts(raw: str) -> list[str]:
    """Split identifiers/camelCase so ``GetSystemInfo`` also matches ``system``."""
    out: list[str] = []
    for match in re.finditer(r"[A-Za-z][A-Za-z0-9]*(?:[_\-\/][A-Za-z0-9]+)*", raw):
        ident = match.group(0)
        for piece in re.split(r"[_\-\/]+", ident):
            for part in re.findall(r"[A-Z]+(?=[A-Z][a-z]|$)|[A-Z]?[a-z]+|\d+", piece):
                low = part.lower()
                if len(low) >= 2 and low != ident.lower():
                    out.append(low)
    return out


def _normalize_phrase(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(text).lower()).strip()


def _prepare_synonyms(synonyms: dict[str, tuple[str, ...]]) -> list[tuple[str, bool, str, tuple[str, ...]]]:
    """Pre-normalize synonym keys and expansion terms once per index build."""
    prepared: list[tuple[str, bool, str, tuple[str, ...]]] = []
    for key, values in synonyms.items():
        key_norm = " ".join(_normalize_phrase(key).split())
        if not key_norm:
            continue
        terms: list[str] = []
        for value in values:
            for token in br.tokenize(value):
                if token:
                    terms.append(token)
        if terms:
            prepared.append((key_norm, " " in key_norm, key_norm, tuple(dict.fromkeys(terms))))
    return prepared


def build_query_weights(
    query: str, synonyms: dict[str, tuple[str, ...]] | None = None,
    *, _prepared: list[tuple[str, bool, str, tuple[str, ...]]] | None = None,
) -> tuple[dict[str, float], dict]:
    """Normalize a query and return ``term -> weight`` plus diagnostics."""
    synonyms = synonyms if synonyms is not None else _load_synonyms()
    prepared = _prepared if _prepared is not None else _prepare_synonyms(synonyms)
    raw = br.tokenize(query or "")
    weights: dict[str, float] = {}
    candidates: list[str] = []

    def add(term: str, weight: float) -> None:
        if not term:
            return
        if weight > weights.get(term, 0.0):
            weights[term] = weight

    for token in raw:
        add(token, 1.0)
        candidates.append(token)
    for part in _identifier_parts(query or ""):
        if part not in weights:
            add(part, 0.7)
            candidates.append(part)

    norm = " ".join(_normalize_phrase(query or "").split())
    expansions: list[str] = []
    if norm:
        for key_norm, has_space, _key, terms in prepared:
            if has_space:
                hit = bool(
                    re.search(
                        r"(?<![a-z0-9])" + re.escape(key_norm) + r"(?![a-z0-9])", norm
                    )
                )
                if not hit:
                    continue
            elif key_norm not in weights:
                continue
            for token in terms:
                add(token, 0.4)
                expansions.append(token)
    meta = {
        "query_tokens": len(raw),
        "weighted_terms": len(weights),
        "expanded_terms": len(set(expansions)),
        "identifier_parts": sorted(set(_identifier_parts(query or ""))),
    }
    return weights, meta


def _weighted_term_counts(skill: dict, tokenize) -> dict[str, float]:
    """Field-weighted term counts (name ×4, description/triggers/tags ×3)."""
    counts: dict[str, float] = {}

    def add_text(text, weight: float) -> None:
        if not text:
            return
        for token in tokenize(str(text)):
            counts[token] = counts.get(token, 0.0) + weight

    name_parts = [
        str(skill.get(k) or "")
        for k in ("name", "frontmatter_name", "leaf_name", "skill_name", "skill_id")
    ]
    add_text(" ".join(p for p in name_parts if p), 3.0)
    add_text(skill.get("description") or "", 2.0)

    text = str(skill.get("text") or "")
    triggers = ""
    tags = ""
    trig_idx = text.find(" triggers: ")
    tags_idx = text.find(" tags: ")
    if trig_idx >= 0 or tags_idx >= 0:
        first = trig_idx if trig_idx >= 0 else tags_idx
        rest = text[first:]
        # Split trigger and tag sections when both exist, preserving the
        # base text weight for the whole string below.
        second = rest.find(" tags: ", 1)
        if rest.startswith(" triggers: "):
            if second >= 0:
                triggers = rest[len(" triggers: "):second]
                tags = rest[second + len(" tags: "):]
            else:
                triggers = rest[len(" triggers: "):]
        elif rest.startswith(" tags: "):
            tags = rest[len(" tags: "):]
    add_text(triggers, 1.5)
    add_text(tags, 1.5)
    add_text(text, 1.0)
    return counts


class WeightedBM25:
    """Precomputed BM25F-style scorer with weighted posting lists.

    Posting weights are fully materialized at build time, so warm retrieval
    only performs integer/hash lookups and float additions.
    """

    def __init__(self) -> None:
        self.k1 = 1.5
        self.b = 0.75
        self.avgdl = 0.0
        self.doc_lens: list[float] = []
        self.terms: list[str] = []
        self.vocab: dict[str, int] = {}
        self.postings: list[list[list]] = []
        self.corpus_ids: list[str] = []
        self.synonyms = _load_synonyms()
        self._prepared_synonyms = _prepare_synonyms(self.synonyms)

    @classmethod
    def build(cls, skills: list[dict], tokenize=None) -> "WeightedBM25":
        tokenize = tokenize or br.tokenize
        scorer = cls()
        n = len(skills)
        scorer.corpus_ids = [str(s.get("skill_id") or "") for s in skills]
        term_counts: list[dict[str, float]] = []
        doc_lens: list[float] = []
        df: dict[str, int] = {}
        for skill in skills:
            counts = _weighted_term_counts(skill, tokenize)
            term_counts.append(counts)
            length = float(sum(counts.values()))
            doc_lens.append(length)
            for term in counts:
                df[term] = df.get(term, 0) + 1
        scorer.doc_lens = doc_lens
        scorer.avgdl = (sum(doc_lens) / n) if n and sum(doc_lens) > 0 else 0.0
        terms = sorted(df)
        scorer.terms = terms
        scorer.vocab = {t: i for i, t in enumerate(terms)}
        postings: list[list[list]] = [[] for _ in terms]
        if scorer.avgdl <= 0:
            scorer.postings = postings
            return scorer
        idf = {
            t: math.log(1.0 + (n - df[t] + 0.5) / (df[t] + 0.5))
            for t in terms
        }
        k1, b, avgdl = scorer.k1, scorer.b, scorer.avgdl
        for doc_idx, counts in enumerate(term_counts):
            dl = doc_lens[doc_idx]
            norm = k1 * (1.0 - b + b * dl / avgdl)
            for term, tf in counts.items():
                tid = scorer.vocab[term]
                weight = idf[term] * (tf * (k1 + 1.0)) / (tf + norm)
                postings[tid].append([doc_idx, weight])
        scorer.postings = postings
        return scorer

    def export_state(self) -> dict:
        return {
            "k1": self.k1,
            "b": self.b,
            "avgdl": self.avgdl,
            "doc_lens": self.doc_lens,
            "terms": self.terms,
            "postings": self.postings,
            "corpus_ids": self.corpus_ids,
        }

    @classmethod
    def from_state(cls, state: dict) -> "WeightedBM25":
        validate_scorer_state(state)
        scorer = cls()
        scorer.k1 = float(state.get("k1", 1.5))
        scorer.b = float(state.get("b", 0.75))
        scorer.avgdl = float(state["avgdl"])
        scorer.doc_lens = [float(x) for x in state["doc_lens"]]
        scorer.terms = [str(t) for t in state["terms"]]
        scorer.vocab = {t: i for i, t in enumerate(scorer.terms)}
        scorer.postings = [
            [[int(d), float(w)] for d, w in plist] for plist in state["postings"]
        ]
        scorer.corpus_ids = [str(x) for x in state["corpus_ids"]]
        return scorer

    def score(
        self,
        query: str,
        top_k: int = DEFAULT_TOP_K,
        allowed: "set[int] | frozenset[int] | None" = None,
        *,
        platform_hint: str | None = None,
        visible_names=None,
    ) -> tuple[list[tuple[str, float]], dict]:
        t0 = time.perf_counter()
        weights, qmeta = build_query_weights(
            query, self.synonyms, _prepared=self._prepared_synonyms
        )
        t_tokens = time.perf_counter()
        qmeta["tokenize_ms"] = _ms(t_tokens - t0)
        if not weights or not self.corpus_ids:
            qmeta["retrieve_ms"] = _ms(time.perf_counter() - t_tokens)
            return [], qmeta
        n_docs = len(self.corpus_ids)
        scores = [0.0] * n_docs
        vocab = self.vocab
        postings = self.postings
        if allowed is None:
            for term, qweight in weights.items():
                tid = vocab.get(term)
                if tid is None:
                    continue
                for doc_idx, weight in postings[tid]:
                    scores[doc_idx] += weight * qweight
        else:
            allowed_set = allowed
            for term, qweight in weights.items():
                tid = vocab.get(term)
                if tid is None:
                    continue
                for doc_idx, weight in postings[tid]:
                    if doc_idx in allowed_set:
                        scores[doc_idx] += weight * qweight

        # Cheap adjacent-term co-occurrence bonus (phrase-like matching) for
        # short posting lists only; never scans the full corpus. Every document
        # matched here already has a positive score from its constituent terms.
        tokens = [t for t in br.tokenize(query or "") if t in vocab]
        if len(tokens) >= 2:
            for i in range(min(len(tokens) - 1, 8)):
                a, b = tokens[i], tokens[i + 1]
                if a == b:
                    continue
                pa, pb = postings[vocab[a]], postings[vocab[b]]
                la, lb = len(pa), len(pb)
                if la + lb > 4000:
                    continue
                qw = min(weights.get(a, 0.0), weights.get(b, 0.0))
                if qw <= 0:
                    continue
                ia = ib = 0
                bonus = 0.2 * qw
                try:
                    while ia < la and ib < lb:
                        da, db = pa[ia][0], pb[ib][0]
                        if da == db:
                            if allowed is None or da in allowed:
                                scores[da] += bonus
                            ia += 1
                            ib += 1
                        elif da < db:
                            ia += 1
                        else:
                            ib += 1
                except TypeError:
                    # Posting entries are [doc_idx, weight] lists; fall back
                    # defensively if a custom tokenize/from_state produced
                    # non-comparable entries.
                    pass

        # Posting weights are positive, so a non-zero score is equivalent to
        # "touched" without paying a per-posting seen[] branch in the hot loop.
        if allowed is None:
            touched = [d for d, score in enumerate(scores) if score > 0.0]
        else:
            touched = [d for d in allowed if scores[d] > 0.0]
        corpus_ids = self.corpus_ids
        limit = max(1, int(top_k))
        key = lambda d: (-scores[d], corpus_ids[d])  # noqa: E731
        if len(touched) <= limit:
            ranked = sorted(touched, key=key)
        else:
            ranked = heapq.nsmallest(limit, touched, key=key)
        results = [(corpus_ids[d], float(scores[d])) for d in ranked[:limit]]
        qmeta["retrieve_ms"] = _ms(time.perf_counter() - t_tokens)
        qmeta["matched_docs"] = len(touched)
        return results, qmeta


def validate_scorer_state(state: object) -> None:
    if not isinstance(state, dict):
        raise ValueError("scorer state is not an object")
    for key in ("avgdl", "doc_lens", "terms", "postings", "corpus_ids"):
        if key not in state:
            raise ValueError(f"scorer state missing {key}")
    terms = state["terms"]
    postings = state["postings"]
    doc_lens = state["doc_lens"]
    corpus_ids = state["corpus_ids"]
    if not isinstance(terms, list) or not isinstance(postings, list):
        raise ValueError("scorer terms/postings must be lists")
    if len(terms) != len(postings):
        raise ValueError("scorer terms/postings length mismatch")
    if not isinstance(doc_lens, list) or not isinstance(corpus_ids, list):
        raise ValueError("scorer doc_lens/corpus_ids must be lists")
    if len(doc_lens) != len(corpus_ids):
        raise ValueError("scorer doc_lens/corpus_ids length mismatch")
    n = len(corpus_ids)
    if not all(isinstance(t, str) for t in terms) or len(set(terms)) != len(terms):
        raise ValueError("scorer terms must be unique strings")
    avgdl = state["avgdl"]
    if not isinstance(avgdl, (int, float)) or not math.isfinite(avgdl) or avgdl < 0:
        raise ValueError("scorer avgdl is invalid")
    for length in doc_lens:
        if not isinstance(length, (int, float)) or not math.isfinite(length) or length < 0:
            raise ValueError("scorer doc length is invalid")
    for plist in postings:
        if not isinstance(plist, list):
            raise ValueError("scorer posting list is invalid")
        previous = -1
        for pair in plist:
            if not isinstance(pair, (list, tuple)) or len(pair) != 2:
                raise ValueError("scorer posting pair is invalid")
            doc_idx, weight = pair
            if not isinstance(doc_idx, int) or doc_idx < 0 or doc_idx >= n:
                raise ValueError("scorer posting doc index out of range")
            if doc_idx <= previous:
                raise ValueError("scorer posting doc indexes must be strictly increasing")
            previous = doc_idx
            if not isinstance(weight, (int, float)) or not math.isfinite(weight) or weight < 0:
                raise ValueError("scorer posting weight is invalid")


@dataclass
class PublishedIndex:
    home: str
    generation: int
    built_at: float
    fingerprint: str
    scorer: WeightedBM25
    skills: tuple[dict, ...]
    disabled_by_platform: dict[str, frozenset[str] | None]
    cache_hit: bool = False
    build_ms: float = 0.0
    _views: OrderedDict = field(default_factory=OrderedDict, repr=False)
    _view_lock: threading.Lock = field(default_factory=threading.Lock, repr=False)
    _results: OrderedDict = field(default_factory=OrderedDict, repr=False)
    _results_lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def cached_result(self, key):
        with self._results_lock:
            cached = self._results.get(key)
            if cached is not None:
                self._results.move_to_end(key)
                return cached
        return None

    def store_result(self, key, results, qmeta) -> None:
        with self._results_lock:
            self._results[key] = (results, dict(qmeta))
            self._results.move_to_end(key)
            while len(self._results) > MAX_RESULT_CACHE:
                self._results.popitem(last=False)

    @property
    def by_id(self) -> dict[str, dict]:
        # Rebuilt per call would be O(n); attach lazily in __post_init__.
        return self._by_id

    def __post_init__(self) -> None:
        self._by_id = {str(s.get("skill_id")): s for s in self.skills}
        identity_names: set[str] = set()
        for skill in self.skills:
            for key in ("leaf_name", "name", "frontmatter_name", "skill_name", "skill_id"):
                value = str(skill.get(key) or "")
                if value:
                    identity_names.add(value)
        self.identity_names = frozenset(identity_names)

    def allowed_view(
        self,
        visible_names,
        disabled: "frozenset[str] | None",
    ) -> "frozenset[int] | None":
        if visible_names is None and not disabled:
            return None
        names_key = None if visible_names is None else frozenset(visible_names)
        dis_key = frozenset(disabled) if disabled else frozenset()
        key = (names_key, dis_key)
        with self._view_lock:
            cached = self._views.get(key)
            if cached is not None:
                self._views.move_to_end(key)
                return cached
        allowed: set[int] = set()
        for idx, skill in enumerate(self.skills):
            if names_key is not None and not br._skill_doc_is_visible(skill, names_key):
                continue
            if dis_key:
                candidates = {
                    str(skill.get(k) or "")
                    for k in ("leaf_name", "name", "frontmatter_name", "skill_name", "skill_id")
                }
                candidates.discard("")
                if candidates & dis_key:
                    continue
            allowed.add(idx)
        frozen = frozenset(allowed)
        with self._view_lock:
            self._views[key] = frozen
            self._views.move_to_end(key)
            while len(self._views) > MAX_VIEWS:
                self._views.popitem(last=False)
        return frozen


class Metrics:
    """Bounded aggregate timings; no per-query unbounded lists."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._data: dict[str, dict[str, float]] = {}

    def record(self, name: str, ms: float) -> None:
        with self._lock:
            entry = self._data.setdefault(
                name, {"count": 0, "total_ms": 0.0, "max_ms": 0.0, "last_ms": 0.0}
            )
            entry["count"] += 1
            entry["total_ms"] = round(entry["total_ms"] + ms, 3)
            entry["max_ms"] = max(entry["max_ms"], ms)
            entry["last_ms"] = ms

    def snapshot(self) -> dict[str, dict[str, float]]:
        with self._lock:
            return {k: dict(v) for k, v in self._data.items()}


@dataclass
class HomeState:
    home: str
    published: PublishedIndex | None = None
    status: str = "cold"
    dirty: bool = False
    force: bool = False
    building: bool = False
    stale: bool = False
    last_error: str | None = None
    last_check: float = 0.0
    last_build_ms: float = 0.0
    last_manifest_ms: float = 0.0
    built_at: float | None = None
    retry_at: float = 0.0
    backoff_s: float = 1.0
    extra_platforms: set[str] = field(default_factory=set)
    reason: str = "startup"


def _fingerprint(manifest) -> str:
    if manifest is None:
        return "unavailable"
    return hashlib.sha256(repr(manifest).encode("utf-8", "replace")).hexdigest()


def _cache_dir_for(home: str) -> Path:
    return Path(home) / "cache" / "skill-retrieval"


def _cache_path_for(home: str) -> Path:
    return _cache_dir_for(home) / f"index-v{SCHEMA_VERSION}.json"


class IndexRuntime:
    """Background index owner for one or more Hermes homes."""

    def __init__(
        self,
        *,
        loader=None,
        manifest_fn=None,
        cache_enabled: bool | None = None,
        refresh_interval: float | None = None,
        synonyms: dict[str, tuple[str, ...]] | None = None,
        cache_dir_for=None,
        clock=time.monotonic,
    ) -> None:
        self._loader = loader or (lambda: br.load_active_skills())
        self._manifest_fn = manifest_fn or (lambda: br._corpus_manifest())
        if cache_enabled is None:
            cache_enabled = os.environ.get("SKILL_RETRIEVAL_CACHE", "1").strip().lower() not in {
                "0", "false", "no", "off",
            }
        self.cache_enabled = bool(cache_enabled)
        if refresh_interval is None:
            raw = os.environ.get("SKILL_RETRIEVAL_REFRESH_INTERVAL", "").strip()
            try:
                refresh_interval = float(raw) if raw else DEFAULT_REFRESH_INTERVAL_S
            except ValueError:
                refresh_interval = DEFAULT_REFRESH_INTERVAL_S
        self.refresh_interval = max(0.0, float(refresh_interval))
        self.synonyms = synonyms if synonyms is not None else _load_synonyms()
        self._cache_dir_for = cache_dir_for or _cache_dir_for
        self._clock = clock

        self._cv = threading.Condition(threading.RLock())
        self._pub_lock = threading.Lock()
        self._states: OrderedDict[str, HomeState] = OrderedDict()
        self._stop = False
        self._thread: threading.Thread | None = None
        self._env_lock = threading.Lock()
        self.metrics = Metrics()
        self.started_at = time.time()

        self._rerank_lock = threading.Lock()
        self._rerank_cache: OrderedDict[str, tuple[float, list[str]]] = OrderedDict()
        self._rerank_inflight: set[str] = set()
        self._rerank_pool: ThreadPoolExecutor | None = None
        self._home_key_lock = threading.Lock()
        self._home_key_cache: dict[str, str] = {}

    def home_key(self, raw_home=None) -> str:
        """Cheap canonical home key cached by the raw Hermes home string.

        The pre_llm_call path calls this on every turn; after the first call
        for a home it is a dict lookup plus the host's cheap home resolver.
        """
        if raw_home is None:
            try:
                raw_home = br.get_hermes_home()
            except Exception:
                raw_home = os.environ.get("HERMES_HOME") or (
                    str(Path(os.environ.get("LOCALAPPDATA", "")) / "hermes")
                    if os.environ.get("LOCALAPPDATA") else str(Path.home() / ".hermes")
                )
        raw = str(raw_home)
        with self._home_key_lock:
            cached = self._home_key_cache.get(raw)
            if cached is not None:
                return cached
        key = _norm_home(raw)
        with self._home_key_lock:
            if len(self._home_key_cache) >= 16:
                self._home_key_cache.clear()
            self._home_key_cache[raw] = key
            self._home_key_cache[key] = key
        return key

    def _resolve_key(self, home) -> str:
        """Return the canonical key for ``home`` using only cached strings."""
        raw = str(home)
        with self._home_key_lock:
            cached = self._home_key_cache.get(raw)
            if cached is not None:
                return cached
        with self._cv:
            if raw in self._states:
                return raw
        key = _norm_home(raw)
        with self._home_key_lock:
            if len(self._home_key_cache) >= 16:
                self._home_key_cache.clear()
            self._home_key_cache[raw] = key
            self._home_key_cache[key] = key
        return key

    # ── lifecycle ─────────────────────────────────────────────────────────

    def start(self) -> None:
        with self._cv:
            if self._thread is not None and self._thread.is_alive():
                return
            self._stop = False
            t0 = time.perf_counter()
            self._thread = threading.Thread(
                target=self._worker_loop,
                name="skill-retrieval-indexer",
                daemon=True,
            )
            self._thread.start()
            self.metrics.record("plugin_initialization", _ms(time.perf_counter() - t0))
        logger.info(
            "skill-retrieval runtime started refresh_interval_s=%.1f cache_enabled=%s",
            self.refresh_interval, self.cache_enabled,
        )

    def stop(self, timeout: float = 2.0) -> None:
        with self._cv:
            self._stop = True
            self._cv.notify_all()
        thread = self._thread
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=timeout)
        with self._rerank_lock:
            pool = self._rerank_pool
            self._rerank_pool = None
        if pool is not None:
            pool.shutdown(wait=False, cancel_futures=True)

    def _state(self, home: str) -> HomeState:
        with self._cv:
            state = self._states.get(home)
            if state is None:
                state = HomeState(home=home)
                self._states[home] = state
                while len(self._states) > 8:
                    self._states.popitem(last=False)
            self._states.move_to_end(home)
            return state

    def _peek(self, home: str) -> HomeState | None:
        with self._cv:
            return self._states.get(home)

    def request_refresh(self, home, reason: str = "request", force: bool = False) -> None:
        """Schedule a background refresh; never blocks and never duplicates."""
        home_key = self._resolve_key(home)
        with self._cv:
            state = self._states.get(home_key)
            if state is None:
                state = HomeState(home=home_key)
                self._states[home_key] = state
            self._states.move_to_end(home_key)
            if force:
                state.dirty = True
                state.force = True
                state.retry_at = 0.0
                state.reason = reason
                self._cv.notify_all()
                return
            if state.dirty or state.building:
                # A build already covers this home; coalesce duplicate work.
                return
            state.dirty = True
            state.reason = reason
            self._cv.notify_all()

    def register_platform(self, home, platform: str | None) -> bool:
        if not platform:
            return True
        home_key = self._resolve_key(home)
        state = self._peek(home_key)
        if state is None:
            return False
        published = state.published
        if published is not None and platform in published.disabled_by_platform:
            return True
        with self._cv:
            state.extra_platforms.add(str(platform))
            if not state.dirty:
                state.dirty = True
                state.reason = f"platform:{platform}"
                self._cv.notify_all()
        return False

    # ── hot-path API ──────────────────────────────────────────────────────

    def query(
        self,
        home,
        query: str,
        top_k: int = DEFAULT_TOP_K,
        *,
        visible_names=None,
        platform_hint: str | None = None,
    ) -> "tuple[list[tuple[str, float]], dict] | None":
        """Return ``(results, infos)`` from the published index or ``None``.

        No filesystem, YAML, lock held by the worker, or network work occurs
        here.  ``None`` means fail open and let the caller preserve the full
        Hermes skills block for this turn.
        """
        home_key = self._resolve_key(home)
        platform = platform_hint or None
        state = self._peek(home_key)
        if state is None:
            self.request_refresh(home_key, "cold-query")
            self.metrics.record("query_cold", 0.0)
            return None
        with self._pub_lock:
            published = state.published
            dirty = state.dirty
            building = state.building
            stale = state.stale
        if published is None:
            if not building:
                self.request_refresh(home_key, "cold-query")
            self.metrics.record("query_cold", 0.0)
            return None
        if platform and platform not in published.disabled_by_platform:
            # Platform-specific disabled list was not computed for this
            # build.  With an explicit visible_names allowlist we can still
            # use the old index safely; otherwise fail open once and ask the
            # worker to include this platform in the next build.
            self.register_platform(home_key, platform)
            if visible_names is None:
                self.metrics.record("query_cold", 0.0)
                return None
        if dirty or stale:
            # Constraints may have changed (disabled skill/config edit).  A
            # capability snapshot from the previous turn can still name a
            # skill that has just been disabled, so even with visible_names
            # fail open until the refreshed index is published.  Never leak
            # a disabled skill from a stale cache.
            if not building:
                self.request_refresh(home_key, "stale-query")
            self.metrics.record("query_cold", 0.0)
            return None

        t0 = time.perf_counter()
        disabled = None
        if platform:
            disabled = published.disabled_by_platform.get(platform)
            if disabled is None and visible_names is None:
                self.metrics.record("query_cold", 0.0)
                return None
        allowed = published.allowed_view(visible_names, disabled)
        if allowed is not None and not allowed:
            self.metrics.record("query_warm", _ms(time.perf_counter() - t0))
            return [], {}
        names_key = None
        if visible_names is not None:
            names_key = visible_names if isinstance(visible_names, frozenset) else frozenset(visible_names)
        cache_key = (
            query,
            int(top_k),
            platform,
            names_key,
            id(allowed),
        )
        cached = published.cached_result(cache_key)
        if cached is not None:
            results, cached_meta = cached
            qmeta = dict(cached_meta)
            qmeta["cache_hit"] = True
            qmeta["retrieve_ms"] = 0.0
            qmeta["tokenize_ms"] = 0.0
        else:
            results, qmeta = published.scorer.score(
                query, top_k=top_k, allowed=allowed, platform_hint=platform,
                visible_names=visible_names,
            )
            qmeta["cache_hit"] = False
            published.store_result(cache_key, list(results), qmeta)
            results = list(results)
        self.metrics.record("query_tokenize", qmeta.get("tokenize_ms", 0.0))
        self.metrics.record("bm25_retrieve", qmeta.get("retrieve_ms", 0.0))
        elapsed = _ms(time.perf_counter() - t0)
        self.metrics.record("query_warm", elapsed)
        infos: dict[str, dict] = {}
        by_id = published.by_id
        for skill_id, _score in results:
            info = by_id.get(skill_id)
            if info is not None:
                infos[skill_id] = info
        return results, infos

    def retrieval_ready(self, home, visible_names=None, platform_hint=None) -> bool:
        """True when an index exists and compaction is safe for this session.

        With ``visible_names`` every advertised skill identity must already
        exist in the published index; otherwise compacting the prompt would
        advertise names whose descriptions cannot yet be retrieved (for
        example a freshly installed skill before the background rebuild
        lands).  In that case the caller preserves the full skills block.
        """
        home_key = self._resolve_key(home)
        state = self._peek(home_key)
        published = state.published if state is not None else None
        if published is None:
            self.request_refresh(home_key, "ready-check")
            return False
        if getattr(state, "stale", False) or getattr(state, "dirty", False):
            return False
        if visible_names:
            if not set(visible_names).issubset(published.identity_names):
                if state is not None and not state.building:
                    self.request_refresh(home_key, "index-coverage")
                return False
        if platform_hint and platform_hint not in published.disabled_by_platform:
            self.register_platform(home_key, platform_hint)
            return False
        return True

    # ── reranking (optional, never in the callback) ──────────────────────

    def clear_rerank_cache(self) -> None:
        with self._rerank_lock:
            self._rerank_cache.clear()

    def cached_rerank(self, key: str) -> list[str] | None:
        now = self._clock()
        with self._rerank_lock:
            item = self._rerank_cache.get(key)
            if item is None:
                return None
            expires, order = item
            if expires < now:
                self._rerank_cache.pop(key, None)
                return None
            self._rerank_cache.move_to_end(key)
            return list(order)

    def schedule_rerank(self, key: str, fn) -> None:
        """Run ``fn() -> list[str]`` on a dedicated background worker."""
        with self._rerank_lock:
            if key in self._rerank_inflight or key in self._rerank_cache:
                return
            self._rerank_inflight.add(key)
            if self._rerank_pool is None:
                self._rerank_pool = ThreadPoolExecutor(
                    max_workers=1, thread_name_prefix="skill-retrieval-rerank"
                )
            pool = self._rerank_pool

        def run() -> None:
            t0 = time.perf_counter()
            try:
                order = fn()
                if isinstance(order, (list, tuple)):
                    with self._rerank_lock:
                        self._rerank_cache[key] = (
                            self._clock() + RERANK_CACHE_TTL_S,
                            [str(x) for x in order],
                        )
                        self._rerank_cache.move_to_end(key)
                        while len(self._rerank_cache) > MAX_RERANK_CACHE:
                            self._rerank_cache.popitem(last=False)
            except Exception:
                logger.debug("background rerank failed", exc_info=True)
            finally:
                self.metrics.record("rerank", _ms(time.perf_counter() - t0))
                with self._rerank_lock:
                    self._rerank_inflight.discard(key)

        pool.submit(run)

    # ── worker ────────────────────────────────────────────────────────────

    def _worker_loop(self) -> None:
        while True:
            home_state = None
            with self._cv:
                if self._stop:
                    return
                now = self._clock()
                next_wake: float | None = None
                for state in list(self._states.values()):
                    retry_ok = self._clock() >= state.retry_at
                    if state.dirty and retry_ok and not state.building:
                        home_state = state
                        break
                    if (
                        self.refresh_interval > 0
                        and state.published is not None
                        and not state.building
                        and now - state.last_check >= self.refresh_interval
                    ):
                        home_state = state
                        break
                    candidates = []
                    if state.dirty:
                        candidates.append(max(0.0, state.retry_at - now))
                    if self.refresh_interval > 0 and state.published is not None:
                        candidates.append(max(0.0, state.last_check + self.refresh_interval - now))
                    for delta in candidates:
                        next_wake = delta if next_wake is None else min(next_wake, delta)
                if home_state is None:
                    timeout = 1.0 if next_wake is None else min(1.0, max(0.01, next_wake))
                    self._cv.wait(timeout=timeout)
                    continue
                home_state.building = True
                home_state.dirty = False
                force = home_state.force
                home_state.force = False
                reason = home_state.reason
                home_state.reason = "periodic"
            try:
                self._process(home_state, force=force, reason=reason)
            except BaseException as exc:  # keep the worker alive on any failure
                logger.warning("skill-retrieval worker unexpected failure: %s", exc, exc_info=True)
                with self._cv:
                    home_state.status = "degraded" if home_state.published else "error"
                    home_state.last_error = f"{type(exc).__name__}: {exc}"
                    home_state.backoff_s = min(home_state.backoff_s * 2.0, 30.0)
                    home_state.retry_at = self._clock() + home_state.backoff_s
            finally:
                with self._cv:
                    home_state.building = False
                    self._cv.notify_all()

    def _process(self, state: HomeState, *, force: bool, reason: str) -> None:
        home = state.home
        t_total = time.perf_counter()
        t0 = time.perf_counter()
        with self._home_env(home):
            manifest = self._manifest_fn()
        manifest_ms = _ms(time.perf_counter() - t0)
        self.metrics.record("manifest_validation", manifest_ms)
        fingerprint = _fingerprint(manifest)
        with self._pub_lock:
            prev = state.published
            state.last_manifest_ms = manifest_ms
            state.last_check = self._clock()
            if prev is not None and not force and manifest is not None and fingerprint == prev.fingerprint:
                state.stale = False
                state.last_error = None
                state.status = "ready"
                return
            if prev is not None and manifest is not None and fingerprint != prev.fingerprint:
                state.stale = True
            state.status = "restoring" if prev is None and self.cache_enabled else "building"

        # Warm startup: restore a validated cache when the manifest matches.
        if prev is None and self.cache_enabled and manifest is not None:
            restored = self._restore_cache(home, fingerprint, state)
            if restored is not None:
                total_ms = _ms(time.perf_counter() - t_total)
                with self._pub_lock:
                    state.published = restored
                    state.status = "ready"
                    state.stale = False
                    state.last_error = None
                    state.last_build_ms = restored.build_ms
                    state.built_at = restored.built_at
                    state.backoff_s = 1.0
                logger.info(
                    "skill-retrieval index cache=hit home=%s generation=%d skills=%d restore_ms=%.1f",
                    home, restored.generation, len(restored.skills), total_ms,
                )
                return

        t0 = time.perf_counter()
        phase_stats: dict = {}
        try:
            with self._home_env(home):
                if hasattr(br, "begin_load_phase_timing"):
                    phase_stats = br.begin_load_phase_timing()
                try:
                    skills = self._loader()
                finally:
                    if hasattr(br, "end_load_phase_timing"):
                        phase_stats = br.end_load_phase_timing()
            if not isinstance(skills, list):
                skills = list(skills or [])
        except Exception as exc:
            logger.warning(
                "skill-retrieval catalog discovery failed home=%s: %s", home, exc, exc_info=True
            )
            with self._pub_lock:
                state.status = "degraded" if prev is not None else "error"
                state.last_error = f"discovery: {type(exc).__name__}: {exc}"
                state.backoff_s = min(state.backoff_s * 2.0, 30.0)
                state.retry_at = self._clock() + state.backoff_s
                state.stale = bool(prev)
            # Keep last known good index.  Mark dirty so the worker retries.
            with self._cv:
                state.dirty = True
            self.metrics.record("catalog_discovery", _ms(time.perf_counter() - t0))
            return
        discovery_total_ms = _ms(time.perf_counter() - t0)
        # Discovery can create Hermes directories (for example an empty
        # skills/ root). Re-snapshot the manifest after loading so the
        # published fingerprint matches the filesystem state left behind;
        # otherwise the very first status check reports a false stale cache.
        if manifest is not None:
            try:
                with self._home_env(home):
                    post_manifest = self._manifest_fn()
                if post_manifest is not None:
                    manifest = post_manifest
                    fingerprint = _fingerprint(post_manifest)
            except Exception as exc:
                logger.debug("post-discovery manifest refresh failed home=%s: %s", home, exc)
        parse_s = float(phase_stats.get("parse_skill_s", 0.0)) if phase_stats else 0.0
        parse_ms = _ms(parse_s)
        discovery_ms = max(0.0, round(discovery_total_ms - parse_ms, 3))
        self.metrics.record("catalog_discovery", discovery_ms)
        self.metrics.record("skill_frontmatter_parse", parse_ms)

        t0 = time.perf_counter()
        scorer = WeightedBM25.build(skills)
        scorer.synonyms = self.synonyms
        index_build_ms = _ms(time.perf_counter() - t0)
        self.metrics.record("index_construction", index_build_ms)
        with self._home_env(home):
            deleted_platforms = self._disabled_sets(state)
        generation = (prev.generation + 1) if prev is not None else 1
        built_at = time.time()
        published = PublishedIndex(
            home=home,
            generation=generation,
            built_at=built_at,
            fingerprint=fingerprint,
            scorer=scorer,
            skills=tuple(dict(s) for s in skills),
            disabled_by_platform=deleted_platforms,
            cache_hit=False,
            build_ms=discovery_total_ms + index_build_ms,
        )

        if self.cache_enabled and manifest is not None:
            t0 = time.perf_counter()
            payload = self._payload(published)
            ok = self._persist_cache(home, payload)
            publish_ms = _ms(time.perf_counter() - t0)
            self.metrics.record("cache_publication", publish_ms)
            if not ok:
                logger.warning("skill-retrieval cache publication failed home=%s (in-memory index remains usable)", home)

        total_ms = _ms(time.perf_counter() - t_total)
        with self._pub_lock:
            state.published = published
            state.status = "ready"
            state.stale = False
            state.last_error = None
            state.last_build_ms = discovery_total_ms + index_build_ms
            state.built_at = built_at
            state.backoff_s = 1.0
            state.retry_at = 0.0
        logger.info(
            "skill-retrieval index cache=miss home=%s generation=%d skills=%d reason=%s "
            "discovery_ms=%.1f parse_ms=%.1f build_ms=%.1f total_ms=%.1f",
            home, generation, len(skills), reason,
            discovery_total_ms, parse_ms, index_build_ms, total_ms,
        )

    def _home_env(self, home: str):
        """Temporarily bind HERMES_HOME for background helpers.

        Prefer Hermes' context-local ``hermes_scope`` override: it only
        changes the worker's own contextvars, so a concurrent hot callback in
        another profile never observes this worker's home.  Fall back to the
        process env var (with a lock) when hermes_scope is unavailable.
        """
        solar = None
        try:
            import hermes_scope as solar  # type: ignore
        except Exception:
            solar = None
        outer = self

        class _Ctx:
            def __enter__(self_inner):
                self_inner._token = None
                self_inner._restore = False
                if solar is not None and hasattr(solar, "push_state"):
                    try:
                        self_inner._token = solar.push_state(home=str(home))
                        return self_inner
                    except Exception:
                        self_inner._token = None
                current = os.environ.get("HERMES_HOME", "")
                try:
                    same = _norm_home(current) == home if current else False
                except Exception:
                    same = False
                if not same:
                    outer._env_lock.acquire()
                    self_inner._old = os.environ.get("HERMES_HOME")
                    os.environ["HERMES_HOME"] = home
                    self_inner._restore = True
                return self_inner

            def __exit__(self_inner, exc_type, exc, tb):
                if self_inner._token is not None:
                    try:
                        self_inner._token.reset()
                    except Exception:
                        pass
                    return False
                if self_inner._restore:
                    old = self_inner._old
                    if old is None:
                        os.environ.pop("HERMES_HOME", None)
                    else:
                        os.environ["HERMES_HOME"] = old
                    outer._env_lock.release()
                return False

        return _Ctx()

    def _disabled_sets(self, state: HomeState) -> dict[str, frozenset[str] | None]:
        platforms = sorted(set(PLATFORMS) | set(state.extra_platforms))
        result: dict[str, frozenset[str] | None] = {}
        try:
            from agent.skill_utils import get_disabled_skill_names  # type: ignore
        except Exception:
            return {p: None for p in platforms}
        for platform in platforms:
            try:
                result[platform] = frozenset(get_disabled_skill_names(platform) or ())
            except Exception:
                result[platform] = None
        return result

    # ── cache ─────────────────────────────────────────────────────────────

    def _cache_path(self, home: str) -> Path:
        return self._cache_dir_for(home) / f"index-v{SCHEMA_VERSION}.json"

    def _payload(self, published: PublishedIndex) -> dict:
        return {
            "schema": SCHEMA_NAME,
            "schema_version": SCHEMA_VERSION,
            "home": published.home,
            "generation": published.generation,
            "built_at": published.built_at,
            "fingerprint": published.fingerprint,
            "skills": list(published.skills),
            "disabled_by_platform": {
                k: (None if v is None else sorted(v))
                for k, v in published.disabled_by_platform.items()
            },
            "scorer": published.scorer.export_state(),
            "build_ms": published.build_ms,
        }

    def _restore_cache(
        self, home: str, fingerprint: str, state: HomeState,
    ) -> PublishedIndex | None:
        t0 = time.perf_counter()
        path = self._cache_path(home)
        try:
            if not path.exists():
                self.metrics.record("cache_restore", _ms(time.perf_counter() - t0))
                logger.info("skill-retrieval index cache=miss home=%s reason=no-cache", home)
                return None
            size = path.stat().st_size
            if size > MAX_CACHE_BYTES:
                logger.warning("skill-retrieval cache too large (%d bytes); rebuilding", size)
                self.metrics.record("cache_restore", _ms(time.perf_counter() - t0))
                return None
            with open(path, "r", encoding="utf-8") as fh:
                payload = json.load(fh)
            if not isinstance(payload, dict):
                raise ValueError("cache root is not an object")
            if payload.get("schema") != SCHEMA_NAME:
                raise ValueError("cache schema mismatch")
            if payload.get("schema_version") != SCHEMA_VERSION:
                raise ValueError("cache schema version mismatch")
            if _norm_home(payload.get("home")) != home:
                raise ValueError("cache home mismatch")
            if payload.get("fingerprint") != fingerprint:
                logger.info("skill-retrieval index cache=miss home=%s reason=manifest-changed", home)
                self.metrics.record("cache_restore", _ms(time.perf_counter() - t0))
                return None
            raw_skills = payload.get("skills")
            if not isinstance(raw_skills, list) or not all(isinstance(s, dict) for s in raw_skills):
                raise ValueError("cache skills invalid")
            for skill in raw_skills:
                if not isinstance(skill.get("skill_id"), str) or "text" not in skill:
                    raise ValueError("cache skill missing required fields")
            scorer = WeightedBM25.from_state(payload.get("scorer"))
            if len(scorer.corpus_ids) != len(raw_skills):
                raise ValueError("cache scorer/corpus length mismatch")
            if any(scorer.corpus_ids[i] != str(raw_skills[i].get("skill_id")) for i in range(len(raw_skills))):
                raise ValueError("cache scorer ids do not match skills")
            disabled_raw = payload.get("disabled_by_platform") or {}
            if not isinstance(disabled_raw, dict):
                raise ValueError("cache disabled map invalid")
            disabled: dict[str, frozenset[str] | None] = {}
            for platform, names in disabled_raw.items():
                if names is None:
                    disabled[str(platform)] = None
                elif isinstance(names, list) and all(isinstance(n, str) for n in names):
                    disabled[str(platform)] = frozenset(names)
                else:
                    raise ValueError("cache disabled entry invalid")
            built_at = float(payload.get("built_at") or time.time())
            generation = int(payload.get("generation") or 1)
            restored = PublishedIndex(
                home=home,
                generation=generation,
                built_at=built_at,
                fingerprint=fingerprint,
                scorer=scorer,
                skills=tuple(dict(s) for s in raw_skills),
                disabled_by_platform=disabled,
                cache_hit=True,
                build_ms=float(payload.get("build_ms") or 0.0),
            )
            restored.scorer.synonyms = self.synonyms
            restore_ms = _ms(time.perf_counter() - t0)
            self.metrics.record("cache_restore", restore_ms)
            return restored
        except Exception as exc:
            logger.warning(
                "skill-retrieval index cache corrupt home=%s: %s — rebuilding", home, exc
            )
            self.metrics.record("cache_restore", _ms(time.perf_counter() - t0))
            return None

    def _persist_cache(self, home: str, payload: dict) -> bool:
        cache_dir = self._cache_path(home).parent
        tmp_path = None
        try:
            cache_dir.mkdir(parents=True, exist_ok=True)
            fd, tmp_name = tempfile.mkstemp(
                prefix=f"index-v{SCHEMA_VERSION}.", suffix=".tmp", dir=str(cache_dir)
            )
            tmp_path = tmp_name
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(payload, fh, ensure_ascii=False, separators=(",", ":"), default=str)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp_path, str(cache_dir / f"index-v{SCHEMA_VERSION}.json"))
            tmp_path = None
            # Bounded disk growth: clean stale temp files left by interrupted
            # earlier builds; keep only the single current cache file.
            now = time.time()
            for entry in cache_dir.glob(f"index-v{SCHEMA_VERSION}.*.tmp"):
                try:
                    if now - entry.stat().st_mtime > 3600:
                        entry.unlink()
                except OSError:
                    pass
            return True
        except Exception as exc:
            logger.warning("skill-retrieval cache write failed home=%s: %s", home, exc)
            if tmp_path is not None:
                try:
                    os.unlink(tmp_path)
                except OSError:
                    pass
            return False

    # ── diagnostics ───────────────────────────────────────────────────────

    def stats(self) -> dict:
        homes = []
        with self._pub_lock:
            states = list(self._states.values())
            for state in states:
                published = state.published
                cache_path = self._cache_path(state.home)
                cache_stat = None
                try:
                    if cache_path.exists():
                        cache_stat = cache_path.stat()
                except Exception:
                    cache_stat = None
                homes.append({
                    "home": state.home,
                    "status": state.status,
                    "generation": published.generation if published else None,
                    "skill_count": len(published.skills) if published else None,
                    "built_at": published.built_at if published else None,
                    "cache_hit": published.cache_hit if published else None,
                    "build_ms": state.last_build_ms,
                    "manifest_ms": state.last_manifest_ms,
                    "last_check": state.last_check,
                    "dirty": state.dirty,
                    "building": state.building,
                    "stale": state.stale,
                    "last_error": state.last_error,
                    "fingerprint": published.fingerprint if published else None,
                    "cache_path": str(cache_path),
                    "cache_exists": cache_stat is not None,
                    "cache_bytes": cache_stat.st_size if cache_stat is not None else None,
                    "cache_age_s": (
                        max(0.0, time.time() - cache_stat.st_mtime) if cache_stat is not None else None
                    ),
                    "disabled_platforms": sorted(published.disabled_by_platform) if published else [],
                })
        return {
            "schema": SCHEMA_NAME,
            "schema_version": SCHEMA_VERSION,
            "refresh_interval_s": self.refresh_interval,
            "cache_enabled": self.cache_enabled,
            "worker_alive": bool(self._thread and self._thread.is_alive()),
            "metrics": self.metrics.snapshot(),
            "homes": homes,
        }

    def wait_until_ready(self, home, timeout: float = 10.0) -> bool:
        home_key = _norm_home(home)
        deadline = self._clock() + timeout
        while self._clock() < deadline:
            state = self._peek(home_key)
            if state is not None and state.published is not None and state.status == "ready":
                return True
            time.sleep(0.01)
        return False

    def validate_current(self, home) -> dict:
        """Compare the on-disk manifest with the published index (diagnostics)."""
        home_key = _norm_home(home)
        state = self._peek(home_key)
        with self._home_env(home_key):
            manifest = self._manifest_fn()
        live_fp = _fingerprint(manifest)
        published = state.published if state is not None else None
        return {
            "home": home_key,
            "index_present": published is not None,
            "index_generation": published.generation if published else None,
            "index_fingerprint": published.fingerprint if published else None,
            "live_fingerprint": live_fp,
            "valid": bool(published is not None and published.fingerprint == live_fp),
            "cache_path": str(self._cache_path(home_key)),
        }
