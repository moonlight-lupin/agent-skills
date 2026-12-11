---
name: story-film
description: >-
  Produce cinematic, emotionally believable AI short films and story series with
  fal.ai models: consistent lifelike characters, restrained acting, directed camera,
  short natural dialogue and a music-led cut. Use for any narrative AI video with
  recurring characters: "AI short film", "AI series", "story video", "keep the same
  face across shots", "realistic skin", "the acting looks fake", "storyboard to
  video", "dialogue scene", "direct the camera", or a project whose clips drift,
  glitch or feel flat. Not for one-off clips with no recurring character or for
  product ads.
license: MIT
compatibility: Needs the fal MCP server (bundled with this plugin). Blender is optional and comes from the separate animation-studio-blender plugin.
metadata:
  version: "0.3.2"
  author: moonlight-lupin
  tags: "video, animation, fal, blender, storytelling"
---


# Story film

A production method for narrative AI video on fal.ai. It came from a breakdown of a viral
AI story series whose clips read as real actors, and it rests on one idea:

**Take every guess away from the model.** A video model asked to invent a face, a room, a
camera move and a performance all at once gets some of them wrong, differently each time.
So decide each of those *before* the video call and hand it over as a reference or a timed
instruction: high-resolution character references, a pre-blocked frame, a second-by-second
performance prompt. The video call is then left with one job: motion.

Each stage below ends in an approved asset that the next stage consumes. Do not skip
ahead: a weak character reference cannot be rescued by a better video prompt, and every
video retry costs far more than an image retry.

## Before any paid call

1. **Find the tools.** This plugin bundles the `fal` MCP server; the `blender` server
   comes from the optional `animation-studio-blender` plugin. `fal` gives
   `recommend_model`, `run_model`, `submit_jobs`, `wait_for_jobs`, `show_media`,
   `estimate_cost`, `upload_file`, `search_guidance` and `read_guidance` (in Hermes
   they appear as `mcp__fal__<tool>`). `blender` gives `get_scene_info`,
   `execute_blender_code` and `get_viewport_screenshot`, and is there only when that
   plugin is enabled on a machine with Blender; without it, use the no-Blender route.
   If the fal tools are missing, stop and tell the user to
   connect fal; do not try to generate another way. There are two routes:
   - **API key** (use this when the machine already has a fal key, and on a server with
     no browser): `hermes mcp add fal --url https://mcp.fal.ai/mcp --auth header`. The
     key is stored in Hermes's `.env`, never in a prompt or a project file.
   - **Browser sign-in**: `hermes mcp add fal --url https://mcp.fal.ai/mcp-relay --auth oauth`.

   If sign-in did not complete, Hermes saves the server disabled: check with
   `hermes mcp get fal` and run `hermes mcp enable fal`.
2. **Read fal's current guidance where it helps.** `search_guidance` lists fal's official
   skills; `character-design`, `character-sheet`, `cinematography`, `fal-shot-craft` and
   `fal-script-writer` cover their topics in more depth than this skill and are kept
   current. Read the one for the stage you are on, not all of them up front.
3. **Pick models with `recommend_model`, not from memory.** Models on fal change monthly.
   `references/fal-routing.md` records what fitted each stage on 2026-12-10 and which
   parameters matter; treat it as a starting point and let `recommend_model` overrule it.
   `recommend_model` picks on fit, not on price: to claim a model is the cheapest, run
   `estimate_cost` on each candidate with the real input and compare the figures.
4. **Agree the spend.** Get the user's budget, call `estimate_cost` on the real inputs
   before each batch, and state the figure. Treat it as a floor: the charge has run up
   to a third higher, so budget the estimate plus half. Draft at low resolution, finish only approved
   shots. Report what each stage cost.

   **When nobody is there to approve** (a one-shot or scheduled run): paid calls are
   refused, by design. Do every free step (story, shot table, anchor text, prompts,
   model choice, cost estimates), write the results to the project folder with a
   `_workings/pending-approval.md` that lists each paid call waiting, its endpoint and
   its estimated cost, then stop. Do not retry the paid call or look for another way to
   make it; it waits for a session with the user.
