#!/usr/bin/env python3
"""
Procedural stereo 44.1kHz soundtrack generator for Maldino Tech — Système ABS video.
Synthesizes a 128 BPM dark tech/cyber-electro beat + frame-accurate SFX with pure stdlib.
"""
import argparse
import math
import os
import random
import struct
import wave
from array import array

parser = argparse.ArgumentParser()
parser.add_argument('--duration', type=float, default=56.0)
parser.add_argument('--output', type=str, default='audio/soundtrack.wav')
parser.add_argument('--seed', type=int, default=42)
args = parser.parse_args()

SR = 44100
DURATION = args.duration
N = int(SR * DURATION)
BPM = 128.0
BEAT = 60.0 / BPM         # 0.46875s
STEP = BEAT / 4.0         # 16th note = 0.1171875s
BAR = BEAT * 4.0          # 1.875s
TWO_PI = 2.0 * math.pi

random.seed(args.seed)

# Stereo float buffers
L = array('f', [0.0]) * N
R = array('f', [0.0]) * N


def clamp(x, a=-1.0, b=1.0):
    return a if x < a else (b if x > b else x)


def add_stereo(idx, vl, vr):
    if 0 <= idx < N:
        L[idx] += vl
        R[idx] += vr


def midi_hz(m):
    return 440.0 * (2.0 ** ((m - 69.0) / 12.0))


def synth_kick(t0, gain=0.85, punch=1.0):
    i0 = int(t0 * SR)
    length = int(0.32 * SR)
    phase = 0.0
    for k in range(length):
        if i0 + k >= N:
            break
        t = k / SR
        freq = 44.0 + 135.0 * punch * math.exp(-t * 28.0)
        phase += TWO_PI * freq / SR
        env = math.exp(-t * 11.5) * (1.0 - math.exp(-t * 900.0))
        click = (random.random() * 2 - 1) * math.exp(-t * 220.0) * 0.25
        val = math.tanh((math.sin(phase) * 1.35 + click) * env) * gain
        L[i0 + k] += val
        R[i0 + k] += val


def synth_clap(t0, gain=0.32):
    i0 = int(t0 * SR)
    length = int(0.18 * SR)
    lp_l = lp_r = 0.0
    for k in range(length):
        if i0 + k >= N:
            break
        t = k / SR
        # Multi-burst envelope for crisp electronic clap
        env = (
            math.exp(-t * 36.0)
            + 0.45 * math.exp(-max(0.0, t - 0.011) * 48.0) * (t >= 0.011)
            + 0.35 * math.exp(-max(0.0, t - 0.022) * 55.0) * (t >= 0.022)
        ) * 0.7
        nl = (random.random() * 2 - 1)
        nr = (random.random() * 2 - 1)
        # Bandpass-ish simple smoothing
        lp_l += 0.32 * (nl - lp_l)
        lp_r += 0.32 * (nr - lp_r)
        L[i0 + k] += (nl - lp_l * 0.65) * env * gain
        R[i0 + k] += (nr - lp_r * 0.65) * env * gain


def synth_hat(t0, dur=0.045, gain=0.14, pan=0.0):
    i0 = int(t0 * SR)
    length = int(dur * SR)
    prev = 0.0
    pl = math.cos((pan + 1) * math.pi * 0.25)
    pr = math.sin((pan + 1) * math.pi * 0.25)
    decay = 5.5 / dur
    for k in range(length):
        if i0 + k >= N:
            break
        t = k / SR
        n = random.random() * 2 - 1
        hp = n - prev  # high-pass character
        prev = n * 0.85
        env = math.exp(-t * decay)
        v = hp * env * gain
        L[i0 + k] += v * pl
        R[i0 + k] += v * pr


