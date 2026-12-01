"""Синтез саундтреков к роликам (без сэмплов): 120 BPM, тайминги совпадают со сценами.

    python motion/audio.py teaser     → motion/out/teaser.wav
    python motion/audio.py showcase   → motion/out/showcase.wav
"""
import sys
import wave
from pathlib import Path

import numpy as np
from scipy.signal import butter, fftconvolve, sosfilt

SR = 48000
DUR = 20.0
OUT = Path(__file__).resolve().parent / "out"
RNG = np.random.default_rng(490)


def ts(d):
    return np.arange(int(d * SR)) / SR


def filt(x, kind, f, order=2):
    sos = butter(order, f, btype=kind, fs=SR, output="sos")
    return sosfilt(sos, x)


def noise(d):
    return RNG.uniform(-1, 1, int(d * SR))


def midi(m):
    return 440 * 2 ** ((m - 69) / 12)


def saw(f, t):
    return 2 * ((t * f) % 1) - 1


def env_ar(n, a, r):
    e = np.ones(n)
    na, nr = int(a * SR), int(r * SR)
    if na:
        e[:na] = np.linspace(0, 1, na)
    if nr:
        e[-nr:] *= np.linspace(1, 0, nr)
    return e


# ---------------- инструменты ----------------
def kick(gain=1.0):
    t = ts(.5)
    f = 42 + 125 * np.exp(-t / .035)
    body = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / .17)
    click = filt(noise(.5), "highpass", 2500) * np.exp(-t / .004) * .35
    return np.tanh(1.7 * (body + click)) * .95 * gain


def clap():
    t = ts(.35)
    n = filt(noise(.35), "bandpass", [900, 4200])
    e = np.zeros_like(t)
    for d in (0, .011, .022):
        e += np.where(t >= d, np.exp(-(t - d) / .006), 0)
    e += np.where(t >= .03, np.exp(-(t - .03) / .13) * .6, 0)
    return n * e * .9


def hat(open_=False):
    d = .3 if open_ else .08
    t = ts(d)
    return filt(noise(d), "highpass", 7500, 4) * np.exp(-t / (.11 if open_ else .022)) * .7


def sub(f, d):
    t = ts(d)
    return (np.sin(2 * np.pi * f * t) + .25 * np.sin(4 * np.pi * f * t)) * env_ar(len(t), .008, .06)


def pad(notes, d, cutoff=1400, attack=.4, release=.9):
    t = ts(d)
    x = np.zeros_like(t)
    for m in notes:
        for cents in (-9, 0, 9):
            x += saw(midi(m) * 2 ** (cents / 1200), t + RNG.random())
    x = filt(x, "lowpass", cutoff) / (len(notes) * 3)
    return x * env_ar(len(t), attack, release)


def stab(notes, d=.45):
    t = ts(d)
    x = sum(saw(midi(m), t) + saw(midi(m) * 1.005, t) for m in notes) / (len(notes) * 2)
    return filt(x, "lowpass", 2600) * np.exp(-t / .16)


def pluck(m, d=.32, cutoff=2400):
    t = ts(d)
    x = saw(midi(m), t) * .7 + np.sin(2 * np.pi * midi(m) * t) * .3
    return filt(x, "lowpass", cutoff) * np.exp(-t / .1)


def riser(d):
    t = ts(d)
    p = t / d
    tone = np.sin(2 * np.pi * np.cumsum(180 * 2 ** (3.2 * p)) / SR) * p ** 2 * .35
    hiss = filt(noise(d), "highpass", 1500) * p ** 2.4 * .6
    return tone + hiss


def swell(d):
    t = ts(d)
    return filt(noise(d), "lowpass", 5000) * (t / d) ** 3 * .7


def impact(big=1.0):
    d = 1.6 * big + .4
    t = ts(d)
    f = 30 + 34 * np.exp(-t / .12)
    boom = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / (.55 * big))
    body = filt(noise(d), "lowpass", 900) * np.exp(-t / .25) * .7
    crack = filt(noise(d), "highpass", 3000) * np.exp(-t / .03) * .5
    return np.tanh(1.5 * (boom + body + crack)) * big


