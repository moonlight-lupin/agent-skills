# skill-retrieval (Hermes plugin)

Nonblocking, persistent BM25 skill retrieval for Hermes Agent.

- **Repository (this fork):** <https://github.com/rtrappman-dev/agent-skills>
- **Upstream reference:** <https://github.com/moonlight-lupin/agent-skills>
- **Version:** 1.0.0 (fork; upstream was 0.9.0)
- **License:** MIT (upstream attribution is preserved in [LICENSE](LICENSE))

The plugin rewrites Hermes' native `<available_skills>` block to names-only in
outgoing requests and injects the descriptions of skills retrieved for each
turn. Version 1.0.0 moves all skill discovery, YAML parsing, index building and
cache I/O out of the `pre_llm_call` callback into a background
`IndexRuntime`. The callback only reads an already-published in-memory index.

---

## Why 1.0.0 exists

Earlier versions rebuilt the catalog manifest, walked skill directories,
loaded the cache and (on a miss) parsed every skill synchronously inside
`_on_pre_llm_call`. With a large catalog, or a slow or cold filesystem, the
callback could exceed Hermes' 30-second hook timeout:

```
Hook 'pre_llm_call' callback _on_pre_llm_call (plugin 'skill-retrieval') timed out after 30s
```

In 1.0.0:

| Work | Where it runs |
| --- | --- |
| Skill discovery, frontmatter parsing, BM25 build | Background worker thread |
| `/skills` filesystem manifest scan | Background worker thread |
| JSON cache read/write, atomic replacement | Background worker thread |
| Query tokenization, BM25 scoring, result ordering | `pre_llm_call` (in-memory only) |
| Optional Jev reranking | Background worker thread; cached ordering only in the callback |
| Native `<available_skills>` rewriting | `llm_request` middleware |

The `pre_llm_call` callback never calls `os.walk()`, never reads a file, never
opens SQLite, never makes an HTTP request and never waits on a build lock. If
the index is not ready it fails open (returns no injection) and schedules the
background build at most once per home. If a refresh is needed it keeps serving
the last published index until the replacement is atomically published.

---

## Architecture

```
Hermes lifecycle / periodic / first query
                │  request_refresh(home, reason, force=False)
                ▼
        IndexRuntime (one daemon worker thread)
        ├── single-flight coalescing per normalized home
        ├── cooldown + exponential backoff after failures
        ├── disabled-skill / platform rule loader
        ├── versioned JSON cache (schema v1, SHA-256 manifest fingerprint)
        └── builds immutable PublishedIndex
                │  published under a short lock (atomic reference swap)
                ▼
   _on_pre_llm_call ── cheap key ──▶ PublishedIndex
        ├── query result LRU (bounded)
        ├── guarded query weights (BM25, identifier parts, synonyms, alias weighting)
        ├── WeightedBM25.score (in-memory postings, deterministic tie-break)
        └── inject TOP_K descriptions, return immediately
```

Important properties:

- **Immutable publication.** Readers hold a `PublishedIndex` object; a rebuild
  constructs a new object and swaps the reference. Concurrent readers are never
  blocked by a running build.
- **Single-flight.** Repeated requests for the same home share one pending
  state slot. The worker coalesces duplicates and bounds job queue growth.
- **Bounded resources.** The job queue is bounded, the query result LRU is
  bounded, cache size is checked before loading (256 MiB default guard) and
  cache files older than a replacement are removed only after a successful
  atomic swap.
- **Profile isolation.** Every state is keyed by the normalized resolved
  Hermes home (`HERMES_HOME` or `%LOCALAPPDATA%\hermes`). Cache files live
  under that home, so named profiles cannot read each other's caches.
- **Cross-process safety.** Cache writes go to a unique temporary file and use
  `os.replace()` (atomic on Windows when the destination is replaced on the
  same volume). Concurrent writers cannot produce a torn JSON file; readers
  see either the old or the new file.
- **Failure recovery.** Corrupt, truncated, oversized, schema-mismatched or
  index-generation-mismatched caches are ignored and rebuilt. A failed build
  leaves the previously published index in place.
- **Capability-aware compaction.** The `llm_request` middleware only compacts
  native `<available_skills>` to names-only when a retrieval index is actually
  ready for that session/profile and the session's flags allow it. A cold
  first turn keeps the full native skills block until retrieval is available,
  so names never become unretrievable. Once retrieval is available, the
  names-only compaction marker and index signature prevent double-processing.
  Session capability snapshots (tools, toolsets, platform, disabled skills)
  are captured on first turn and reused; `pre_llm_call` never depends on the
  snapshot arriving before it.

### Skill sources

The same catalog loader used by upstream is preserved, now executed only in
the background worker:

