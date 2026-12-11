"""Звук ролика «Сводка»: синтезированная подложка (инструменты из audio.py) + четыре голоса VoiceStudio.

    python motion/brief_audio.py [--solo]   → motion/out/brief.wav или brief_solo.wav (48 кГц, стерео, −14 LUFS)

Нужны готовые реплики из brief_voice.py (out/brief_voice/*.wav и timeline.json).
Диспетчер звучит чисто, посты — «по рации»: полоса 300–3400 Гц, лёгкий шум эфира, щелчки
в начале и конце реплики. Музыка приседает под голосом, удары совпадают со склейками сцен в brief.js.
"""
import json
import subprocess
import sys
import wave
from pathlib import Path

import numpy as np
from scipy.signal import butter, resample_poly, sosfilt

import audio as A

A.DUR = 40.0                      # длина ролика: Mix берёт её из модуля audio
HERE = Path(__file__).resolve().parent
SOLO = "--solo" in sys.argv       # вариант «один голос»: один диктор читает всё, без эффекта рации
SUFFIX = "_solo" if SOLO else ""
VOICE = HERE / "out" / f"brief_voice{SUFFIX}"
SR = A.SR
DUR = A.DUR


def load_voice(f):
    with wave.open(str(f)) as w:
        x = np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(float) / 32768
        sr = w.getframerate()
    x = resample_poly(x, SR, sr) if sr != SR else x
    return x / (np.sqrt(np.mean(x[np.abs(x) > .02] ** 2)) + 1e-9) * .16      # голоса выравниваем по громкости


def radio(x):
    """Голос поста: телефонная полоса, лёгкий перегруз и шум эфира под речью."""
    sos = butter(4, [300, 3400], btype="bandpass", fs=SR, output="sos")
    y = np.tanh(sosfilt(sos, x) * 3.2) / 3.2 * 1.5
    hiss = sosfilt(butter(2, [900, 4200], btype="bandpass", fs=SR, output="sos"), A.RNG.standard_normal(len(y))) * .006
    edge = np.minimum(1, np.minimum(np.arange(len(y)), np.arange(len(y))[::-1]) / (.02 * SR))
    return y + hiss * edge


def main():
    tl = json.loads((VOICE / "timeline.json").read_text(encoding="utf-8"))
    T = {L["id"]: L for L in tl}
    b1, b2, b3, b4 = (T[k]["start"] - .2 for k in ("upper", "sormovo", "electro", "total"))
    b5 = T["total"]["end"] + .5
    hits = [T["upper"]["parts"][2]["end"] - .15, T["sormovo"]["parts"][1]["end"] - .1]     # счётчик добегает до перегруза

    m = A.Mix()
    m.add("fx", A.blip(880), .05, .4); m.add("fx", A.blip(1320), .12, .3)
    # гармония: Dm — Bb — Gm — F — A — финал на D
    prog = [(0, b1, [50, 53, 57], 38), (b1, b2, [46, 50, 53], 34), (b2, b3, [43, 46, 50], 31),
            (b3, b4, [41, 45, 48], 29), (b4, b5, [45, 49, 52], 33)]
    for a, b, notes, root in prog:
        m.add("music", A.pad(notes, b - a + .6, cutoff=1100, attack=.5, release=.6), a, .55)
        k = a
        while k < b - .05:                            # пульс 120 BPM: бас на сильные доли
            beat = round(k / .5)
            m.add("bass", A.sub(A.midi(root), .42), k, .55 if beat % 2 == 0 else .3)
            if a >= b1:
                m.add("drums", A.hat(), k + .25, .16)
            if (b1 <= a < b3 or a >= b4) and beat % 2 == 0:      # бочка — в докладах о перегрузе и в итоге
                m.kick(k, .5)
            k += .5
    for c in (b1, b2, b3, b4):
        m.add("fx", A.whoosh(.55), c - .45, .7)
        m.add("fx", A.impact(.45), c, .55)
    for h in hits:
        m.add("fx", A.riser(1.2), h - 1.2, .32)
        m.add("fx", A.impact(.6), h, .5)
    # щелчки рации: пост вышел на связь / отключился
    for L in tl:
        if L["who"] != "disp" and not SOLO:
            m.add("fx", A.tick(), L["start"] - .12, .5); m.add("fx", A.blip(1760, .05), L["start"] - .08, .22)
            m.add("fx", A.tick(), L["end"] + .05, .45)
    # финал: удар и аккорд D
    m.add("fx", A.swell(.6), b5 - .6, .5)
    m.add("fx", A.impact(1.0), b5, .9)
    m.add("music", A.pad([50, 54, 57, 62], DUR - b5 + .5, cutoff=1800, attack=.05, release=1.0), b5, .7)
    m.add("music", A.stab([62, 66, 69]), b5, .5)
    m.add("fx", A.zap_off(), DUR - .6, .6)
    music = m.render(fade_out=(DUR - .7, DUR - .05))       # стерео, нормировано

    n = len(music)
    voice = np.zeros(n)
    for L in tl:
        x = load_voice(VOICE / L["file"])
        if L["who"] != "disp" and not SOLO:
            x = radio(x)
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

    raw = HERE / "out" / f"brief{SUFFIX}_raw.wav"
    pcm = (mix * .89 * 32767).astype("<i2")
    with wave.open(str(raw), "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes(pcm.tobytes())
    out = HERE / "out" / f"brief{SUFFIX}.wav"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(raw), "-af", "loudnorm=I=-14:TP=-1.5:LRA=9",
                    "-ar", str(SR), "-ac", "2", str(out)], check=True)
    print("готово:", out, f"{n / SR:.1f} c")


if __name__ == "__main__":
    main()
