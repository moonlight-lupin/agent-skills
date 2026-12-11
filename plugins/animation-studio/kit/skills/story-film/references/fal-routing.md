# fal routing and cost discipline

Checked against the fal catalog on **2026-12-10**. Model line-ups move fast: confirm each
choice with `recommend_model` (pass the `operation`, the sources you will supply and any
hard requirement such as duration, resolution or native audio) and build the input from
the `input_contract` it returns. If a model named here is gone or superseded, use what
`recommend_model` selects and carry the method across. Copy endpoint IDs exactly.

## Stage → operation → model that fitted

| Stage | `operation` | Fitted on 2026-12-10 | Parameters that matter |
|---|---|---|---|
| Hero still | `text-to-image` | `google/nano-banana-3` | `resolution: "2K"` (or `"4K"` for a face plate), `aspect_ratio` of the film, `num_images` 2–4 to choose from |
| Turnaround, emotion set, keyframes | `image-edit` | `google/nano-banana-3/edit` | `image_urls` in the order the prompt names them, `resolution: "2K"`, same `aspect_ratio` |
| Shot from a keyframe, no dialogue | `image-to-video` | `minimax/h3-max/image-to-video` | `image_url`, optional `end_image_url`, `duration` up to 15, `resolution` 480P draft / 768P / 1080P, `prompt_expansion_mode` (required) |
| Shot with character references | `reference-to-video` | `minimax/h3-max/reference-to-video` | `image_url` first frame, `reference_image_urls` (called `Image 1…` in the prompt), `reference_video_urls` for camera or motion, `end_image_url`; at most 12 reference files |
| Dialogue shot, long take, many references | `reference-to-video` | `bytedance/seedance-2.5/reference-to-video` | `image_urls` (called `@Image1…`), `audio_urls` for a voice reference, `generate_audio: true` for lip-synced speech, `duration` 4–30, `draft: true` for a 480p preview, `return_last_frame: true` |
| Long single take at 1080p | `image-to-video` | `alibaba/happy-wan/image-to-video` | `start_image_url`, `end_image_url`, `duration` up to 45, `audio` on by default |
| Music | `music` | ask `recommend_model` | length, instrumental or vocal |
| Voice replacement, lip-sync | `text-to-speech`, `lip-sync` | ask `recommend_model` | see fal's audio guidance for voices and consent |

Notes on the reference routes:

- **First frame.** H3 routes pin the first frame with `image_url`. The Seedance
  reference route has no first-frame field: put the keyframe first in `image_urls` and
  say in the prompt "@Image1 is the first frame; open exactly on it". When the opening
  frame must be exact, use an image-to-video endpoint instead.
- **Aspect and resolution.** Not every endpoint takes `aspect_ratio`. Image-to-video
  endpoints such as `minimax/h3-max/image-to-video` have no such field and take the
  clip's shape from the input image, so make every keyframe in the film's aspect
  ratio. Reference routes usually do take it. Read the endpoint's input schema
  (`get_model_schema`, or the `input_contract` from `recommend_model`), set
  `resolution` on every shot and `aspect_ratio` wherever the field exists, so the cut
  does not mix sizes. A draft is small: 480P from a 2720 × 1530 keyframe came back as
  832 × 480.
- **Values are case sensitive and differ per endpoint.** One endpoint wants `"480P"`,
  another `"480p"`. Copy each value from that endpoint's schema, never from another
  endpoint's request.
- **Speech.** `minimax/h3-max/reference-to-video` speaks a quoted line from the prompt
  and moves the lips with it (tested 2026-12-11, two close-ups, one line each), so a
  dialogue shot does not need a different model. The Seedance 2.5 routes were priced at
  about US$4.64 for one 10-second 720p clip against US$0.81 on H3 Max, and fal's notes
  say they often reject inputs with faces: estimate before choosing them.
- **Sheets as references.** Pass the keyframe as `image_url` and the character sheets
  as `reference_image_urls`; say in the prompt which image is whose face sheet and
  body sheet. References beyond the included allowance add a little to the price.
- **Voice.** A voice reference is a short audio clip passed as reference audio
  (`audio_urls` on Seedance, called `@Audio1`; `reference_audio_urls` on H3, called
  `Audio 1`) with a line in the prompt saying whose voice it is. Without one, expect the
  voice to differ between shots and two characters to share one voice; a written voice
  description did not separate them in testing. Make the reference clips with a
  text-to-speech model (`recommend_model`, operation `text-to-speech`): one distinct
  voice per character, 3 to 10 seconds. H3 takes clips of 2 to 15 seconds, at most 15
  seconds combined.

Choosing between the video routes:

- Start with what `recommend_model` selects for the shot.
- A shot with a spoken line needs an endpoint whose schema says it generates speech.
  Check the schema field, not the model's reputation.
- A focus pull or exact landing needs first-and-last-frame support.
- A specific camera path from a playblast needs reference-video support.
- Use one video model for all shots in a scene where you can; mixing models inside a
  scene shows as a change in texture and colour.

## Files

Local images, playblasts and audio must be uploaded before a model can read them:
`upload_file` (or `request_upload` then `verify_upload`) returns a URL to pass in the
input. Output URLs from earlier jobs can be passed straight into later jobs. Download
anything approved into `_workings/` and record both URL and local path in the manifest.

## Cost discipline

1. `estimate_cost` on the exact input before each batch; tell the user the figure and
   keep a running total against their budget. `recommend_model` returns the model that
   fits best and does not compare prices, even when asked for a cheap one. When the
   draft model should be the cheapest, list the candidates (`search_models`), run
   `estimate_cost` on each with the same input, and choose from the figures. Say
   "cheapest of the N compared", not "cheapest".

   **An estimate is a floor.** fal's reported cost has come in 7 to 35 percent above
   the estimate on image calls, because the model returned more output tokens than
   estimated. Hold the budget against the estimate plus half: do not start a call
   whose estimate times 1.5 does not fit in what is left. After each call, record the
   reported cost, not the estimate, in the manifest and the running total.
2. Spend in this order, cheapest first: bible images → layout frames → keyframes → draft
   clips → final clips. Get approval at each step before moving to the next.
3. Draft video at the lowest resolution the endpoint offers (or its draft mode), check
   performance, timing and identity there, then regenerate only approved shots at final
   resolution. Reuse the seed where the endpoint has one, knowing that a resolution
   change can still alter the take.
4. Prove the pipeline on one shot end to end before batching the rest. The first shot
   always exposes something (a reference that is ignored, a rewrite mode that breaks
   timing) that would otherwise be paid for many times over.
5. Batch independent shots with `submit_jobs`; keep the returned job handles; read them
   with `wait_for_jobs`. Never resubmit to check a job.
6. A shot that fails three times is a planning problem, not bad luck: simplify the
   action, split it in two, or fix the keyframe.

## When the budget is small

Cut in this order, and tell the user what was cut:

1. Fewer shots, not shorter ones: tell the story in four to six shots.
2. Emotion stills only for the lead, and only the emotions the shot table uses.
3. Skip the turnaround when every shot is frontal or three-quarter.
4. Skip layout frames; go straight to keyframes.
5. Review every shot as a draft, and finish at a middle resolution, not the top one.
6. One or two spoken lines at most; dialogue shots cost the most retries.

Never cut the hero stills or the keyframes: they are the cheapest stage and the one
every later stage depends on.

## Safety filters

Requests can be refused for violence, minors, real people or franchise characters.
Report a refusal to the user as a refusal; do not reword a prompt to get around a filter.
Change the content instead (an original character, an implied rather than shown act).
