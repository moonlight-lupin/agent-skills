---
name: map-story-explainer
description: >
  Build a vertical (9:16, 1080x1920, ~60-75 s) map-first explainer video from a
  real historical or geographic story, using open NASA Earth Observatory
  satellite imagery, public-domain archive.org footage and booklet scans,
  edge-tts narration with word-level captions, a synthesised ambient score, and
  a Remotion (React) composition animated with the cubic-bezier(.82,0,.3,1)
  easing curve. Use when the user asks to "make a vertical video from a real map
  story", "map story short", "history/geography explainer on a map", "9:16
  documentary short with captions", "a short film about [event] on a map", or
  wants to reproduce or extend the 1960 Valdivia tsunami film. Not for stock
  footage montages, AI-generated image/video (image-studio, clips-studio),
  slide decks, charts or dashboards.
license: MIT
metadata:
  version: 1.0.0
  author: Dphoshoba
  platforms: [linux, macos, windows]
  tags:
    [video, remotion, map, explainer, vertical, nasa-earth-observatory, archive-org, edge-tts, captions, documentary]
  related_skills: [clips-studio, image-studio, pexels-stock-photos]
---

# Map Story Explainer (9:16, Remotion + NASA EO + archive.org)

A reusable workflow for turning one real geographic story into a ~60–75 s vertical film
(1080×1920, 30 fps, H.264/AAC, ~−14 LUFS).

Reference film produced with this skill: "1960 Valdivia tsunami — ONE OCEAN",
71.17 s raw / 71.2 s master, 2135 frames, 1080×1920 @ 30 fps, −14.1 LUFS.

```
story beat ──► asset pack (NASA EO + archive.org + booklet scans)
          ──► narration (edge-tts, word boundaries) ──► src/timeline.json
          ──► ambient bed (numpy synth)  ──► public/audio/music_bed.wav
          ──► Remotion composition (SVG map + HUD header + context strip + captions)
          ──► stills QA loop ──► full render ──► loudness check ──► out/<slug>.mp4
```

## What ships in this skill

```text
map-story-explainer/
├── SKILL.md                 ← you are here
├── README.md
├── LICENSE                  ← MIT
├── package.json             ← Remotion 4.0.551 manifest (deps + example scripts)
├── remotion.config.ts       ← JPEG frames + overwrite
├── scripts/
│   ├── make_narration.py    ← edge-tts per scene + lead padding + src/timeline.json
│   ├── pad_narration.py     ← re-pad existing sN.mp3 → sN.wav, rewrite timeline.json
│   ├── make_music.py        ← numpy ambient bed + rumble / whoosh / impacts / bells
│   ├── bed_probe.py         ← RMS + peak of the bed at the film's key cues
│   ├── caption_check.py     ← preview caption pages (≤34 chars/line) from timeline.json
│   ├── words_dump.py        ← print every word with its absolute time
│   ├── qa.py                ← ffprobe summary + EBU R128 loudness of a render
│   └── loudnorm_master.py   ← two-pass linear loudnorm to −14 LUFS, video copied
└── tests/                   ← pytest checks run by the collection CI
```

The scripts are **project-relative**: each treats the parent of its own folder as the
project root, so copy them into `<project>/scripts/` before running (see §2). They carry
the Valdivia film as a worked example:

- `make_narration.py` → replace `SCENES` (text, lead, tail, kicker) with your story.
- `make_music.py` → move the cue times (quake 5.8–23.5 s, whoosh 24.2 s, impacts 35.2 s and
  45.3 s, bells 6.3 / 24.2 / 62.9 s) to your scene starts, then re-run `bed_probe.py`.
- `loudnorm_master.py out/raw.mp4 renders/<slug>-v1.mp4` takes source/destination args.

---

## 0. Pick and fact-check the story

1. Choose a story that lives **on a map**: a path, a wave front, a border, a route, a
   spreading epidemic. The Valdivia pick works because one rupture at one point radiates
   across one ocean to two far shores (Chile → Hawaii → Japan), which gives a clean
   "origin → travel → arrival → lesson" arc.
2. Write the beats as **7 scenes** (~10 s each): hook, scale, mechanism, first arrival,
   farthest arrival, why it hurt / what changed, closing line.
