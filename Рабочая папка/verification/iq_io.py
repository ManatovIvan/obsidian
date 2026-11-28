"""Чтение записей HackRF (весенние сессии 4 мая 2026).

Обоснования строк кода (источники, цитаты, решения) — в хранилище статьи Obsidian, а не в коде.
"""
import hashlib  # ВЫБОР: SHA-256 — тот же алгоритм, что в выводе sha256sum
from pathlib import Path

import numpy as np

SAMPLE_RATE = 20_000_000
N_SAMPLES = 2_400_000_000
BYTES_PER_SAMPLE = 2

DATASET = Path(__file__).resolve().parent.parent / "dataset"

SESSION_ORDER = ["R1", "E1", "R2", "E2", "R3", "E3"]

SHA256 = {
    "E1": "902d78940b554820b5348e2b902923e9449709cfcecf80ade01f9b0a9f2eb585",
    "E2": "21390b857ea21b943d25c067b4d04038e565624d449a4f1da04462544c893ec6",
    "E3": "af9ec037b7dfe955378540cd15ae9e94b20ae8cd8da68a978daf864711dd5514",
    "R1": "55392275ee5394e53cfa62fac43f17b3dc73166110f45188cdb52cfb5606fa55",
    "R2": "666803985dfc268d10818c1b6339ad7853dee8353bfd20f2a9eaf7ed123159ef",
    "R3": "3444ef5359ecd51e3b35df5d88f8b0d7d9833f981c94b25a390556428afcb143",
}


def session_path(sid):
    return DATASET / f"session_{sid}.bin"


def open_session(sid):
    """Отображение файла в память без чтения целиком (ВЫБОР: файл 4,8 ГБ, ОЗУ 15 ГБ)."""
    p = session_path(sid)
    size = p.stat().st_size
    if size != N_SAMPLES * BYTES_PER_SAMPLE:  # = n × 2 байта
        raise ValueError(f"{p}: размер {size}, ожидалось {N_SAMPLES * BYTES_PER_SAMPLE}")
    return np.memmap(p, dtype=np.int8, mode="r")


def to_complex(raw_int8):
    """Байты I,Q,I,Q,... -> комплексные отсчёты в единицах АЦП (без масштабирования)."""
    raw = np.asarray(raw_int8, dtype=np.float32)  # ВЫБОР: float32 точно представляет целые −128..127
    return raw[0::2] + 1j * raw[1::2]


def read_samples(mm, start, stop):
    """Отсчёты [start, stop) сессии как complex64; индексы — в отсчётах, а не в байтах."""
    start = max(int(start), 0)                    # ВЫБОР: окно у начала файла обрезается, а не падает
    stop = min(int(stop), N_SAMPLES)              # ВЫБОР: то же у конца файла
    return to_complex(mm[2 * start:2 * stop]).astype(np.complex64)


def iter_blocks(sid, block_samples, hasher=None):
    """Последовательно отдаёт непересекающиеся блоки сырых байт; попутно считает SHA-256,
    чтобы проверить целостность за тот же единственный проход по файлу (ВЫБОР: экономия чтения 4,8 ГБ)."""
    p = session_path(sid)
    with open(p, "rb") as f:
        while True:
            buf = f.read(block_samples * BYTES_PER_SAMPLE)
            if not buf:
                break
            if hasher is not None:
                hasher.update(buf)                # ВЫБОР: хэш по всем байтам файла по порядку, как sha256sum
            yield np.frombuffer(buf, dtype=np.int8)


def check_sha(sid, hexdigest):
    if hexdigest != SHA256[sid]:
        raise RuntimeError(f"session_{sid}.bin: SHA-256 {hexdigest} не совпадает с GJI5ZH7N")