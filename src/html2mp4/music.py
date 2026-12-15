"""Generate royalty-free background music beds with plain DSP synthesis (no AI).

The calm beds are seamless loops (chords Am7 - Fmaj7 - Cadd9 - G at 80 BPM) designed to sit quietly under narration. The upbeat
beds (bright-groove, upbeat-drive) bring drums, a moving bass line and offbeat chords at 112-122 BPM for energy, and are mixed with
their busy middle frequencies pulled back while the voice speaks (see cli.master_audio). Beds are 48 kHz / 24-bit stereo FLAC,
generated once and cached.

usage: html2mp4-music [OUT_DIR]       # writes every style (default: current directory)
"""
import pathlib, sys
import numpy as np, soundfile as sf
from scipy.signal import butter, sosfilt, fftconvolve, lfilter

SR = 48000
BPM = 80
BEAT = 60 / BPM
CHORD = 8 * BEAT                       # two bars per chord = 6 s
PROG = [                               # (bass note, voicing) in MIDI
    (45, [57, 60, 64, 67]),            # Am7
    (41, [53, 57, 60, 64]),            # Fmaj7
    (48, [55, 60, 62, 64]),            # Cadd9
    (43, [55, 59, 62, 67]),            # G
]
CYCLES = 2
LOOP = len(PROG) * CHORD * CYCLES      # 48 s loop
TAIL = 5.0
CALM = ("gentle-pulse", "calm-pad", "warm-keys")
UPBEAT = ("bright-groove", "upbeat-drive")
EXPLAINER = ("happy-ukulele", "inspiring-piano", "tech-pulse", "lofi-study")   # the styles of explainer and learning videos
STYLES = UPBEAT + EXPLAINER[:3] + CALM + EXPLAINER[3:]
GROUP = {**{k: "Upbeat & lively" for k in UPBEAT + EXPLAINER[:3]}, **{k: "Calm" for k in CALM + EXPLAINER[3:]}}
DEFAULT = "bright-groove"
rng = np.random.default_rng(7)


def hz(m): return 440.0 * 2 ** ((m - 69) / 12)
def t_axis(dur): return np.arange(int(dur * SR)) / SR
def lowpass(x, fc, order=2): return sosfilt(butter(order, fc, fs=SR, output="sos"), x, axis=-1)


def add(buf, start, sig):
    i = int(start * SR); buf[:, i:i + sig.shape[-1]] += sig[:, : buf.shape[1] - i]


def pan(sig, p):                       # p in [-1, 1], constant power
    a = (p + 1) * np.pi / 4
    return np.stack([sig * np.cos(a), sig * np.sin(a)])


def ar_env(t, attack, hold, release):
    e = np.clip(t / attack, 0, 1)
    rel = np.clip(1 - (t - attack - hold) / release, 0, 1)
    return (e * np.where(t > attack + hold, rel, 1)) ** 2


def pad_note(m, dur, cutoff):
    """Detuned band-limited saws, separate for L/R for width."""
    f, t = hz(m), t_axis(dur)
    out = []
    for detunes in ((-7, 0, 5), (-5, 0, 7)):
        s = np.zeros_like(t)
        for c in detunes:
            fd = f * 2 ** (c / 1200)
            for n in range(1, int(min(cutoff * 1.6, 6000) / fd) + 1):
                s += np.sin(2 * np.pi * fd * n * t + rng.uniform(0, 2 * np.pi)) / n
        out.append(s)
    return lowpass(np.array(out) / 6, cutoff)


def pluck(m, dur=0.9, decay=0.28):
    f, t = hz(m), t_axis(dur)
    s = np.sin(2 * np.pi * f * t) + 0.3 * np.sin(4 * np.pi * f * t) + 0.08 * np.sin(6 * np.pi * f * t)
    return lowpass(s * np.exp(-t / decay) * (1 - np.exp(-t / 0.004)), 3200)


