# animation-studio

Narrative AI video in Hermes: a production method for short films and story series with
consistent, believable characters, the fal.ai MCP server it drives, hooks that keep a
weaker model on the method, and an optional Blender MCP server.

The method takes every guess away from the video model. Faces, the frame, the camera and
the performance are each decided first and handed over as a reference or a timed
instruction, so the video call is left with one job: motion.

## What is in the box

Hermes loads MCP servers only from portable packages (`plugin.json`) and hooks only from
native plugins (`plugin.yaml`), so this plugin is three parts in one folder. Hermes
discovers all of them when the folder is in `plugins/`; you enable the ones you want.

| Part | Hermes name | Kind | Provides |
|---|---|---|---|
| `kit/` | `animation-studio` | portable, no Python | skill `animation-studio:story-film`; MCP server `fal` |
| `guard/` | `animation-studio-guard` | native | hooks `pre_llm_call`, `pre_tool_call`, `post_tool_call` |
| `blender/` | `animation-studio-blender` | portable, no Python, optional | MCP server `blender` |

The kit alone gives the skill and the fal tools. The guard alone does nothing useful.
Blender is separate because Hermes starts a package's local servers as soon as the
package is enabled, with or without the app, and refuses `hermes plugins install` for
a package whose app is missing. In 0.1.x the Blender server sat in the kit and ran
`uvx blender-mcp` on machines that had no Blender.

### The skill

`animation-studio:story-film` is a seven-stage pipeline, each stage ending in an asset the
user approves before the next one spends money:

1. Story: beats written as behaviour, a shot table, music chosen early.
2. Character bible: fixed anchor text, a 2K hero still with skin described in six layers,
   a turnaround and an emotion set made by editing that still.
3. Blocking: a Blender graybox render per shot, or a generated layout frame without Blender.
4. Keyframes: the real first frame of each shot, built from layout, characters and location.
5. Performance prompt: four labelled blocks ending in second-by-second timed beats.
6. Generate and review: cheap draft, then final, reshoot by shot number.
7. Sound and cut: music first, shots cut to it.

### The MCP servers

| Server | Transport | Notes |
|---|---|---|
| `fal` | Streamable HTTP, `https://mcp.fal.ai/mcp-relay` (browser sign-in) or `https://mcp.fal.ai/mcp` (API key) | Model search, cost estimates, generation, uploads, fal's own guidance. |
| `blender` | stdio, `uvx blender-mcp` | In `animation-studio-blender`; enable it only on a machine with Blender. Marked `untrusted`: every call asks first, because it runs Python inside your Blender. The package is now a wrapper that installs `mcp-for-blender`, its new name. |

Blender is optional. Without it the skill uses generated layout frames; you lose exact
camera paths and a room that is identical from shot to shot.

### The hooks

| Hook | What it does | Setting |
|---|---|---|
| `pre_llm_call` | Once per session, when the request looks like a narrative video project, tells the model to load the skill. Plugin skills are not listed in the system prompt, so weaker models do not find it unaided. | `nudge` (default `true`) |
| `pre_tool_call` | After the skill is loaded in a session, refuses a fal video request that has no keyframe or reference image, uses a text-to-video endpoint, or whose prompt lacks the four block labels and timed beats. The refusal names what to fix. | `lint`: `skill` (default), `always`, `off` |
| `pre_tool_call` | Sends every fal generation call (`run_model`, `submit_jobs`) to Hermes's approval prompt with the endpoints and the session's running count. Fails closed where nobody can answer. | `approve_spend` (default `true`) |
| `post_tool_call` | Keeps a ledger of fal generation calls (time, session, endpoints, status) in plugin state, capped at 500 entries. A refused call is not recorded; a call that returned an error is recorded as `error` and left out of the session count. No prompts or media URLs are stored. | — |

Every hook fails open: an error inside one never blocks a tool call. Read-only fal tools
(model search, estimates, job polling) are never prompted or blocked.

The method check looks at the form of a request, not at the picture. It cannot tell an
approved keyframe from a portrait used in its place, so approving each keyframe stays
your job.

With nobody to answer the approval prompt (a one-shot `hermes chat -q`, a scheduled
run), paid calls are refused. The skill then does the free steps, writes what is waiting
and its estimated cost to `_workings/pending-approval.md`, and stops.

## Install

```bash
git clone https://github.com/moonlight-lupin/agent-skills
cp -r agent-skills/plugins/animation-studio ~/.hermes/plugins/
hermes plugins enable animation-studio
hermes plugins enable animation-studio-guard
```

Then connect fal, by one of two routes. The entry this writes replaces the package's
URL but keeps its settings.

With an API key (works on a server with no browser; Hermes asks for the key and stores
it in its `.env` as `MCP_FAL_API_KEY`):

```bash
hermes mcp add fal --url https://mcp.fal.ai/mcp --auth header
```

