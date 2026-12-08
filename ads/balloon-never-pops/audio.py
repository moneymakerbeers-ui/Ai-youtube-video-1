#!/usr/bin/env python3
"""Synthesised soundtrack, 7.0 s, 48 kHz stereo: twang, whoosh, impact, drone + heartbeat, silence + latex creaks."""
import numpy as np, os, wave, sys
from scipy.signal import butter, sosfilt, sosfiltfilt
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import timeline as TL

SR, DUR = 48000, TL.DUR
T_REV, T_PRIM = TL.T_REV, TL.T_PRIM
N = int(SR * DUR)
t = np.arange(N) / SR
rng = np.random.default_rng(7)
L = np.zeros(N); R = np.zeros(N)

def bp(x, lo, hi, order=2):
    return sosfilt(butter(order, [lo, hi], 'bandpass', fs=SR, output='sos'), x)
def lp(x, f, order=2):
    return sosfilt(butter(order, f, 'lowpass', fs=SR, output='sos'), x)
def hp(x, f, order=2):
    return sosfilt(butter(order, f, 'highpass', fs=SR, output='sos'), x)
def place(sig, start, gain=1.0, pan=0.0):
    i = int(start * SR); n = min(len(sig), N - i)
    if n <= 0: return
    gl = np.cos((pan + 1) * np.pi / 4); gr = np.sin((pan + 1) * np.pi / 4)
    L[i:i + n] += sig[:n] * gain * gl * 1.414
    R[i:i + n] += sig[:n] * gain * gr * 1.414
def env_adsr(n, a, d_tau):
    k = np.arange(n) / SR
    return np.minimum(k / max(a, 1e-4), 1.0) * np.exp(-np.maximum(k - a, 0) / d_tau)

# 1) bowstring twang at release (0.085 s): Karplus-Strong string + low body thump + click
def karplus(f0, dur, decay=0.996):
    n = int(dur * SR); p = int(SR / f0)
    buf = rng.uniform(-1, 1, p); out = np.zeros(n)
    for i in range(n):
        out[i] = buf[i % p]
        buf[i % p] = decay * 0.5 * (buf[i % p] + buf[(i + 1) % p])
    return out
tw = karplus(98.0, 0.9, 0.9965); tw[:int(0.6 * SR)] += 0.5 * karplus(196.5, 0.6, 0.994)
tw *= env_adsr(len(tw), 0.002, 0.22)
k = np.arange(int(0.25 * SR)) / SR
body = np.sin(2 * np.pi * (70 * k + 40 * (1 - np.exp(-k / 0.03)))) * np.exp(-k / 0.06)
click = hp(rng.normal(0, 1, int(0.012 * SR)), 2500) * np.exp(-np.arange(int(0.012 * SR)) / (0.002 * SR))
place(tw, 0.08, 0.55, -0.1); place(body, 0.08, 0.55); place(click, 0.082, 0.35)

