# animation-studio

## 0.2.2

From the first completed graybox render (Blender on a second computer, safe mode on).

- Skill: safe-mode rules corrected to the server's: rendering and saving through
  Blender's operators are allowed; `bmesh`, `mathutils` and pure-Python standard
  library imports are allowed; `os`, `subprocess` and `pathlib` are not.
- Skill: a frame list per shot (whole, partly, outside, face size, eyes on), checked
  on the layout frame before any keyframe is made, then carried into the keyframe.
- README: with Blender on another computer the image-viewing tool fails; copy the
  render across and view the copy.

## 0.2.1

Documentation from a test with Blender 5.3.1 on a second computer. No code change.

- README: "Blender on another computer" (SSH tunnel, server added by hand, the two
  safe set-ups); the first Blender call in a session takes a minute or more; give the
  Blender stage its own test run of 15 minutes or more.
- Skill: `references/blocking.md` says how to write scripts that safe mode accepts,
  what to do when one is rejected, and that renders stay on the remote computer.

## 0.2.0

Fixes from the retest of 0.1.1 and two paid image tests.

- **Changed:** the Blender MCP server moved out of `kit/` into its own optional
  package, `blender/` (`animation-studio-blender`). In 0.1.x, enabling the kit started
  `uvx blender-mcp` on machines without Blender, and `hermes plugins install` would
  have refused the kit there. After upgrading, restart the gateway, and enable
  `animation-studio-blender` only where Blender is installed.
- Skill: the anchor check is now a table with one row per anchor line, small points
  read twice on a full-size crop, "not certain" counts as a fail.
- Skill: the hero still may look into the lens; each keyframe names what the eyes are on.
- Skill: fine shapes (brows that meet) are soft traits; marks with a fixed place are
  the identity lock.
- Skill: an identity check after every edit of the hero still, on four fixed points.
- Skill: each keyframe lists what must be whole in the frame; a close-up and a whole
  prop are two shots. A keyframe that fails its check stops the shot.
- Routing: a cost estimate is a floor; budget the estimate plus half and record the
  reported cost.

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
