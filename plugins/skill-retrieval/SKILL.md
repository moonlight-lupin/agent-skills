---
name: skill-retrieval
description: >-
  Nonblocking BM25 skill retrieval plugin for Hermes Agent. Builds and refreshes
  a persistent in-memory skill index in the background, rewrites the native
  skills list to a compact names-only view, and injects top-K relevant skill
  descriptions per turn. Use when system-prompt skill overhead matters, when
  skill discovery quality matters, or when synchronous indexing causes
  pre_llm_call hook timeouts.
license: MIT
metadata:
  version: 1.0.0
  author: rtrappman-dev (fork of moonlight-lupin)
  platforms: [linux, macos, windows]
  tags: [bm25, skill-retrieval, system-prompt, token-optimization, plugin, nonblocking]
  homepage: https://github.com/rtrappman-dev/agent-skills/tree/main/plugins/skill-retrieval
  upstream: https://github.com/moonlight-lupin/agent-skills/tree/main/plugins/skill-retrieval
  hermes:
    plugin_type: hook
    hooks: [pre_llm_call, on_skill_lifecycle]
    middleware: [llm_request]
---

# Skill Retrieval 1.0.0

This is a **Hermes Agent** plugin (not a Claude Code plugin). It requires
Hermes Agent >= 0.21.1 and the existing `pyyaml>=6.0` dependency.

It provides progressive skill disclosure: instead of sending every full skill
description on every turn, Hermes sends a compact names-only view and this
plugin injects descriptions for the top-K skills matching the current turn.

## What changed in 1.0.0

The `pre_llm_call` hook used to build the catalog manifest, traverse skill
directories, load the persistent cache, and on a miss parse every skill YAML
synchronously. With large catalogs or cold storage that work exceeded Hermes'
30-second hook timeout. Version 1.0.0 moves all of it into a background
`IndexRuntime`:

- **Background worker:** discovery, frontmatter parsing, platform/disabled
  filtering, BM25 construction, JSON cache load/save and optional Jev rerank.
- **Hot callback:** cheap normalized-home key lookup, published immutable
  index read, in-memory scoring, bounded result-cache lookup and injection.
  No filesystem walks, YAML loads, disk-cache reads, HTTP requests or waiting
  on a build lock.
- **Single-flight:** concurrent requests for the same index coalesce into one
  build; lifecycle events only schedule work.
- **Persistent cache:** versioned JSON under
  `<HERMES_HOME>/cache/skill-retrieval/index-v1.json`, isolated per profile,
  validated by schema + SHA-256 manifest fingerprint, written by atomic
  `os.replace`. No pickle. Corrupt or incompatible caches rebuild
  automatically; the last known good published index survives a failed build.
- **Cold start and first turn:** the callback never waits. Until a matching
  index is ready, the `llm_request` middleware preserves the full native
  `<available_skills>` block so names never become unretrievable. Once ready
  and session flags allow, it compacts to names-only and records a marker/signature
  to prevent double processing. Session capability snapshots are handled
  across first-turn ordering between `pre_llm_call` and `llm_request`.
- **Freshness:** manifest change detection happens in the background on
  lifecycle events and on a configurable interval (default 30 s). Disabled
  skills and platform rules are enforced when publishing and restoring, so
  stale cache entries cannot leak.

## Retrieval quality

BM25 remains the local baseline. Queries are normalized (case/NFKC, identifier
splitting, acronym handling) and scored with skill-name, tag and trigger
weighting, names/description field weights, bounded synonym/alias expansion,
and a short-list adjacent-term bonus. Deterministic tie-breaking is score
descending then corpus id. Built-in terminology covers EoP/LPE/privilege
escalation, DoS/crash/hang/resource exhaustion, kernel/driver/IOCTL/IRP,
named pipes/IPC/impersonation, object security/access tokens, disassembly/
decompilation, and fuzzing/differential testing/root-cause analysis. Aliases
are configurable data (`SKILL_RETRIEVAL_SYNONYMS` or
`SKILL_RETRIEVAL_SYNONYMS_FILE`); they are not domain code.

Retrieval recommends relevant skills; it does not restrict what the agent may
investigate or hide complementary skills from other vulnerability classes.

## Configuration

Environment variables (all optional):

- `SKILL_RETRIEVAL_RUNTIME=1` — nonblocking runtime (default). `0` falls back
  to the legacy synchronous path for troubleshooting only.
- `SKILL_RETRIEVAL_CACHE=1` — persistent JSON cache (default on).
- `SKILL_RETRIEVAL_REFRESH_INTERVAL=30` — idle manifest check interval (s).
- `SKILL_RETRIEVAL_COMPACT=1` — names-only system-prompt compaction.
- `SKILL_RETRIEVAL_TOP_K=6` — candidate pool size.
- `SKILL_RETRIEVAL_INJECT_K=6` — injected description count (defaults to
  `TOP_K`; larger values clamp to `TOP_K`).
- `SKILL_RETRIEVAL_SYNONYMS` — inline JSON object of term → alias list/string.
- `SKILL_RETRIEVAL_SYNONYMS_FILE` — UTF-8 JSON file of the same schema.
- `SKILL_RETRIEVAL_RERANK=jev` — enable optional background Jev reranking
  (default off; strict deadline; BM25 order is preserved on failure or when
  no cached rerank is available).
- `SKILL_RETRIEVAL_RERANK_PROVIDER=typesafe|openrouter`,
  `SKILL_RETRIEVAL_RERANK_MODEL`, `SKILL_RETRIEVAL_RERANK_LOG`,
  `SKILL_RETRIEVAL_RERANK_SESSION_CACHE=0|1` — reranker options.

The callback never performs optional reranking HTTP itself. `TOP_K` and
`INJECT_K` are parsed without crashing plugin load.

## Diagnostics

Run the standalone script from the plugin directory with Hermes' Python
(native PowerShell; it prints JSON and never prints secrets):

```powershell
& $python .\scripts\diagnostics.py status --strict
& $python .\scripts\diagnostics.py validate
& $python .\scripts\diagnostics.py rebuild
& $python .\scripts\diagnostics.py explain "eop kernel driver ioctl" --platform cli
& $python .\scripts\diagnostics.py benchmark --size 1000
```

`status` reports cache/generation/skill count/freshness, `validate` compares
the cache with the active skill loader, `rebuild` builds and atomically
publishes once in the foreground, `explain` shows tokenization, ranking and
inclusion/exclusion reasons, and `benchmark` measures cold callback, uncached
and cached warm retrieval, and cache restoration against the acceptance
targets. Diagnostics run out-of-process and never touch a running gateway's
in-memory index; the gateway picks up a rebuilt disk cache on its next refresh.

## Failure behavior

Missing, corrupt, oversized or schema-mismatched cache: ignored and rebuilt in
the background. Interrupted write: atomic replacement keeps old cache valid.
Build failure: last known good index stays published and retries use backoff.
First turn before index ready: full native `<available_skills>` remains.
Missing optional dependency: fail soft to BM25/no rerank. Named profiles and
custom `HERMES_HOME`: separate normalized-home state and cache files.

See `README.md` for architecture, cache format, benchmark table, full
installation/update steps, and recovery procedures. Upstream MIT attribution
is preserved in `LICENSE`.