5. **Check the subject matter.** Default to original characters. A real person's likeness
   needs that person's consent. Characters and worlds from an existing franchise are
   someone else's property: say so once, plainly, and suggest an original cast with the
   same dynamic; fan work for private use is the user's call, commercial use is not safe.

## The pipeline

| # | Stage | Produces | Reference |
|---|---|---|---|
| 1 | Story | beat sheet and shot list | `references/story-and-sound.md` |
| 2 | Character bible | anchor text, hero still, turnaround, emotion set | `references/character-bible.md` |
| 3 | Blocking | a layout frame (and camera path) per shot | `references/blocking.md` |
| 4 | Keyframes | approved first frame per shot, last frame where needed | `references/blocking.md` |
| 5 | Performance prompt | one four-block prompt per shot | `references/performance-prompt.md` |
| 6 | Generate and review | draft clip, then final clip, per shot | `references/fal-routing.md` |
| 7 | Sound and cut | music, dialogue, assembled film | `references/story-and-sound.md` |

### 1. Story — show, don't tell

Write the story as behaviour. The source series runs for minutes on a few seconds of
dialogue; glances, avoidance and changed habits carry the plot. For each beat, write what
a camera would see, never the feeling's name. Choose the music early, because the cut
follows it. Output a shot table: number, duration, framing, who is in it, the one action,
the line if any, what carries in from the previous shot, and which emotion reference it
needs. The emotion stills do not exist yet, so name the emotion in this column
("E1 hurt, held in") and replace each name with the real file once stage 2 has made it.
Get the table approved before generating anything.

### 2. Character bible — detail is what survives a close-up

Faces blur and drift when the model has to invent detail the reference never had. Build,
per character and in this order:

- an **anchor**: a short fixed text description that is pasted unchanged into every
  prompt. Left and right in it mean the character's own left and right;
- a **hero still** at 2K or higher, lit neutrally, with skin described in six layers
  rather than one adjective (real skin is not one colour);
- a **turnaround** made by *editing* the approved hero still, not by re-rolling from text;
- for any film of more than one shot, a **face sheet** and a **body sheet** per character,
  used as references in every keyframe and clip. The build is written as specifically
  as the face, and the body sheet wears fitted clothes so real proportions carry through;
- an **emotion set**: the same face as separate stills for the emotions the story needs,
  each made by editing the hero still.

The anchor is the specification and the hero still must pass it. Copy every line of the
anchor into a check table before the first still, read each small point twice on a
full-size crop, and count "not certain" as a fail (`references/character-bible.md`,
"The anchor check"). If the still fails, generate another; never edit the anchor
to match an image. Only the user may change the anchor, and then every asset made from
the old one is remade.

The emotion set is the "acting database": for each shot you pass the one or two emotion
stills that shot needs, so the model copies a real expression of this face instead of
guessing one. Details and prompt blocks are in `references/character-bible.md`.

### 3–4. Blocking and keyframes — decide the frame before paying for motion

The source creator blocks every scene as an untextured "white model" in Blender, so the
composition, focus and camera path are known before generation. That is what removes the
spatial glitches and the wasted retries. Use the strongest route available:

- **Blender available** (a Blender connector, or `blender` on the command line): build a
  graybox of the set with mannequins, place a camera per shot, render a still per shot and
  a short playblast for any shot with a camera move.
- **No Blender**: generate the layout frame with an image model as a plain clay-render
  blocking image, or go straight to the keyframe.

Before building a shot's camera, write its frame list: what must be whole in the
frame, what is partly in, what is left out, the face size, and what the eyes are on.
Check the layout frame against the list before any keyframe is made from it.