def epiano(m, dur=3.0):
    """Two-operator FM electric piano."""
    f, t = hz(m), t_axis(dur)
    idx = 1.6 * np.exp(-t / 0.35)
    s = np.sin(2 * np.pi * f * t + idx * np.sin(2 * np.pi * f * t))
    s += 0.05 * np.sin(2 * np.pi * f * 14 * t) * np.exp(-t / 0.03)        # tine
    return lowpass(s * np.exp(-t / 1.4) * (1 - np.exp(-t / 0.003)), 4000)


def sub_bass(m, dur):
    t = t_axis(dur)
    return np.sin(2 * np.pi * hz(m + 12) * t) * ar_env(t, 0.8, dur - 2.6, 1.8)


def reverb(x, rt60=2.6, wet=0.35):
    t = t_axis(3.5)
    irs = [lowpass(rng.standard_normal(len(t)) * 10 ** (-3 * t / rt60), 5000) for _ in range(2)]
    irs = [ir / np.sqrt(np.sum(ir ** 2)) for ir in irs]
    w = np.stack([fftconvolve(x[i], irs[i])[: x.shape[1]] for i in range(2)])
    return (1 - wet) * x + wet * w


def pad_layer(cutoff, level):
    """One chord cycle of pad, rendered once and reused."""
    cyc = np.zeros((2, int((len(PROG) * CHORD + TAIL) * SR)))
    for k, (_, voicing) in enumerate(PROG):
        dur = CHORD + 2.2
        env = ar_env(t_axis(dur), 1.4, CHORD - 1.4, 2.2)
        for m in voicing:
            add(cyc, k * CHORD, pad_note(m, dur, cutoff) * env * level)
    return cyc


# ---------------------------------------------------------------- upbeat beds: drums, bass, offbeat chords

UP = {   # style -> (bpm, progression as (bass, voicing) in MIDI)
    "bright-groove": (112, [(48, [60, 64, 67, 72]), (43, [59, 62, 67, 71]), (45, [60, 64, 69, 72]), (41, [60, 65, 69, 72])]),   # C G Am F
    "upbeat-drive":  (122, [(45, [57, 60, 64, 69]), (41, [57, 60, 65, 69]), (48, [55, 60, 64, 67]), (43, [55, 59, 62, 67])]),   # Am F C G
}


def kick(level=1.0):
    t = t_axis(0.45)
    f = 48 + 110 * np.exp(-t / 0.045)
    s = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / 0.22)
    s[: int(0.004 * SR)] += rng.standard_normal(int(0.004 * SR)) * 0.25                         # click
    return np.tanh(1.6 * s) * level


def clap(level=1.0):
    t = t_axis(0.35)
    n = sosfilt(butter(2, [900, 5200], "bandpass", fs=SR, output="sos"), rng.standard_normal(len(t)))
    env = sum(np.exp(-np.clip(t - d, 0, None) / 0.008) * (t >= d) for d in (0, 0.011, 0.022)) * 0.5 + np.exp(-t / 0.12) * (t >= 0.03)
    body = 0.35 * np.sin(2 * np.pi * 190 * t) * np.exp(-t / 0.05)
    return (n * env + body) * level * 0.7


def hat(open_=False, level=1.0):
    t = t_axis(0.3 if open_ else 0.08)
    n = sosfilt(butter(2, 7000, "highpass", fs=SR, output="sos"), rng.standard_normal(len(t)))
    return n * np.exp(-t / (0.11 if open_ else 0.022)) * level * 0.35


def bass_note(m, dur):
    """A round, slightly gritty synth bass: saw + sine, low-passed, short attack."""
    f, t = hz(m), t_axis(dur)
    saw = sum(np.sin(2 * np.pi * f * k * t) / k for k in range(1, 9))
    s = lowpass(0.6 * saw + 0.8 * np.sin(2 * np.pi * f * t), 700) * ar_env(t, 0.006, dur - 0.08, 0.07)
    return np.tanh(1.3 * s)


def stab(m, dur=0.22):
    """A short bright chord stab note (offbeat 'skank')."""
    f, t = hz(m), t_axis(dur + 0.25)
    s = sum(np.sin(2 * np.pi * f * k * t + rng.uniform(0, 6.28)) / k ** 1.3 for k in range(1, 7))
    return lowpass(s * np.exp(-t / 0.12) * (1 - np.exp(-t / 0.002)), 4200)