3. Fact-check every number you put on screen. Sources used for the reference:
   NOAA/ITIC (arrival 14–15 h Hawaii, 22 h Japan), USGS/NOAA (M 9.5, ~1,000 km rupture,
   ~10 min shaking, open-ocean speed ~700 km/h), Hawaii/Japan death tolls (61 / 139),
   UNESCO IOC → International Tsunami Information Centre, Honolulu 1965. Note in the
   script that a U.S. warning centre existed since 1949 — the 1960 gap was *international*.
4. Never let stock imagery imply a false date/place: every NASA EO plate carries its own
   year in the tag (e.g. "NASA EARTH OBSERVATORY · 2010") and the note says what it is.

## 1. Fetch assets

### 1.1 NASA Earth Observatory (NASA EO)

- Media library: `https://science.nasa.gov/earth/earth-observatory/`
- Find articles through the WordPress REST API (the HTML site is behind a WAF that drops
  some scripted requests; the REST API is reliable):

```powershell
$r = Invoke-RestMethod "https://science.nasa.gov/wp-json/wp/v2/search?search=tsunami&per_page=30&_fields=title,url"
$r | ForEach-Object { $_.title + " | " + $_.url }
```

- Open the article, find the hero image under `assets.science.nasa.gov/dynamicimage/...jpg`,
  and request a print-size copy with `?w=2400&fit=clip` (Patagonia portrait comes back
  2400×3200). Save as `public/nasa/nasa_<topic>.jpg`.
- Read the caption: it gives you the honest note (instrument, date, credit line).
  - `88-magnitude-quake-near-concepcion-chile-42993` — subduction-zone topography map of
    the same margin that ruptured in 1960 (2010 M8.8 quake; circles = aftershocks).
  - `strong-aftershocks-rattle-chile-following-big-quake-43123` — variant of the same map.
  - `the-seafloor-focuses-and-merges-tsunami-waves-77331` — 2011 Tōhoku wave-height
    model; the article itself says merging waves are suspected to have doubled the 1960
    Chilean tsunami in Japan/Hawaii. Use it for that link.
  - `deep-ocean-tsunami-waves-off-the-sri-lankan-coast-5198` — MISR sunglint image of the
    26 Dec 2004 tsunami 30–40 km off Sri Lanka (Terra). "A tsunami you can only see from orbit."
  - `north-patagonian-icefield-90341` — Patagonia icefield (optional texture/beauty plate).
- Credit "NASA Earth Observatory" / the instrument credit printed in the article.
  EO imagery is freely reusable with credit.

### 1.2 Internet Archive: newsreel footage

- Search: `https://archive.org/advancedsearch.php?q=<terms>+AND+mediatype:movies&fl[]=identifier&fl[]=title&rows=20&output=json`
- Metadata (license, files): `https://archive.org/metadata/<id>`
- Reference item: `1960-05-27_cataclysm` — Universal Newsreel
  "Cataclysm. Volcano, Tidal Waves, Devastate Pacific Area, 1960/05/27", 158 s, 640×486,
  licence `creativecommons.org/licenses/publicdomain/`. Download the 512kb MP4.
- The autogenerated transcript lives next to it as
  `https://archive.org/download/<id>/<id>_512kb.autogenerated.vtt` — read the VTT timings
  to know which footage belongs to which narration line (the Hilo segment runs
  ~0:57–1:16, harbours ~1:16–1:30, then California/Japan).
- Cut only the segments you need, strip audio, normalise the size so the context strip
  never has to rescale during playback, and slow/accelerate the clip so it fills its
  on-screen slot exactly:

```powershell
ffmpeg -ss 4.4  -t 4.6 -i newsreel.mp4 -an -vf "scale=880:660:flags=lanczos" -c:v libx264 -crf 19 -preset medium -pix_fmt yuv420p clip_c_aerial.mp4   # Chile, aerial
ffmpeg -ss 61.0 -t 8.0 -i newsreel.mp4 -an -vf "scale=880:660:flags=lanczos" -c:v libx264 -crf 19 -preset medium -pix_fmt yuv420p clip_a_wreck.mp4    # Hilo damage
ffmpeg -ss 80.0 -t 8.6 -i newsreel.mp4 -an -vf "scale=880:660:flags=lanczos" -c:v libx264 -crf 19 -preset medium -pix_fmt yuv420p clip_b_harbor.mp4   # Pacific harbours
```

- In Remotion set `playbackRate = clipSeconds / slotSeconds` on `<OffthreadVideo muted>` so
  the cut ends exactly when its plate leaves.

