---
name: one-shot-film
description: >-
  Make a longer AI video (about 30 seconds to a few minutes, several shots joined) in
  one run from a story or prompt the user describes, asking the user only about art
  style and visuals. Use when the user wants the whole film made without approving each
  stage: "make the video from this story", "just make it", "one shot", "don't ask me
  about the plot", "run it end to end", or an unattended or scheduled film run. Asks a
  single round of look questions, then plans, generates, checks, retries, cuts to music
  and delivers a film with a report. Photoreal by default; other styles on request.
  For stage-by-stage work with approvals, use story-film instead.
license: MIT
compatibility: Needs the fal MCP server and ffmpeg. Uses Blender for blocking when the blender tools are available.
metadata:
  version: "0.3.2"
  author: moonlight-lupin
  tags: "video, animation, fal, blender, storytelling, unattended"
---


# One-shot film

This is the unattended way to run the `animation-studio:story-film` method. The method is
unchanged: decide the face, the frame and the performance before the video call. What
changes is who decides. In story-film the user approves each stage. Here the user answers
one round of questions about the look, and after that **you** are the approver: you check
every asset against written rules, retry within fixed limits, keep the best, and write
down every doubt in a report the user reads with the film.

**First, load `skill_view("animation-studio:story-film")`.** Its `references/` files hold
the prompts, the checks and the model routing; this skill names them and does not repeat
them. Where the two skills disagree, this one wins for this run.

## The contract

- **Ask about the look, once.** Nothing else is asked. Take the story as given: do not
  ask about plot, characters' motives, the ending or the dialogue. Fill gaps in the
  story yourself and list what you assumed in the report.
- **After the look is confirmed, do not stop to ask.** A failed check is retried, then
  accepted with a note. Only the stop conditions below end the run early.
- **Never raise your own ceiling.** The budget, the retry limits and the guard's settings
  are the user's. Do not change plugin settings, and do not look for another way to
  generate when a paid call is refused.
- **Deliver something.** A shorter film with an honest report beats no film.

## Step 0 — preflight (free)

Check, and stop with a clear message if one fails:

1. The fal tools are present (`recommend_model`, `run_model` or `submit_jobs`,
   `wait_for_jobs`, `estimate_cost`, `upload_file`).
2. `ffmpeg` runs.
3. A spending ceiling exists: either the guard is in budget mode, or the user gave a
   budget in this conversation. If a paid call is refused for want of approval, do the
   free steps, write `_workings/pending-approval.md` as story-film describes, and stop.
4. Whether Blender can be reached: the `blender` command or its install folder on this
   machine, or the `blender` tools. Note which; it picks the blocking route.
5. Whether the user supplied photos of a character. If they show a real person, confirm
   consent first (`references/character-bible.md`); this is the one question outside
   the look interview, and it is asked before anything is uploaded.

## Step 1 — the look interview (the only questions)

Ask in one message, as a numbered list with a default for each, so the user can answer
"defaults" or change a few lines. Skip any line the user's prompt already answers.

1. **Rendering.** Default: photoreal live action. Others: stylised 3D, 2D anime, painted
   illustration, stop-motion clay, or a named look described in the user's own words.
2. **Era and world.** Period, place, level of wear.
3. **Palette and grade.** Two or three colours, and warm, cool or neutral.
4. **Light.** Default: motivated practical light, soft, with real shadow.
5. **Lens and camera.** Default: 35 to 85 mm, shallow depth of field, a still or slowly
   moving camera. Alternatives: handheld, wide and deep, locked tableau.
6. **Characters' look.** Age, build, hair, wardrobe, one or two marks with a fixed place,
   for each named character. Offer your own proposal from the story.
7. **Format.** Aspect ratio (default 16:9), target length (default about 60 seconds),
   and music mood. Default: no spoken lines.
8. **Reference images**, if the user has any, and what each is for.
9. **Ceiling.** The budget in US dollars, if it is not already set.

