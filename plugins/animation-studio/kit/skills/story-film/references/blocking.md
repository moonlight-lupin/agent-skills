# Blocking and keyframes

The aim is to know what each shot looks like before paying for motion. A layout frame
fixes where everyone stands, where the camera is, and what is in focus. A keyframe turns
that layout into the real first frame. The video model then only has to add movement.

## Route A — Blender graybox ("white model")

Use when Blender can be reached. Pick the route in this order:

1. **Blender on this machine, from the command line.** Fastest and needs no add-on:
   write one Python script that builds the set, the mannequins and the cameras and
   renders the stills, then run it without the window: `blender -b -P script.py -- <output folder>`.
   A studio with a posed mannequin and two stills rendered in about 9 seconds this
   way. If `blender` is not on the PATH, look in the usual install folder (on Windows,
   `C:\Program Files\Blender Foundation\Blender <version>\blender.exe`). Start from an
   empty scene (`bpy.ops.wm.read_factory_settings(use_empty=True)`), use EEVEE, save
   the `.blend` at the end. Pass output paths with forward slashes.
2. **The `blender` MCP tools, Blender on this machine.** Use when the user wants to
   watch or adjust the scene in the open Blender window.
3. **The `blender` MCP tools, Blender on another computer over a tunnel.** It works but
   is slow (one frame took 16 minutes and 11 scripts in testing), and files stay on
   the other computer. Use it only when Blender is nowhere else.

On a long Windows path a command-line tool can fail to open a file that exists. Copy
inputs to a short folder first and work there.

With the MCP tools: call `get_scene_info` first, build with `execute_blender_code`
(Python using `bpy`; keep each call small, one step at a time), and look at the result
with `get_viewport_screenshot` after every step. Each Blender tool call asks the user
to approve, because it runs code inside their Blender.

The first Blender call in a session can take a minute or more while the server starts;
wait for it, do not call again or give up on the route. Do all the Blender work of a
film in one session. If Blender runs on another computer the tools work the same way,
but files Blender saves (renders, the `.blend`) are on that computer, and the
server's image-viewing tool (`look`) fails there because it looks for the file on this
one. Render to a file on the Blender computer, then have it copied here (for example
with `scp`, or by the user) and view the copy.

**If the server runs in safe mode** (a call is rejected with a message about an
allowlist, or the user says safe mode is on), it accepts only plain scripts. These
rules were confirmed against the server on 2026-12-10 (10 of 11 scripts written this
way were accepted first time); the rule set is the server's and may change, so its
rejection message outranks this list. Write this way from the first call, because
each rejection costs a minute or two:

- one small step per call, a few dozen lines at most;
- plain statements and `for` loops calling `bpy` directly;
- no `lambda` (rejected: "use def"), and no helper names of your own: write the steps
  out inline;
- imports: `bpy`, `bmesh`, `mathutils` and pure-Python standard library modules such
  as `math`. Not `os`, `subprocess` or `pathlib`;
- rendering, saving and import/export **are allowed through Blender's own operators**:
  set `scene.render.filepath` and call `bpy.ops.render.render(write_still=True)`;
  save with `bpy.ops.wm.save_as_mainfile`. Do not touch files from Python itself
  (`open()`, `os`).

When a script is rejected, read the message: it names the line and the rule. Fix that
one thing and resend; do not rewrite the script in a different style. If the same step
is rejected three times, stop and tell the user. They can turn safe mode off and
approve each call instead.

1. Build the set from primitives at real-world scale: floor, walls, key furniture, doors,
   windows. Untextured, one pale material. Real scale matters because lens and distance
   then behave like a real camera's.
2. Place a mannequin per character (a simple rigged figure or capsule at the right
   height), posed roughly for the shot. Give each a flat distinct colour so the image
   model can be told "the blue figure is Image 2".
3. Add one camera per shot. Set focal length deliberately: 24–35 mm for wides, 50 mm for
   two-shots, 85 mm and above for close-ups. Name the cameras by shot number.
4. Render per shot: a still at the film's aspect ratio, and for any shot with a camera
   move, a 3–6 second low-sample playblast of that move.
5. Check each still against the shot's **frame list** (below) before showing it, and
   move the camera or the objects until it passes. Then show the stills to the user as
   a storyboard. Fixing a composition here is free; no keyframe is made from a layout
   that fails its list.