def render_upbeat(style):
    bpm, prog = UP[style]
    beat = 60 / bpm; bar = 4 * beat; chord = 2 * bar
    cycles, n_bars = 2, 2 * len(prog) * 2
    loop = n_bars * bar
    drums = np.zeros((2, int((loop + 1.0) * SR)))
    music = np.zeros_like(drums)
    pump = np.ones(drums.shape[1])                                   # the chords and pad duck on every kick (side-chain feel)
    drive = style == "upbeat-drive"
    for b in range(n_bars):
        t0 = b * bar
        intro = b < 2                                                # the first two bars build in, which also smooths the loop point
        kicks = (0, 1, 2, 3) if drive else (0, 2, 2.5)
        for k in kicks:
            add(drums, t0 + k * beat, pan(kick(0.5 if k in (0, 2) else 0.42), 0))
            i = int((t0 + k * beat) * SR); L = int(0.28 * SR)
            pump[i:i + L] = np.minimum(pump[i:i + L], 0.55 + 0.45 * np.linspace(0, 1, len(pump[i:i + L])) ** 0.7)
        if not intro or b == 1:
            for k in (1, 3): add(drums, t0 + k * beat, pan(clap(1.25), 0.05))
        for e in range(8):                                           # eighth-note hats; open ones on the offbeats when driving
            off = e % 2 == 1
            if intro and not off: continue
            add(drums, t0 + e * beat / 2 + (0.012 if off and not drive else 0), pan(hat(open_=drive and off, level=1.5 if off else 1.0), 0.3))
        if not drive:
            for e in range(16):                                      # light sixteenth shaker for groove
                if e % 4: add(drums, t0 + e * beat / 4, pan(hat(level=0.4 + 0.2 * (e % 2)), -0.35))
    for c in range(cycles):
        for k, (bass, voicing) in enumerate(prog):
            t0 = (c * len(prog) + k) * chord
            pattern = (0, 0.5, 1.5, 2, 2.5, 3.5) if not drive else (0.5, 1.5, 2.5, 3.5)            # bass: groovy vs offbeat pump
            for bb in range(2):
                for x in pattern:
                    note = bass + (12 if (not drive and x in (1.5, 3.5)) else 0)
                    add(music, t0 + bb * bar + x * beat, pan(bass_note(note, beat * (0.45 if drive else 0.4)) * 0.2, 0))
                for x in ((0.5, 1.5, 2.5, 3.5) if not drive else (0.5, 1, 1.5, 2.5, 3, 3.5)):   # offbeat chord stabs
                    for j, m in enumerate(voicing):
                        add(music, t0 + bb * bar + x * beat + 0.004 * j, pan(stab(m) * 0.2, -0.45 + 0.3 * j))
            pad = sum(pad_note(m, chord + 1.0, 2400) for m in voicing) * ar_env(t_axis(chord + 1.0), 0.3, chord - 0.4, 0.9)
            add(music, t0, pad * (0.12 if drive else 0.09))
            if c == 1:                                               # a simple hook on the second pass
                top = [voicing[-1] + 12, voicing[-2] + 12, voicing[-1] + 12, voicing[1] + 12]
                for i, m in enumerate(top):
                    add(music, t0 + i * beat * 2 + (beat if i % 2 else 0), pan(pluck(m, 0.6, 0.18) * 0.3, 0.4))
    music = music * pump
    music = reverb(music, rt60=1.4, wet=0.22)
    buf = music + drums
    tail = buf[:, int(loop * SR):]
    out = buf[:, : int(loop * SR)].copy()
    out[:, : tail.shape[1]] += tail
    out = sosfilt(butter(2, 30, "highpass", fs=SR, output="sos"), out, axis=-1)
    out = np.tanh(out / np.max(np.abs(out)) * 1.4) / np.tanh(1.4)  # glue
    return (out * 0.8).T


# ---------------------------------------------------------------- explainer beds: ukulele, piano, tech arpeggio, lo-fi

