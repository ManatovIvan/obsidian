#!/usr/bin/env python3
"""
Реалистичный сценарий развёртывания: HackRF-сенсор и роутер закреплены
НЕПОДВИЖНО раз и навсегда на одном месте (как в реальной защите конкретной
точки доступа) -- задача не "обобщиться на любую геометрию" (это и не нужно,
и, как показал experiment_heldout_position.py, сейчас не работает), а "для
ЭТОЙ ОДНОЙ зафиксированной установки отличать настоящий трафик роутера от
поддельного, устойчиво по времени (разные дни/сессии)".

pos1..pos8 -- это НАМЕРЕННО разные физические позиции (стресс-тест геометрии),
их здесь нет. Берём только auto_* + legit_* + router_only_01 -- это все
сессии, записанные на ОДНОЙ и той же "боевой" расстановке оборудования day
after day. Honest split -- по сессиям, как обычно.
"""
import json
import numpy as np
from pathlib import Path

RAW_DIR = Path('dataset/raw')
OUT_DIR = Path('dataset')
SEED = 42
RATIOS = (0.70, 0.15, 0.15)
FAMILIES = {'auto', 'legit', 'router_only'}

rng = np.random.default_rng(SEED)


def family_of(name: str) -> str:
    if name.startswith('auto_'):
        return 'auto'
    if name.startswith('legit_'):
        return 'legit'
    if name.startswith('router_only'):
        return 'router_only'
    return None


files = sorted(RAW_DIR.glob('*_packets.npz'))
by_family = {}
for f in files:
    name = f.stem.replace('_packets', '')
    fam = family_of(name)
    if fam in FAMILIES:
        by_family.setdefault(fam, []).append(f)

split_assignment = {}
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

OUT_DIR.joinpath('session_split_fixed_position.json').write_text(
    json.dumps(split_assignment, ensure_ascii=False, indent=2))

buckets = {'train': [], 'val': [], 'test': []}
for f in files:
    name = f.stem.replace('_packets', '')
    if name not in split_assignment:
        continue
    split = split_assignment[name]
    d = np.load(f, allow_pickle=True)
    buckets[split].append((d['packets'], d['label'], d['device'], d['session']))

for split, items in buckets.items():
    packets = np.concatenate([x[0] for x in items])
    labels = np.concatenate([x[1] for x in items])
    devices = np.concatenate([x[2] for x in items])
    sessions = np.concatenate([x[3] for x in items])
    out_path = OUT_DIR / f'fixedpos_{split}.npz'
    np.savez(out_path, packets=packets, label=labels, device=devices, session=sessions)
    n_legit = int((labels == 0).sum())
    n_attack = int((labels == 1).sum())
    print(f"{split:5s}: {len(packets):8d} пакетов (legit={n_legit}, attack={n_attack}) -> {out_path}")