### 1.3 Internet Archive: public-domain booklets as props

- Texts items expose page scans without downloading the 90 MB PDF:
  `https://archive.org/download/<id>/page/n<N>_w1200.jpg` (n0 = cover, n2 = title, n4 = pp. 2–3).
- Reference: `tsunami-seismic-sea-wave-warning-system-coast-geodetic-survey-1965`
  ("Tsunami! The Story of the Seismic Sea-Wave Warning System", U.S. Coast & Geodetic
  Survey, 1965, Public Domain). Page n0 = cover with the woodblock-style wave and
  "TSUNAMI!"; page n4 = "perhaps… the great waves have never touched your town" with a
  Ring-of-Fire globe. Crop to 3:2 with `ffmpeg -vf "crop=W:H:X:Y"` (cover ≈
  `crop=1490:993:580:677`; globe ≈ `crop=1979:1319:100:1200` from the ~2126×3081 scan)
  and save under `public/archive/booklet_*_crop.jpg`.

### 1.4 Basemap

- `world-atlas/countries-50m.json` (Natural Earth, public domain) + `topojson-client`
  `feature()` + `d3-geo` `geoEquirectangular().rotate([150, 0])`. Natural Earth does not
  draw Hawaii at 50m — add five hand-placed ellipses for the main islands.

## 2. Project scaffold

```powershell
# from the skill folder (adjust <skill> if yours lives elsewhere)
cd <project>
New-Item -ItemType Directory -Force -Path scripts | Out-Null
Copy-Item "<skill>\scripts\*" scripts\ -Force
Copy-Item "<skill>\package.json", "<skill>\remotion.config.ts" .
# edit package.json name/scripts, then:
npm install --no-audit --no-fund
# equivalent fresh install:
# npm i --no-audit --no-fund remotion@4.0.551 @remotion/cli@4.0.551 react@19 react-dom@19 d3-geo topojson-client world-atlas typescript @types/react @types/react-dom @types/d3-geo @types/topojson-client
```

```
<project>/
  public/nasa/*.jpg              NASA EO plates (2400 px)
  public/archive/*.mp4|*.jpg     newsreel clips + booklet crops
  public/audio/s1..s7.mp3        raw edge-tts narration per scene
  public/audio/s1..s7.wav        the same with the scene `lead` baked in (played in Remotion)
  public/audio/music_bed.wav     48 kHz stereo ambience (numpy)
  scripts/make_narration.py      TTS + lead padding + timeline.json   ← copied from skill
  scripts/pad_narration.py       re-pad existing mp3s into wav + rewrite timeline.json
  scripts/make_music.py          music bed synthesis
  scripts/bed_probe.py           RMS/peak of the bed at the film's key cues
  scripts/caption_check.py       preview caption pages from timeline.json
  scripts/words_dump.py          print every word with its absolute time
  scripts/qa.py                  ffprobe summary + EBU R128 loudness of a render
  scripts/loudnorm_master.py     two-pass linear loudnorm to −14 LUFS (video copied)
  src/timeline.json              generated: scene starts, frames, word timings
  src/theme.ts                   colours + font stacks
  src/pacific.ts                 projection, geo helpers, camera keys, wave clock, easing
  src/MapBand.tsx                the animated SVG map
  src/Main.tsx                   header, captions, context strip, audio, credits
  src/Root.tsx / src/index.ts    Remotion composition "Valdivia"
  remotion.config.ts             ← copied from skill
  out/raw.mp4                    Remotion render (pre-loudness)
  renders/<slug>-v1.mp4          final master (two-pass loudnorm)
```

The `src/*.tsx` and `src/pacific.ts` files are the story-specific Remotion layer and are
not shipped in this folder — §5 specifies exactly what each one contains so an agent can
rebuild them for a new story. Keep `Valdivia` or rename the composition id in `Root.tsx`
and update the render commands to match.

## 3. Narration + timeline (`scripts/make_narration.py`)

- Use `edge-tts` (installed for Python 3.11: `python3 -m pip install edge-tts`, run the
  script with `python3`). Voice `en-US-AndrewNeural`, rate `-4%`.
- `edge_tts.Communicate(text, voice, rate=RATE, boundary="WordBoundary")` — the default
  `SentenceBoundary` yields **zero** word events; you must ask for `WordBoundary`.
- Collect audio chunks and `{t: offset/1e7, d: duration/1e7, text}` per word, write the
  mp3, then probe its real duration with `ffprobe`.
