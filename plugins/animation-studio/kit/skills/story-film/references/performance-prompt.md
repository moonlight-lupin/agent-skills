# Performance prompt

Generated acting fails in a predictable way: it performs the emotion at the audience.
Faces go wide, gestures go big, people stare at the lens, and lines are delivered in
clean turns that no real conversation has. The four blocks exist to prevent each of those.

## Template

```text
CHARACTER AND EMOTIONAL CONTROL
[Name A] is [reference label]. [ANCHOR A]. Wearing [wardrobe].
[Name B] is [reference label]. [ANCHOR B]. Wearing [wardrobe].
Emotion is shown through restraint, never display. [A] is [inner state], and it shows
only as [two or three small physical behaviours]. [B] is [inner state], shown as [...].
No exaggerated expressions, no theatrical gestures.

PERFORMANCE RULES
Nobody looks at the camera. Eyes move before the head does. Blinks are natural and
irregular. Hands are occupied: [what each person's hands are doing]. Breathing is
visible in the shoulders. Speech is conversational, slightly imperfect; [B] starts their
line about 0.2 seconds before [A] has finished.

CONTINUITY
Same faces, age, hair, skin marks and wardrobe as the first frame and references for the
whole clip. Same location and light: [LIGHT block in one line]. No new people or objects
enter. No cuts.

TIMED BEATS (total [N] s)
0.0–1.5 s: [action]. Camera: [locked off / move and why].
1.5–3.0 s: [action].
3.0–5.5 s: [A] says, [delivery note]: "[line]"
5.5–[N] s: [reaction, held]. Camera: [...].

SOUND
[Room tone and two or three sounds caused by visible actions. No music.]
```

## How to write each block

**Emotional control.** Name the inner state once, then translate it into things a camera
sees. A useful test: if the sentence could be a stage direction for a silent film actor
in a close-up, keep it; if it is an adjective, replace it. Restraint behaviours: holding
back tears (eyes glassy, rapid blinks, look up and away), swallowing, a breath taken and
held, jaw working, a half-started word abandoned, looking away at the moment of
greatest feeling.

**Performance rules.** These are the same in most shots; keep a project-wide copy and
adjust the hands line and the overlap line per shot. The 0.1–0.3 second overlap or delay
between speakers is what makes dialogue sound like two people instead of two recordings.

**Continuity.** Restate everything in absolute terms. The model has not seen the previous
shot; "same as before" means nothing to it.

**Timed beats.** One continuous action, divided into three to six beats. Give each beat a
time range, and put the line of dialogue in its own beat with a delivery note. Leave the
last one to two seconds for a held reaction with no new action: the held look after the
line is usually the strongest moment, and it gives the editor a clean cut point. Keep
clips to roughly 4–10 seconds; longer timelines are followed less faithfully.

## Dialogue

- Keep lines short: at natural pace about 2.5 words per second, so a 3-second beat holds
  7 words. Fewer is better. Most shots should have none.
- Write hesitation into the text itself: "I— I don't need help from you." A stutter
  described in a note is often ignored; one written into the line is spoken.
- Give delivery as behaviour: "quietly, not meeting his eyes", not "sadly".
- Only write lines for an endpoint that generates speech (see `fal-routing.md`). On a
  silent endpoint, describe the mouth movement only if the shot needs it and add the
  voice afterwards with a lip-sync or dubbing model.
- **A voice reference clip is optional and unproven.** Where the endpoint accepts
  reference audio, a short clip of the character's voice kept one character's pitch
  close across shots (216 Hz in the reference, 205 and 195 Hz in two lines). It has not
  been shown to give two characters two voices: a written description alone did not
  (two women described as "soft low" and "light, higher-pitched, slightly breathy" came
  back tagged as one speaker, about 199 Hz against 225 Hz), and two references in one
  scene have not been tried. It did not help the picture either. The three speech takes
  made with a reference had more silent mouth movement and a more distressed face than
  the one made without, at both 7.5 and 2.3 seconds of reference; those were different
  shots, so that is a warning, not a result. Use one when a consistent voice matters
  more than a restrained face, make it with a text-to-speech model saying a neutral
  sentence that is not in the script, and pass it with the line "Audio 1 is her voice"
  (see `fal-routing.md`, Voice). Otherwise leave it out, keep a written voice
  description word for word in each of the character's shots, and separate or replace
  voices in the edit. For a real person, use only a voice that person agreed to; never
  imitate their real voice from recordings without their consent.