### The frame list

Write one per shot before building its camera, and keep it with the shot through the
layout frame and the keyframe:

```text
Shot [n] frame list
Whole in frame: [the one or two things that must be fully visible]
Partly in frame: [things that anchor the picture but may be cut by the edge]
Outside the frame: [things deliberately left out]
Face size: [head as a share of frame height, e.g. about one half]
Eyes on: [the object or person, which must be in "whole" or "partly"]
Eyeline: [where the eyes point in the frame and how steeply, e.g. down 25 degrees to frame left]
Camera: [height above the floor, tilt up or down, lens]
```

- **Mirrors and glass.** If a mirror, window or polished floor is in frame, the list
  says what it reflects. A person in front of a mirror has a reflection, showing their
  back when they face the camera, in line with them and the camera. A keyframe with a
  mirror and no reflection fails; so does a reflection standing somewhere the camera
  angle cannot explain. If the reflection is not wanted, take the mirror out of the set.
- Whatever the eyes are on belongs in the frame. A reading close-up whose page is
  outside the frame cannot show what he reads.
- Name what an object rests on. A page that is whole in frame while its table is
  outside reads as floating: put the table edge in "partly".
- A layout made for a close-up tends to come out tighter than asked (a head at 70
  percent of frame height is an extreme close-up). To hold a face and a prop
  together, move the camera back and use a longer lens: in one test 3 m at 100 mm
  held the head and a whole page.