- **Bake `lead` into the audio** (`pad_lead` in `make_narration.py`, or
  `scripts/pad_narration.py` to re-pad existing mp3s): edge-tts offsets are relative to
  the raw mp3, which starts speaking after ~0.15 s, while the timeline shifts word times
  by `lead`. Prepending `lead` seconds of silence with
  `ffmpeg -i sN.mp3 -af "adelay=<lead_ms>:all=1" -ar 48000 -ac 2 -c:a pcm_s16le sN.wav`
  and playing `audio/sN.wav` in the scene `<Sequence>` keeps voice, captions, camera keys
  and plates on one clock (measured onset = first-word time + 0.15–0.20 s for the soft
  initial consonant). Without this the voice runs 0.35–0.65 s ahead of the captions.
- Per scene: `duration = lead + mp3 + tail`; `startFrame = round(t*30)`;
  `frames = round(duration*30)`; scene start is the frame-quantised time. Word times are
  stored scene-relative (including `lead`). Store `kicker`, `text`, `audio`, `frames`,
  `words`, `start`, `startFrame`, `audioLead`.
- Kick the timeline to `src/timeline.json`; `Root.tsx` reads `totalFrames` from it so
  render length always matches audio.
- Every scene's `text` is the single source of truth for punctuation: edge-tts words are
  bare tokens, so captions re-attach punctuation by aligning tokens to `text`
  (see `withPunctuation` in `Main.tsx`; `scripts/caption_check.py` previews pages).
  Only the em-dash is not spoken (token count = word count + number of "—").

## 4. Ambience (`scripts/make_music.py`, needs numpy only)

```powershell
python scripts\make_music.py      # any Python 3.11+ with numpy; no scipy needed
python scripts\bed_probe.py       # RMS / peak per cue
```

- 48 kHz stereo float → int16 WAV, `DUR = total + 0.5 s`, peak-normalised to 0.90.
- Layers: detuned sine chord pad (D minor → B♭ major → D minor, L/R detune), two one-pole
  low-passed noise "surf" layers, brown-noise rumble under the quake (6→23 s), a band
  noise whoosh at wave launch (24.2 s), pitch-falling thuds + splash bursts at the two
  arrival times (35.2 s, 45.3 s), soft sine bells at quake start / wave launch / final scene.
- Mix by **balance, not by peak**: the file is peak-normalised to 0.90, then plays in
  Remotion at `volume={0.32}` while each narration wav plays at `volume={1.3}`. Run
  `python scripts/bed_probe.py` and aim for, relative to speech mean ≈ −20 dB:
  pad ≈ −31, rumble ≈ −25, whoosh ≈ −26 (never above speech), impacts ≈ −24 with a
  −12 dBFS transient, closing pad ≈ −31. The reference whoosh/thud/splash gains were
  lowered and the closing pad ×2.0 after probing: the first render was 3 dB too quiet
  overall and the whoosh buried the "700 km/h" line.

## 5. Remotion composition

### 5.1 Easing: `cubic-bezier(0.82, 0, 0.3, 1)`

Reference: <https://cubic-bezier.com/#.82,0,.3,1>. Drag-style "fast start, long soft
landing": use it for every camera move, label rise, plate slide and stat change.

- Implement it once in `src/pacific.ts` with Remotion's own bezier solver and use it everywhere:

```ts
import { Easing } from 'remotion';
export const BEZIER: [number, number, number, number] = [0.82, 0, 0.3, 1];
export const clamp = (v: number, a = 0, b = 1) => Math.min(b, Math.max(a, v));
const curve = Easing.bezier(...BEZIER);                       // cubic-bezier(.82, 0, .3, 1)
export const easeBezier = (t: number) => curve(clamp(t));
export const ss = (a: number, b: number, t: number) => easeBezier(clamp((t - a) / (b - a)));
```

- `Easing.bezier(x1, y1, x2, y2)` in Remotion (equivalently CSS `cubic-bezier`) evaluates the
  same curve shown at <https://cubic-bezier.com/#.82,0,.3,1>: very fast start, long soft landing.
  The JS source uses Remotion's own bezier solver so the curve is identical to any CSS animation.

- `ss(a, b, t)` is the workhorse: it is the eased 0→1 fade/slide between two absolute
  times. In the reference, camera keys use `easeBezier((t - a.t)/(b.t - a.t))` between
  keyframes; entrance animations use `ss(sceneStart+0.05, sceneStart+0.5, t)`.