def synth_bass_note(t0, freq, dur=0.11, gain=0.28, cutoff=0.16):
    i0 = int(t0 * SR)
    length = int(dur * SR)
    phase1 = 0.0
    phase2 = 0.0
    lp = 0.0
    for k in range(length):
        if i0 + k >= N:
            break
        t = k / SR
        phase1 = (phase1 + freq / SR) % 1.0
        phase2 = (phase2 + (freq * 1.004) / SR) % 1.0
        saw = (phase1 * 2 - 1) * 0.55 + (phase2 * 2 - 1) * 0.45
        sub = math.sin(TWO_PI * freq * 0.5 * t) * 0.45
        env = math.exp(-t * 14.0) * (1.0 - math.exp(-t * 500.0))
        c = cutoff + 0.32 * math.exp(-t * 24.0)
        lp += min(0.85, c) * (saw - lp)
        v = math.tanh((lp * 1.4 + sub) * env) * gain
        L[i0 + k] += v
        R[i0 + k] += v


def synth_arp_note(t0, freq, dur=0.19, gain=0.11, pan=0.0):
    i0 = int(t0 * SR)
    length = int(dur * SR)
    phase = 0.0
    lp = 0.0
    pl = math.cos((pan + 1) * math.pi * 0.25)
    pr = math.sin((pan + 1) * math.pi * 0.25)
    for k in range(length):
        if i0 + k >= N:
            break
        t = k / SR
        phase = (phase + freq / SR) % 1.0
        # Bright pluck waveform (saw + sine overtone)
        raw = (phase * 2 - 1) * 0.65 + math.sin(TWO_PI * freq * 2 * t) * 0.25
        env = math.exp(-t * 15.0) * (1.0 - math.exp(-t * 700.0))
        c = 0.09 + 0.52 * math.exp(-t * 22.0)
        lp += c * (raw - lp)
        v = lp * env * gain
        L[i0 + k] += v * pl
        R[i0 + k] += v * pr


def synth_pad_chord(t0, freqs, dur=1.875, gain=0.065):
    i0 = int(t0 * SR)
    length = int(dur * SR)
    phases = [[0.0, 0.0] for _ in freqs]
    for k in range(length):
        if i0 + k >= N:
            break
        t = k / SR
        attack = min(1.0, t / 0.28)
        release = min(1.0, (dur - t) / 0.35)
        env = attack * release
        vl = vr = 0.0
        for idx, f in enumerate(freqs):
            p = phases[idx]
            p[0] = (p[0] + (f * 0.996) / SR) % 1.0
            p[1] = (p[1] + (f * 1.004) / SR) % 1.0
            # Soft triangle-sine hybrid
            s0 = math.sin(TWO_PI * p[0]) * 0.7 + (abs(p[0] * 4 - 2) - 1) * 0.3
            s1 = math.sin(TWO_PI * p[1]) * 0.7 + (abs(p[1] * 4 - 2) - 1) * 0.3
            if idx % 2 == 0:
                vl += s0 * 0.75 + s1 * 0.25
                vr += s0 * 0.25 + s1 * 0.75
            else:
                vl += s0 * 0.25 + s1 * 0.75
                vr += s0 * 0.75 + s1 * 0.25
        scale = env * gain / max(1, len(freqs))
        L[i0 + k] += vl * scale
        R[i0 + k] += vr * scale


# ---- SOUND EFFECTS ----
def sfx_whoosh(t0, dur=0.52, gain=0.28, f_start=180, f_end=2400):
    i0 = int(t0 * SR)
    length = int(dur * SR)
    lp_l = lp_r = 0.0
    for k in range(length):
        if i0 + k >= N:
            break
        u = k / length
        env = math.sin(u * math.pi) ** 1.6
        pan = u * 1.6 - 0.8
        pl = math.cos((pan + 1) * math.pi * 0.25)
        pr = math.sin((pan + 1) * math.pi * 0.25)
        cutoff = (f_start * ((f_end / f_start) ** u)) / (SR * 0.5)
        c = min(0.85, max(0.01, cutoff))
        nl = random.random() * 2 - 1
        nr = random.random() * 2 - 1
        lp_l += c * (nl - lp_l)
        lp_r += c * (nr - lp_r)
        L[i0 + k] += lp_l * env * gain * pl
        R[i0 + k] += lp_r * env * gain * pr


