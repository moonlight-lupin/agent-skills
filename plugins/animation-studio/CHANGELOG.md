# animation-studio

## 0.3.2

- Skill: the MiniMax H3 field format as a second way to write a speech shot on H3
  routes (three fields, dialogue tag, single time points, no prohibitions), and vendor
  guidance on first and last frames and on chained clips. Source: the capability notes
  of rea-video (Apache-2.0), reworded. One test clip; see the README.
- Guard: a prompt in the H3 field format on an H3 route passes the video check without
  the four block labels. It must fill both sound fields and use time points, not ranges.

## 0.3.1

From a third test (one character, two spoken lines) and a follow-up take.

- Skill, speech: a shot with a line is 4 to 5 seconds and holds the line and a brief
  lead-in; the looks before and after it go in separate shots with no dialogue in the
  prompt. Every clip with a line moved the mouth outside the line for 3 to 4 seconds,
  and "lips closed" did not stop it. Not yet run as a combination.
- Skill, speech: prompts for speech shots are written as fragments with one labelled
  dialogue line, because narrative sentences were read aloud.
- Skill, speech: the voice reference clip is now optional and marked unproven. It kept
  one voice's pitch close, did not reduce mouth movement at 7.5 or 2.3 seconds, and
  the takes made with one overacted.

## 0.3.0

- New skill `animation-studio:one-shot-film`: a longer multi-shot film in one run from
  the user's story, with one round of questions about the look only. Self-checks with
  retry limits replace the approval gates; ends with a cut to music and a report.
  Photoreal by default, other styles supported; Blender blocking when available.
  Tested on one 15-second single-shot clip; chained shots not yet run.
- Guard: budget mode (`budget_usd`, `max_paid_calls`) for unattended runs. Under the
  ceiling paid calls are allowed without a prompt; at it they are refused. Ledger
  entries gain `cost_usd` where fal's result names a cost.
- Guard: loading either skill turns the video-request check on; the nudge names both.
- Guard: costs are read when a job finishes (`run_model` result or a later
  `wait_for_jobs`), once per job. New setting `unpriced_call_usd` for results that name
  no cost, which video results did not.
- Skill: Blender from the command line on the same machine is the first blocking route;
  the tunnel route to another computer is the last.
- Skill: rules for photos the user supplies (consent first, photos replace the hero
  still, two or three references, likeness is the user's to judge).
- Skill: a mirror in frame must show a correct reflection; a camera move that matters
  gets a last frame.
- Skill, from a three-shot two-character test with speech: a face sheet and a body
  sheet per character before any keyframe; the build written as specifically as the
  face, in fitted clothes, confirmed by the user against supplied photos; eyeline and
  camera height in the frame list, with close-up pairs checked together; mannequin
  layouts for wide and medium shots only.
- Skill, speech: nothing speakable in the prompt except the line; a distinct voice
  description per character; lines land about a second late; every speech clip and the
  finished film are checked by transcript; no time-varying loudness normaliser.
- Routing: H3 Max reference-to-video speaks quoted lines; Seedance 2.5 priced about
  six times higher for the same clip.
- Skill, from the retest: a voice reference clip per speaking character, because a
  description alone left two characters with one voice; 3 seconds of margin after a
  line, which landed up to 2.6 seconds late; "lips closed" in every silent beat and a
  check for mouth movement where the transcript is silent.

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
