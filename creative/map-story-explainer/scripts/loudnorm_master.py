"""Two-pass EBU R128 loudness normalisation of a Remotion render (video stream copied).

usage: python3 scripts/loudnorm_master.py out/raw.mp4 renders/master-v1.mp4 [I] [TP]
defaults: I=-14 LUFS, TP=-1.5 dBTP, LRA=11
"""
import json, os, re, subprocess, sys

src = sys.argv[1] if len(sys.argv) > 1 else "out/raw.mp4"
dst = sys.argv[2] if len(sys.argv) > 2 else "renders/master-v1.mp4"
I = sys.argv[3] if len(sys.argv) > 3 else "-14"
TP = sys.argv[4] if len(sys.argv) > 4 else "-1.5"
os.makedirs(os.path.dirname(dst) or ".", exist_ok=True)

AF = f"loudnorm=I={I}:TP={TP}:LRA=11"

# pass 1: measure
p = subprocess.run(
    ["ffmpeg", "-hide_banner", "-nostats", "-i", src, "-vn", "-af", AF + ":print_format=json", "-f", "null", "-"],
    capture_output=True, text=True, check=True,
)
m = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", p.stderr, re.S)
if not m:
    sys.exit("could not parse loudnorm JSON:\n" + p.stderr[-1500:])
d = json.loads(m.group(0))
print("pass 1 measured:", {k: d[k] for k in ("input_i", "input_tp", "input_lra", "input_thresh", "target_offset")})

# pass 2: linear normalisation with the measured values
AF2 = (
    f"{AF}:linear=true:measured_I={d['input_i']}:measured_TP={d['input_tp']}"
    f":measured_LRA={d['input_lra']}:measured_thresh={d['input_thresh']}:offset={d['target_offset']}"
)
subprocess.run(
    ["ffmpeg", "-v", "error", "-y", "-i", src, "-map", "0:v:0", "-map", "0:a:0",
     "-c:v", "copy", "-af", AF2, "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
     "-movflags", "+faststart", dst],
    check=True,
)
print("wrote", dst)
