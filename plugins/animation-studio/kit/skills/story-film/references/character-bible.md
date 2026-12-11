# Character bible

Everything downstream copies from these images, so spend the retries here, where they are
cheap. Image model and edit model: see `fal-routing.md`.

## 1. Anchor

A short, fixed description. Write it once, paste it unchanged into every image and video
prompt, and never paraphrase it: a paraphrase is a new character.

```text
ANCHOR — [codename]: [age range], [face shape], [eye shape and colour], [brows],
[nose], [lips], [skin tone and marks: moles, scars, freckles and where],
[hair colour, texture, length, parting], [build and posture], [signature wardrobe].
```

Keep it to what a camera sees. Marks with a location ("small mole under the left eye") are
the cheapest identity lock there is, because they are easy to check in every clip.

Lock identity with marks that have a fixed place (a mole, a scar), not with fine
shapes. Image models do not hold traits such as "brows that meet over the nose", a
slight asymmetry or an exact hairline: in one test the brows met in one still of five
on the same anchor, and an extra line in the prompt did not change that. Keep such a
trait in the anchor if the user wants it, mark it "(soft)", and do not reject a still
for it.

**Left and right are the character's own**, as an actor would use them, not the sides of
the picture. Image models often read "left" as the left of the frame, which puts the
mark on the wrong cheek. So say it in the anchor and in every prompt that names a side:
"his own left cheek, which is on the right of the frame when he faces the camera".

**The anchor outranks the image.** A still that contradicts the anchor (a ring the
anchor rules out, glasses missing, a mark on the wrong side) is rejected and generated
again. Do not rewrite the anchor to match what the model produced: every prompt that
already used the old wording would then describe a different person. If the user
prefers the image, they change the anchor, and assets made from the old one are remade.

## When the user supplies photos of the character

Photos of a real person are that person's likeness. Before uploading or generating
anything, confirm the person is the user or has agreed, and stop if not. This applies
however the user describes the photos ("a character", "a model").

With consent, the photos replace the hero still; do not generate a new one, because a
generated face is a step away from the real one.

- Choose two or three as identity references: a front view of the face, a close view
  of the face, and one that shows the whole body. More references dilute each other.
  Leave out photos where the face is small, turned away or covered.
- Write the anchor from the photos as usual (what a camera sees), and decide the
  film's wardrobe separately.
- In every prompt say what the photos are for: "Images 1 to 3 are the same woman: use
  them only for her identity (face, hair, skin tone, build). Do not copy the clothes,
  props or backgrounds of the reference photos."
- Run the identity check after each edit against the front photo. Report consistency
  of features (hair, face shape, marks, build). Whether it reads as the person is for
  the user and that person to judge: do not state that the likeness is good.
- Keep the photos and everything made from them inside the project folder, and do not
  describe or name the person beyond what the user said.

## 2. Hero still

One neutral portrait per character: chest-up, eye level, soft even light, plain
background, relaxed neutral face. Generate at 2K or above in the film's aspect ratio (the
source series used 2048 × 1080 references). Generate a few, let the user choose one, and
treat the chosen file as the single source of truth.

**Size the face, not the body.** In a wide frame "chest-up" is often drawn from the
thighs up, which leaves the face too small to be a reference for a close-up. State the
framing in the prompt: "the head, from chin to the top of the hair, fills about two
thirds of the frame height; the frame is cut at the collarbone; empty background on
both sides". Reject a still that shows the waist or more, or whose head fills less than
half the frame height.

The hero still is a reference, never a keyframe: its subject is centred and lit flat.
It may look into the lens. Neutral portraits nearly always do (four stills of five in
one test, whatever the prompt said), so do not reject a hero still for its gaze and do
not spend retries on it. The gaze is set per shot, in the keyframe.

### The anchor check

Before the first still is generated, copy **every line of the anchor** into a check
table, one row per line: age, face shape, eyes, brows, nose, lips, skin tone, each
mark, hair, build, wardrobe, and each thing the anchor rules out. Use no other list. A
trait with no row is not checked: in one test the anchor said "dark weathered skin",
the stills came back light-skinned, and nobody caught it because the list had no row
for skin tone.

Then, for each still:

1. Read each row against the image. Large traits (skin tone, hair, build, wardrobe)
   can be read on the whole image.
2. For each small point (a mark, a scar, glasses, a ring), crop that area at full
   size and read the crop twice, as two separate looks. One look at the whole image
   is not reliable for small points.
3. A row passes only when both reads say yes. "Not certain", or two different
   answers, is a fail. Soft traits are recorded and never fail a still.
4. Reject a failing still yourself. Show the user only stills that pass, with the table.

The user makes the final decision; the table is what they decide from.

### The identity check after an edit

Every edit moves the face a little, and a chain of edits moves it further. After each
edit of the hero still (turnaround view, emotion still, keyframe), crop the face at
full size and compare it with the hero still on four fixed points: nose shape,
hairline, facial hair, and the side of each mark. Two reads, as above. A head that is
bowed or turned away hides marks and makes the check less certain: say so in the
table, and leave that still to the user to accept or reject. Always edit from the
hero still, never from another edit.

### Skin in six layers

"Realistic skin" as a phrase gives plastic. Describe skin the way a retoucher would, one
layer at a time. The first five are permanent and go in the hero still; the sixth changes
per scene.