If nobody answers (an unattended run), take every default, say so in the report, and go on.

Write the answers to `look.md` at the top of the project folder: a **LOOK block** (one
paragraph, pasted unchanged into every image and video prompt), one **anchor** per
character, and one **LIGHT block** per location. Show `look.md` once and continue; a
correction from the user at that moment is applied, silence is consent.

### Photoreal and other styles

Photoreal is the default and the hardest: use the six skin layers and the full anchor
check from `references/character-bible.md`. For a stylised look, replace the six skin
layers with a **surface block** that says how this style draws a face and a material
("flat cel shading, two tones, clean ink line", "hand-shaped clay with fingerprints"),
keep everything else (anchor, marks with a fixed place, frame list, four-block prompt),
and write "not photographic" in the LOOK block so no prompt drifts back to live action.

## Step 2 — plan (free)

From the story, write the beat sheet and the shot table as `references/story-and-sound.md`
says, with these limits:

- **Length.** One clip holds one continuous action, 5 to 15 seconds. Length comes from
  the number of shots: about 6 to 10 shots per minute. Do not ask one call for the
  whole film.
- **Fit the plan to the ceiling.** Estimate every paid call in the plan with
  `estimate_cost`, add half (an estimate is a floor), and add one retry per image and
  half a retry per clip. If the total passes the ceiling, cut shots, never checks.
- **Chain.** For each shot write what it carries in from the one before, and whether it
  opens on that shot's last frame (a continuing action) or on a fresh keyframe (a cut).
- **A frame list per shot** (`references/blocking.md`).
- **Spoken lines only if the user asked for them**, and then at most two. Give each
  line its own short shot, 4 to 5 seconds, holding the line and a brief lead-in. Put
  the looks before and after it in separate shots with no dialogue in the prompt. A
  voice reference clip per speaking character is optional and unproven
  (`references/performance-prompt.md`, Dialogue).
- **Eye heights.** For each shot write how high each person's eyes are, and derive the
  close-ups' camera height, tilt and eyeline from that (`references/blocking.md`).

Save `shotlist.md`. Do not ask for approval.

## Step 3 — character bible

Per character: hero still, then a face sheet and a body sheet made from it, and
optionally a short voice reference clip for a character who speaks
(`references/character-bible.md`, "Character sheets"). The sheets are the references for
every keyframe and clip. Write the build as specifically as the face, and dress the body
sheet in fitted clothes so the real proportions carry through. When the user supplied photos of the character, those
photos are the references and no hero still is generated: make the two sheets directly
from the photos, body-showing photos first. The body sheet is the one asset in this
run that a self-check cannot settle: say in the report that the user should confirm it
against the photos.

## Step 4 — blocking

- **Blender on this machine:** write one script per location that builds the graybox set,
  a mannequin per character and a camera per shot, and renders a still per shot, then
  run it from the command line (`references/blocking.md`, Route A). This takes seconds.
  For a shot whose camera moves, render the end position too.
- **Blender only through the `blender` tools on another computer:** the same build, one
  session, with its safe-mode rules. Give this a time box: if the first render has not
  arrived after 20 minutes, or the same script step is rejected three times, switch the
  rest of the film to Route B and note it in the report.
- **No Blender:** Route B. One location plate per location; a generated layout
  frame for any shot with two or more people or a prop that must be placed; straight to
  the keyframe for single close-ups and inserts.

## Step 5 — keyframes

One per shot, from the layout, the references and the frame list. For a shot that
continues an action, add the last frame of the previous approved clip as a reference,
alongside the hero still, never instead of it.

## Step 6 — clips

Write the four-block prompt (`references/performance-prompt.md`; a speech shot on an
H3 route may use the H3 field format described there), with the LOOK block
inside block 1. A dance, a walk or another routine is one continuous action: break it
into two-to-three-second beats, name the tempo, and say which body part leads. Draft at the lowest resolution, check, then finish the accepted take at
final resolution. Use one video model for the whole film where you can. Ask the endpoint
for its last frame when the next shot chains from it; otherwise extract it with ffmpeg.

