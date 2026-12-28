"""QA probe for a rendered master: container/stream facts + EBU R128 loudness."""
import json, re, subprocess, sys

path = sys.argv[1] if len(sys.argv) > 1 else "out/raw.mp4"

info = json.loads(
    subprocess.check_output(
        ["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", path], text=True
    )
)
fmt = info["format"]
v = next(s for s in info["streams"] if s["codec_type"] == "video")
a = next(s for s in info["streams"] if s["codec_type"] == "audio")
print(f"file      {path}")
print(f"duration  {float(fmt['duration']):.3f} s   size {int(fmt['size'])/1e6:.1f} MB   bitrate {int(fmt['bit_rate'])/1000:.0f} kb/s")
print(f"video     {v['codec_name']} {v['width']}x{v['height']}  {v['r_frame_rate']} fps  {v.get('pix_fmt')}  frames {v.get('nb_frames')}")
print(f"audio     {a['codec_name']} {a.get('sample_rate')} Hz  {a.get('channels')} ch  {int(a.get('bit_rate', 0))/1000:.0f} kb/s")

p = subprocess.run(
    ["ffmpeg", "-hide_banner", "-nostats", "-i", path, "-vn", "-af", "loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json", "-f", "null", "-"],
    capture_output=True, text=True,
)
m = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", p.stderr, re.S)
if m:
    l = json.loads(m.group(0))
    print(f"loudness  I {l['input_i']} LUFS   TP {l['input_tp']} dBTP   LRA {l['input_lra']} LU   thresh {l['input_thresh']} LUFS")
