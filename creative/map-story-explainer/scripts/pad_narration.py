"""Bake each scene's `lead` silence in front of its edge-tts mp3.

edge-tts word offsets start at the first word of the raw mp3, while the timeline
shifts word times by `lead`. Mounting the raw mp3 at scene start would therefore
play the voice `lead` seconds early. This rewrites public/audio/sN.mp3 as a PCM
public/audio/sN.wav = [lead s of silence] + mp3, so word times, scene durations,
camera keys and plates all stay on one clock.
"""
import json, os, subprocess, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TL = os.path.join(ROOT, "src", "timeline.json")
AD = os.path.join(ROOT, "public", "audio")


def pad(scene_id: str, lead: float) -> str:
    src = os.path.join(AD, scene_id + ".mp3")
    dst = os.path.join(AD, scene_id + ".wav")
    ms = int(round(lead * 1000))
    subprocess.check_call([
        "ffmpeg", "-v", "error", "-y", "-i", src,
        "-af", f"adelay={ms}:all=1", "-ar", "48000", "-ac", "2",
        "-c:a", "pcm_s16le", dst,
    ])
    return f"audio/{scene_id}.wav"


def main():
    d = json.load(open(TL, encoding="utf-8"))
    for sc in d["scenes"]:
        lead = float(sc.get("lead", sc.get("audioLead", 0.0)))
        sc["audio"] = pad(sc["id"], lead)
        print(sc["id"], "lead %.2fs ->" % lead, sc["audio"])
    json.dump(d, open(TL, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    print("timeline.json updated")


if __name__ == "__main__":
    main()