| Layer | What it fixes | Example wording |
|---|---|---|
| 1. Physical state | what the skin is doing | rested, dry indoor air, no makeup beyond tinted balm |
| 2. Regional texture | texture differs by area | fine visible pores across nose and inner cheeks, smoother forehead, faint vertical lip lines, soft vellus hair along the jaw |
| 3. Restrained imperfections | real faces are not clean | two small moles on the left cheek, a faint healed blemish near the chin, slight under-eye shadow; nothing dramatic |
| 4. Highlight distribution | where light catches | soft sheen on the bridge of the nose, brow bone and cupid's bow; no highlight on the cheeks' lower half |
| 5. Semi-matte finish | overall surface | natural semi-matte, not oily, not powdered, no airbrushed smoothness |
| 6. Situational state | changes per scene | just exercised: flushed cheeks and ears, damp hairline, light sheen of sweat on forehead and upper lip |

Add one line on tone variation, because uniform colour is the main tell: "forehead
slightly paler, cheeks warmer and pinker, neck a shade cooler and less saturated".

Layer 3 is where prompts go wrong: too much and the face looks diseased, and blemishes
that are not fixed in place will wander between shots. Name few, place each one.

## 3. Turnaround

Make it by **editing the hero still** ("same person, same light, now three-quarter left /
profile / full body standing"), not by generating from the anchor text. Text re-rolls
produce a cousin, not the same person. Front, three-quarter, profile and one full-body
view are enough. Skip the turnaround when every shot shows the character from the front or three-quarter.

### Character sheets

For a film of more than one shot, or any film with two or more characters, make two
sheets per character before any keyframe, and pass them as references to every keyframe
and every clip that character is in:

- **Face sheet**, 16:9, six cells: top row neutral (front, three-quarter, profile);
  bottom row the three held-in expressions the story needs most (for example hurt and
  hiding it, surprised and touched, a small closed-mouth smile). Head and shoulders,
  the head filling most of each cell.
- **Body sheet**, 16:9, four full-body views side by side: front, three-quarter, side,
  back. Same clothes, hair and proportions in all four. This is also the wardrobe
  reference: say in later prompts "take the clothes from the body sheet".

In testing, a face sheet and a body sheet per character held two women's faces, hair
and clothes across a wide shot and two close-ups, each sheet made in one take. Check
the sheets as one image against the anchor (and the photos, when supplied) before
anything is built from them: an error in a sheet is copied into every shot.

**Bodies are part of identity.** A generic body under the right face reads as a
different person. Write the build in the anchor as specifically as the face (shoulders,
bust, waist, hips, leg length, height), never as one word such as "slim". When the user
supplied photos:

- put the photos that show the body first in the reference list, and say that the
  body's real proportions must be matched and must not be slimmed, flattened,
  averaged or idealised;
- dress the character in fitted clothes for the sheet. Loose clothes hide the figure,
  and the model then fills in an average one. Fitted does not mean revealing: plain
  sportswear is enough;
- add a "body" row to the check table and ask the user to confirm the body sheet
  against the photos. In testing the first body sheets passed the face check and were
  rejected by the user as "not representative": both had been written as "slim build"
  in loose clothes.

## 4. Emotion set

For each emotion the shot table calls for, edit the hero still into a separate
full-resolution still. Typical set: neutral, quiet happiness, sad, hurt but hiding it,
angry, crying, surprised, afraid. Add story-specific ones ("pretending not to care").

Write each as muscle and behaviour, not as a label:

```text
Same person as the reference image, same framing, light, hair and wardrobe. Change only
the expression: [jaw set, lips pressed thin, brows drawn low and together, nostrils
slightly flared, eyes fixed and narrowed, tendons visible in the neck].
Keep every mark and mole exactly where it is.
```

Useful vocabulary:

- **hurt, held in**: eyes drop, lower lip caught briefly between the teeth, a swallow, chin tightens
- **anger**: masseter (jaw) muscle bunched, brows low, lips thin, neck tendons, stillness before the outburst
- **shy or flustered**: eyes flick away then back, small involuntary half-smile suppressed, shoulders rise slightly
- **relief**: shoulders drop, long exhale through the nose, eyes close for a beat
- **fear**: eyes wider with visible upper sclera, lips parted, breath held, head pulled slightly back

Run the identity check after an edit (section 2) on each emotion still before
approving it. Reject any that changed the face to get the expression.

## 5. Using the bible per shot

Video models take a limited number of references (see `fal-routing.md`), and every extra
image dilutes the others. Per shot, per character, pass the face sheet and the body
sheet (a close-up needs only the face sheet). Without sheets, pass the hero still or the
best-angle turnaround view, plus the one or two emotion stills that shot needs.
Add the situational skin layer (layer 6) in the shot's keyframe prompt, never by changing
the hero still.

## 6. Lighting as an emotional control

The source creator prompts lighting separately, per scene, to carry mood. Write a lighting
block for each scene and reuse it word for word across that scene's keyframes:

```text
LIGHT — [scene name]: key [source, direction, quality: e.g. low window light from camera
left, soft], fill [none / bounce from pale wall], practicals [candle at frame right],
colour [warm key, cool shadows], contrast [faces half in shadow], time [late dusk].
```

Mood mapping that tends to work: isolation → single hard side key, deep shadow, cool;
intimacy → low warm practicals, shallow depth of field; dread → top light, eyes in shadow;
release → the scene's first frontal soft light.
