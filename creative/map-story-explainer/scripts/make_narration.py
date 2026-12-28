"""Generate narration with edge-tts (word boundaries) and build the scene timeline."""
import asyncio, json, math, os, subprocess, sys
import edge_tts

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
AUDIO_DIR = os.path.join(ROOT, "public", "audio")
os.makedirs(AUDIO_DIR, exist_ok=True)

VOICE = os.environ.get("VOICE", "en-US-AndrewNeural")
RATE = os.environ.get("RATE", "-4%")
FPS = 30

SCENES = [
    {
        "id": "s1",
        "kicker": "22 MAY 1960  ·  15:11  ·  SOUTHERN CHILE",
        "text": "May twenty-second, nineteen sixty. Three eleven in the afternoon. Southern Chile. The ground begins to move — and doesn't stop.",
        "lead": 0.55,
        "tail": 0.45,
    },
    {
        "id": "s2",
        "kicker": "MAGNITUDE 9.5",
        "text": "Magnitude nine point five. The most powerful earthquake ever recorded. For ten minutes, a thousand kilometres of coast tears apart, and shoves the ocean upward.",
        "lead": 0.35,
        "tail": 0.50,
    },
    {
        "id": "s3",
        "kicker": "THE WAVE",
        "text": "The shaking stops. The ocean doesn't. A wave races west across the Pacific at seven hundred kilometres an hour — invisible in deep water, until it feels the shore.",
        "lead": 0.40,
        "tail": 0.60,
    },
    {
        "id": "s4",
        "kicker": "HAWAII  ·  T+15 H",
        "text": "Fifteen hours later, it reaches Hawaii. Hilo is hit in the dark. Sixty-one people die.",
        "lead": 0.40,
        "tail": 0.75,
    },
    {
        "id": "s5",
        "kicker": "JAPAN  ·  T+22 H",
        "text": "Twenty-two hours, and seventeen thousand kilometres from Chile, the same water hits Japan. One hundred and thirty-nine more.",
        "lead": 0.40,
        "tail": 0.70,
    },
    {
        "id": "s6",
        "kicker": "NO WARNING",
        "text": "In nineteen sixty, no international system linked the Pacific. Warnings crossed the ocean by telegram, and luck. Five years later, UNESCO created one — with Honolulu at its centre.",
        "lead": 0.40,
        "tail": 0.65,
    },
    {
        "id": "s7",
        "kicker": "ONE OCEAN",
        "text": "The Pacific is not many oceans. It is one. And a wave is just a map you can't see — until it reaches you.",
        "lead": 0.65,
        "tail": 1.10,
    },
]


def probe_duration(path: str) -> float:
    out = subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path
    ], text=True).strip()
    return float(out)


def pad_lead(scene_id: str, lead: float) -> str:
    """Bake `lead` seconds of silence in front of the raw TTS mp3 (PCM wav).

    edge-tts word offsets are relative to the raw mp3, but the timeline shifts
    them by `lead`; padding the audio keeps voice, captions and scene starts on
    one clock."""
    src = os.path.join(AUDIO_DIR, scene_id + ".mp3")
    dst = os.path.join(AUDIO_DIR, scene_id + ".wav")
    ms = int(round(lead * 1000))
    subprocess.check_call([
        "ffmpeg", "-v", "error", "-y", "-i", src,
        "-af", f"adelay={ms}:all=1", "-ar", "48000", "-ac", "2",
        "-c:a", "pcm_s16le", dst,
    ])
    return f"audio/{scene_id}.wav"


async def synth(scene: dict) -> dict:
    mp3 = os.path.join(AUDIO_DIR, scene["id"] + ".mp3")
    comm = edge_tts.Communicate(scene["text"], VOICE, rate=RATE, boundary="WordBoundary")
    audio = bytearray()
    words = []
    async for ch in comm.stream():
        if ch["type"] == "audio":
            audio.extend(ch["data"])
        elif ch["type"] == "WordBoundary":
            words.append({
                "t": round(ch["offset"] / 1e7, 4),
                "d": round(ch["duration"] / 1e7, 4),
                "text": ch["text"],
            })
    with open(mp3, "wb") as f:
        f.write(audio)
    dur = probe_duration(mp3)
    return {"mp3": mp3, "words": words, "duration": dur}


async def main():
    results = []
    for s in SCENES:
        r = await synth(s)
        print(f'{s["id"]}: audio {r["duration"]:.2f}s, words {len(r["words"])}')
        results.append(r)

    t = 0.0
    timeline = []
    for s, r in zip(SCENES, results):
        lead, tail = s["lead"], s["tail"]
        dur = lead + r["duration"] + tail
        start_frame = round(t * FPS)
        frames = round(dur * FPS)
        start = start_frame / FPS
        words = [
            {"t": round(lead + w["t"], 3), "d": round(w["d"], 3), "text": w["text"]}
            for w in r["words"]
        ]
        timeline.append({
            "id": s["id"],
            "kicker": s["kicker"],
            "text": s["text"],
            "audio": pad_lead(s["id"], lead),
            "start": round(start, 3),
            "frames": frames,
            "startFrame": start_frame,
            "audioLead": lead,
            "audioDur": round(r["duration"], 3),
            "words": words,
        })
        t = (start_frame + frames) / FPS

    total_frames = timeline[-1]["startFrame"] + timeline[-1]["frames"]
    data = {
        "fps": FPS,
        "width": 1080,
        "height": 1920,
        "voice": VOICE,
        "rate": RATE,
        "duration": round(total_frames / FPS, 3),
        "totalFrames": total_frames,
        "scenes": timeline,
    }
    with open(os.path.join(ROOT, "src", "timeline.json"), "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1, ensure_ascii=False)
    print(f"TOTAL {total_frames} frames = {total_frames / FPS:.2f}s")
    for sc in timeline:
        print(f'  {sc["id"]} start {sc["start"]:6.2f}s  frames {sc["frames"]:4d}  "{sc["kicker"]}"')


if __name__ == "__main__":
    asyncio.run(main())