def whoosh(d=.6):
    t = ts(d)
    x = filt(noise(d), "bandpass", [350, 3200])
    return x * np.sin(np.pi * t / d) ** 2 * .9


def blip(f, d=.07):
    t = ts(d)
    return filt(np.sign(np.sin(2 * np.pi * f * t)), "lowpass", 5000) * np.exp(-t / .025) * .5


def beep(f, d=.14):
    t = ts(d)
    return np.sin(2 * np.pi * f * t) * env_ar(len(t), .004, .06) * .6


def tick():
    t = ts(.03)
    return filt(noise(.03), "highpass", 3000) * np.exp(-t / .0025) * RNG.uniform(.5, 1)


def zap_off():
    t = ts(.6)
    f = 1500 * np.exp(-t / .09) + 40
    return (np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / .25) * .6
            + filt(noise(.6), "lowpass", 3000) * np.exp(-t / .08) * .3)


def drone(d):
    t = ts(d)
    x = np.sin(2 * np.pi * 36.71 * t) + .5 * np.sin(2 * np.pi * 73.42 * t + 1)
    x += filt(noise(d), "lowpass", 140) * 1.5
    return x * env_ar(len(t), d * .7, .05) * .35


# ---------------- микшер ----------------
class Mix:
    def __init__(self):
        self.n = int((DUR + 3) * SR)
        self.bus = {k: np.zeros(self.n) for k in ("drums", "bass", "music", "fx", "verb")}
        self.kicks = []

    def add(self, bus, sig, at, gain=1.0):
        i = int(at * SR)
        if i >= self.n:
            return
        j = min(self.n, i + len(sig))
        self.bus[bus][i:j] += sig[: j - i] * gain

    def kick(self, at, gain=1.0):
        self.add("drums", kick(gain), at)
        self.kicks.append(at)

    def render(self, mute=(), fade_out=None):
        t = np.arange(self.n) / SR
        duck = np.zeros(self.n)
        for k in self.kicks:
            i = int(k * SR)
            seg_ = np.exp(-np.arange(self.n - i) / SR / .13)
            duck[i:] = np.maximum(duck[i:], seg_)
        duck = 1 - .6 * duck
        ir_t = ts(2.2)
        ir = filt(noise(2.2), "lowpass", 4500) * np.exp(-ir_t / .55)
        verb = fftconvolve(self.bus["verb"] + .35 * self.bus["music"] + .25 * self.bus["fx"], ir)[: self.n]
        verb /= np.max(np.abs(verb)) + 1e-9
        center = self.bus["drums"] * .9 + self.bus["bass"] * duck * .8 + self.bus["fx"] * .8
        side = self.bus["music"] * duck * .7 + verb * .22
        delay = int(.013 * SR)
        L = center + side
        R = center + np.concatenate([np.zeros(delay), side[:-delay]])
        st = np.stack([L, R], axis=1)
        for a, b in mute:
            g = np.ones(self.n)
            i, j = int(a * SR), int(b * SR)
            g[i:j] = 0
            g[max(0, i - 480):i] = np.linspace(1, 0, min(480, i))
            st *= g[:, None]
        # сначала выставляем уровень по почти-пику, потом мягко ограничиваем редкие пики
        st = st / (np.percentile(np.abs(st), 99.97) + 1e-9) * .9
        st = np.tanh(st * 1.05) / np.tanh(1.05)
        st = st[: int(DUR * SR)]
        if fade_out:
            a, b = fade_out
            i, j = int(a * SR), int(b * SR)
            g = np.ones(len(st))
            g[i:j] = np.linspace(1, 0, j - i) ** 1.5
            g[j:] = 0
            st *= g[:, None]
        st /= np.max(np.abs(st)) + 1e-9
        return st * 10 ** (-1 / 20)


