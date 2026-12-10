# animation-studio

## 0.1.1

Fixes from a field test on Hermes with a weaker model (one paid image, one paid clip).

- Guard: a refused call (lint, denied approval) is no longer written to the ledger or
  added to the session count. A call that returned an error is recorded with
  `status: "error"` and not counted. Ledger entries gain a `status` field.
- Guard: the refusal names `performance-prompt.md` for a prompt problem and
  `blocking.md` for a keyframe problem, not both every time.
- Skill: fal can be connected with an API key (`https://mcp.fal.ai/mcp`) as well as by
  browser sign-in; what to do when nobody can approve a paid call; left and right are
  the character's own; the anchor outranks the image; a face-size rule for the hero
  still; placeholder emotion names at stage 1; the guard does not judge the keyframe.
- Routing: not every video endpoint takes `aspect_ratio`; parameter values are case
  sensitive; `recommend_model` does not compare prices, so estimate each candidate.
- README: the `hermes mcp enable fal` step; `blender-mcp` is now `mcp-for-blender`.

## 0.1.0

First release.

- `kit/` (portable): skill `animation-studio:story-film` with five reference files, and
  MCP servers `fal` (Streamable HTTP, OAuth) and `blender` (`uvx blender-mcp`, gated on
  Blender being installed, `untrusted`).
- `guard/` (native): `pre_llm_call` skill nudge, `pre_tool_call` video-request lint and
  spend approval, `post_tool_call` generation ledger. Settings: `nudge`, `lint`,
  `approve_spend`.
- Tests for the hook logic and the package structure.
