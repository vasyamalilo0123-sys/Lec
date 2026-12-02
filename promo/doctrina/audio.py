"""Procedural soundtrack for the Doctrina promo, synced to cues.json from scene.py.
python3 audio.py  ->  soundtrack.wav (48 kHz stereo, 60 s)
"""
import json, os, wave
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
SR = 48000
DUR = 60.0
N = int(SR * DUR)
rng = np.random.default_rng(3)
L = np.zeros(N); R = np.zeros(N)

def t_(d):
    return np.arange(int(SR * d)) / SR

def put(sig, at, gain=1.0, pan=0.0):
    i = int(at * SR)
    if i >= N:
        return
    sig = sig[: N - i] * gain
    gl, gr = np.sqrt(0.5 * (1 - pan)), np.sqrt(0.5 * (1 + pan))
    L[i:i + len(sig)] += sig * gl
    R[i:i + len(sig)] += sig * gr

def env(d, a=0.005, k=8.0):
    t = t_(d)
    return np.minimum(t / a, 1.0) * np.exp(-k * t)

def lp(x, cutoff):
    """one-pole low-pass (vectorised via FFT filter)"""
    X = np.fft.rfft(x); f = np.fft.rfftfreq(len(x), 1 / SR)
    X /= np.sqrt(1 + (f / cutoff) ** 4)
    return np.fft.irfft(X, len(x))

def bp_sweep(d, f0, f1, q=6.0):
    """noise through a band-pass sweeping f0 -> f1 (STFT-ish in chunks)"""
    n = rng.standard_normal(int(SR * d))
    out = np.zeros_like(n); hop = 1024
    for s in range(0, len(n), hop):
        seg = n[s:s + hop * 2]
        u = s / len(n); fc = f0 * (f1 / f0) ** u
        X = np.fft.rfft(seg); f = np.fft.rfftfreq(len(seg), 1 / SR)
        X *= np.exp(-((np.log2(np.maximum(f, 1) / fc)) * q / 2) ** 2)
        y = np.fft.irfft(X, len(seg)) * np.hanning(len(seg))
        out[s:s + len(y)] += y
    return out / (np.abs(out).max() + 1e-9)

def thump(f0=58, d=0.35, drop=0.5):
    t = t_(d); f = f0 * (1 + drop * np.exp(-t * 30))
    ph = 2 * np.pi * np.cumsum(f) / SR
    return np.sin(ph) * env(d, 0.003, 11)

def heart(soft=1.0):
    s = np.zeros(int(SR * 0.6))
    a = thump(60, 0.3); b = thump(52, 0.3) * 0.7
    s[:len(a)] += a; s[int(0.17 * SR):int(0.17 * SR) + len(b)] += b
    return s * soft

def pluck(f, d=0.6, k=7.0, bright=3):
    t = t_(d)
    y = sum(np.sin(2 * np.pi * f * h * t) / h ** 1.6 for h in range(1, bright + 1))
    return y * env(d, 0.002, k)

def bell(f, d=1.4):
    t = t_(d)
    return (np.sin(2 * np.pi * f * t) + 0.5 * np.sin(2 * np.pi * f * 2.01 * t) + 0.25 * np.sin(2 * np.pi * f * 3.02 * t)) * env(d, 0.002, 4)

def click(f=2200, d=0.03):
    return np.sin(2 * np.pi * f * t_(d)) * env(d, 0.0005, 160)

def noise_hit(d=0.4, cut=3000, k=10):
    return lp(rng.standard_normal(int(SR * d)), cut) * env(d, 0.001, k)

def whoosh(d=0.6, f0=300, f1=4000, g=1.0):
    s = bp_sweep(d, f0, f1, 3.0)
    t = t_(d); e = np.sin(np.pi * np.minimum(t / d, 1)) ** 2
    return s[:len(e)] * e * g

def riser(d=1.8):
    t = t_(d)
    s = bp_sweep(d, 200, 6000, 2.5) * (t / d) ** 2
    f = 110 * 2 ** (2 * t / d)
    s += 0.3 * np.sin(2 * np.pi * np.cumsum(f) / SR) * (t / d) ** 2
    return s

def impact(big=1.0):
    d = 3.5 if big > 1 else 2.2
    s = thump(45, d, 1.2) * 1.2
    nh = noise_hit(0.5, 5000, 9) * 0.5; s[:len(nh)] += nh
    t = t_(d)
    for f in (261.6, 329.6, 392.0, 523.3):          # C major stab
        s += 0.12 * np.sin(2 * np.pi * f * t) * env(d, 0.004, 2.2 / big)
    return s

# ---------------------------------------------------------------- music bed
def pad(freqs, d, g=0.05):
    t = t_(d); y = np.zeros_like(t)
    for f in freqs:
        for det in (-0.25, 0.0, 0.25):
            y += np.sin(2 * np.pi * (f + det) * t + rng.uniform(0, 6.28))
    y = lp(y, 900)
    fade = np.minimum(1, np.minimum(t / 1.5, (d - t) / 1.5))
    return y * fade * g / len(freqs)