def sfx_impact(t0, gain=0.65, f0=120, f1=28):
    i0 = int(t0 * SR)
    length = int(0.85 * SR)
    ph = 0.0
    for k in range(length):
        if i0 + k >= N:
            break
        t = k / SR
        freq = f1 + (f0 - f1) * math.exp(-t * 8.5)
        ph += TWO_PI * freq / SR
        env = math.exp(-t * 4.2) * (1.0 - math.exp(-t * 400.0))
        noise = (random.random() * 2 - 1) * math.exp(-t * 28.0) * 0.35
        v = math.tanh((math.sin(ph) * 1.5 + noise) * env) * gain
        L[i0 + k] += v
        R[i0 + k] += v


def sfx_beep(t0, freq=1080, dur=0.11, gain=0.19, pan=0.0):
    i0 = int(t0 * SR)
    length = int(dur * SR)
    pl = math.cos((pan + 1) * math.pi * 0.25)
    pr = math.sin((pan + 1) * math.pi * 0.25)
    for k in range(length):
        if i0 + k >= N:
            break
        t = k / SR
        env = math.exp(-t * 14.0) * min(1.0, t / 0.004) * min(1.0, (dur - t) / 0.008)
        s = math.sin(TWO_PI * freq * t) + 0.22 * math.sin(TWO_PI * freq * 2 * t)
        L[i0 + k] += s * env * gain * pl
        R[i0 + k] += s * env * gain * pr


def sfx_sonar_ping(t0, freq=880, gain=0.22, pan=0.0):
    i0 = int(t0 * SR)
    length = int(0.42 * SR)
    pl = math.cos((pan + 1) * math.pi * 0.25)
    pr = math.sin((pan + 1) * math.pi * 0.25)
    for k in range(length):
        if i0 + k >= N:
            break
        t = k / SR
        env = math.exp(-t * 9.5) * min(1.0, t / 0.005)
        s = math.sin(TWO_PI * freq * t) + 0.3 * math.sin(TWO_PI * freq * 1.5 * t) * math.exp(-t * 12)
        L[i0 + k] += s * env * gain * pl
        R[i0 + k] += s * env * gain * pr


def sfx_riser(t0, dur=0.9, gain=0.22, f0=180, f1=2200):
    i0 = int(t0 * SR)
    length = int(dur * SR)
    ph = 0.0
    for k in range(length):
        if i0 + k >= N:
            break
        u = k / length
        freq = f0 * ((f1 / f0) ** (u ** 1.4))
        ph += TWO_PI * freq / SR
        env = (u ** 2.2) * (1.0 - max(0.0, (u - 0.96) / 0.04))
        tone = math.sin(ph) * 0.55 + (random.random() * 2 - 1) * 0.35
        L[i0 + k] += tone * env * gain
        R[i0 + k] += tone * env * gain


def sfx_skid(t0, dur=1.45, gain=0.14):
    i0 = int(t0 * SR)
    length = int(dur * SR)
    ph1 = ph2 = 0.0
    for k in range(length):
        if i0 + k >= N:
            break
        t = k / SR
        u = k / length
        env = math.sin(u * math.pi) ** 0.7
        f1 = 1950 + 180 * math.sin(t * 23.0)
        f2 = 2480 + 140 * math.sin(t * 17.0 + 1.2)
        ph1 += TWO_PI * f1 / SR
        ph2 += TWO_PI * f2 / SR
        s = (math.sin(ph1) * 0.45 + math.sin(ph2) * 0.3 + (random.random() * 2 - 1) * 0.25)
        L[i0 + k] += s * env * gain * 0.9
        R[i0 + k] += s * env * gain * 0.75