def ks_pluck(m, dur=1.2, bright=0.6, decay=0.996):
    """A plucked string (Karplus-Strong): a burst of filtered noise fed through a tuned delay line."""
    f = hz(m); N = int(SR / f); n = int(dur * SR)
    x = np.zeros(n); burst = rng.uniform(-1, 1, N)
    x[:N] = lowpass(burst, 1500 + 7000 * bright)
    a = np.zeros(N + 2); a[0] = 1; a[N] = a[N + 1] = -decay / 2
    y = lfilter([1.0], a, x)
    f0 = SR / (N + 0.5)                                              # the loop sounds at SR / (N + ½): retune it exactly to f
    y = np.interp(np.arange(n) * f / f0, np.arange(n), y, right=0.0)
    return y * (1 - np.exp(-t_axis(dur) / 0.002))


def glock(m, dur=1.4):
    f, t = hz(m), t_axis(dur)
    s = sum(a * np.sin(2 * np.pi * f * r * t) * np.exp(-t / d) for r, a, d in ((1, 1, 0.9), (2.76, 0.35, 0.25), (5.4, 0.15, 0.08)))
    return s * (1 - np.exp(-t / 0.001))


def piano(m, dur=2.5, vel=1.0):
    """An additive piano tone: slightly stretched partials, the high ones dying first, a soft hammer."""
    f, t = hz(m), t_axis(dur)
    s = np.zeros_like(t)
    for k in range(1, 9):
        fk = f * k * np.sqrt(1 + 0.0004 * k * k)
        if fk > 9000: break
        s += np.sin(2 * np.pi * fk * t + rng.uniform(0, 6.28)) * (0.6 ** (k - 1)) * np.exp(-t * (0.9 + 0.55 * k) * (f / 260) ** 0.3)
    s *= (1 - np.exp(-t / 0.003))
    return s * vel


def crackle(dur, level=0.02):
    n = int(dur * SR)
    pops = (rng.random(n) < 6 / SR) * rng.uniform(-1, 1, n)
    hiss = lowpass(rng.standard_normal(n), 5000) * 0.08
    return (lowpass(pops, 3500) * 6 + hiss) * level


def _loop(buf, loop):
    tail = buf[:, int(loop * SR):]
    out = buf[:, : int(loop * SR)].copy()
    out[:, : tail.shape[1]] += tail
    out = sosfilt(butter(2, 30, "highpass", fs=SR, output="sos"), out, axis=-1)
    out = np.tanh(out / np.max(np.abs(out)) * 1.3) / np.tanh(1.3)
    return (out * 0.8).T