- If the list cannot be met in one frame, it is two shots.
- **Eyelines must agree across a cut.** When two people talk, each close-up's eyeline
  points at where the other person's eyes are. If one sits and one stands, the seated
  one looks up and the standing one looks steeply down, and the close-up of the
  standing one is shot from low (about the seated person's eye height, tilted up),
  showing a little under the chin and the upper room behind. Write the height of each
  person's eyes in the shot table, and derive each close-up's camera height, tilt and
  eyeline from those numbers. Check the two close-ups side by side before making
  either clip: a level eyeline on a standing figure makes the seated one seem to
  stand. This was the main fault in a test scene.
- **A mannequin layout is for wide and medium shots.** In a close-up the mannequin is
  a sphere and tells the image model nothing; a limb left over from the wide pose can
  block the lens. For close-ups take only numbers from the 3D scene (camera height,
  distance, tilt, lens, what is behind the head) and write them into the keyframe prompt.

Route B uses the same list: check the generated layout against it.

One set model serves every shot in that location, which is also what keeps the room the
same from shot to shot. Save the `.blend` under `_workings/blocking/`.

An agent can write these scenes from the story description, but it places things by
numbers and cannot see the result: always render and look at the stills, and expect the
user to nudge cameras by hand.

## Route B — no Blender

Generate the layout with the image model instead:

```text
Untextured clay render, plain grey materials, flat studio light, no faces, no detail.
[Framing and lens: e.g. eye-level medium two-shot, 50 mm]. [Set: three concrete
things and where they are]. A blue mannequin [position, pose, facing]. A red mannequin
[position, pose, facing]. [What is nearest the camera / what is in focus].
```

It is less exact than a 3D scene and the room will not be identical between shots, so
also generate one **location plate** per location (the empty set, properly lit, no people)
and pass it as a reference to every keyframe in that location. For simple shots (single
close-ups, inserts) skip the layout and write the keyframe directly.

## Keyframes

One image-edit call per shot. References, in a stated order, and a prompt that says what
each one is for:

```text
Image 1 is the layout: keep its composition, camera height, lens and the position and
pose of each figure exactly. Image 2 is [character A]: replace the blue mannequin with
this person, same face, hair, marks. Image 3 is [A's emotion still]: use this expression.
Image 4 is [character B]: replace the red mannequin. Image 5 is the location.
[ANCHOR A] [ANCHOR B] [wardrobe for this scene]
[LIGHT block for this scene]
[Skin situational layer if any: e.g. flushed, damp hairline after exertion]
[Focus: sharp on A's eyes, B soft in the background]. Photographic, [lens], film still.
```

When there is no layout frame (a close-up, an insert, or a simple two-shot without
Blender), leave Image 1 out and describe the framing in words instead: start the prompt
with "Image 1 is [character A] ... Image N is the location; place them as follows:" and
then give lens, camera height, who stands where, who faces whom and what is in focus.

Three lines belong in every keyframe prompt:

- **What the eyes are on.** Name the object or person the character looks at ("his
  eyes are on the page in his hands"). "Not looking at the camera" does not hold; a
  named target does. Where the character looks past the camera, give a direction the
  camera can see: "at a point about 30 degrees to his own left, past the camera".
- **What must be whole in the frame.** Carry over the shot's frame list from the
  layout stage (write one now if the shot had no layout): the one or two things that
  must be fully inside the frame, what is partly in, and what is left out. A face
  close-up and a whole prop rarely fit together in 16:9: asked for both, the model
  gives a medium shot with the prop cut off. Choose one, or make two shots (the
  close-up, then an insert of the prop).
- **How big the face is.** For a close-up, give the size as in the hero still ("the
  head fills about two thirds of the frame height").

Before showing a keyframe, run the identity check after an edit
(`character-bible.md`, section 2) and check the three lines above, each small point
on a full-size crop, read twice; "not certain" is a fail. A keyframe that fails stops
the shot: do not pay for a clip from it. Output at 2K or higher so a close-up carries
real facial detail into the video model.

### When to make a last frame too

- **Focus pull**: first frame sharp on A with B soft, last frame the reverse. Same
  composition, only focus differs. Make the last frame by editing the first.
- **A move that must land somewhere exact**: a push-in ending on a specific close-up.
- **Any camera move that matters.** A move asked for only in words is often ignored: a
  slow half-metre push-in written into the timed beats came back as a static camera.
  Render the camera's end position in Blender, make the last frame from it, and pass
  both frames.
- **A pose that must be reached**: a hand that ends on a door handle.

Skip it otherwise; a forced last frame on a shot that did not need one makes motion stiff.

Vendor guidance for first and last frames (collected by the rea-video project from the
model makers' guides; not tested here except where said):

- **One change between the two frames.** Same composition and subject, one thing
  different. Frames that differ too much are read as a cut or a morph; split such a
  shot in two.
- **A first frame the action can start from.** Choose a pose with room to move, not the
  peak of the action. If the camera will push in, frame the first frame wider; if the
  subject will walk left, leave space on the left.
- **Name where a camera move starts and ends.** "Slow dolly-in" alone moves very
  little; "from a full shot to a close-up" moves. This fits the static push-in above.
- **With a first frame, the words are for motion.** Several makers say that describing
  again what the frame already shows weakens the motion. The four-block prompt restates
  the picture on purpose, for continuity; if a shot comes back too still, cut the
  restated description before anything else.
- **Clean, sharp frames.** No subtitles, logos or watermarks in a frame, no motion
  blur, and no smaller than the output size; a blurred hand or face gets worse.

### Carrying continuity between shots

For shots that continue an action, use the last frame of the approved previous clip as a
reference (some models return it directly; otherwise extract it with ffmpeg) alongside
the hero stills. Do not use it as the *only* identity reference: small errors compound
down a chain of clips, so always re-anchor to the bible.

When a clip opens on the previous clip's last frame, the picture softens a little at
each handover, faces first (vendor guidance, not measured here). Keep such chains
short, go back to a clean keyframe when the shot allows, and at the join drop about
the last six frames of the first clip and the first frame of the second.

The same last frame is the reference for a cut to a new angle in the same scene: "Image 1
is the last frame of the previous shot; make the close-up of the woman at its left, same
room, clothes, light and the bottle she holds". In testing this kept room, clothes and
props across a wide shot and two close-ups. Small garment details still drift (a
neckline changed), so name each garment and point at the body sheet.

Light asked for in words is often overruled: three keyframes asked for faces in shadow
with rim light from behind and all came back lit from the front. If the light matters
to the scene, light the 3D layout that way, or check it as a row of the frame list and
retry.

## Feeding motion to the video model

- **Still shots and simple moves**: keyframe as first frame, camera move described in the
  timed-beats block.
- **Complex or specific camera paths**: pass the Blender playblast as a reference video
  and say "follow the camera movement of Video 1; take people, set and light from the
  first frame and the reference images". Check the endpoint accepts reference video.
- **Follow shots** (camera tracking a moving character through a wide scene): the
  playblast route is the reliable one; from text alone the camera tends to wander.