If the machine already has `FAL_KEY` in Hermes's `.env`, you can instead set the `fal`
server's header in `config.yaml` to `Authorization: Bearer ${FAL_KEY}`.

Or with browser sign-in:

```bash
hermes mcp add fal --url https://mcp.fal.ai/mcp-relay --auth oauth
```

`hermes mcp add` tests the connection before it saves. If that test fails (for example
sign-in was not completed), the server is saved disabled. Check and enable it:

```bash
hermes mcp get fal
hermes mcp enable fal
```

For Blender (optional, and only on a machine that has it): install Blender, then

```bash
hermes plugins enable animation-studio-blender
```

Install the add-on from
[mcp-for-blender](https://github.com/ahujasid/mcp-for-blender) (formerly `blender-mcp`;
`uvx blender-mcp` still works and installs the renamed package), and start its connection from
Blender's sidebar. Hermes offers the `blender` tools from the next session.

The first Blender call in a session is slow: the server process took about a minute to
start in testing, and the first call longer. Later calls answer in under a second, so
keep the Blender work of a film in one session.

### Blender on another computer

`animation-studio-blender` looks for Blender on the machine where Hermes runs, so it
offers nothing when Hermes is on a server and Blender is on your PC. Leave it disabled
there and connect by hand:

1. On the PC, open Blender and start the add-on's connection. It listens on the PC's
   local address only (port 9876 by default), so it cannot be reached directly.
2. Open an SSH tunnel so that port 9876 on the Hermes machine reaches port 9876 on the
   PC. From the Hermes machine, if the PC accepts SSH: `ssh -N -L 9876:127.0.0.1:9876 you@pc`.
   From the PC, if only the Hermes machine accepts SSH: `ssh -N -R 9876:127.0.0.1:9876 you@server`.
3. On the Hermes machine, add the server (`--env` goes before `--args`):

   ```bash
   hermes mcp add blender --command uvx --env DISABLE_TELEMETRY=true --args blender-mcp
   ```

4. Choose one of two safe set-ups, and tell the model which one is on:
   - add `trust: untrusted` to the `blender` entry in `config.yaml`, so every call
     asks you first (what the bundled package does); or
   - set `BLENDER_MCP_SAFE_MODE=1` in the server's environment, so the server itself
     rejects scripts outside its allowlist. This works with nobody at the keyboard,
     but it rejects ordinary Python: see `references/blocking.md` in the skill.

Renders are written on the PC. The server's image-viewing tool looks for the file on
the Hermes machine and fails with "No such file or directory", so copy the render
across (for example `scp you@pc:path/to/shot10.png .`) and view the copy.

In safe mode, scripts may render and save through Blender's own operators and may
import `bpy`, `bmesh`, `mathutils` and pure-Python standard library modules; `os`,
`subprocess`, `pathlib`, lambdas and helper names of the model's own are rejected.

The tunnel carries commands that run Python in your Blender. Keep it bound to the
local address at both ends, and close it when the session ends.

Upgrading from 0.1.x: copy the folder again, then restart the gateway so the old
`uvx blender-mcp` processes stop (`hermes gateway restart`). The Blender server stays
off until you enable `animation-studio-blender`.

Start a new session and ask for a short film. Change a setting with
`hermes plugins config animation-studio-guard`.

## Trust notes

- The `blender` server is a third-party package (`blender-mcp`, which since 2.0.0 only
  installs `mcp-for-blender`) fetched by `uvx` at its latest version,
  and its main tool executes arbitrary Python in Blender. Keep it `untrusted`, or pin a
  version you have reviewed by adding your own `blender` entry with `hermes mcp add`.
- fal generation costs money. The guard asks before each call; the skill estimates cost
  before each batch and drafts at low resolution first.
- The skill defaults to original characters and flags real people's likenesses and
  franchise characters.

## Tests

```bash
python3 -m pytest plugins/animation-studio/tests/
hermes plugins doctor plugins/animation-studio/kit --ci
hermes plugins doctor plugins/animation-studio/guard --ci
hermes plugins doctor plugins/animation-studio/blender --ci
```

The pytest suite covers the hook logic and the package structure with no Hermes install
and no network.

When testing the skill with a model, give the Blender blocking stage its own run with a
time limit of 15 minutes or more. Server start, reading the scene and a few script
round trips used a 9-minute run before any render was made; a 16-minute run with safe
mode on produced one graybox frame from 11 scripts. Model line-ups on fal change often: `references/fal-routing.md` in the
skill is dated, and the skill tells the model to confirm each choice with fal's
`recommend_model`.

## Provenance

The method was reconstructed from a third-party video breakdown of a viral AI story
series. The six-layer skin description and the four-block performance prompt follow the
structure that breakdown describes; the wording is original, and the fal-specific routing
was checked against the fal catalog on 2026-12-10.