Then make the **keyframe**: an image edit that takes the layout frame, the character
references and the location reference and produces the real first frame of the shot. For a
focus pull or a move that must land on an exact composition, make the last frame too. In
each keyframe prompt name what the eyes are on and what must be whole in the frame, then
check the face against the hero still. Show keyframes to the user and get them approved.
A keyframe that fails its check stops the shot before any clip is paid for: a shot whose
keyframe is wrong will be wrong in motion.

### 5. Performance prompt — four blocks

Write one prompt per shot with four labelled blocks, in this order:

1. **Character and emotional control** — the anchor, wardrobe, and how emotion shows:
   through restraint (a swallow, a held breath, eyes dropping away), not display.
2. **Performance rules** — behaviour that keeps people natural: no look into the lens,
   hands that do something specific, replies that land 0.1–0.3 s late or cut in early.
3. **Continuity** — what must not change from the keyframe and the previous shot.
4. **Timed beats** — a second-by-second timeline: who moves, blinks, turns or speaks at
   which timestamp, and what the camera does across the same seconds.

Keep one continuous action and one camera idea per clip; the timeline breaks that single
action into small beats, it does not pack in several events. Template, a worked example
and each model's reference syntax are in `references/performance-prompt.md`.

### 6. Generate and review

Draft each shot cheaply, look at it, and only then pay for the final. Submit independent
shots together with `submit_jobs`, read them with `wait_for_jobs`, show them with
`show_media`. Review every clip against the checklist below and reshoot by shot number.
Never resubmit a job to check on it. Record each approved asset in the manifest.

When the `animation-studio-guard` plugin is enabled it checks every video request made
after this skill is loaded: a request with no keyframe or reference image, or whose
prompt lacks the four block labels and a timed beat, is refused with the reason (on a
MiniMax H3 route the H3 field format in `references/performance-prompt.md` is accepted
instead). Fix
the request; do not rephrase around the check. Paid fal calls ask the user to approve.
The guard checks the form of the request only. It cannot tell an approved keyframe from
a portrait standing in for one, so the user's approval of the keyframe is the only
check on the image: never pass a hero still or another stand-in as the first frame.

### 7. Sound and cut

Lay the music first and cut the shots to it. Keep generated dialogue, replace or duck the
rest of the generated audio, and burn in any on-screen text in the edit, not in the prompt.

## Review checklist

Reject a clip, and say which line failed, when:

- the face, age, hair, skin or costume differs from the hero still;
- emotion is displayed rather than held (wide mouths, theatrical gestures, instant tears);
- a character looks into the lens without the shot calling for it;
- the camera drifts or moves without a reason the shot table gives;
- anything morphs, pops or changes state inside the clip;
- a spoken line is garbled, mistimed, or the mouth does not match it;
- the transcript of a speech clip has words that are not in the script, or the line twice;
- a mouth moves where the transcript is silent, or two characters share one voice;
- two people who are talking do not look at where the other's eyes are;
- a body does not match its body sheet;
- the skin is uniform, waxy or over-smoothed in close-up.

One failed line usually has one fix: identity → stronger or fewer references; overacting →
tighten block 1 and pass a calmer emotion still; camera → fix the keyframe or supply a
last frame; morphing → split the shot in two.

## Project files

Keep the working folder clean: the finished film and the shot list at the top level,
everything else under `_workings/` (`bible/`, `blocking/`, `keyframes/`, `clips/`,
`audio/`, `prompts/`). Keep `_workings/manifest.json` with one entry per asset: stage,
shot number, endpoint, full input (prompt, seed, reference URLs), output URL, local path,
cost, and approved or rejected. Download approved assets locally; a reshoot three weeks
later needs the exact references and seed, and hosted URLs should not be relied on to
last. New cuts get a version suffix and the old one moves to `superseded/`.

## What this method cannot promise

Wording and references improve the odds; they do not guarantee identity, lip-sync or exact
timing. Say that when it matters, show the user the real clips, and do not describe a
result as matching the reference until someone has looked at it.
