# map-story-explainer

Turn one real historical or geographic story into a **9:16 map-first explainer film**
(1080×1920, 30 fps, ~60–75 s, H.264/AAC, ≈ −14 LUFS) using:

- **NASA Earth Observatory** satellite imagery (open, credit required),
- **Internet Archive** public-domain newsreel footage and booklet scans,
- **edge-tts** narration with word-level timestamps and word-highlighted captions,
- a **numpy-synthesised** ambient bed + rumble / whoosh / impact cues,
- a **Remotion (React)** composition whose every camera move, label, plate and caption is
  eased with `cubic-bezier(.82, 0, .3, 1)`.

Reference film: "1960 Valdivia tsunami — ONE OCEAN" (71.2 s master, 2135 frames,
−14.1 LUFS, 40.2 MB) — Chile → Hawaii → Japan on one Pacific map.

## Structure

```text
map-story-explainer/
├── SKILL.md                 # full workflow: story → assets → narration → music → Remotion → QA → master
├── README.md
├── LICENSE                  # MIT
├── package.json             # Remotion 4.0.551 manifest (deps + example scripts)
├── remotion.config.ts       # JPEG frames + overwrite
├── scripts/
│   ├── make_narration.py    # edge-tts per scene (WordBoundary) → sN.mp3 + lead-padded sN.wav → src/timeline.json
│   ├── pad_narration.py     # re-pad existing sN.mp3 → sN.wav and rewrite the audio paths in timeline.json
│   ├── make_music.py        # ambient pad + surf + rumble + whoosh + impacts + bells (numpy) → music_bed.wav
│   ├── bed_probe.py         # RMS / peak of the bed at the film's cues (level-balance check)
│   ├── caption_check.py     # preview caption pages (≤ 34 chars/line, 2 lines/page) from timeline.json
│   ├── words_dump.py        # print every word with its absolute time
│   ├── qa.py                # ffprobe summary + EBU R128 loudness of a rendered file
│   └── loudnorm_master.py   # two-pass linear loudnorm to −14 LUFS, video stream copied
└── tests/                   # pytest checks (metadata, files, syntax, no hardcoded paths)
```

The scripts are project-relative (project root = parent of their folder). Copy them into
`<project>/scripts/`, copy `package.json` + `remotion.config.ts` to the project root, and
follow `SKILL.md` §2–§7. The story-specific Remotion components (`src/pacific.ts`,
`src/MapBand.tsx`, `src/Main.tsx`, `src/Root.tsx`, `src/index.ts`) are **not** shipped —
`SKILL.md` §5 specifies them precisely enough to rebuild for a new story.

## Requirements

- Node 18+ and npm (Remotion 4.0.551, React 19), a local Chrome/Chromium for rendering
  (`--browser-executable`), `ffmpeg` + `ffprobe` on PATH.
- Python 3.11+; `edge-tts` (`python3 -m pip install edge-tts`); `numpy` for `make_music.py`
  and `bed_probe.py`; `pytest` to run the tests.
- Fonts: the reference layout uses Windows' Bahnschrift + Segoe UI; on other systems swap
  them in `src/theme.ts` for a condensed display face + a clean sans.
- No API keys are needed (NASA EO and archive.org are open; edge-tts is keyless).

## Quick start

```powershell
# 1. scaffold from this skill
cd <project>
New-Item -ItemType Directory -Force -Path scripts | Out-Null
Copy-Item "<skill>\scripts\*" scripts\ -Force
Copy-Item "<skill>\package.json", "<skill>\remotion.config.ts" .
npm install --no-audit --no-fund

# 2. edit SCENES in scripts/make_narration.py, then generate narration + timeline
python3 scripts\make_narration.py

# 3. synth the bed (numpy) and inspect its balance
python scripts\make_music.py
python scripts\bed_probe.py

# 4. preview captions, then build the Remotion layer per SKILL.md §5 and QA stills
python3 scripts\caption_check.py
npx tsc --noEmit
npx remotion still src/index.ts Valdivia out/stills/f_1065.jpg --frame=1065 --image-format=jpeg

# 5. render raw + finalise loudness
npx remotion render src/index.ts Valdivia out/raw.mp4 --codec=h264 --crf=18 --audio-codec=aac --audio-bitrate=192k
python3 scripts\loudnorm_master.py out\raw.mp4 renders\<slug>-v1.mp4 -14 -1.5
python3 scripts\qa.py renders\<slug>-v1.mp4
```

## Notes

- **Easing:** `Easing.bezier(0.82, 0, 0.3, 1)` (same as CSS `cubic-bezier(.82,0,.3,1)`) for
  every camera move, label rise, plate slide and fade; wrap it once as `ss(a, b, t)`.
- **Two bugs the workflow guards against:** edge-tts word timings shifted by `lead` but
  audio not padded (voice 0.35–0.65 s ahead of captions) and a peak-normalised music bed
  where one loud cue (whoosh) sets the whole level and masks narration. Both are fixed in
  the shipped scripts.
- **Credits and licences:** NASA EO imagery is freely reusable with the credit printed in
  each article; archive.org items must be checked for public-domain / CC status;
  `SKILL.md` §9 has the exact credit lines for the reference film.
- The scripts carry the Valdivia scene list and cue times as a worked example — replace
  them with your own story.

## License

MIT