- standalone skills under the Hermes home (`skills/`)
- plugin-bundled skills under `plugins/*/skills`
- project-local skills (project directories and `.hermes/skills`)
- configured external skill directories
- profile-specific skill roots resolved from the active Hermes home
- Hermes disabled-skill rules and config
- platform-specific availability filtering
- optional organization visibility when the Hermes host exposes it

### Cache location and format

Default cache file:

```
%LOCALAPPDATA%\hermes\cache\skill-retrieval\index-v1.json
```

For a custom `HERMES_HOME`, or a named profile, the equivalent path is:

```
<HERMES_HOME>\cache\skill-retrieval\index-v1.json
```

The file is UTF-8 JSON (never pickle). Top-level schema:

```json
{
  "schema": "skill-retrieval-index",
  "schema_version": 1,
  "home": "C:\\Users\\rhett\\AppData\\Local\\hermes",
  "generation": 1,
  "built_at": 1790000000.0,
  "fingerprint": "<sha256 of normalized manifest>",
  "skills": [{"skill_id": "...", "name": "...", "description": "...", "tags": [], "triggers": []}],
  "disabled_by_platform": {"cli": ["skill-a"], "desktop": ["skill-b"]},
  "scorer": {"k1": 1.5, "b": 0.75, "avgdl": 120.0, "doc_lens": [], "terms": [], "postings": [], "corpus_ids": []},
  "build_ms": 700.0
}
```

There is no API key, environment dump, user message or secret in the cache.
The cache stores only the index and the visibility metadata needed to restore
it without a filesystem scan. Corrupt or incompatible files are ignored and
replaced.

### Background refresh and invalidation

- Startup schedules a warm in the background (no callback blocking).
- Hermes `on_skill_lifecycle` events only schedule a background refresh; they
  never synchronously rebuild.
- A configurable periodic check (`SKILL_RETRIEVAL_REFRESH_INTERVAL`, default
  30 seconds) compares a cheap manifest fingerprint in the worker. Unchanged
  catalogs keep the published index; changed catalogs trigger a rebuild.
- Skill install, removal, edit, enable/disable, `config.yaml` changes,
  external-root changes and platform changes all change the manifest
  fingerprint and therefore trigger refresh.
- `config.yaml` is read by the worker on the next refresh; a changed config
  changes the fingerprint. A long refresh interval delays discovery of such a
  change but never blocks retrieval; dispatch a lifecycle event or run the
  diagnostics rebuild if an immediate refresh is required.
- Disabled skills and platform rules are applied to the versioned cache key
  and to the published `allowed_view`, so stale disabled entries cannot leak
  through cache restore. When disabled/platform rules cannot be determined,
  the worker conservatively falls back to the unfiltered catalog and records
  the reason in metrics rather than blocking the callback.

### Optional Jev reranking

Disabled by default (`SKILL_RETRIEVAL_RERANK` unset or not `jev`). When enabled
with `SKILL_RETRIEVAL_RERANK=jev`, the callback
never performs the HTTP request. It consumes the last cached reranked order
for an identical query when available; otherwise it injects the BM25 order and
schedules a background rerank with a strict deadline. Failures, timeouts or a
missing optional dependency preserve BM25 ordering. See `scripts/jev_rerank.py`.

---

## Configuration

All configuration is environment-based; there is no new config file.

| Variable | Default | Description |
| --- | --- | --- |
| `SKILL_RETRIEVAL_RUNTIME` | `1` | `1` uses the nonblocking background runtime. `0` is a troubleshooting escape hatch to the legacy synchronous path and can block again. |
| `SKILL_RETRIEVAL_CACHE` | `1` | Set `0` to disable persistent cache read/write. Index still builds in the background. |
| `SKILL_RETRIEVAL_REFRESH_INTERVAL` | `30` | Seconds between background manifest checks when idle. |
| `SKILL_RETRIEVAL_COMPACT` | `1` | Set `0` to disable names-only compaction of `<available_skills>` (retrieval injection still works). |
| `SKILL_RETRIEVAL_TOP_K` | `6` | Positive integer candidate pool size. Invalid or non-positive values warn and fall back to 6. |
| `SKILL_RETRIEVAL_INJECT_K` | `TOP_K` (`6`) | Number of retrieved skill descriptions injected per turn. Values above `TOP_K` are clamped down to `TOP_K`. |
| `SKILL_RETRIEVAL_SYNONYMS` | built-in | Inline JSON object mapping a term or phrase to a list of aliases (or a comma-separated string). Merged with built-in aliases. |
| `SKILL_RETRIEVAL_SYNONYMS_FILE` | none | Path to a UTF-8 JSON object with the same schema as `SKILL_RETRIEVAL_SYNONYMS`. Never executed; malformed files are ignored with a warning. |
| `SKILL_RETRIEVAL_RERANK` | `off` | Set to `jev` to enable optional Jev reranking (background, fail-soft). Any other value disables it. |
| `SKILL_RETRIEVAL_RERANK_PROVIDER` | `typesafe` | Rerank provider: `typesafe` or `openrouter`. |
| `SKILL_RETRIEVAL_RERANK_MODEL` | provider default | Rerank model identifier. |
| `SKILL_RETRIEVAL_RERANK_LOG` | none | Optional path for rerank diagnostics. |
| `SKILL_RETRIEVAL_RERANK_SESSION_CACHE` | `0` | Set `1` to reuse confirmed reranked candidates within a named session. |

