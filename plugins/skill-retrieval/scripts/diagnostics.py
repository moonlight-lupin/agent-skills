"""Standalone diagnostics and benchmarks for the skill-retrieval plugin.

Run from native PowerShell with Hermes' Python (no Hermes CLI extension is
required)::

    python C:\\Users\\<you>\\source\\repos\\agent-skills\\plugins\\skill-retrieval\\scripts\\diagnostics.py status
    python ...\\diagnostics.py validate
    python ...\\diagnostics.py rebuild
    python ...\\diagnostics.py explain "kernel driver ioctl privilege escalation"
    python ...\\diagnostics.py benchmark --size 1000

All commands print JSON. Diagnostics run in a separate process, so they never
touch the live gateway's published in-memory index. ``rebuild`` writes the
persistent cache atomically; the running gateway will pick it up on its next
background refresh.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import statistics
import sys
import tempfile
import time
from pathlib import Path

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

import bm25_retriever as br  # noqa: E402
import index_runtime as ir  # noqa: E402

BENCHMARK_QUERIES = (
    "windows privilege escalation kernel driver ioctl",
    "named pipe ipc impersonation access token",
    "fuzzing differential testing crash root cause",
    "reverse engineering disassembly decompilation windows object security",
)


def _emit(obj: dict) -> None:
    print(json.dumps(obj, indent=2, sort_keys=True, default=str))


def _home(args) -> Path:
    if getattr(args, "home", None):
        return Path(args.home).expanduser().resolve(strict=False)
    try:
        return Path(br.get_hermes_home()).expanduser().resolve(strict=False)
    except Exception:
        return Path(os.environ.get("HERMES_HOME") or
                    (Path(os.environ.get("LOCALAPPDATA", "")) / "hermes"
                     if os.environ.get("LOCALAPPDATA") else Path.home() / ".hermes")).resolve(strict=False)


def _cache_path(home: Path) -> Path:
    return home / "cache" / "skill-retrieval" / f"index-v{ir.SCHEMA_VERSION}.json"


@contextlib.contextmanager
def _scoped_home(home: Path):
    """Bind HERMES_HOME to the canonical path for standalone manifest reads."""
    previous = os.environ.get("HERMES_HOME")
    os.environ["HERMES_HOME"] = str(home)
    try:
        yield
    finally:
        if previous is None:
            os.environ.pop("HERMES_HOME", None)
        else:
            os.environ["HERMES_HOME"] = previous


def _read_cache(home: Path):
    path = _cache_path(home)
    if not path.exists():
        return None, None, str(path), "cache-missing"
    try:
        raw = path.read_bytes()
        if len(raw) > ir.MAX_CACHE_BYTES:
            return None, None, str(path), f"cache-too-large:{len(raw)}"
        payload = json.loads(raw.decode("utf-8"))
        if not isinstance(payload, dict):
            return None, None, str(path), "cache-root-not-object"
        if payload.get("schema") != ir.SCHEMA_NAME:
            return None, None, str(path), f"schema-mismatch:{payload.get('schema')!r}"
        if payload.get("schema_version") != ir.SCHEMA_VERSION:
            return None, None, str(path), (
                f"schema-version-mismatch:{payload.get('schema_version')!r}"
            )
        if not isinstance(payload.get("skills"), list):
            return None, None, str(path), "skills-not-list"
        if not isinstance(payload.get("scorer"), dict):
            return None, None, str(path), "scorer-missing"
        return payload, path.stat(), str(path), None
    except Exception as exc:  # corrupt cache is a diagnostic result
        return None, None, str(path), f"cache-invalid:{type(exc).__name__}:{exc}"


def _skill_id(skill) -> str:
    if isinstance(skill, dict):
        return str(skill.get("skill_id") or skill.get("name") or "").strip()
    return ""


def cmd_status(args) -> int:
    home = _home(args)
    payload, st, path, error = _read_cache(home)
    manifest_error = None
    fresh = None
    current_fingerprint = None
    if payload is not None and not args.offline:
        try:
            with _scoped_home(home):
                current_fingerprint = ir._fingerprint(br._corpus_manifest())
            fresh = current_fingerprint == payload.get("fingerprint")
        except Exception as exc:
            manifest_error = f"{type(exc).__name__}: {exc}"
    if payload is not None:
        skills = payload.get("skills") or []
        disabled = payload.get("disabled_by_platform") or {}
        report = {
            "command": "status",
            "home": str(home),
            "cache_path": path,
            "cache_exists": True,
            "cache_valid": True,
            "cache_bytes": st.st_size,
            "cache_age_s": round(max(0.0, time.time() - st.st_mtime), 3),
            "schema": payload.get("schema"),
            "schema_version": payload.get("schema_version"),
            "generation": payload.get("generation"),
            "built_at": payload.get("built_at"),
            "skill_count": len(skills),
            "disabled_platforms": sorted(disabled.keys()),
            "fingerprint": payload.get("fingerprint"),
            "current_fingerprint": current_fingerprint,
            "fresh": fresh,
            "manifest_error": manifest_error,
            "refresh_interval_s": ir.DEFAULT_REFRESH_INTERVAL_S,
            "cache_enabled": os.environ.get("SKILL_RETRIEVAL_CACHE", "1"),
            "runtime_enabled": os.environ.get("SKILL_RETRIEVAL_RUNTIME", "1"),
        }
    else:
        report = {
            "command": "status",
            "home": str(home),
            "cache_path": path,
            "cache_exists": Path(path).exists(),
            "cache_valid": False,
            "error": error,
            "manifest_error": manifest_error,
            "refresh_interval_s": ir.DEFAULT_REFRESH_INTERVAL_S,
        }
    _emit(report)
    if args.strict and (payload is None or fresh is False):
        return 1
    return 0


def cmd_validate(args) -> int:
    home = _home(args)
    payload, _st, path, error = _read_cache(home)
    report = {
        "command": "validate",
        "home": str(home),
        "cache_path": path,
        "cache_valid": payload is not None,
        "cache_error": error,
    }
    try:
        with _scoped_home(home):
            manifest = br._corpus_manifest()
            current_fingerprint = ir._fingerprint(manifest)
            active = br.load_active_skills()
        active_ids = {_skill_id(s) for s in active if _skill_id(s)}
        report["active_skill_count"] = len(active_ids)
        report["current_fingerprint"] = current_fingerprint
    except Exception as exc:
        report["ok"] = False
        report["error"] = f"{type(exc).__name__}: {exc}"
        _emit(report)
        return 1
    if payload is None:
        report["ok"] = False
        _emit(report)
        return 1
    cached_ids = {_skill_id(s) for s in payload.get("skills", []) if _skill_id(s)}
    report.update({
        "cached_skill_count": len(cached_ids),
        "fingerprint_matches": payload.get("fingerprint") == current_fingerprint,
        "missing_from_index": sorted(active_ids - cached_ids)[:50],
        "extra_in_index": sorted(cached_ids - active_ids)[:50],
        "missing_count": len(active_ids - cached_ids),
        "extra_count": len(cached_ids - active_ids),
        "disabled_platforms": sorted((payload.get("disabled_by_platform") or {}).keys()),
    })
    report["ok"] = bool(
        report["fingerprint_matches"]
        and not report["missing_count"]
        and not report["extra_count"]
    )
    _emit(report)
    return 0 if report["ok"] else 1


def cmd_rebuild(args) -> int:
    home = _home(args)
    runtime = ir.IndexRuntime(cache_enabled=True, refresh_interval=3600.0)
    runtime.start()
    try:
        runtime.request_refresh(str(home), "diagnostics-rebuild", force=True)
        ready = runtime.wait_until_ready(str(home), timeout=args.timeout)
        stats = runtime.stats()
        homes = stats.get("homes") or []
        info = homes[0] if homes else {}
        report = {
            "command": "rebuild",
            "home": str(home),
            "ready": ready,
            "status": info.get("status"),
            "skill_count": info.get("skill_count"),
            "generation": info.get("generation"),
            "build_ms": info.get("build_ms"),
            "cache_hit": info.get("cache_hit"),
            "cache_path": info.get("cache_path"),
            "last_error": info.get("last_error"),
            "metrics": stats.get("metrics"),
        }
        _emit(report)
        return 0 if ready and info.get("status") == "ready" else 1
    finally:
        runtime.stop(timeout=2.0)


def _synthetic_corpus(size: int) -> list[dict]:
    topics = list(BENCHMARK_QUERIES)
    extra = (
        "windows kernel driver ioctl named pipe ipc impersonation access token "
        "object security reverse engineering disassembly decompilation fuzzing "
        "differential testing crash triage root cause analysis"
    )
    skills = []
    for i in range(max(1, int(size))):
        topic = topics[i % len(topics)]
        skill_id = f"bench-skill-{i:05d}"
        description = f"{topic} workflow for Windows security research ({i})"
        skills.append({
            "skill_id": skill_id,
            "name": skill_id,
            "description": description,
            "text": f"{skill_id} {description} {extra}",
        })
    return skills


def _pct(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = min(len(ordered) - 1, max(0, int(round((p / 100.0) * (len(ordered) - 1)))))
    return float(ordered[idx])


def _round_stats(values: list[float]) -> dict:
    if not values:
        return {"count": 0}
    return {
        "count": len(values),
        "mean_ms": round(statistics.mean(values), 3),
        "p50_ms": round(_pct(values, 50), 3),
        "p95_ms": round(_pct(values, 95), 3),
        "p99_ms": round(_pct(values, 99), 3),
        "max_ms": round(max(values), 3),
    }


def cmd_benchmark(args) -> int:
    size = int(args.size)
    skills = _synthetic_corpus(size)
    report = {
        "command": "benchmark",
        "corpus": "synthetic",
        "skill_count": len(skills),
        "queries": list(BENCHMARK_QUERIES),
    }
    with tempfile.TemporaryDirectory(prefix="skill-retrieval-bench-") as tmp:
        home = str((Path(tmp) / "home").resolve(strict=False))
        (Path(tmp) / "home").mkdir(parents=True, exist_ok=True)
        loader_calls = {"n": 0}

        def loader():
            loader_calls["n"] += 1
            time.sleep(0.05)  # simulate slow discovery for cold-callback check
            return skills

        manifest = lambda: ("bench-manifest", size, 1)  # noqa: E731
        runtime = ir.IndexRuntime(
            loader=loader,
            manifest_fn=manifest,
            cache_enabled=True,
            refresh_interval=3600.0,
            cache_dir_for=lambda h: Path(h) / "cache" / "skill-retrieval",
        )
        runtime.start()
        try:
            t0 = time.perf_counter()
            cold_result = runtime.query(home, BENCHMARK_QUERIES[0], top_k=6)
            cold_ms = (time.perf_counter() - t0) * 1000.0
            ready = runtime.wait_until_ready(home, timeout=args.timeout)
            stats = runtime.stats()
            info = (stats.get("homes") or [{}])[0]
            if not ready:
                report["error"] = info.get("last_error") or "build did not become ready"
                _emit(report)
                return 1
            report.update({
                "cold_callback_ms": round(cold_ms, 3),
                "cold_callback_returned_none": cold_result is None,
                "initial_build_ms": info.get("build_ms"),
                "loader_calls": loader_calls["n"],
                "cache_path": info.get("cache_path"),
                "cache_bytes": info.get("cache_bytes"),
            })
            # Uncached distinct queries (each query string is unique).
            uncached = []
            for i in range(80):
                q = f"{BENCHMARK_QUERIES[i % len(BENCHMARK_QUERIES)]} unique{i}"
                t0 = time.perf_counter()
                runtime.query(home, q, top_k=6, platform_hint="cli")
                uncached.append((time.perf_counter() - t0) * 1000.0)
            # Warm repeated queries (bounded result cache).
            for q in BENCHMARK_QUERIES:
                runtime.query(home, q, top_k=6, platform_hint="cli")
            cached = []
            for i in range(60):
                q = BENCHMARK_QUERIES[i % len(BENCHMARK_QUERIES)]
                t0 = time.perf_counter()
                runtime.query(home, q, top_k=6, platform_hint="cli")
                cached.append((time.perf_counter() - t0) * 1000.0)
            report["uncached_retrieval"] = _round_stats(uncached)
            report["warm_repeated_retrieval"] = _round_stats(cached)
            t0 = time.perf_counter()
            _ = ir.WeightedBM25.build(skills)
            report["offline_scorer_build_ms"] = round((time.perf_counter() - t0) * 1000.0, 3)
        finally:
            runtime.stop(timeout=2.0)

        # Cache restore into a fresh runtime: the loader must not be called.
        runtime2 = ir.IndexRuntime(
            loader=lambda: (_ for _ in ()).throw(AssertionError("cache restore called loader")),
            manifest_fn=manifest,
            cache_enabled=True,
            refresh_interval=3600.0,
            cache_dir_for=lambda h: Path(h) / "cache" / "skill-retrieval",
        )
        runtime2.start()
        try:
            t0 = time.perf_counter()
            runtime2.query(home, BENCHMARK_QUERIES[0], top_k=6)
            ready2 = runtime2.wait_until_ready(home, timeout=args.timeout)
            restore_ms = (time.perf_counter() - t0) * 1000.0
            info2 = (runtime2.stats().get("homes") or [{}])[0]
            report["cache_restore"] = {
                "ready": ready2,
                "upper_bound_ms": round(restore_ms, 3),
                "cache_hit": info2.get("cache_hit"),
                "skill_count": info2.get("skill_count"),
                "generation": info2.get("generation"),
                "last_error": info2.get("last_error"),
            }
        finally:
            runtime2.stop(timeout=2.0)

    targets = {
        "warm_repeated_p99_ms_lt_10": report["warm_repeated_retrieval"].get("p99_ms", 999.0) < 10.0,
        "uncached_p99_ms_lt_50": report["uncached_retrieval"].get("p99_ms", 999.0) < 50.0,
        "cold_callback_ms_lt_10": report["cold_callback_ms"] < 10.0,
        "cache_restore_no_loader": report["cache_restore"].get("cache_hit") is True,
    }
    if size <= 1000:
        targets["uncached_mean_ms_lt_10"] = report["uncached_retrieval"].get("mean_ms", 999.0) < 10.0
    report["targets"] = targets
    report["ok"] = all(targets.values())
    _emit(report)
    return 0 if report["ok"] else 1


def cmd_explain(args) -> int:
    home = _home(args)
    runtime = ir.IndexRuntime(cache_enabled=False, refresh_interval=3600.0)
    runtime.start()
    try:
        runtime.request_refresh(str(home), "diagnostics-explain", force=True)
        if not runtime.wait_until_ready(str(home), timeout=args.timeout):
            info = (runtime.stats().get("homes") or [{}])[0]
            _emit({
                "command": "explain",
                "ok": False,
                "error": info.get("last_error") or "index did not become ready",
            })
            return 1
        key = runtime.home_key(str(home))
        state = runtime._peek(key)
        published = state.published if state is not None else None
        if published is None:
            _emit({"command": "explain", "ok": False, "error": "no published index"})
            return 1
        platform = args.platform or None
        disabled = None
        disabled_known = True
        if platform:
            disabled = published.disabled_by_platform.get(platform)
            if disabled is None:
                disabled_known = False
        allowed = published.allowed_view(None, disabled) if disabled_known else None
        query = args.query
        top_k = max(1, int(args.top))
        scorer = published.scorer
        weights, qmeta = ir.build_query_weights(
            query, scorer.synonyms, _prepared=scorer._prepared_synonyms
        )
        ranked, score_meta = scorer.score(
            query, top_k=max(1, len(published.skills)), allowed=allowed
        )
        rank_by_id = {sid: (i + 1, score) for i, (sid, score) in enumerate(ranked)}
        report = {
            "command": "explain",
            "ok": True,
            "home": str(home),
            "query": query,
            "platform": platform,
            "platform_disabled_known": disabled_known,
            "skill_count": len(published.skills),
            "top_k": top_k,
            "query_tokens": qmeta.get("query_tokens"),
            "matched_doc_count": score_meta.get("matched_docs", len(ranked)),
            "query_terms": sorted(weights.items(), key=lambda kv: (-kv[1], kv[0]))[:40],
            "results": [
                {"rank": i + 1, "skill_id": sid, "score": round(score, 6)}
                for i, (sid, score) in enumerate(ranked[:top_k])
            ],
        }
        if args.skill:
            target = None
            for skill in published.skills:
                if _skill_id(skill) == args.skill or str(skill.get("name", "")) == args.skill:
                    target = skill
                    break
            if target is None:
                report["skill"] = {
                    "query": args.skill,
                    "indexed": False,
                    "included_in_top_k": False,
                    "excluded_reason": "not discovered by the active skill loader",
                }
            else:
                sid = _skill_id(target)
                rank_info = rank_by_id.get(sid)
                skill_tokens = set(br.tokenize(
                    " ".join(str(target.get(k, "") or "") for k in
                             ("skill_id", "name", "description", "triggers", "tags", "text"))
                ))
                matched = [
                    {"term": term, "query_weight": weight,
                     "present_in_skill": term in skill_tokens}
                    for term, weight in sorted(weights.items(), key=lambda kv: (-kv[1], kv[0]))
                    if term in skill_tokens
                ]
                disabled_hit = None
                if platform:
                    if disabled is None:
                        disabled_hit = False if disabled_known else None
                    else:
                        disabled_hit = sid in disabled
                excluded = None
                if disabled_hit:
                    excluded = f"disabled for platform={platform}"
                elif not rank_info:
                    excluded = "no query term matched this skill"
                elif rank_info[0] > top_k:
                    excluded = f"ranked {rank_info[0]}, below top_k={top_k} cutoff"
                report["skill"] = {
                    "query": args.skill,
                    "skill_id": sid,
                    "indexed": True,
                    "platform_disabled": disabled_hit,
                    "included_in_top_k": bool(
                        not disabled_hit and rank_info and rank_info[0] <= top_k
                    ),
                    "rank": rank_info[0] if rank_info else None,
                    "score": round(rank_info[1], 6) if rank_info else 0.0,
                    "matched_query_terms": matched,
                    "excluded_reason": excluded,
                }
        _emit(report)
        return 0
    finally:
        runtime.stop(timeout=2.0)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Standalone diagnostics for Hermes skill-retrieval (no Hermes CLI required)"
    )
    parser.add_argument("--home", default=None, help="Hermes home / profile directory")
    sub = parser.add_subparsers(dest="command", required=True)

    p_status = sub.add_parser("status", help="Inspect persistent cache and freshness")
    p_status.add_argument("--offline", action="store_true", help="Skip manifest freshness check")
    p_status.add_argument("--strict", action="store_true", help="Exit 1 if cache missing or stale")
    p_status.set_defaults(func=cmd_status)

    p_validate = sub.add_parser("validate", help="Compare cache against active Hermes skills")
    p_validate.set_defaults(func=cmd_validate)

    p_rebuild = sub.add_parser("rebuild", help="Trigger a foreground rebuild of the cache")
    p_rebuild.add_argument("--timeout", type=float, default=60.0)
    p_rebuild.set_defaults(func=cmd_rebuild)

    p_bench = sub.add_parser("benchmark", help="Benchmark cold callback, restore and warm retrieval")
    p_bench.add_argument("--size", type=int, default=1000, help="Synthetic corpus size")
    p_bench.add_argument("--timeout", type=float, default=120.0)
    p_bench.set_defaults(func=cmd_benchmark)

    p_explain = sub.add_parser("explain", help="Explain retrieval ranking or a skill's exclusion")
    p_explain.add_argument("query", help="Query text")
    p_explain.add_argument("--skill", default=None, help="Skill id or name to explain")
    p_explain.add_argument("--platform", default=None, help="Platform hint (cli/desktop/...)")
    p_explain.add_argument("--top", type=int, default=10)
    p_explain.add_argument("--timeout", type=float, default=60.0)
    p_explain.set_defaults(func=cmd_explain)
    return parser


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