def render_explainer(style):
    if style == "happy-ukulele":            # C - Am - F - G, bouncy strums, claps, a glockenspiel tune
        bpm, prog = 118, [(48, [60, 64, 67, 72]), (45, [57, 60, 64, 69]), (41, [57, 60, 65, 69]), (43, [55, 59, 62, 67])]
    elif style == "inspiring-piano":        # C - G - Am - F, piano eighths over strings, building to a soft beat
        bpm, prog = 96, [(48, [60, 64, 67]), (43, [59, 62, 67]), (45, [60, 64, 69]), (41, [60, 65, 69])]
    elif style == "tech-pulse":             # Am - F - C - G, a sixteenth-note synth arpeggio, a light pulse
        bpm, prog = 116, [(45, [57, 60, 64, 69]), (41, [57, 60, 65, 69]), (48, [55, 60, 64, 67]), (43, [55, 59, 62, 67])]
    else:                                   # lofi-study: Dm9 - G13 - Cmaj9 - Am9, swung, dusty
        bpm, prog = 80, [(38, [53, 57, 60, 64]), (43, [53, 57, 59, 64]), (36, [52, 55, 59, 62]), (45, [55, 59, 60, 64])]
    beat = 60 / bpm; bar = 4 * beat; chord = 2 * bar
    n_bars = len(prog) * 2 * 2; loop = n_bars * bar
    buf = np.zeros((2, int((loop + 3.0) * SR)))
    swing = lambda i: (beat / 2) * (i // 2) * 2 + (0.62 * beat if i % 2 else 0)          # swung eighths for lo-fi
    for b in range(n_bars):
        t0 = b * bar; k = (b // 2) % len(prog); bass, voicing = prog[k]; second = b >= n_bars // 2
        if style == "happy-ukulele":
            for e, (down, acc) in enumerate(((1, 1.0), (0, 0), (1, 0.7), (0, 0.6), (0, 0), (0, 0.6), (1, 0.8), (0, 0.6))):   # D - D U - U D U
                if not acc: continue
                notes = voicing if down else voicing[::-1]
                for j, m in enumerate(notes):
                    add(buf, t0 + e * beat / 2 + j * 0.011, pan(ks_pluck(m + 12, 0.9, 0.55 if down else 0.4) * 0.22 * acc, -0.25 + 0.15 * j))
            for x in (1, 3): add(buf, t0 + x * beat, pan(clap(0.7 if second else 0.45), 0.1))
            add(buf, t0, pan(kick(0.2), 0)); add(buf, t0 + 2 * beat, pan(kick(0.17), 0))
            add(buf, t0, pan(bass_note(bass, beat * 0.9) * 0.09, 0)); add(buf, t0 + 2 * beat, pan(bass_note(bass + 7, beat * 0.9) * 0.08, 0))
            if second:
                tune = [voicing[-1] + 12, voicing[-2] + 12, voicing[-1] + 12, voicing[1] + 24]
                for i, m in enumerate(tune): add(buf, t0 + i * beat + (beat / 2 if i == 3 else 0), pan(glock(m) * 0.2, 0.35))
        elif style == "inspiring-piano":
            arp = [voicing[0], voicing[1], voicing[2], voicing[1] + 12, voicing[2], voicing[1], voicing[0] + 12, voicing[2]]
            for e, m in enumerate(arp): add(buf, t0 + e * beat / 2, pan(piano(m + 12, 2.0, 0.22 if e % 4 else 0.3), -0.2 + 0.05 * (e % 4)))
            add(buf, t0, pan(piano(bass + 12, 3.0, 0.3), -0.1))
            if b % 2 == 0:
                dur = chord + 1.5
                pad = sum(pad_note(m, dur, 1800) for m in voicing) * ar_env(t_axis(dur), 1.2, chord - 1.2, 1.5)
                add(buf, t0, pad * (0.1 if second else 0.06))
                add(buf, t0, pan(sub_bass(bass, chord + 1.0) * 0.16, 0))
            if second:
                for x in (0, 2): add(buf, t0 + x * beat, pan(kick(0.4), 0))
                for x in (1, 3): add(buf, t0 + x * beat, pan(clap(0.5), 0.05))
                for e in range(8): add(buf, t0 + e * beat / 2, pan(hat(level=0.5 if e % 2 else 0.3), 0.3))
        elif style == "tech-pulse":
            arp = [voicing[0], voicing[2], voicing[1] + 12, voicing[3], voicing[2] + 12, voicing[1] + 12, voicing[3], voicing[2]]
            for e in range(16):
                m = arp[e % 8] + 12
                add(buf, t0 + e * beat / 4, pan(stab(m, 0.12) * (0.22 if e % 4 else 0.28), 0.4 if e % 2 else -0.4))
            for x in range(4): add(buf, t0 + x * beat, pan(kick(0.3 if second else 0.2), 0))
            if second:
                for x in (1, 3): add(buf, t0 + x * beat, pan(clap(0.65), 0.05))
            for e in range(8):
                if e % 2: add(buf, t0 + e * beat / 2, pan(hat(open_=True, level=0.8), 0.25))
            for x in (0.5, 1.5, 2.5, 3.5): add(buf, t0 + x * beat, pan(bass_note(bass, beat * 0.45) * 0.1, 0))
            if b % 2 == 0:
                dur = chord + 1.0
                add(buf, t0, sum(pad_note(m, dur, 2200) for m in voicing) * ar_env(t_axis(dur), 0.6, chord - 0.6, 1.0) * 0.06)
        else:
            for x, lv in ((0, 0.38), (2.5, 0.3)): add(buf, t0 + x * beat, pan(lowpass(kick(lv), 2500), 0))
            for x in (1, 3): add(buf, t0 + x * beat + 0.02, pan(lowpass(clap(0.55), 3800), 0.05))
            for e in range(8): add(buf, t0 + swing(e), pan(lowpass(hat(level=0.7 if e % 2 else 0.45), 9000), 0.3))
            for j, m in enumerate(voicing):
                for x in ((0, 1.6) if b % 2 == 0 else (0, 2.5)):
                    add(buf, t0 + x * beat + 0.02 * j, pan(lowpass(epiano(m, 2.4), 2600) * 0.22, -0.3 + 0.2 * j))
            add(buf, t0, pan(bass_note(bass, beat * 1.6) * 0.12, 0)); add(buf, t0 + 2.5 * beat, pan(bass_note(bass + 7, beat) * 0.09, 0))
    if style == "lofi-study":
        c = crackle(loop + 3.0); buf += np.stack([c, np.roll(c, 97)])
        buf = np.stack([lowpass(buf[0], 6500), lowpass(buf[1], 6500)])
    buf = reverb(buf, rt60=1.8 if style == "inspiring-piano" else 1.3, wet=0.28 if style == "inspiring-piano" else 0.2)
    return _loop(buf, loop)


def render(style):
    global rng
    if style in EXPLAINER:
        rng = np.random.default_rng(STYLES.index(style) + 23)
        return render_explainer(style)
    if style in UP:
        rng = np.random.default_rng(STYLES.index(style) + 11)
        return render_upbeat(style)
    rng = np.random.default_rng(CALM.index(style) + 7)               # deterministic per style
    buf = np.zeros((2, int((LOOP + TAIL) * SR)))
    pad = {"calm-pad": pad_layer(1500, 0.55), "gentle-pulse": pad_layer(950, 0.4),
           "warm-keys": pad_layer(900, 0.22)}[style]
    for c in range(CYCLES):
        add(buf, c * len(PROG) * CHORD, pad)
        for k, (bass, voicing) in enumerate(PROG):
            t0 = (c * len(PROG) + k) * CHORD
            add(buf, t0, pan(sub_bass(bass, CHORD + 1.8) * 0.22, 0))
            if style == "gentle-pulse":
                notes = [v + 12 for v in voicing]
                seq = [0, 1, 2, 3, 2, 1, 2, 3] if c == 0 else [0, 2, 1, 3, 2, 3, 1, 2]
                for i in range(16):                                  # eighth notes
                    add(buf, t0 + i * BEAT / 2,
                        pan(pluck(notes[seq[i % 8]]) * (0.16 if i % 4 else 0.2), 0.35 if i % 2 else -0.35))
            if style == "warm-keys":
                for b in (0, 3, 4, 6):                               # gentle syncopated comping
                    for j, v in enumerate(voicing):
                        add(buf, t0 + b * BEAT + j * 0.012, pan(epiano(v) * (0.13 if b in (0, 4) else 0.08), -0.3 + 0.2 * j))
                top = voicing[-1] + 12 if c == 0 else voicing[-2] + 12
                add(buf, t0 + 7 * BEAT, pan(epiano(top) * 0.07, 0.25))
    buf = reverb(buf, wet=0.42 if style == "calm-pad" else 0.33)
    tail = buf[:, int(LOOP * SR):]                                   # fold tail into start: seamless loop
    out = buf[:, : int(LOOP * SR)].copy()
    out[:, : tail.shape[1]] += tail
    out = sosfilt(butter(2, 35, "highpass", fs=SR, output="sos"), out, axis=-1)  # remove rumble/DC
    return (out / np.max(np.abs(out)) * 0.7).T


def ensure(style, directory):
    """Path to the cached bed for `style`, synthesising it on first use (~10 s)."""
    path = pathlib.Path(directory) / f"{style}.flac"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        print(f"[html2mp4] synthesising music bed '{style}' (first use only)", flush=True)
        sf.write(path, render(style), SR, subtype="PCM_24")
    return path


def main():
    out = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else ".")
    for style in STYLES:
        path = out / f"{style}.flac"
        path.unlink(missing_ok=True)
        print("wrote", ensure(style, out))


if __name__ == "__main__":
    main()