`TOP_K` and `INJECT_K` are validated without crashing plugin load (`TOP_K`
must be a positive integer; `INJECT_K` is clamped to `TOP_K`). The retrieval
system recommends skills; it does not restrict what the agent may investigate. Results that merely match an unrelated research
domain are not hidden by overly aggressive filtering.

### Terminology and matching

`WeightedBM25` remains the local baseline. In 1.0.0 the query path adds:

- NFKC/case/underscore hyphen splitting and lightweight identifier/acronym
  extraction (for example `EoP` → `eop`, `elevation`, `privilege`, `escalation`)
- weighted skill-name, tag and trigger fields in addition to description/text
- adjacent-term co-occurrence bonus for short posting lists (phrase-like)
- bounded, configurable synonym and alias expansion
- a small built-in Windows security / reverse-engineering vocabulary covering
  EoP/LPE, privilege escalation, DoS/crash/hang/resource exhaustion, kernel /
  driver / IOCTL / IRP, named pipes / IPC / impersonation, object security /
  access tokens, disassembly / decompilation, fuzzing / differential testing /
  root-cause analysis
- deterministic tie-breaking (score descending, then corpus id)
- a relevance threshold that only suppresses zero-score results, preserving
  complementary matches for other vulnerability classes

Terminology mappings are data, not code: extend them from the environment
instead of editing the engine.

---

## Diagnostics and benchmarks (native Windows)

Hermes has no plugin-specific CLI subcommands; use the standalone script with
Hermes' Python. All commands print JSON and exit non-zero on failure checks.

```powershell
# Inspect cache, generation, age and freshness (default: live manifest check)
& $python .\scripts\diagnostics.py status --strict

# Compare the cache against the active Hermes skill loader
& $python .\scripts\diagnostics.py validate

# Rebuild and atomically publish the cache in this process (foreground)
& $python .\scripts\diagnostics.py rebuild

# Explain query terms, ranking, or why a skill was included/excluded
& $python .\scripts\diagnostics.py explain "kernel driver ioctl privilege escalation" --skill EoP --platform cli --top 10

# Synthetic cold-callback, uncached, cached and restore benchmark
& $python .\scripts\diagnostics.py benchmark --size 1000
```

Use `--home C:\path\to\hermes` (or set `HERMES_HOME`) for a named profile.
No diagnostic prints messages or API keys.

### Measuring a live process

The diagnostics script runs in its own process and never touches the gateway's
in-memory index. `rebuild` writes the cache for the live gateway to pick up on
its next refresh. Inside Hermes, `IndexRuntime.stats()` / `metrics.snapshot()`
report per-home status, `generation`, `skill_count`, `cache_hit`, `build_ms`,
`last_error`, `last_reason`, queue/coalescing counters and the timing
breakdowns listed below.

Structured timing metrics recorded separately include: plugin initialization,
catalog discovery, frontmatter parsing, cache restoration, manifest validation,
index construction, cache publication, query tokenization, BM25 retrieval,
context injection and optional reranking. Logs include cache hit/miss, build
state, generation, profile identity, skill count and failure reason. Logs never
include API keys, secrets or entire user messages.

### Benchmark results

Measured on this Windows 11 host with Hermes' CPython 3.14.9, synthetic
corpora whose skills contain dense overlapping terminology (a deliberately
worst-case match pattern for 5,000-skill stress). Times are milliseconds.
`diagnostics.py benchmark` runs 80 distinct uncached queries and 60 repeated
queries; any target failing makes the command exit 1.

| Skills | Cold callback | Uncached mean / p99 | Cached warm mean / p99 | Cache restore (upper bound) |
| ---: | ---: | ---: | ---: | ---: |
| 873 | 0.94 | 5.20 / 19.68 | 0.009 / 0.017 | 128.2 |
| 1,000 | 0.82 | 5.95 / 26.18 | 0.027 / 0.042 | 142.7 |
| 3,000 | 1.03 | 11.26 / 29.51 | 0.023 / 0.036 | 434.9 |
| 5,000 | 0.50 | 20.62 / 30.58 | 0.023 / 0.037 | 767.8 |