Am = [110.0, 164.8, 220.0, 261.6]
F_ = [87.3, 130.8, 174.6, 261.6]
C_ = [130.8, 196.0, 261.6, 329.6]
G_ = [98.0, 146.8, 196.0, 293.7]
put(pad([55.0, 110.0], 6.5, 0.05), 0.0)                      # dark hook
put(pad(Am, 8.5, 0.07), 5.8)                                 # chaos
put(pad(C_, 6.5, 0.08), 14.8)                                # order / logo
prog = [F_, C_, G_, Am, F_, C_, G_, C_]
for i, ch in enumerate(prog):                                # features 20–44
    put(pad(ch, 3.4, 0.06), 20.0 + i * 3.0)
put(pad(Am, 4.0, 0.06), 44.2); put(pad(F_, 4.0, 0.07), 47.6)
put(pad(C_ + [392.0], 9.0, 0.09), 51.0)                      # resolve to C

# beat under the features: 100 BPM
bpm = 100; beat = 60 / bpm
t = 20.2
while t < 43.5:
    put(thump(55, 0.25, 1.5) * 0.55, t)
    put(lp(rng.standard_normal(int(SR * 0.05)), 9000) * env(0.05, 0.001, 70) * 0.12, t + beat / 2, pan=0.3)
    t += beat
# arpeggio sparkle in features
notes = [523.3, 659.3, 784.0, 659.3]
t = 20.2; i = 0
while t < 43.5:
    put(pluck(notes[i % 4], 0.4, 9) * 0.05, t + beat / 4, pan=(-0.4 if i % 2 else 0.4)); t += beat / 2; i += 1
# heartbeat-tempo build 44–51
for k, tt in enumerate(np.arange(44.4, 51.0, 0.75 - 0.0)):
    pass

# ---------------------------------------------------------------- cues
cues = json.load(open(os.path.join(HERE, 'cues.json')))
tile_i = 0
for at, kind in cues:
    if kind == 'heart':
        put(heart(0.9), at - 0.02)
    elif kind == 'heart2':
        put(heart(0.6), at - 0.02); put(pluck(392.0, 0.8, 5) * 0.08, at)
    elif kind == 'burst':
        put(impact(1.0) * 0.8, at); put(whoosh(1.2, 4000, 300, 0.4), at)
    elif kind == 'tick':
        put(click(1800) * 0.25, at)
    elif kind == 'pop':
        put(pluck(880.0, 0.5, 9) * 0.12, at)
    elif kind == 'riser':
        d = 1.6 if at < 30 else 2.0
        put(riser(d) * 0.35, at)
    elif kind == 'impact':
        put(impact(1.0), at)
    elif kind == 'final':
        put(impact(2.0) * 1.1, at)
    elif kind == 'whoosh':
        put(whoosh(0.65, 250, 5000, 0.35), at - 0.15, pan=0.0)
    elif kind == 'whoosh_soft':
        put(whoosh(0.9, 500, 3000, 0.18), at)
    elif kind == 'thud':
        put(thump(85, 0.25, 0.8) * 0.45, at); put(noise_hit(0.08, 2500, 40) * 0.12, at)
    elif kind == 'flip':
        put(whoosh(0.45, 800, 4000, 0.3), at)
    elif kind == 'ding':
        put(bell(1318.5) * 0.18, at); put(bell(1975.5) * 0.10, at + 0.09)
    elif kind == 'ping':
        put(bell(1046.5 * (1.12 ** (tile_i % 3)), 1.0) * 0.12, at); tile_i += 1
    elif kind == 'tile':
        put(click(3200 if tile_i % 2 else 2700, 0.02) * 0.06, at, pan=rng.uniform(-0.5, 0.5)); tile_i += 1

# ---------------------------------------------------------------- reverb + master
def reverb(x, dsec=1.6, mix=0.22):
    n = int(SR * dsec)
    ir = rng.standard_normal(n) * np.exp(-np.arange(n) / SR * 4.0)
    ir = lp(ir, 5000); ir /= np.sqrt((ir ** 2).sum())
    m = len(x) + n
    y = np.fft.irfft(np.fft.rfft(x, m) * np.fft.rfft(ir, m), m)[:len(x)]
    return x + mix * y

L = reverb(L); R = reverb(R)
# master fade-out
fo = int(SR * 1.2)
g = np.ones(N); g[-fo:] = np.linspace(1, 0, fo) ** 2
L *= g; R *= g
# soft limiter
peak = max(np.abs(L).max(), np.abs(R).max())
L = np.tanh(1.4 * L / peak) / np.tanh(1.4) * 0.89
R = np.tanh(1.4 * R / peak) / np.tanh(1.4) * 0.89
pcm = (np.stack([L, R], 1) * 32767).astype('<i2')
with wave.open(os.path.join(HERE, 'soundtrack.wav'), 'wb') as w:
    w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes(pcm.tobytes())
print('soundtrack.wav', len(cues), 'cues')