- Keep the curve identical on both sides: do not mix with `spring()` for the same element.

### 5.2 Map (`MapBand.tsx`, 1080×920 SVG at y=410)

- Equirectangular projection rotated to the Pacific: `x = 540 + (lon + 150) * 6`,
  `y = 420 - lat * 6` at k=1 (Chile x≈1000, Japan x≈120, Hawaii x≈510). Everything is
  drawn in stage coordinates and moved by one camera transform
  `translate(540,460) scale(k) translate(-fx,-fy)`.
- Camera keys (`CAM_KEYS` in `pacific.ts`), each with the target stage point and zoom:
  Valdivia 2.45× → pull back to 1.0× for the ocean crossing → Hawaii 2.75× → Japan 2.55× →
  back to 1.0× for the warning-system view → slow drift 1.0→1.07× for the closing line.
  Fast moves are 1.4–2.1 s long so the easing curve is felt; holds are slower drifts.
- One `t` (seconds) drives everything, so visuals never desync from audio:
  - quake: epicentre pulse + three shockwave circles, rupture polyline drawn with
    `pathLength={1} strokeDasharray={1} strokeDashoffset={1 - p}` from Lebu to Aysén,
    ocean-uplift glow offset 16 px offshore;
  - wave clock `clockHours(t)`: 0 at 24.2 s, 15 at 35.2 s (Hilo), 22 at 45.3 s (Honshu),
    then frozen; header shows `T+ HH:MM` with a 0–22 h bar;
  - front: main circle + 4 trailing echo rings, radius interpolated so it touches Hilo at
    T+15 and Ishinomaki at T+22 (camera zooms in while the front is huge — the arc reads
    as a line sweeping in from the open ocean);
  - pins: Valdivia always; Hilo from scene 3 ("HAWAII · T+15 H" → "HAWAII · 61 DEAD" on
    impact); Japan from the Hawaii scene ("T+22 H" → "139 DEAD"); impact flash = dot
    scale + 3 rings; labels use `paintOrder="stroke"` dark halo so they stay legible;
  - scene 6: dashed amber "telegram" arcs from Valdivia, then the 1965 network — pulsing
    Honolulu hub + eased bezier arcs drawn with `strokeDashoffset` to Tokyo, Sydney,
    Anchorage, Valdivia; in scene 7 the network drops to ~58 % so the slow closing pulses
    from Chile read first.
- All SVG overlays are in a screen-space group inside the clip so labels stay crisp and
  never scale with zoom.

### 5.3 Layout (1080×1920) and safe areas

| Band | y | Content |
|---|---|---|
| top margin | 0–72 | empty (platform UI) |
| header | 72–392 | row: "THE PACIFIC BASIN · 1960" + `T+` clock/bar; amber kicker (27 px); **headline stat** (124 px Bahnschrift bold, white→cyan gradient clip); sub line (24 px); hairline rule with amber segment |
| map | 410–1330 | `MapBand` 1080×920, hairline edges, clipped |
| captions | 1346–1522 | rounded plaque, 2 lines max, 46 px bold, word states: upcoming 46 % muted / spoken white / active warm `#ffe0b0`; max 34 chars per line from a greedy packer, pages of 2 lines |
| context strip | 1536–1752 | 300×200 thumbnail (NASA EO image or archive clip) + coloured tag, 29 px title, 20.5 px note; 1.5 px border, dark glass fill |
| footer | 1786–1840 | two-line micro-credit (d3-geo · Natural Earth · NASA EO · Internet Archive · Remotion) |

- The header is a **scoreboard**: one `Phase {from, to, kicker, headline, sub}` per scene
  (scene 6 has two: "NO LINK" before 57.0 s and "1965" after). Each element enters with
  `easeBezier` over 0.5–0.62 s (kicker → headline → sub staggered 0.06–0.18 s) and leaves
  with a 0.22 s fade. Compute the exit from **local** time (`lt = t - ph.from`) — using
  absolute `t` silently blanks every phase after the first.
- Captions overlay nothing interactive; the plaque overlaps the empty Southern Ocean band
  only by design of the camera keys. Everything a viewer must read stays above y≈1750.

### 5.4 Context strip ("plates")

