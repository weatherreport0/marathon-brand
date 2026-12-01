"""Куда скрипты бренда складывают готовые картинки и видео.

Папка бренда лежит в папке проекта рядом с «05 Картинки» и «06 Видео».
Если папки переименуют, поправить нужно только этот файл.
"""
from pathlib import Path

BRAND = Path(__file__).resolve().parent.parent
PROJECT = BRAND.parent

IMAGES = PROJECT / "05 Картинки"
AVATAR_DIR = IMAGES / "Аватарка беседы"
KEY_DIR = IMAGES / "Ключевой постер"
POSTERS_DIR = IMAGES / "Постеры"
SHEETS_DIR = IMAGES / "Шаблоны листов"
EARLY_DIR = IMAGES / "Ранние варианты"
VK_DIR = IMAGES / "Сообщество ВК"

VIDEOS = PROJECT / "06 Видео"
