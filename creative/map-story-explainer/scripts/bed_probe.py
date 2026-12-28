"""Print RMS / peak of the generated music bed over the film's key windows."""
import math, os, wave
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
path = os.path.join(ROOT, "public", "audio", "music_bed.wav")
w = wave.open(path, "rb")
sr = w.getframerate()
a = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float64) / 32768
a = a.reshape(-1, 2).mean(axis=1)

WINDOWS = [
    ("intro pad", 0.2, 2.0),
    ("bell1", 6.3, 6.8),
    ("rumble", 8.0, 10.0),
    ("rumble late", 18.0, 20.0),
    ("whoosh", 24.5, 26.0),
    ("pad mid", 28.0, 31.0),
    ("gap 32.5", 32.5, 33.2),
    ("hilo impact", 35.2, 35.7),
    ("japan impact", 45.3, 45.8),
    ("pad s6", 49.5, 51.0),
    ("bell3", 62.5, 63.0),
    ("closing pad", 65.0, 69.0),
    ("tail", 70.3, 70.9),
]
for name, a0, a1 in WINDOWS:
    seg = a[int(a0 * sr):int(a1 * sr)]
    rms = 20 * math.log10(float(np.sqrt(np.mean(seg * seg))) + 1e-9)
    pk = 20 * math.log10(float(np.max(np.abs(seg))) + 1e-9)
    print(f"  {name:13s} rms {rms:6.1f} dB  peak {pk:6.1f} dB")
print("file peak", round(float(np.max(np.abs(a))), 3))