`PLATES` is a list of `{id, start, end, kind:'nasa'|'archive', tag, title, note, img|video, rate, pos, zoom}`.
Each plate is a `<Sequence from={round(start*30)} durationInFrames={round((end-start)*30)}>`
rendering `PlateView`, which fades/slides with `ss(0, 0.28, lt)` in and `ss(dur-0.22, dur, lt)`
out. `kind` picks the accent (cyan = NASA EO, amber = archive) and the corner chip.
Plates run back-to-back (gap ≈ 0.2 s) and are independent of scene boundaries, so footage
can carry across a scene cut.

Reference plate order: NASA subduction map → newsreel Chile aerial → newsreel wreckage →
NASA seafloor model → newsreel harbours → NASA MISR sunglint → NASA seafloor model
(re-cropped on Japan) → 1965 booklet p.4 globe → 1965 booklet cover → none during the
closing line (gives the last 9 s air). Every plate names its source + year in the tag and
one sentence of honest context in the note.

### 5.5 Audio in the composition

```tsx
<Audio src={staticFile('audio/music_bed.wav')} volume={0.32} />
{timeline.scenes.map((sc) => (
  <Sequence key={sc.id} from={sc.startFrame} durationInFrames={sc.frames}>
    <Audio src={staticFile(sc.audio)} volume={1.3} />   {/* audio/sN.wav = [lead silence] + mp3 */}
  </Sequence>
))}
```

Global close: black overlay `ss(total-0.6, total-0.04, t)`; vignette gradient on top of
everything; render `<OffthreadVideo muted volume={0} playbackRate={rate}>` inside a
`overflow:hidden` rounded box.

## 6. QA loop (stills first, render second)

```powershell
npx tsc --noEmit
npx remotion still src/index.ts Valdivia out/stills/f_1065.jpg --frame=1065 --image-format=jpeg `
  --browser-executable="C:\Program Files\Google\Chrome\Application\chrome.exe"
```

- `--browser-executable` with a local Chrome avoids downloading Chrome Headless Shell; the
  first call bundles (~15 s) and later calls reuse the cache. Layout units: 1 frame = 1/30 s,
  so frame 1065 = 35.5 s = Hilo impact.
- Pick stills at: every scene's header phase, each plate, each arrival impact, each
  caption page change, first/last frame. Read them back at full size and check:
  - header not blank, headline fits (no wrap), kicker/sub not clipped at 60 px margins;
  - map labels not colliding with pins, each other, or the band edges (at k≈1 Tokyo sits
    at x≈113 — put its label to the right/below);
  - captions: 2 lines max, punctuation present, active word readable, plaque inside 1000 px;
  - strip text ≤ 2-line title + 2-line note, thumbnail fills its 300×200 box;
  - nothing overlapping where the close-on-black fade starts;
  - every hard-coded map/plate label matches the narration's wording (the first cut of
    MapBand said "warnings crossed the ocean by cable" while the voice said "telegram" —
    fix text before the full render, not after).
- Then one full draft (`out/draft_v1.mp4`, `--crf=20 --concurrency=4`), check duration with
  `ffprobe`, extract a 1 frame/1.5 s contact sheet, and spot-check audio sync.

## 7. Final render and audio QC

```powershell
npx remotion render src/index.ts Valdivia out/raw.mp4 `
  --codec=h264 --crf=18 --audio-codec=aac --audio-bitrate=192k `
  --browser-executable="<path-to-chrome>" --concurrency=4
