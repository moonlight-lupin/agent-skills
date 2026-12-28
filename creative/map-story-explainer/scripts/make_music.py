"""Synthesises the ambient score + rumble/whoosh/impact cues for the Valdivia film."""
import math, os, wave
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "public", "audio", "music_bed.wav")
SR = 48000
DUR = 71.6
N = int(SR * DUR)
t = np.arange(N, dtype=np.float64) / SR
rng = np.random.default_rng(1960)

L = np.zeros(N)
R = np.zeros(N)


def env_ramp(a, b, c, d):
    """0 before a, up to 1 at b, hold to c, down to 0 at d."""
    e = np.zeros(N)
    e[(t >= a) & (t < b)] = (t[(t >= a) & (t < b)] - a) / (b - a)
    e[(t >= b) & (t < c)] = 1.0
    e[(t >= c) & (t < d)] = 1.0 - (t[(t >= c) & (t < d)] - c) / (d - c)
    return e


def add(sig, pan=0.0, gain=1.0):
    global L, R
    l = math.sqrt((1 - pan) / 2)
    r = math.sqrt((1 + pan) / 2)
    L += sig * l * gain
    R += sig * r * gain


# ---- chord pad (D minor -> Bb major -> D minor) ----
def chord(freqs, w):
    s = np.zeros(N)
    for i, f in enumerate(freqs):
        det = 0.12 * math.sin(i * 1.7)
        ph = i * 1.3
        s += np.sin(2 * math.pi * (f + det) * t + ph) * 0.5
        s += np.sin(2 * math.pi * (f * 2 + det * 0.5) * t + ph * 2) * 0.12
        s += np.sin(2 * math.pi * (f * 0.5) * t + ph) * 0.25
    return s * w


w_dm = env_ramp(0.0, 2.0, 30.0, 36.0)
w_bb = env_ramp(31.0, 36.0, 47.0, 52.0)
w_dm2 = env_ramp(48.0, 52.0, 69.5, 71.4)
dm = [73.42, 110.0, 146.83, 174.61, 220.0]
bb = [58.27, 87.31, 116.54, 146.83, 174.61, 233.08]
pad = chord(dm, w_dm) + chord(bb, w_bb) + chord(dm, w_dm2) * 2.0
lfo = 0.75 + 0.25 * np.sin(2 * math.pi * 0.055 * t + 0.4)
add(pad * lfo, -0.25, 0.045)
add(pad * np.roll(lfo, 1200), 0.25, 0.045)

# ---- ocean swell (filtered noise) ----
white = rng.standard_normal(N)
# one-pole lowpass twice for a soft surf texture
a = 0.02
lp = np.zeros(N)
acc = 0.0
for i in range(0, N, 1):
    acc += a * (white[i] - acc)
    lp[i] = acc
surf = lp * (0.55 + 0.45 * np.sin(2 * math.pi * 0.085 * t + 0.9))
add(surf, -0.4, 0.75)
add(np.roll(surf, 900), 0.4, 0.75)

# ---- earthquake rumble: 6.0s -> 22s ----
brown = np.cumsum(rng.standard_normal(N))
brown -= np.linspace(brown[0], brown[-1], N)
brown /= np.max(np.abs(brown)) + 1e-9
rum_env = env_ramp(5.8, 8.2, 18.8, 23.5)
rumble = brown * rum_env * (0.8 + 0.2 * np.sin(2 * math.pi * 7.0 * t))
add(rumble, 0.0, 0.30)

# ---- wave launch whoosh at 24.2s ----
w_env = env_ramp(23.6, 25.0, 26.2, 31.0)
# band-limited-ish noise (difference of lowpasses)
lp2 = np.zeros(N)
acc = 0.0
a2 = 0.08
for i in range(N):
    acc += a2 * (white[i] - acc)
    lp2[i] = acc
whoosh = (lp2 - lp) * w_env * (0.7 + 0.3 * np.sin(2 * math.pi * 1.4 * t))
add(whoosh, -0.15, 0.72)
add(np.roll(whoosh, 500), 0.15, 0.72)

# ---- impacts: Hilo 35.2s, Japan 45.3s ----
for (tt, amp) in [(35.2, 1.0), (45.3, 0.9)]:
    dt = t - tt
    env = np.where(dt >= 0, np.exp(-np.maximum(dt, 0) * 2.6), 0.0)
    freq = 46.0 + 34.0 * np.exp(-np.maximum(dt, 0) * 6.0)
    thud = np.sin(2 * math.pi * np.cumsum(freq) / SR) * env
    splash = np.zeros(N)
    idx = (dt >= 0) & (dt < 1.6)
    splash[idx] = (white[idx] * 0.35) * np.exp(-dt[idx] * 2.9) * (0.6 + 0.4 * np.sin(2 * math.pi * 5 * t[idx]))
    add(thud, 0.0, 0.36 * amp)
    add(splash, 0.2, 0.45 * amp)

# ---- gentle bell at quake start 6.3s and wave start 24.2s ----
for tt, f0, amp in [(6.3, 293.66, 0.05), (24.2, 440.0, 0.045), (62.9, 220.0, 0.05)]:
    dt = t - tt
    e = np.where(dt >= 0, np.exp(-np.maximum(dt, 0) * 1.6), 0.0)
    bell = (np.sin(2 * math.pi * f0 * dt) + 0.5 * np.sin(2 * math.pi * f0 * 2.01 * dt) + 0.25 * np.sin(2 * math.pi * f0 * 3.02 * dt)) * e
    add(bell, 0.0, amp)

# master fade in/out
master = np.ones(N)
master[t < 1.0] = t[t < 1.0] / 1.0
master[t > DUR - 1.6] = np.clip((DUR - t[t > DUR - 1.6]) / 1.6, 0, 1)

stereo = np.stack([L * master, R * master], axis=1)
peak = np.max(np.abs(stereo))
stereo = stereo / peak * 0.90  # keep headroom; final bed level is set in Main.tsx

pcm = (stereo * 32767).astype(np.int16)
with wave.open(OUT, "wb") as w:
    w.setnchannels(2)
    w.setsampwidth(2)
    w.setframerate(SR)
    w.writeframes(pcm.tobytes())
print("wrote", OUT, "peak", float(np.max(np.abs(stereo))))