def sfx_glitch(t0, dur=0.22, gain=0.25):
    i0 = int(t0 * SR)
    length = int(dur * SR)
    for k in range(length):
        if i0 + k >= N:
            break
        u = k / length
        gate = 1.0 if int(u * 18) % 2 == 0 else -0.6
        val = ((k // 18) % 2 * 2 - 1) * 0.45 + (random.random() * 2 - 1) * 0.55
        env = (1.0 - u) * gate
        if int(u * 12) % 2 == 0:
            L[i0 + k] += val * env * gain
        else:
            R[i0 + k] += val * env * gain


def sfx_solenoid_click(t0, freq=260, gain=0.20, pan=0.0):
    i0 = int(t0 * SR)
    length = int(0.032 * SR)
    pl = math.cos((pan + 1) * math.pi * 0.25)
    pr = math.sin((pan + 1) * math.pi * 0.25)
    for k in range(length):
        if i0 + k >= N:
            break
        t = k / SR
        env = math.exp(-t * 150.0)
        s = math.sin(TWO_PI * freq * t) * 0.6 + (random.random() * 2 - 1) * 0.4
        L[i0 + k] += s * env * gain * pl
        R[i0 + k] += s * env * gain * pr


# =========================================================================
# 1. BUILD 128 BPM DARK TECH / CYBER-ELECTRO SCORE
# =========================================================================
# Chord progression in F minor (midi notes):
# Fm: [53, 56, 60], Db: [49, 53, 56], Ab: [56, 60, 63], Eb: [51, 55, 58]
CHORDS = [
    (41, [53, 56, 60, 65]),  # Fm
    (37, [49, 53, 56, 61]),  # Db
    (44, [56, 60, 63, 68]),  # Ab
    (39, [51, 55, 58, 63]),  # Eb
]
ARP_PATTERN = [0, 1, 2, 3, 2, 1, 3, 2, 0, 2, 3, 1, 2, 3, 2, 1]

num_bars = int(DURATION / BAR) + 1
for b in range(num_bars):
    bt = b * BAR
    if bt >= DURATION:
        break
    root_m, chord_m = CHORDS[b % len(CHORDS)]
    root_hz = midi_hz(root_m)
    chord_hz = [midi_hz(m) for m in chord_m]

    # Dynamic energy curve matching storyboard scenes
    if bt < 3.35:
        energy = 0.25       # Intro build-up (atmospheric + ticking pulse)
        kick_on = False
        clap_on = False
    elif bt < 50.5:
        energy = 0.92 if (34.5 <= bt < 43.5) else (1.0 if bt >= 43.5 else 0.85)
        kick_on = True
        clap_on = bt >= 7.2
    else:
        energy = 0.45       # Outro resolve
        kick_on = False
        clap_on = False

    # Pad chord
    pad_gain = 0.055 if bt < 3.35 else (0.085 if bt >= 50.5 else 0.052)
    synth_pad_chord(bt, chord_hz, dur=BAR + 0.25, gain=pad_gain)

    # 4 beats per bar
    for beat_i in range(4):
        tt = bt + beat_i * BEAT
        if tt >= DURATION - 0.15:
            break
        if kick_on:
            synth_kick(tt, gain=0.62 * energy)
        if clap_on and beat_i in (1, 3):
            synth_clap(tt, gain=0.26 * energy)
        # Off-beat crisp open hat
        if tt + BEAT * 0.5 < DURATION and kick_on:
            synth_hat(tt + BEAT * 0.5, dur=0.075, gain=0.11 * energy, pan=0.22 if beat_i % 2 == 0 else -0.22)

    # 16th-note bass & arpeggio
    for s in range(16):
        ts = bt + s * STEP
        if ts >= DURATION - 0.15:
            break
        # Driving sidechain-feeling bass (skip beat 1 downbeat slightly for breathing kick)
        if s % 4 != 0 and bt >= 3.35 and bt < 50.5:
            oct_shift = 2.0 if s in (6, 14) else 1.0
            synth_bass_note(ts, root_hz * oct_shift, dur=STEP * 0.92, gain=0.23 * energy, cutoff=0.15)
        elif s % 4 == 2 and bt < 3.35:
            # Subtle pulsing intro sub
            synth_bass_note(ts, root_hz, dur=STEP * 0.85, gain=0.10, cutoff=0.10)

        # Cyber arpeggiator (plays crisp plucks on 16th notes)
        if bt >= 3.35 or s % 2 == 0:
            note_m = chord_m[ARP_PATTERN[s]] + (12 if s % 4 == 3 else 0)
            pan = math.sin(s * 0.85) * 0.55
            arp_gain = (0.088 if bt < 50.5 else 0.055) * (0.55 if bt < 3.35 else 1.0)
            synth_arp_note(ts, midi_hz(note_m), dur=STEP * 1.4, gain=arp_gain, pan=pan)

        # Tight closed hi-hats on even 16ths
        if kick_on and s % 2 == 0:
            synth_hat(ts, dur=0.032, gain=0.055 * energy, pan=-0.25 if s % 4 == 0 else 0.25)

# =========================================================================
# 2. SYNCED SOUND EFFECTS (EXACT TIMESTAMPS FROM index.html!)
# =========================================================================
# Scene 1: Intro Nadi
sfx_impact(0.02, gain=0.58, f0=110, f1=30)
sfx_whoosh(0.15, dur=0.85, gain=0.18, f_start=120, f_end=1600)
sfx_beep(1.75, freq=1240, dur=0.09, gain=0.20)
sfx_beep(1.90, freq=1240, dur=0.09, gain=0.20)
sfx_impact(1.92, gain=0.55, f0=180, f1=36)      # Caliper clamp hit!
sfx_riser(2.38, dur=0.95, gain=0.26, f0=160, f1=2400)
sfx_glitch(3.25, dur=0.20, gain=0.28)
sfx_impact(3.35, gain=0.72, f0=140, f1=28)      # SYSTÈME ABS reveal drop!
sfx_sonar_ping(3.80, freq=1046, gain=0.18, pan=0.0)

# Scene transitions (smooth cinematic stereo whooshes)
for t_tr in [7.25, 15.25, 24.75, 34.25, 43.25, 50.25]:
    sfx_whoosh(t_tr, dur=0.52, gain=0.26, f_start=200, f_end=2800)

# Scene 2: Sans ABS vs Avec ABS
sfx_skid(8.55, dur=1.65, gain=0.11)             # Locked wheels skid
sfx_impact(10.45, gain=0.36, f0=150, f1=45)     # Cone impact
sfx_whoosh(10.65, dur=0.65, gain=0.18, f_start=400, f_end=1800)
sfx_sonar_ping(12.65, freq=784, gain=0.16, pan=-0.25)
sfx_sonar_ping(12.82, freq=1046, gain=0.18, pan=0.25)  # ÉVITÉ ✓ chime!

# Scene 3: 4 Composants lock-on pings
sfx_sonar_ping(15.95, freq=740, gain=0.20, pan=-0.45)  # 01 Capteur
sfx_sonar_ping(17.75, freq=880, gain=0.20, pan=0.35)   # 02 ECU
sfx_sonar_ping(19.50, freq=988, gain=0.20, pan=-0.35)  # 03 Bloc hydr
sfx_sonar_ping(21.10, freq=1175, gain=0.22, pan=0.40)  # 04 Pompe

# Scene 4: Electrical Signal pulse ticks decelerating to zero + alarm!
tick_t = 25.35
while tick_t < 30.25:
    lt = tick_t - 25.0
    if lt < 4.3:
        interval = 0.145
        freq = 1480
    else:
        u = min(1.0, (lt - 4.3) / 0.95)
        interval = 0.145 + u * 0.42
        freq = 1480 - u * 720
    sfx_solenoid_click(tick_t, freq=freq, gain=0.14, pan=0.15)
    tick_t += interval

# Lockup zero-Hz double alarm!
sfx_beep(30.10, freq=620, dur=0.14, gain=0.22, pan=0.0)
sfx_beep(30.30, freq=480, dur=0.20, gain=0.22, pan=0.0)

# Scene 5: Hydraulic 3-step cycle solenoid clicks & bursts
sfx_solenoid_click(34.65, freq=340, gain=0.22, pan=-0.2)   # 01 Maintien
sfx_whoosh(36.70, dur=0.35, gain=0.16, f_start=900, f_end=350)  # 02 Détente release
sfx_solenoid_click(36.75, freq=520, gain=0.22, pan=0.2)
sfx_impact(39.00, gain=0.28, f0=220, f1=65)                # 03 Remise en pression
# Rapid 15x/s feel flutter at end of scene 5 (41.3s - 43.2s)
rt = 41.30
while rt < 43.15:
    sfx_solenoid_click(rt, freq=420 + (hash(rt) % 120), gain=0.16, pan=math.sin(rt * 14) * 0.4)
    rt += 0.085

# Scene 6: 3 Importance KPI hits
for t_kpi, f_kpi in [(43.80, 698.46), (45.05, 880.0), (46.30, 1046.5)]:
    sfx_impact(t_kpi, gain=0.32, f0=120, f1=38)
    sfx_sonar_ping(t_kpi, freq=f_kpi, gain=0.19)
sfx_sonar_ping(47.55, freq=1396.9, gain=0.18)

# Scene 7: Outro Maldino Tech signature chord swell
sfx_impact(50.52, gain=0.45, f0=110, f1=32)
synth_pad_chord(50.52, [midi_hz(53), midi_hz(60), midi_hz(65), midi_hz(68), midi_hz(72)], dur=4.9, gain=0.12)
sfx_sonar_ping(50.90, freq=1046.5, gain=0.16, pan=-0.3)
sfx_sonar_ping(51.15, freq=1318.5, gain=0.14, pan=0.3)

# =========================================================================
# 3. LIGHT PING-PONG DELAY + MASTER FADE + SOFT LIMITER
# =========================================================================
delay_samp = int(STEP * 3.0 * SR)  # dotted 8th echo
for i in range(delay_samp, N):
    L[i] += R[i - delay_samp] * 0.14
    R[i] += L[i - delay_samp] * 0.12

# Master fade in/out & peak normalization with soft saturation
fade_in_n = int(0.15 * SR)
fade_out_n = int(1.4 * SR)

peak = 0.001
for i in range(N):
    env = 1.0
    if i < fade_in_n:
        env = i / fade_in_n
    elif i > N - fade_out_n:
        env = (N - i) / fade_out_n
    vl = math.tanh(L[i] * env * 1.15)
    vr = math.tanh(R[i] * env * 1.15)
    L[i] = vl
    R[i] = vr
    if abs(vl) > peak:
        peak = abs(vl)
    if abs(vr) > peak:
        peak = abs(vr)

scale = 0.89 / peak  # ~ -1.0 dBFS target

out_path = args.output
os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
with wave.open(out_path, 'wb') as wf:
    wf.setnchannels(2)
    wf.setsampwidth(2)
    wf.setframerate(SR)
    # Chunk write for speed
    chunk = 8192
    for start in range(0, N, chunk):
        end = min(N, start + chunk)
        buf = array('h')
        for i in range(start, end):
            buf.append(int(clamp(L[i] * scale) * 32767))
            buf.append(int(clamp(R[i] * scale) * 32767))
        wf.writeframes(buf.tobytes())

print(f'Generated {out_path} ({DURATION:.1f}s, {SR}Hz stereo, peak pre-norm={peak:.3f})')