def write(name, st):
    OUT.mkdir(exist_ok=True)
    pcm = (st * 32767).astype("<i2")
    with wave.open(str(OUT / f"{name}.wav"), "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes(pcm.tobytes())
    rms = np.sqrt(np.mean(st ** 2))
    print(f"{name}.wav: пик {20 * np.log10(np.max(np.abs(st))):.1f} dBFS, RMS {20 * np.log10(rms):.1f} dBFS")


def ticks_for(m, text, t0, t1, gain=.35):
    n = len(text)
    for k in range(n):
        m.add("fx", tick(), t0 + (k / n) * (t1 - t0), gain)


# ---------------- тизер ----------------
def teaser():
    m = Mix()
    D, Bb, G, A = 38, 34, 31, 33                      # корни (MIDI) Dm, Bb, Gm, A
    chords = {2: [50, 53, 57], 4: [46, 50, 53], 6: [43, 46, 50], 8: [45, 49, 52], 10: [50, 53, 57]}
    roots = {2: D, 4: Bb, 6: G, 8: A, 10: D}
    m.add("fx", blip(880), .05, .5); m.add("fx", blip(1320), .12, .4)
    m.add("bass", drone(2.15), 0, 1)
    for text, a, b in [("> СКАН СИСТЕМЫ .......... [ДА]", .35, .85), ("> СВЯЗЬ ................. [ЕСТЬ]", .9, 1.35),
                       ("> ИСТОЧНИК СИГНАЛА ...... ΜΑΡΑΘΩΝ", 1.4, 1.9)]:
        ticks_for(m, text, a, b, .3)
    m.add("fx", impact(1.0), 2.0, .9)
    b = 2.0
    while b < 11.5 - 1e-6:
        m.kick(b); b += .5
    for i, k in enumerate([11.5, 11.625, 11.75, 11.875]):
        m.kick(k, .6 + .1 * i)
    for bar in (4, 6, 8, 10):
        m.add("drums", clap(), bar + .5, .55); m.add("drums", clap(), bar + 1.5, .55)
    h = 4.0
    while h < 12 - 1e-6:
        m.add("drums", hat(open_=(h >= 8 and abs(h * 4 % 2 - 1) < 1e-6)), h, .5 if abs(h * 2 % 1) < 1e-6 else .8)
        h += .25
    for bar, r in roots.items():
        if bar == 2:
            m.add("bass", sub(midi(r), 1.95), 2.0, .9)
        else:
            for k in range(4):
                m.add("bass", sub(midi(r), .22), bar + .25 + k * .5, .9)
        m.add("music", pad(chords[bar], 2.4, 1200 if bar < 6 else 1800), bar, .55)
    for g_at in (3.0, 3.5, 4.5, 5.0, 5.5):
        m.add("fx", blip(220 + 660 * RNG.random(), .05), g_at, .35)
    m.add("fx", swell(.5), 5.5, .6); m.add("fx", whoosh(.7), 5.95, .7)
    m.add("fx", beep(880), 7.3, .5); m.add("fx", beep(1320), 7.38, .5)
    ticks_for(m, "ΝΕΝΙΚΗΚΑΜΕΝ", 7.4, 7.9, .3)
    m.add("fx", impact(.7), 8.0, .7)
    m.add("fx", beep(1760, .1), 9.3, .45); m.add("fx", beep(2349, .1), 9.42, .45)
    m.add("fx", riser(2.0), 10.0, .8)
    for i, (at, ch) in enumerate([(12.0, [50, 53, 57, 62]), (12.5, [46, 50, 53, 58]), (13.0, [43, 46, 50, 55]), (13.5, [45, 49, 52, 57])]):
        m.kick(at, 1.0)
        m.add("drums", clap(), at, .8)
        m.add("music", stab(ch), at, .9)
        m.add("fx", impact(.55 + .15 * (i == 3)), at, .6)
        m.add("bass", sub(midi([D, Bb, G, A][i]), .45), at, 1.0)
    m.add("fx", impact(1.35), 14.0, 1.0)
    m.add("bass", sub(midi(D), 2.95), 14.0, .8)
    m.add("music", pad([50, 53, 57, 62], 3.2, 1600, attack=.9), 14.0, .8)
    for i in range(8):
        m.add("fx", tick(), 14.05 + i * .06, .5)
    m.add("fx", whoosh(.75), 15.05, .9)
    ticks_for(m, "PROJECT", 14.85, 15.35, .3)
    m.kick(16.0, .5); m.kick(16.5, .4)
    m.add("fx", impact(1.0), 17.0, .85)
    m.add("bass", sub(midi(D), 2.3), 17.0, .8)
    m.add("music", pad([50, 54, 57, 62, 66], 2.6, 2200, attack=.05, release=1.2), 17.0, .9)   # D-мажор в конце
    m.add("music", stab([50, 54, 57, 62]), 17.0, .7)
    ticks_for(m, "КМ 00.0 / 42.195 — СТАРТ", 17.3, 17.95, .28)
    m.add("fx", zap_off(), 19.3, .8)
    return m.render(mute=[(13.86, 14.0)], fade_out=(19.35, 19.9))


# ---------------- шоурил ----------------
def showcase():
    m = Mix()
    prog = [(57, [57, 60, 64]), (53, [53, 57, 60]), (48, [48, 52, 55]), (55, [55, 59, 62]),
            (57, [57, 60, 64]), (53, [53, 57, 60]), (48, [48, 52, 55]), (52, [52, 56, 59]),
            (57, [57, 60, 64]), (57, [57, 60, 64, 71])]
    pattern = [0, 1, 2, 3, 2, 1, 0, 2]
    for bar, (root, ch) in enumerate(prog):
        t0 = bar * 2.0
        if bar < 9:
            tones = [ch[0] + 12, ch[1] + 12, ch[2] + 12, ch[0] + 24]
            for k in range(16):
                at = t0 + k * .125
                cutoff = 1200 + 1500 * min(1, bar / 3)
                m.add("music", pluck(tones[pattern[k % 8]], .3, cutoff), at, .45 if k % 4 == 0 else .3)
        m.add("music", pad([n + 12 for n in ch] if bar < 9 else [n + 12 for n in ch] + [76], 2.4 if bar < 9 else 2.0,
                           1500, attack=.35 if bar else .9), t0, .5 if bar < 9 else .75)
        if 2 <= bar < 9:
            for k in range(4):
                m.add("bass", sub(midi(root - 24), .22), t0 + .25 + k * .5, .85)
        if bar == 1:
            m.kick(2.0, .8); m.kick(3.0, .8)
        if 2 <= bar < 9:
            for k in range(4):
                m.kick(t0 + k * .5, .85)
            for k in range(8):
                m.add("drums", hat(), t0 + k * .25, .35 if k % 2 == 0 else .6)
        if 3 <= bar < 9:
            m.add("drums", clap(), t0 + .5, .45); m.add("drums", clap(), t0 + 1.5, .45)
        if 5 <= bar < 9:
            for k in range(16):
                m.add("drums", hat(), t0 + k * .125 + .0625, .12)
        if 1 <= bar <= 9:
            m.add("fx", whoosh(.45), t0 - .3, .35)
            m.add("fx", blip(1046, .05), t0, .2)
    for i in range(20):
        m.add("fx", blip(660 + 90 * (i % 7), .04), 8.05 + i * .04, .18)
    m.add("fx", beep(1568, .25), 7.3, .3)
    m.add("fx", beep(1760, .1), 15.0, .35); m.add("fx", beep(2349, .1), 15.12, .35)
    m.add("fx", impact(.8), 18.0, .55)
    m.add("bass", sub(midi(33), 1.9), 18.0, .7)
    m.add("fx", zap_off(), 19.45, .7)
    return m.render(fade_out=(19.5, 19.95))


if __name__ == "__main__":
    name = sys.argv[1]
    write(name, {"teaser": teaser, "showcase": showcase}[name]())
