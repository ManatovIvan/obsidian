#!/usr/bin/env python3
"""
Build a single honest session-based train/val/test split from ALL extracted
sessions (dataset/raw/*_packets.npz — the 2026-09-25 test archive is
deliberately excluded, see rf_fingerprinting memory).

Split is done PER FAMILY (auto / legit / pos1..pos8 / router_only) so every
split gets representation from every physical position / collection day —
this is exactly the "channel-diverse" dataset the original PoC (3 sessions
per class) was missing. Split is by whole session (file), never by packet,
so no channel/temporal leakage between train and test.
"""
import json
import re
import numpy as np
from pathlib import Path

RAW_DIR = Path('dataset/raw')
OUT_DIR = Path('dataset')
SEED = 42
RATIOS = (0.70, 0.15, 0.15)  # train, val, test

rng = np.random.default_rng(SEED)

files = sorted(RAW_DIR.glob('*_packets.npz'))
print(f"Найдено {len(files)} файлов в {RAW_DIR}")


def family_of(name: str) -> str:
    m = re.match(r'(pos\d+)_session_\d+', name)
    if m:
        return m.group(1)
    if name.startswith('auto_'):
        return 'auto'
    if name.startswith('legit_'):
        return 'legit'
    if name.startswith('router_only'):
        return 'router_only'
    raise ValueError(f"unknown family for {name}")


by_family = {}
for f in files:
    name = f.stem.replace('_packets', '')
    fam = family_of(name)
    by_family.setdefault(fam, []).append(f)

split_assignment = {}  # session_name -> 'train'/'val'/'test'
for fam, flist in sorted(by_family.items()):
    flist = sorted(flist)
    rng.shuffle(flist)
    n = len(flist)
    n_train = max(1, round(n * RATIOS[0]))
    n_val = max(1, round(n * RATIOS[1])) if n >= 3 else 0
    n_test = n - n_train - n_val
    if n_test < 0:
        n_test = 0
        n_train = n - n_val
    if n == 1:
        n_train, n_val, n_test = 1, 0, 0
    splits = (['train'] * n_train) + (['val'] * n_val) + (['test'] * n_test)
    for f, s in zip(flist, splits):
        split_assignment[f.stem.replace('_packets', '')] = s
    print(f"  {fam:12s}: {n:3d} сессий -> train={n_train} val={n_val} test={n_test}")

OUT_DIR.joinpath('session_split.json').write_text(
    json.dumps(split_assignment, ensure_ascii=False, indent=2))
print(f"\nСохранено: {OUT_DIR/'session_split.json'}")

# --- Собираем пакеты по сплитам ---
buckets = {'train': [], 'val': [], 'test': []}
for f in files:
    name = f.stem.replace('_packets', '')
    split = split_assignment[name]
    d = np.load(f, allow_pickle=True)
    buckets[split].append((d['packets'], d['label'], d['device'], d['session']))

for split, items in buckets.items():
    packets = np.concatenate([x[0] for x in items])
    labels = np.concatenate([x[1] for x in items])
    devices = np.concatenate([x[2] for x in items])
    sessions = np.concatenate([x[3] for x in items])
    out_path = OUT_DIR / f'combined_{split}.npz'
    np.savez(out_path, packets=packets, label=labels, device=devices, session=sessions)
    n_legit = int((labels == 0).sum())
    n_attack = int((labels == 1).sum())
    print(f"{split:5s}: {len(packets):8d} пакетов (legit={n_legit}, attack={n_attack}) -> {out_path}")

print("\nГотово.")
