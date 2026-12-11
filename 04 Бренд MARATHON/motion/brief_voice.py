"""Озвучка ролика «Сводка» (40 c): четыре диктора VoiceStudio и раскладка реплик по времени.

    python motion/brief_voice.py          → out/brief_voice/<id>_<N>.wav (по предложениям), <id>.wav + brief_timeline.js
    python motion/brief_voice.py --check  → то же + обратная расшифровка каждой реплики
    python motion/brief_voice.py --solo=electro  → вариант «один голос»: out/brief_voice_solo, brief_solo_timeline.js

VoiceStudio должен быть запущен (127.0.0.1:3900), дикторы заведены профилями (brief_cast.py).
Готовые реплики не перегенерируются: чтобы переозвучить, удалите wav.
Цифры в репликах — из расчёта модели (08 Модель/site/data/results.js), см. prep_brief.py.
"""
import json
import re
import sys
import wave
from pathlib import Path

import numpy as np

from brief_cast import post_json, transcribe

HERE = Path(__file__).resolve().parent
# --solo=<роль>: весь текст читает один диктор (например --solo=electro); файлы получают суффикс _solo
SOLO = next((a.split("=")[1] for a in sys.argv if a.startswith("--solo=")), None)
SUFFIX = "_solo" if SOLO else ""
OUT = HERE / "out" / f"brief_voice{SUFFIX}"
DUR = 40.0

VOICES = {"disp": "Марафон · Диспетчер", "upper": "Марафон · Верхняя часть",
          "sormovo": "Марафон · Сормово", "electro": "Марафон · Электротранспорт"}

# Числа написаны словами: так синтезатор читает их без ошибок.
LINES = [
    {"id": "open",    "who": "disp",    "text": "Марафон, утренняя сводка. Нижний Новгород, восемь ноль-ноль. Докладывают районы."},
    {"id": "upper",   "who": "upper",   "text": "Нагорная часть. Автобус восемнадцать, участок до Большой Покровской. Загрузка двести двадцать три процента. Нужен интервал четыре с половиной минуты вместо десяти."},
    {"id": "sormovo", "who": "sormovo", "text": "Со́рмово. Автобус пятьдесят пять, перегруз в два раза. Машины идут раз в шестнадцать минут, нужно раз в восемь."},
    {"id": "electro", "who": "electro", "text": "Электротранспорт. Трамваи и троллейбусы недозагружены: занято меньше семи мест из ста."},
    {"id": "total",   "who": "disp",    "text": "Итог по городу. Тридцать девять маршрутов перегружены, тридцать два идут пустыми. Средняя загрузка меньше пятнадцати процентов."},
]
START = 1.1         # начало первой реплики, с
GAP = 0.32          # пауза между докладчиками, с
PAUSE = 0.13        # пауза между предложениями одной реплики, с
SEED = 4900


def tts(text, who, f, speed):
    if not f.exists():
        f.write_bytes(post_json("/v1/audio/speech", {
            "model": "omnivoice", "input": text, "voice": VOICES[SOLO or who], "language": "ru",
            "response_format": "wav", "speed": speed, "seed": SEED, "num_step": 64,
        }))
    with wave.open(str(f)) as w:
        x = np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(float) / 32768
        sr = w.getframerate()
    loud = np.flatnonzero(np.abs(x) > .02)                  # тишину по краям срезаем: паузы задаём сами
    return x[max(0, loud[0] - sr // 50): loud[-1] + sr // 12], sr


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    speed = float(next((a.split("=")[1] for a in sys.argv if a.startswith("--speed=")), "1.16"))
    t = START
    timeline = []
    for line in LINES:
        # Каждое предложение озвучивается отдельно: так точно известно, когда оно звучит,
        # и цифры на экране появляются вместе с голосом.
        sentences = re.findall(r"[^.:]+[.:]", line["text"])
        chunks, parts, pos, sr = [], [], 0.0, None
        for k, sent in enumerate(sentences):
            f = OUT / f"{line['id']}_{k}.wav"
            x, sr = tts(sent.strip(), line["who"], f, speed)
            d = len(x) / sr
            parts.append({"text": sent.strip(), "start": round(t + pos, 3), "end": round(t + pos + d, 3)})
            chunks += [x, np.zeros(int(PAUSE * sr))]
            pos += d + PAUSE
            if "--check" in sys.argv:
                print(f"   {parts[-1]['start']:6.2f}  слышно:", transcribe(f), flush=True)
        x = np.concatenate(chunks[:-1])
        d = len(x) / sr
        with wave.open(str(OUT / f"{line['id']}.wav"), "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr); w.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())
        timeline.append({"id": line["id"], "who": line["who"], "text": line["text"], "start": round(t, 3), "end": round(t + d, 3),
                         "file": f"{line['id']}.wav", "parts": parts})
        print(f"{line['id']:8s} {t:6.2f} - {t + d:6.2f}  ({d:.2f} c)", flush=True)
        t += d + GAP
    end = timeline[-1]["end"]
    print(f"речь заканчивается на {end:.2f} c из {DUR:.0f}")
    if end > DUR - 3.0:
        print("ВНИМАНИЕ: под логотип остаётся меньше 3 c, ускорьте речь (--speed=) или сократите текст")
    (HERE / f"brief{SUFFIX}_timeline.js").write_text("window.TIMELINE = " + json.dumps(timeline, ensure_ascii=False) + ";\n", encoding="utf-8")
    (OUT / "timeline.json").write_text(json.dumps(timeline, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