## The checks: you are the approver

Run the check that `story-film` gives for each asset, with its strict reading rule: each
small point on a full-size crop, read twice, and "not certain" or two different answers
is a fail. What differs here is what happens after a fail.

| Asset | Check | Tries | After the last try |
|---|---|---|---|
| Hero still | anchor check table, one row per anchor line | 3 | keep the still with the fewest failed rows; if a mark with a fixed place is wrong in all three, rewrite nothing, and record it |
| Emotion still, keyframe | identity check after an edit; frame list; what the eyes are on | 3 | keep the best; if identity failed on every try, re-frame the shot wider or cut it |
| Layout frame | frame list | 3 camera moves | go to Route B for that shot |
| Character sheet | anchor check; body row against the photos or the anchor; all cells the same person | 2 | keep the better; list the doubtful rows first in the report |
| Close-up pair | the two eyelines agree with where each person's eyes are (seated and standing, tall and short) | 2 per keyframe | widen to a two-shot |
| Speech clip | transcript: the scripted words, once, nothing else, a different speaker label per character; no open mouth in frames where the transcript is silent | 2 | trim the clip to the line by its word timestamps and cover the rest with a reaction shot; cut extra words out in the edit; or drop the line and keep the picture |
| Draft clip | review checklist on frames | 2 | keep the better take, or cut the shot if a face or object morphs |
| Final clip | same, at final resolution | 1 | fall back to the draft take, upscaled in the edit |

**Checking a clip.** You cannot watch it. Extract frames with ffmpeg at the first frame,
the last frame, and one per second between, and read those: same face as the hero still,
nothing morphed or appeared, the frame list still holds, eyes where the shot says. Say in
the report that motion, timing and sound were not judged, because they were not.

**Change one thing per retry**, and write down what: a tighter prompt line, one reference
fewer, a calmer emotion still, a simpler action. A retry that repeats the same request is
wasted money.

**"Best" has an order:** identity first, then the frame list, then gaze, then everything else.

## Stop conditions

End generation early, assemble what is accepted, and report, when:

- a paid call is refused because the ceiling is reached;
- the remaining budget cannot cover the next shot's estimate plus half;
- three shots in a row end with no accepted clip (the plan is wrong, not the luck);
- a safety filter refuses the content. Report it as a refusal; do not reword around it.

## Step 7 — music and cut

Generate one music track for the whole film (`recommend_model`, operation `music`), to the
total length, in the mood from the look interview. Then with ffmpeg: trim each clip to its
table duration, join in order, lay the music, keep ambience low under it, drop any
generated music inside clips, fade in and out, and set loudness with one fixed gain
(`references/story-and-sound.md`, Assembly). If the film has speech, transcribe the
finished cut and compare it with the script. Extract six frames
across the finished film and check that the grade and the format do not jump between shots.

## Deliver

At the top level of the project folder: the film (`<title> v1.mp4`), `look.md`,
`shotlist.md` and `report.md`. Everything else under `_workings/`, with the manifest
story-film describes.

`report.md` says, in this order:

1. What was made: length, shots planned and shots in the film, resolution.
2. **What to look at first:** every asset accepted with a failed or uncertain check,
   by shot number, with the row that failed.
3. What was cut or changed from the plan, and why.
4. What was assumed about the story and the look.
5. What was not checked: motion, timing, lip-sync, how the voices sound. Words and
   their timing are checked by transcript; say so, and give the transcript.
6. Cost: reported cost per stage and in total, against the ceiling.
7. How to redo one shot: the shot number and the manifest entry to rerun in story-film.

Tell the user the film is a first cut that nobody has watched. Do not call it finished
or say it matches the references.
