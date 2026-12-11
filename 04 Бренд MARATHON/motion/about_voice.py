"""Озвучка ролика «О проекте» через локальный VoiceStudio и раскладка фраз по времени.

    python motion/about_voice.py          → out/about_voice/lNN.wav + about_timeline.js
    python motion/about_voice.py --check  → то же + обратная расшифровка каждой фразы (проверка чтения)

VoiceStudio должен быть запущен (бэкенд на 127.0.0.1:3900). Уже готовые фразы не перегенерируются:
чтобы переозвучить фразу, удалите её wav.
"""
import json
import sys
import urllib.request
import uuid
import wave
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "out" / "about_voice"
API = "http://127.0.0.1:3900"
DUR = 20.0

# Числа написаны словами: так синтезатор читает их без ошибок.
# at — момент начала фразы в ролике, с. Сцены в about.js берут время из about_timeline.js.
LINES = [
    {"id": "city",  "at": 0.4,   "text": "Нижний Новгород. Двести сорок шесть маршрутов, семьсот двадцать одна остановка."},
    {"id": "team",  "at": None,  "text": "Команда «Марафон» строит модель всего общественного транспорта города."},
    {"id": "over",  "at": None,  "text": "По первому расчёту, утром автобус сорок везёт почти втрое больше людей, чем вмещает."},
    {"id": "empty", "at": None,  "text": "А в среднем салоны заполнены меньше чем на четверть."},
]
# Девиз «Один город. Одна команда. Один маршрут.» идёт текстом на финальной карточке, без голоса.
GAP = 0.25          # пауза между фразами, с
SEED = 4900


def post_json(path, payload, timeout=900):
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(API + path, data=body, headers={"Content-Type": "application/json; charset=utf-8"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def tts(line, speed):
    f = OUT / f"{line['id']}.wav"
    if not f.exists():
        audio = post_json("/v1/audio/speech", {
            "model": "omnivoice", "input": line["text"], "voice": "default", "language": "ru",
            "response_format": "wav", "speed": speed, "seed": SEED, "num_step": 32,
        })
        f.write_bytes(audio)
    with wave.open(str(f)) as w:
        return f, w.getnframes() / w.getframerate()


def transcribe(f):
    boundary = uuid.uuid4().hex
    parts = [f"--{boundary}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n".encode()
             for k, v in (("model", "whisper-1"), ("language", "ru"), ("response_format", "text"))]
    parts.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{f.name}\"\r\n"
                 f"Content-Type: audio/wav\r\n\r\n".encode() + f.read_bytes() + f"\r\n--{boundary}--\r\n".encode())
    req = urllib.request.Request(API + "/v1/audio/transcriptions", data=b"".join(parts),
                                 headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
    with urllib.request.urlopen(req, timeout=900) as r:
        return r.read().decode("utf-8").strip()


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    speed = float(next((a.split("=")[1] for a in sys.argv if a.startswith("--speed=")), "1.08"))
    t = LINES[0]["at"]
    timeline = []
    for line in LINES:
        f, d = tts(line, speed)
        start = line["at"] if line["at"] is not None else t
        timeline.append({"id": line["id"], "text": line["text"], "start": round(start, 3), "end": round(start + d, 3), "file": f.name})
        t = start + d + GAP
        print(f"{line['id']:6s} {start:6.2f} - {start + d:6.2f}  ({d:.2f} c)")
        if "--check" in sys.argv:
            print("        слышно:", transcribe(f))
    end = timeline[-1]["end"]
    print(f"речь заканчивается на {end:.2f} c из {DUR:.0f}")
    if end > DUR - 2.0:
        print("ВНИМАНИЕ: под логотип остаётся меньше 2 c, ускорьте речь (--speed=) или сократите текст")
    (HERE / "about_timeline.js").write_text("window.TIMELINE = " + json.dumps(timeline, ensure_ascii=False) + ";\n", encoding="utf-8")
    (OUT / "timeline.json").write_text(json.dumps(timeline, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
