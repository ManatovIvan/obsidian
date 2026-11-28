"""R-A: признаки PARADIS и расстояние до сигнатуры роутера (PARADIS-kNN), PREREG_v4_approved.md §4.

Вход — окна dataset.npz (последние 64 символа SYNC+SFD, 1280 отсчётов) после C1/C2 и снятия CFO,
сырые биты DBPSK этих символов и оценка CFO кадра.

Обоснования строк кода (источники, цитаты, решения) — в хранилище статьи Obsidian, а не в коде.
"""
import numpy as np

import dsss_rx as rx

N_SYM = 64                                        # символов в окне (dataset_build.WIN_SYMBOLS)
NAMES = ("frequency_error", "sync_correlation", "iq_offset", "magnitude_error", "phase_error")


def ideal_signs(bits):
    """Идеальные символы окна (±1) по сырым битам DBPSK: бит 1 — смена фазы на π, бит 0 — без смены.
    Бит j несёт разность фаз символов j−1 и j, поэтому бит первого символа окна (связь с символом
    вне окна) не используется. ВЫБОР: первый символ окна принят за +1 — общая фаза снимается в phasors_ref."""
    b = np.array([[int(c) for c in s] for s in bits], np.int8)       # (N, 64)
    flips = np.cumsum(b[:, 1:], axis=1) % 2                           # число смен фазы от первого символа
    return np.concatenate([np.ones((len(b), 1)), 1 - 2 * flips], axis=1)


def phasors(iq):
    """Символы окна — выход согласованного фильтра dsss_rx в момент символа: c_j = Σ_k x[20j+k]·tmpl[k]."""
    return iq.reshape(len(iq), N_SYM, rx.SPS) @ rx.TEMPLATE


def features(iq, bits, cfo_hz):
    """Пять признаков на кадр (порядок — NAMES). iq — окна после снятия CFO."""
    sgn = ideal_signs(bits)
    s = phasors(iq)
    ref = np.mean(s * sgn, axis=1, keepdims=True)  # ВЫБОР: общая комплексная амплитуда — МНК для модели s = ref·sgn
    m = s / ref                                   # измеренные символы в масштабе идеальных (идеал — ±1)
    offset = np.mean(m - sgn, axis=1)             # ВЫБОР: смещение начала координат — среднее отклонение от идеала
    mag_err = np.mean(np.abs(np.abs(m) - 1), axis=1)            # ВЫБОР: среднее модуля ошибки по символам
    ph_err = np.mean(np.abs(np.angle(m * sgn)), axis=1)         # угол между измеренным и идеальным (sgn вещественный)
    wave = (sgn[:, :, None] * rx.TEMPLATE[None, None, :]).reshape(len(iq), -1)   # идеальный SYNC в отсчётах
    corr = np.abs(np.sum(iq * wave, axis=1)) / (np.linalg.norm(iq, axis=1) * np.linalg.norm(wave, axis=1))
    return np.stack([cfo_hz, corr, np.abs(offset), mag_err, ph_err], axis=1)


def fit_signature(f):
    """Сигнатура роутера по обучающим кадрам: нормировка признаков, отбрасывание половины кадров как
    выбросов, покомпонентное среднее остальных."""
    mu, sd = f.mean(axis=0), f.std(axis=0)        # ВЫБОР: нормировка по среднему и с. к. о. обучающих кадров
    z = (f - mu) / sd
    d = np.abs(z - np.median(z, axis=0)).sum(axis=1)   # ВЫБОР: выбросы — дальше всех (L1) от покомпонентной медианы
    keep = np.argsort(d, kind="mergesort")[:len(d) // 2]
    return mu, sd, z[keep].mean(axis=0)


def score(f, signature):
    """Оценка аномальности — сумма модулей покомпонентных разностей с сигнатурой (L1)."""
    mu, sd, sig = signature
    return np.abs((f - mu) / sd - sig).sum(axis=1)
