"""Подбор дикторов для ролика «Сводка»: пробы голосов через конструктор VoiceStudio.

    python motion/brief_cast.py            → out/brief_cast/<роль>_<seed>.wav + таблица (расшифровка, высота тона)
    python motion/brief_cast.py --save role=seed ...   → сохранить выбранные пробы профилями VoiceStudio

У движка OmniVoice нет готовых голосов: голос задаётся тегами (пол, возраст, высота) и сидом.
Чтобы диктор звучал одинаково во всех репликах, удачная проба сохраняется профилем-клоном
(«Марафон · <роль>»), и реплики в brief_voice.py читаются уже этим профилем.
"""
import json
import sys
import urllib.request
import uuid
import wave
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
OUT = HERE / "out" / "brief_cast"
API = "http://127.0.0.1:3900"

REF = "Говорит пост наблюдения. Движение на линии идёт по расписанию, отклонений не отмечено, продолжаю работу."
ROLES = {
    "disp":   ("Марафон · Диспетчер",        "male, middle-aged, very low pitch"),
    "upper":  ("Марафон · Верхняя часть",    "female, young adult, moderate pitch"),
    "sormovo": ("Марафон · Сормово",         "male, young adult, moderate pitch"),
    "electro": ("Марафон · Электротранспорт", "female, elderly, low pitch"),
}
SEEDS = [11, 207, 4900]


def post_json(path, payload, timeout=900):
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(API + path, data=body, headers={"Content-Type": "application/json; charset=utf-8"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def multipart(path, fields, files=(), timeout=900):
    b = uuid.uuid4().hex
    parts = [f"--{b}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n".encode("utf-8") for k, v in fields.items()]
    for name, f in files:
        parts.append(f"--{b}\r\nContent-Disposition: form-data; name=\"{name}\"; filename=\"{f.name}\"\r\n"
                     f"Content-Type: audio/wav\r\n\r\n".encode() + f.read_bytes() + b"\r\n")
    parts.append(f"--{b}--\r\n".encode())
    req = urllib.request.Request(API + path, data=b"".join(parts), headers={"Content-Type": f"multipart/form-data; boundary={b}"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8").strip()


def transcribe(f):
    return multipart("/v1/audio/transcriptions", {"model": "whisper-1", "language": "ru", "response_format": "text"}, [("file", f)])


def load(f):
    with wave.open(str(f)) as w:
        x = np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(float) / 32768
        return x, w.getframerate()


def pitch(x, sr):
    """Медианная высота тона, Гц: автокорреляция по окнам 40 мс."""
    n, out = int(.04 * sr), []
    for i in range(0, len(x) - n, n // 2):
        s = x[i:i + n]
        if np.sqrt(np.mean(s * s)) < .03:
            continue
        s = s - s.mean()
        ac = np.correlate(s, s, "full")[n - 1:]
        lo, hi = sr // 350, sr // 65
        k = lo + int(np.argmax(ac[lo:hi]))
        if ac[k] > .45 * ac[0]:
            out.append(sr / k)
    return float(np.median(out)) if out else 0.0


def audition():
    OUT.mkdir(parents=True, exist_ok=True)
    for role, (_, instruct) in ROLES.items():
        for seed in SEEDS:
            f = OUT / f"{role}_{seed}.wav"
            if not f.exists():
                f.write_bytes(post_json("/v1/audio/speech", {
                    "model": "omnivoice", "input": REF, "voice": "default", "language": "ru", "instruct": instruct,
                    "response_format": "wav", "speed": 1.0, "seed": seed, "num_step": 64}))
            x, sr = load(f)
            print(f"{role:8s} seed {seed:5d}  {len(x) / sr:5.2f} c  тон {pitch(x, sr):5.0f} Гц  пик {np.max(np.abs(x)):.2f}  | {transcribe(f)}", flush=True)


def save(picks):
    have = {p["name"]: p["id"] for p in json.loads(urllib.request.urlopen(API + "/profiles").read())}
    for role, seed in picks.items():
        name, instruct = ROLES[role]
        if name in have:
            print(f"{name}: уже есть ({have[name]})"); continue
        r = multipart("/profiles", {"name": name, "ref_text": REF, "language": "Russian", "kind": "clone"},
                      [("ref_audio", OUT / f"{role}_{seed}.wav")])
        print(name, "→", r[:200])


if __name__ == "__main__":
    if "--save" in sys.argv:
        save({a.split("=")[0]: int(a.split("=")[1]) for a in sys.argv[sys.argv.index("--save") + 1:]})
    else:
        audition()