# 2) whoosh as the arrow leaves the close-up (0.09-0.42) and flight whoosh (0.40-1.0) passing left->right
def whoosh(dur, f_lo, f_hi, peak):
    n = int(dur * SR); x = rng.normal(0, 1, n); kk = np.arange(n) / n
    out = np.zeros(n); seg = 2048
    for s in range(0, n, seg // 2):
        c = np.exp(np.log(f_lo) + (np.log(f_hi) - np.log(f_lo)) * min(s / n, 1))
        y = bp(x[s:s + seg], c * 0.6, min(c * 1.6, SR / 2 - 100))
        w = np.hanning(len(y)); out[s:s + len(y)] += y * w
    e = np.where(kk < peak, (kk / peak) ** 2, ((1 - kk) / (1 - peak)) ** 1.5)
    return out * e
place(whoosh(0.33, 400, 2600, 0.55), 0.09, 0.30, 0.3)
fw = whoosh(0.62, 250, 1800, 0.85)
for j, pan in enumerate(np.linspace(-0.8, 0.0, 8)):
    pass
place(fw, 0.40, 0.34, -0.4)

# 3) impact at 1.0: deep pitch-dropping thump + sub tail + rubbery latex stretch
n = int(1.6 * SR); k = np.arange(n) / SR
ph = 2 * np.pi * np.cumsum(38 + 80 * np.exp(-k / 0.07)) / SR
thump = np.sin(ph) * np.exp(-k / 0.45) * np.minimum(k / 0.003, 1)
thump += 0.5 * np.sin(2 * np.pi * 31 * k) * np.exp(-k / 0.9) * np.minimum(k / 0.01, 1)
trans = lp(rng.normal(0, 1, n), 900) * np.exp(-k / 0.025)
rub = np.sin(2 * np.pi * np.cumsum(180 - 90 * (1 - np.exp(-k / 0.25))) / SR) * np.exp(-k / 0.18) * 0.25
imp = np.tanh(1.6 * (thump + 0.6 * trans + rub)) / np.tanh(1.6)
place(imp, 1.0, 0.95)

# 4) rising drone 1.0-5.5 (cut at 5.5 with a 40 ms fade)
d0, d1 = 1.0, 5.5
m = (t >= d0) & (t < d1 + 0.04)
u = np.clip((t - d0) / (d1 - d0), 0, 1)
f = 46 + 18 * u ** 1.5
phase = 2 * np.pi * np.cumsum(f) / SR
drone = (np.sin(phase) + 0.5 * np.sin(2 * phase + 0.3) + 0.25 * np.sin(3.01 * phase) + 0.15 * np.sin(5.02 * phase))
drone += 0.35 * lp(rng.normal(0, 1, N), 220)
amp = (0.03 + 0.30 * u ** 2.2) * np.clip((t - d0) / 0.6, 0, 1)
cut = np.clip((d1 + 0.04 - t) / 0.04, 0, 1)
drone *= amp * cut * m
drone = lp(drone, 400)
L += drone * 0.9; R += drone * 0.9

# 5) heartbeat, accelerating, 1.25-5.5
beats = []; tb = 1.25; ib = 0.92
while tb < 5.42:
    beats.append(tb); ib = max(0.33, ib * 0.86); tb += ib
def thud(f, dur, g):
    kk = np.arange(int(dur * SR)) / SR
    return g * np.sin(2 * np.pi * np.cumsum(f * (1 + 0.6 * np.exp(-kk / 0.02))) / SR) * np.exp(-kk / (dur / 4)) * np.minimum(kk / 0.004, 1)
for i, b in enumerate(beats):
    g = 0.35 + 0.45 * i / max(len(beats) - 1, 1)
    place(lp(thud(52, 0.22, 1.0), 300), b, g)
    place(lp(thud(60, 0.16, 0.7), 300), b + 0.17 * min(1, 0.6 + ib), g)

# 6) near silence from 5.5: faint room tone + latex creaks (stick-slip pulses through resonances)
room = lp(rng.normal(0, 1, N), 1500) * 0.0016 * (t >= 5.5) * (t < T_REV + 0.05)
L += room; R += room
def creak(dur, rate0, rate1, f_res, g):
    n = int(dur * SR); kk = np.arange(n) / SR
    rate = rate0 + (rate1 - rate0) * kk / dur
    ph = np.cumsum(rate * (1 + 0.25 * rng.normal(0, 1, n) * 0.1)) / SR
    pulses = (np.diff(np.floor(ph), prepend=0) > 0).astype(float)
    pulses *= rng.uniform(0.5, 1.0, n)
    y = sum(bp(pulses, fr * 0.92, fr * 1.08) * w for fr, w in f_res)
    e = np.sin(np.pi * kk / dur) ** 0.7
    return g * y * e
place(creak(0.42, 55, 120, [(620, 1.0), (1150, 0.6), (2300, 0.25)], 6.0), 5.62, 1.0, 0.1)
place(creak(0.30, 90, 60, [(700, 1.0), (1400, 0.5)], 5.0), 6.08, 1.0, -0.05)
place(creak(0.50, 40, 140, [(560, 1.0), (1050, 0.7), (2100, 0.3)], 6.5), 6.33, 1.0, 0.15)
place(creak(0.22, 120, 160, [(820, 1.0), (1650, 0.4)], 3.5), 6.70, 1.0, 0.0)


# ---------------- continuation ----------------
# faint creaks while the question is on screen
place(creak(0.35, 50, 110, [(600, 1.0), (1200, 0.5)], 3.0), 7.7, 1.0, -0.1)
place(creak(0.40, 70, 130, [(680, 1.0), (1350, 0.5)], 3.4), 9.0, 1.0, 0.1)
# soft UI tick as each text line appears
def tick(f=2200, dur=0.05, g=0.12):
    kk = np.arange(int(dur * SR)) / SR
    return g * np.sin(2 * np.pi * f * kk) * np.exp(-kk / 0.008)
for j, tp in enumerate(TL.PHRASE_TIMES):                            # one soft tick per phrase
    place(tick(2200 - 60 * j, g=0.10), tp, 1.0)
# low swell into the reveal
T_SW = T_REV - 1.4
sw = (t > T_SW) & (t < T_REV)
swell = np.sin(2 * np.pi * 55 * t) * 0.05 * np.clip((t - T_SW) / (T_REV - T_SW), 0, 1) ** 2 * sw
L += swell; R += swell
# glitch at the reveal: bit-crushed downward sweep with stutter
n = int(0.32 * SR); kk = np.arange(n) / SR
sweep = np.sign(np.sin(2 * np.pi * np.cumsum(1400 * np.exp(-kk / 0.09) + 70) / SR))
noise = rng.normal(0, 1, n)
g_ = 0.55 * sweep + 0.45 * noise
hold = 12                                          # sample-rate reduction
g_ = np.repeat(g_[::hold], hold)[:n]
g_ = np.round(g_ * 6) / 6                          # bit crush
g_ *= np.exp(-kk / 0.16) * np.minimum(kk / 0.003, 1)
gl = np.zeros(int(0.45 * SR))
for j, off in enumerate((0.0, 0.07, 0.13)):        # stutter
    seg = g_[:int(0.06 * SR)] if j < 2 else g_
    i0 = int(off * SR); gl[i0:i0 + len(seg)] += seg[:len(gl) - i0] * (0.8 if j < 2 else 1.0)
place(lp(gl, 6000), T_REV, 0.22, 0.0)
# clean digital blip as the vectors resolve, then three blips as shapes snap apart
def blip(f, dur=0.12, g=0.18):
    kk = np.arange(int(dur * SR)) / SR
    return g * (np.sin(2 * np.pi * f * kk) + 0.2 * np.sin(4 * np.pi * f * kk)) * np.exp(-kk / 0.035) * np.minimum(kk / 0.002, 1)
place(blip(660, 0.18, 0.22), T_REV + 0.32, 1.0)
for j, f_ in enumerate((880, 1175, 1320)):
    place(blip(f_), T_PRIM + 0.08 + 0.1 * j, 1.0, (-0.3, 0.0, 0.3)[j])
# quiet digital hum until the zoom
hm = (t >= T_REV + 0.3)
hum = (np.sin(2 * np.pi * 110 * t) + 0.5 * np.sin(2 * np.pi * 165 * t) + 0.25 * np.sin(2 * np.pi * 220 * t))
hum *= 0.035 * np.clip((t - T_REV - 0.3) / 0.6, 0, 1) * np.clip((TL.T_ZOOM1 - t) / 0.5, 0, 1) * hm
L += hum; R += hum

# ---------------- zoom + speed reading ----------------
FPS = TL.FPS
SCHED = TL.SCHEDULE
# rising whoosh into the words, soft air thump as we arrive
place(whoosh(TL.T_ZOOM1 - TL.T_ZOOM0 + 0.08, 300, 4200, 0.9), TL.T_ZOOM0, 0.32, 0.0)
kk = np.arange(int(0.3 * SR)) / SR
place(lp(np.sin(2 * np.pi * np.cumsum(90 * np.exp(-kk / 0.05) + 45) / SR) * np.exp(-kk / 0.08), 500), TL.T_ZOOM1, 0.30)
# one very soft tick per word; pitch climbs with the reading speed
words = [e for e in SCHED if e['kind'] in ('word', 'number', 'brand')]
for e in words:
    t0 = e['f0'] / FPS
    if e['style'] == 'fast':
        f_ = 1300 + (e['wpm'] - 360) * 3.2
        place(tick(f_, 0.03, 0.05), t0, 1.0, 0.0)
    elif e['kind'] != 'brand':
        place(tick(900, 0.04, 0.06), t0, 1.0, 0.0)
# rising filtered pad under the fast part, cut dead at the pause
pause = next(e for e in SCHED if e['kind'] == 'pause')
p0, p1 = TL.T_RSVP, pause['f0'] / FPS
seg = (t >= p0) & (t < p1 + 0.03)
u = np.clip((t - p0) / (p1 - p0), 0, 1)
pad = np.zeros(N)
for fr, g in ((110, 1.0), (164.8, 0.7), (220, 0.6), (277.2, 0.4)):
    ph = 2 * np.pi * np.cumsum(fr * (1 + 0.35 * u ** 2)) / SR          # pitch rises with the speed
    pad += g * (2 * ((ph / (2 * np.pi)) % 1) - 1)                        # saw
padf = np.zeros(N)
i0, i1 = int(p0 * SR), int((p1 + 0.03) * SR)
blk = 2400
for s0 in range(i0, i1, blk):                                            # opening low-pass
    c = 300 + 3200 * u[s0] ** 1.6
    a_, b_ = max(s0 - 4800, 0), min(s0 + blk, i1, N)
    padf[s0:b_] = lp(pad[a_:b_], c, 2)[s0 - a_:]
padf *= (0.018 + 0.10 * u ** 2) * np.clip((t - p0) / 0.3, 0, 1) * np.clip((p1 + 0.03 - t) / 0.03, 0, 1) * seg
L += padf; R += padf
# Emporia: warm chord with a shimmer, sustained under the brand line; a second bloom on the end card
f_brand = next(e for e in SCHED if e['kind'] == 'brand')['f0'] / FPS
f_end = SCHED[-1]['f0'] / FPS
def chord(t0, dur, notes, g, att=0.06):
    n = int(dur * SR); kk = np.arange(n) / SR
    y = sum(w * (np.sin(2 * np.pi * f * kk) + 0.25 * np.sin(4 * np.pi * f * kk + 0.3)) for f, w in notes)
    env = np.minimum(kk / att, 1) * np.exp(-kk / (dur * 0.55)) * np.clip((dur - kk) / 0.25, 0, 1)
    sh = sum(0.12 * np.sin(2 * np.pi * f * 4 * kk) * (0.5 + 0.5 * np.sin(2 * np.pi * 6.5 * kk + j)) for j, (f, _) in enumerate(notes[-2:]))
    return g * (y + sh * np.exp(-kk / 0.9)) * env
notes = [(146.83, 1.0), (220.0, 0.8), (293.66, 0.6), (369.99, 0.5), (554.37, 0.35), (659.25, 0.25)]   # Dmaj9 voicing
place(chord(f_brand, f_end - f_brand + 0.2, notes, 0.125), f_brand, 1.0)
place(chord(f_end, DUR - f_end, notes, 0.16, 0.12), f_end, 1.0)
for j in range(5):                                                       # sparkle as the shine crosses
    place(blip(1760 * 2 ** (j / 12 * 2), 0.25, 0.05), f_end + (10 + 4 * j) / FPS, 1.0, -0.4 + 0.2 * j)
place(blip(988, 0.16, 0.16), f_end + TL.T_CTA / FPS, 1.0)                # 'Follow our page' pops in
place(blip(1319, 0.20, 0.12), f_end + (TL.T_CTA + 3) / FPS, 1.0)

# master: gentle high-pass, normalise, fade the very last 15 ms so the loop point does not click
mix = np.stack([L, R], 1)
mix = sosfiltfilt(butter(2, 24, 'highpass', fs=SR, output='sos'), mix, axis=0)
mix /= np.max(np.abs(mix)) + 1e-9
mix *= 10 ** (-1.5 / 20)
fade = np.clip((DUR - t) / 0.6, 0, 1) ** 1.5      # end card resolves to silence
mix *= fade[:, None]
out = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'out', 'audio.wav')
with wave.open(out, 'wb') as w:
    w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
    w.writeframes((np.clip(mix, -1, 1) * 32767).astype('<i2').tobytes())
print('wrote', out, mix.shape, 'beats', [round(b, 2) for b in beats])
