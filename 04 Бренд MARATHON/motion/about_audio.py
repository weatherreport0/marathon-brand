"""Звук ролика «О проекте»: синтезированная подложка (инструменты из audio.py) + голос VoiceStudio.

    python motion/about_audio.py   → motion/out/about.wav (48 кГц, стерео, −14 LUFS)

Нужны готовые фразы из about_voice.py (out/about_voice/*.wav и timeline.json).
Музыка приседает под голосом, удары совпадают со склейками сцен в about.js.
"""
import json
import subprocess
import wave
from pathlib import Path

import numpy as np
from scipy.signal import resample_poly

import audio as A

HERE = Path(__file__).resolve().parent
VOICE = HERE / "out" / "about_voice"
SR = A.SR


def load_voice(f):
    with wave.open(str(f)) as w:
        x = np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(float) / 32768
        sr = w.getframerate()
    return resample_poly(x, SR, sr) if sr != SR else x


def main():
    tl = json.loads((VOICE / "timeline.json").read_text(encoding="utf-8"))
    T = {L["id"]: L for L in tl}
    b1, b2, b3 = T["team"]["start"] - .12, T["over"]["start"] - .12, T["empty"]["start"] - .12
    b4 = T["empty"]["end"] + .1

    m = A.Mix()
    m.add("fx", A.blip(880), .05, .4); m.add("fx", A.blip(1320), .12, .3)
    # гармония: Dm — Bb — Gm — A — финал на D
    prog = [(0, b1, [50, 53, 57], 38), (b1, b2, [46, 50, 53], 34), (b2, b3, [43, 46, 50], 31), (b3, b4, [45, 49, 52], 33)]
    for a, b, notes, root in prog:
        m.add("music", A.pad(notes, b - a + .6, cutoff=1100, attack=.5, release=.6), a, .55)
        k = a
        while k < b - .05:                            # пульс 120 BPM: бас на сильные доли
            beat = round(k / .5)
            m.add("bass", A.sub(A.midi(root), .42), k, .55 if beat % 2 == 0 else .3)
            if a >= b1:
                m.add("drums", A.hat(), k + .25, .18)
            if a >= b2 and beat % 2 == 0:
                m.kick(k, .55)
            k += .5
    for c in (b1, b2, b3):
        m.add("fx", A.whoosh(.55), c - .45, .7)
        m.add("fx", A.impact(.45), c, .55)
    # «втрое»: ниже нижнего края шкалы — удар
    m.add("fx", A.riser(1.2), T["over"]["start"] + 1.6, .35)
    # финал: удар и аккорд D
    m.add("fx", A.swell(.6), b4 - .6, .5)
    m.add("fx", A.impact(1.0), b4, .9)
    m.add("music", A.pad([50, 54, 57, 62], 20 - b4 + .5, cutoff=1800, attack=.05, release=1.0), b4, .7)
    m.add("music", A.stab([62, 66, 69]), b4, .5)
    m.add("fx", A.zap_off(), 19.4, .6)
    music = m.render(fade_out=(19.3, 19.95))       # стерео, нормировано

    # голос
    n = len(music)
    voice = np.zeros(n)
    for L in tl:
        x = load_voice(VOICE / L["file"])
        i = int(L["start"] * SR)
        j = min(n, i + len(x))
        voice[i:j] += x[: j - i]
    # «присед» музыки: огибающая голоса, сглаженная, −10 дБ под речью
    env = np.abs(voice)
    k = int(.12 * SR)
    env = np.convolve(env, np.ones(k) / k, mode="same")
    env = np.clip(env / (np.percentile(env[env > 0], 90) + 1e-9), 0, 1)
    duck = 1 - (1 - 10 ** (-10 / 20)) * env
    voice = voice / (np.max(np.abs(voice)) + 1e-9)
    mix = music * duck[:, None] * .5 + voice[:, None] * .95
    mix /= np.max(np.abs(mix)) + 1e-9

    raw = HERE / "out" / "about_raw.wav"
    pcm = (mix * .89 * 32767).astype("<i2")
    with wave.open(str(raw), "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes(pcm.tobytes())
    out = HERE / "out" / "about.wav"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(raw), "-af", "loudnorm=I=-14:TP=-1.5:LRA=9",
                    "-ar", str(SR), "-ac", "2", str(out)], check=True)
    print("готово:", out)


if __name__ == "__main__":
    main()