Initial background builds take roughly 0.7–0.9 s for 1,000 skills and 3.4 s
for 5,000 skills on this host; the callback never waits for these builds.
These are indicative single-host measurements, not promises for slower
hardware; the acceptance targets enforced by the benchmark checks are
uncached p99 < 50 ms and cold callback < 10 ms, with cached repeated retrieval
p99 < 10 ms. For ordinary 873–1,000 skill catalogs, uncached warm retrieval
mean is also < 10 ms. A 5,000-skill dense-match stress is intentionally
worst-case; mean scales with matching postings, while cached repeat queries
stay well below 10 ms.

---

## Failure and recovery behavior

| Situation | Behavior |
| --- | --- |
| Cold cache, cold process | Callback returns immediately (None/empty); full native skills block remains until `llm_request` sees a matching ready index; one background build starts. |
| Cache corrupt/truncated | Worker logs reason, ignores cache, builds from live catalog, atomically replaces cache. Last published in-memory index (if any) stays usable. |
| Cache schema/plugin major mismatch | Same as corrupt: rebuild; never deserialize unknown shapes. |
| Build fails | Error recorded in status/metrics; last known good index remains published; retry uses exponential backoff. |
| Lifecycle event storm | Events only schedule; worker coalesces per home and processes single-flight. |
| Hermes home/profile changes | State keyed by normalized resolved home; separate cache file and index; no cross-profile mixing. |
| Windows `os.replace` contention | Unique temp names; replacement retried briefly; failure keeps the old cache and leaves temp file cleanup bounded. |
| Optional dependency missing (PyYAML, reranker client) | Plugin still loads; skills without YAML fail soft to empty corpus until dependency present; rerank falls back to BM25. |
| Retrieval result cache pressure | Bounded LRU drops old query results; index itself is immutable and shared. |

To recover manually on Windows:

```powershell
& $python .\scripts\diagnostics.py status
& $python .\scripts\diagnostics.py rebuild
# If the cache is suspected corrupt:
Remove-Item "$env:LOCALAPPDATA\hermes\cache\skill-retrieval\index-v1.json" -ErrorAction SilentlyContinue
```

Deleting the cache is safe; the next background refresh rebuilds it. Never
delete skills or plugin directories as a cache workaround.

---

## Install / update on native Windows Hermes

1. Clone the fork and check out `fix/skill-retrieval-nonblocking`:

   ```powershell
   git clone https://github.com/rtrappman-dev/agent-skills.git
   cd agent-skills
   git switch fix/skill-retrieval-nonblocking
   ```

2. Copy or link `plugins\skill-retrieval` into the Hermes plugins directory
   under the resolved Hermes home (`%LOCALAPPDATA%\hermes\plugins\skill-retrieval`
   by default, or `%HERMES_HOME%\plugins\skill-retrieval` for a profile).
   Do not copy the plugin's `tests\` or `.pytest_cache` into production if
   you prefer a minimal install; nothing in `scripts\` imports tests.

3. Ensure the Hermes Python environment satisfies `plugin.yaml`:

   ```powershell
   & $python -m pip install "pyyaml>=6.0"
   ```

4. Restart Hermes (or the gateway) so the plugin loads with the new runtime.
   On first startup the cache builds in the background. Do not run a
   synchronous diagnostics rebuild in the gateway process while the gateway
   is handling requests; run it from a separate terminal.

5. Verify:

   ```powershell
   & $python .\scripts\diagnostics.py status
   & $python .\scripts\diagnostics.py explain "windows privilege escalation kernel named pipe"
   ```

6. Update later by pulling the branch, replacing the plugin directory and
   restarting Hermes. Keep the cache directory only if you want warm startup;
   schema/generation checks will rebuild automatically when needed.

### Testing from the checkout

Run from `plugins\skill-retrieval` with Hermes' Python:

```powershell
& $python -m pytest -q
& $python -m compileall -q .
& $python .\scripts\diagnostics.py benchmark --size 1000
```

The suite includes deterministic timeout-regression tests that monkeypatch
slow discovery, slow YAML, slow cache restoration and concurrent builders to
prove the callback returns promptly and never launches duplicate builds, plus
873 / 1,000 / 3,000 / 5,000-skill performance tests and concurrent
rebuild/publication tests.

---

## Compatibility and attribution

- Requires Hermes `>=0.21.1` (`plugin.yaml`), CPython 3.14 tested on Windows 11.
- Hooks: `pre_llm_call`, `on_skill_lifecycle`. Middleware: `llm_request`.
- Python standard library plus the existing `pyyaml>=6.0` dependency; no new
  third-party packages.
- Upstream `moonlight-lupin/agent-skills` and its MIT license are preserved.
  Fork ownership and attribution are in [LICENSE](LICENSE) and
  [plugin.yaml](plugin.yaml).
- Legacy behavior can be forced with `SKILL_RETRIEVAL_RUNTIME=0` for A/B
  diagnosis, but that path is synchronous and is not recommended for large
  catalogs.
