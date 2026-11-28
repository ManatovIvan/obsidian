"""Эксперименты по утверждённой предрегистрации v4 (PREREG_v4_approved.md, §2–§6).

Обучение — только кадры роутера из R1, R2, R3; тест T1 = E1, T2 = E3 (роутер — класс 0, ESP32 — класс 1).
Вход: out/dataset.npz (dataset_build.py, тот же, что в v3). Выход: out/results_v4.jsonl (строка на
реализацию × тест × вариант × зерно), out/experiments_v4_log.txt. Повторный запуск пропускает посчитанное.

Запуск: python experiments_v4.py [--check]   (--check — только проверка признаков на обучающих кадрах роутера)

Обоснования строк кода (источники, цитаты, решения) — в хранилище статьи Obsidian, а не в коде.
"""
import hashlib
import json
import sys
import time
from pathlib import Path

import numpy as np

import experiments as v3
import models
import paradis
import rc_cdae
import svdd

OUT = Path(__file__).resolve().parent / "out"
TRAIN_S = ("R1", "R2", "R3")
TESTS = {"T1": "E1", "T2": "E3"}
SEEDS = [v3.SEED + k for k in range(10)]          # ВЫБОР: 10 зёрен подряд от зерна v3
LOG = OUT / "experiments_v4_log.txt"
RES = OUT / "results_v4.jsonl"


def log(msg):
    with open(LOG, "a") as f:
        f.write(msg + "\n")
    print(msg, flush=True)


def parts(d):
    """Обучение и валидация (последние 20 % времени каждой из R1–R3), тесты T1 и T2."""
    idx = np.nonzero(np.isin(d["session"], TRAIN_S) & (d["label"] == 0))[0]
    tr, va, _ = v3.time_split(d, idx, 0.8, 0.2)
    tests = {t: np.nonzero(d["session"] == s)[0] for t, s in TESTS.items()}
    return tr, va, tests


def ra_features(d, idx, lab, snr, rng):
    """Признаки PARADIS считаются после снятия CFO (захват несущей) в обоих вариантах C4."""
    iq = v3.prepare(d, idx, lab, snr, True, rng)
    return paradis.features(iq, d["bits"][idx], d["cfo"][idx])


def check(d):
    """Проверка инструмента на обучающих кадрах роутера (тестовые кадры не используются)."""
    tr, va, _ = parts(d)
    idx = np.concatenate([tr, va])
    f = ra_features(d, idx, d["label"], False, np.random.default_rng(v3.SEED))
    log(f"--- проверка R-A на {len(idx)} обучающих кадрах роутера: NaN {int(np.isnan(f).sum())}")
    for k, name in enumerate(paradis.NAMES):
        log(f"    {name}: медиана {np.median(f[:, k]):.6g}, P1 {np.percentile(f[:, k], 1):.6g}, "
            f"P99 {np.percentile(f[:, k], 99):.6g}")


def write_row(row):
    with open(RES, "a") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def evaluate(key, sc, d, te, lab, done, extra, t0, h):
    if key in done:
        return
    a, boots = v3.bootstrap(sc, lab[te], d["order"][te], v3.SEED)
    row = dict(key=key, auc=a, score_std=float(np.std(sc)), n_unique=int(len(np.unique(sc))),
               constant=bool(np.std(sc) == 0), n_test=int(len(te)), n_pos=int(lab[te].sum()), boot=boots,
               seconds=round(time.time() - t0, 1), dataset_sha256=h, **extra)
    write_row(row)
    log(f"    {key}: AUC = {a:.4f}, с. к. о. оценки {row['score_std']:.4g}; интервалы: " +
        "; ".join(f"C={b['C']},B={b['B']}: [{b['lo']:.4f}; {b['hi']:.4f}]" for b in boots))


def main():
    h = hashlib.sha256((OUT / "dataset.npz").read_bytes()).hexdigest()
    d = v3.load()
    lab = d["label"]
    log(f"=== запуск v4 {time.strftime('%Y-%m-%d %H:%M:%S')}, dataset.npz SHA-256 {h}, устройство {v3.DEVICE}")
    if "--check" in sys.argv:
        check(d)
        return
    done = {json.loads(l)["key"] for l in RES.read_text().splitlines() if l.strip()} if RES.exists() else set()
    tr, va, tests = parts(d)
    tr_all = np.concatenate([tr, va])             # R-A и R-B валидация не нужна — обучение на всех кадрах R1–R3
    log(f"обучение: {len(tr_all)} кадров роутера (R-C: {len(tr)} + валидация {len(va)}); "
        + ", ".join(f"{t}: {len(i)} кадров, ESP32 {int(lab[i].sum())}" for t, i in tests.items()))
    for snr in (False, True):
        for cfo_rm in (False, True):
            var = f"s{int(snr)}c{int(cfo_rm)}"
            extra = lambda impl, seed=None, t=None: dict(impl=impl, test=t, variant=var, snr_match=snr,
                                                       cfo_removed=cfo_rm, seed=seed)
            # --- R-A: признаки PARADIS ---
            t0 = time.time()
            keys = [f"{t}|R-A|{var}" for t in tests]
            if not all(k in done for k in keys):
                cols = slice(1, None) if cfo_rm else slice(None)   # Г-а: частотная ошибка исключается
                sig = paradis.fit_signature(ra_features(d, tr_all, lab, False, np.random.default_rng(v3.SEED))[:, cols])
                rng = np.random.default_rng(v3.SEED)  # шум C2 — тот же, что у R-B и R-C (тот же порядок T1, T2)
                for t, te in tests.items():
                    f = ra_features(d, te, lab, snr, rng)[:, cols]
                    evaluate(f"{t}|R-A|{var}", paradis.score(f, sig), d, te, lab, done, extra("R-A", None, t), t0, h)
            # --- R-B и R-C: 10 зёрен ---
            for seed in SEEDS:
                for impl in ("R-B", "R-C"):
                    keys = [f"{t}|{impl}|{var}|seed={seed}" for t in tests]
                    if all(k in done for k in keys):
                        continue
                    t0 = time.time()
                    log(f"--- {impl} {var} зерно {seed}")
                    rng = np.random.default_rng(v3.SEED)  # шум C2 — один для всех зёрен и реализаций
                    xtest = {t: v3.prepare(d, te, lab, snr, cfo_rm, rng) for t, te in tests.items()}
                    if impl == "R-B":
                        x = v3.prepare(d, tr_all, lab, False, cfo_rm, rng)
                        enc, c = svdd.train(models.to_tensor_m1(x), v3.DEVICE, seed, log)
                        scores = {t: svdd.score(enc, c, models.to_tensor_m1(xt), v3.DEVICE) for t, xt in xtest.items()}
                    else:
                        xtr = v3.prepare(d, tr, lab, False, cfo_rm, rng)
                        xva = v3.prepare(d, va, lab, False, cfo_rm, rng)
                        mm = models.minmax_fit(np.stack([xtr.real, xtr.imag], axis=2))
                        m = rc_cdae.train(models.to_tensor_m2(xtr, mm), models.to_tensor_m2(xva, mm),
                                          v3.DEVICE, seed, log)
                        scores = {t: rc_cdae.score(m, models.to_tensor_m2(xt, mm), v3.DEVICE) for t, xt in xtest.items()}
                    for t, te in tests.items():
                        evaluate(f"{t}|{impl}|{var}|seed={seed}", scores[t], d, te, lab, done,
                                 extra(impl, seed, t), t0, h)


if __name__ == "__main__":
    sys.exit(main())