python3 scripts\loudnorm_master.py out\raw.mp4 renders\<slug>-v1.mp4 -14 -1.5
python3 scripts\qa.py renders\<slug>-v1.mp4
```

- `<path-to-chrome>` is your local Chrome/Chromium executable (on Windows typically
  `C:\Program Files\Google\Chrome\Application\chrome.exe`); it avoids downloading Chrome
  Headless Shell. Omit the flag to let Remotion fetch its own browser.
- Target −14 LUFS integrated, true peak ≤ −1.5 dBTP. If the mix is off, fix the balance
  in `make_music.py` / the two `volume` props first; then finish the loudness with the
  two-pass linear `loudnorm` that keeps the video stream untouched (above).
- Reference result: raw `out/raw.mp4` = 71.168 s, 1080×1920, 30 fps, 2135 frames, h264
  `yuvj420p`, 40.2 MB, −18.05 LUFS / −3.03 dBTP; master = 71.2 s, −14.09 LUFS /
  −1.40 dBTP / LRA 3.4, AAC 48 kHz stereo 193 kb/s, 40.2 MB. (The AAC encode lifts true
  peak ~0.1 dB over the −1.5 target.)
- A render that dies with "Chrome ran out of memory" usually means a worker was killed
  mid-run; check no orphan `node`/`chrome` workers remain, then re-run with
  `--concurrency=3` or `4`.

- `scripts/loudnorm_master.py` measures with `loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json`,
  then re-runs it with `linear=true` + the measured values, copies the H.264 stream and
  re-encodes audio to AAC 192 kb/s. `scripts/qa.py` prints duration, resolution, fps,
  codecs and the resulting integrated LUFS / true peak / LRA.
- Verify: 1080×1920, 30/1 fps, h264 + aac, duration = `timeline.totalFrames / 30`.
  (The Remotion output reports `yuvj420p` from JPEG frames; the master copied stream keeps
  that full-range flag — players handle it, or add `-pix_fmt yuv420p` when re-encoding.)

## 8. Pitfalls that cost a re-render

- `edge_tts.Communicate` default boundary = sentences → empty `words`; pass `WordBoundary`.
- Words offset by `lead` but audio not padded → narration plays 0.35–0.65 s ahead of the
  caption highlight; bake the lead into `public/audio/sN.wav` (see §3).
- Peak-normalising the music bed lets one loud cue (whoosh) set the whole bed's level;
  balance the layers, then set the bed volume in the composition (see §4).
- Header exit computed from absolute `t` instead of `lt` → blank header for every phase
  after the first (visible only in stills at t > first phase length).
- Captions straight from edge-tts tokens lose all punctuation → "Hawaii Hilo is hit in the
  dark"; always re-attach punctuation from the script text.
- `d3.geoEquirectangular` wraps longitudes: with `rotate([150,0])` Japan lands at x≈120,
  not x≈2280 — verify with a still before placing labels.
- Natural Earth 50m has no visible Hawaii at this scale; draw the islands yourself.
- Keep plate and header timings in seconds as plain numbers derived from the same
  constants (`S.s2.start`, `S6_SPLIT`, `clockHours`), and remember `src/timeline.json`
  is regenerated by `make_narration.py` — re-run stills after any script edit.
- `world-atlas/countries-50m.json` is untyped JSON: `resolveJsonModule` + `any` casts.

## 9. Credits / licence block (reference video)

- Basemap: Natural Earth via `world-atlas` (public domain), drawn with d3-geo/topojson.
- NASA Earth Observatory:
  - "8.8 Magnitude Quake near Concepción, Chile", Image of the Day, 2 Mar 2010.
    Credit: "NASA Earth Observatory image created by Jesse Allen, using earthquake and
    plate tectonics data from the USGS Earthquake Hazard Program, elevation data from
    SRTM provided by the University of Maryland's Global Land Cover Facility, and ocean
    bathymetry data from the British Oceanographic Data Center's GEBCO. Caption by
    Rebecca Lindsey." (Plate tag: "NASA EARTH OBSERVATORY · 2010".)
  - "The Seafloor Focuses and Merges Tsunami Waves", Image of the Day, 12 Mar 2012.
    Credit: "NASA Earth Observatory images and movies created [by] Jesse Allen and
    Robert Simmon, using data provided by Tony Song (NASA/JPL). Caption by Michael
    Carlowicz." Data-based model of the 11 Mar 2011 Tōhoku tsunami; the article quotes
    Tony Song: merging tsunamis "might have been responsible for the 1960 Chilean
    tsunami". (Plates: "NASA EARTH OBSERVATORY · MODEL".)
  - "Deep Ocean Tsunami Waves off the Sri Lankan Coast", Image of the Day, 27 Jan 2005.
    Credit: NASA/GSFC/LaRC/JPL, MISR Team. Terra/MISR sunglint, 26 Dec 2004 tsunami,
    waves ~30–40 km off Sri Lanka's south-western coast. (Plate tag: "· 2004".)
  - "Strong Aftershocks Rattle Chile" (2010) was downloaded but not used in the cut.
- Internet Archive: Universal Newsreel "Cataclysm… 1960/05/27" (public domain);
  U.S. Coast & Geodetic Survey, "Tsunami! The Story of the Seismic Sea-Wave Warning
  System", 1965 (public domain).
- Narration: edge-tts `en-US-AndrewNeural`; score synthesised with numpy; motion built
  with Remotion 4.0.551 + React 19.