- **The model speaks any sentence it can find.** Put no sentence in the prompt that
  could be said aloud except the line itself. Do not describe what the listener has
  just been told ("she has been told that she was the better one today" was spoken by
  an off-screen voice as "He was the better one today"), and do not narrate the scene
  in full sentences: a block of narrative sentences was read aloud in place of the
  line. Write every block of a speech prompt as fragments ("Rooftop, night. Standing at
  the rail. Phone at her ear. Eyes on the skyline."), and give the line once, on its
  own, labelled: `DIALOGUE (the only words spoken): "I got the part."` Add: "Before and
  after it nobody speaks; no off-screen voice."
- **A speech shot holds the line and little else.** Every clip with a line in its
  prompt had the mouth moving outside the line, for 3 to 4 seconds of a 10-second clip,
  and "lips closed" written into the silent beats did not stop it. Clips with no
  dialogue in the prompt showed none. So keep a shot with a line to 4 or 5 seconds: a
  lead-in of about a second, the line, and the cut. That also halves its price.
- **Reactions go in their own shots.** The look before the line and the held look after
  it are separate clips with no dialogue in the prompt, cut against the speech shot.
  In a speech shot the last-seconds held reaction from "Timed beats" does not apply.
- **Speech lands late.** Lines started 1 to 2.6 seconds after their timed beat in
  10-second clips. Time the line to start within the first second, and expect to trim
  the head and tail of the clip to the transcript's word timestamps.
- Still write "lips closed" for any silent moment and put breath through the nose; it
  costs nothing, but do not rely on it.

Short speech shots with separate reaction shots follow from the tests above but have
not been run as a combination.

### Check every speech clip by transcript

Frames cannot show what was said. Run each clip with a line through a speech-to-text
model (`recommend_model`, operation `speech-to-text`, with timestamps and speaker
labels; it costs a fraction of a cent) and compare with the script:

- the words are the scripted line and nothing else;
- it is said once;
- it starts and ends inside the clip, with silence after it;
- in a scene with two speakers, the speaker labels differ;
- **no mouthing:** take the word timestamps from the transcript, sample a frame every
  half second outside them, and look at the mouth of each character in frame. An open
  or moving mouth where the transcript is silent fails the clip.

A clip with extra or repeated words fails and is regenerated, or the extra words are
cut out in the edit (see `story-and-sound.md`, Assembly). Mouthing cannot be fixed in
the edit except by cutting away: trim the clip to start just before the line, or cover
the silent stretch with the other character's shot. Transcribe the finished film
too: that is the only proof a muted passage stayed muted.

## Reference labels differ by model

The prompt must refer to references the way the endpoint expects. Check the schema's
field descriptions. On 2026-12-10: MiniMax H3 routes use `Image 1`, `Video 1`, `Audio 1`
by position in each list; Seedance routes use `@Image1`, `@Video1`, `@Audio1`.
Write "[Name A] is Image 2" (or "@Image2") in block 1 so every later mention of the name
resolves to that face.

## The MiniMax H3 field format

MiniMax publishes its own prompt format for the H3 family. On an H3 route a speech shot
may be written this way instead of the four blocks; the guard accepts either. The rules
below come from MiniMax's guides and third-party guides as collected by the rea-video
project (Apache-2.0, github.com/JuneYaooo/rea-video, `capabilities/prompting.yaml`),
reworded here. They were not tested by that project line by line.

```text
integrated_multimodal_description: Image 1 is the face sheet of the woman in the first
frame; she keeps this face. [Shot 1] Locked-off medium close-up at night. She looks down
at the phone in her hands, lips together. Her thumb presses the screen once and she
lifts the phone toward her chin. At 00:01.000, as the phone stops rising, (S1) says
quietly into the phone <d>[English] I got the part.</d> As the line ends her lips come
together and she holds still, eyes on the phone.
overall_soundscape: Her one quiet line. A distant city hum and a light wind.
non_diegetic_music: N/A
```

- **Three fields, in English.** Picture and action; then ambient sound and effects in
  one to four sentences; then music, or `N/A`. Fill both sound fields: an empty one
  invites extra voices.
- **The line goes in a tag.** `(S1) <d>[English] the words</d>`, one speaker number per
  character for the whole film, delivery and action outside the tag. No ellipsis inside
  it. A narrator is "says in an off-screen voiceover", with the visible mouth closed.
- **Single time points, not ranges.** `At 00:03.500`, rising through the shot. A cut is
  `[Shot 2] At 00:03.500, the camera cuts to: ...`, so a speech shot and its reaction
  shot can be one generation. Give each shot at least two seconds.
- **Say what is there, not what is absent.** A list of forbidden things brings them
  into the clip. Write "lips together", not "no talking".
- **Tie the line to a visible action**, more so with a voice reference, where the
  wrong person may speak.
- **Lines land late**: time them early and keep the action before them short.
- First frame and reference material cannot be combined on MiniMax's own API. fal's
  reference-to-video route accepts both; MiniMax's API refuses clips under 5 seconds,
  fal's schema does not (read 2026-12-11).

Tested once (2026-12-11, the prompt above with one more word in the line, 5 seconds, no
voice reference): the transcript was the scripted line, once, with nothing else. "Hey"
came 1.2 seconds after its time point and the rest of the line 1.5 seconds after that.
The mouth was open for about 1.5 seconds outside the words, against 3 to 4 seconds in
the 10-second four-block takes. That is the same share of the clip, so the shorter
length explains the gain at least as well as the format does. Cuts inside one
generation have not been tried.

## Prompt rewriting

Some endpoints rewrite the prompt before generating (H3 routes require a
`prompt_expansion_mode`). A rewrite can loosen a hand-timed timeline. For timed
performance prompts, try the mode that disables or minimises rewriting first, compare one
shot against the default, and keep whichever follows the beats better. This is a
judgement from how the parameter is described, not a measured result.

## Worked example

Two original characters at a fencing academy. Shot 14: after a bout in which he pulled
her back from a fall, he tells her to be careful; she is flustered and covers it.

```text
CHARACTER AND EMOTIONAL CONTROL
Mara is Image 2. Early twenties, narrow face, grey-green eyes, straight dark brows, small
mole under the left eye, ash-blonde hair tied back with loose strands at the temples,
slight build, very upright posture. White fencing jacket unzipped at the collar.
Idris is Image 4. Early twenties, broad face, dark brown eyes, short black curls, faint
scar through the right eyebrow, tall, relaxed shoulders. Same fencing whites, mask under
his arm.
Emotion is shown through restraint, never display. Mara is flustered and grateful and
refuses to show either: it appears only as eyes that will not stay on his face, a
swallow before she speaks, and colour in her cheeks from exertion. Idris is concerned and
slightly amused, shown as a steady look and the smallest lift at one corner of the mouth.
No exaggerated expressions, no theatrical gestures.

PERFORMANCE RULES
Nobody looks at the camera. Eyes move before the head does. Blinks are natural and
irregular. Mara's hands are busy unfastening her glove; Idris holds his mask against his
hip. Both are still breathing hard, visible in the shoulders. Speech is conversational
and imperfect; Mara begins her reply about 0.2 seconds before Idris has finished.

CONTINUITY
Same faces, age, hair, marks and fencing whites as the first frame and references
throughout. Same training hall: tall arched windows camera left, late-afternoon light,
warm key from the windows, cool shadow on the right, dust in the air. Skin flushed and
slightly damp at the hairline on both. No one else enters. No cuts.

TIMED BEATS (total 9 s)
0.0–1.5 s: Mara, in the foreground, tugs at her glove strap, eyes down. Idris steps into
the background, soft focus. Camera: locked off, medium close on Mara, 85 mm.
1.5–4.0 s: Focus pulls slowly to Idris as he says, low and even: "You shouldn't have
lunged like that."
3.8–6.5 s: Focus returns to Mara. She glances up at him, away, swallows, and says,
quickly, not meeting his eyes: "I— I don't need lessons from you."
6.5–9.0 s: She looks back down at the glove. Her mouth tightens against a smile she
does not allow. Idris, soft in the background, watches her a moment longer. Hold.

SOUND
Large empty hall, faint reverb. Glove strap, breathing, a distant door. No music.
```

Notes on why it works: the line overlap is in the timestamps (3.8 s starts before 4.0 s
ends); the stutter is written into the line; the last 2.5 seconds are a held reaction;
the only camera idea is one focus pull out and back, which the first and last frames can
pin down.
