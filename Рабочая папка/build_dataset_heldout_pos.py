#!/usr/bin/env python3
"""
Более жёсткий тест обобщения, чем build_dataset.py: вместо честного split по
сессиям ВНУТРИ каждого физического положения (pos1..pos8), здесь ЦЕЛЫЕ
позиции pos7 и pos8 полностью исключены из train/val и используются ТОЛЬКО
как test. Модель никогда не видит эти физические конфигурации (расстояние/
взаимное расположение roутера, HackRF и ESP32) ни на одном этапе обучения.

train/val: auto + legit + router_only + pos1..pos6 (90/10 по сессиям)
test:      pos7 + pos8 целиком (20 сессий, никогда не виденные)
"""
import json
import re
import numpy as np
from pathlib import Path

RAW_DIR = Path('dataset/raw')
OUT_DIR = Path('dataset')
SEED = 42
HELD_OUT = {'pos7', 'pos8'}

rng = np.random.default_rng(SEED)

files = sorted(RAW_DIR.glob('*_packets.npz'))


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
    raise ValueError(name)


by_family = {}
for f in files:
    name = f.stem.replace('_packets', '')
    by_family.setdefault(family_of(name), []).append(f)

split_assignment = {}
for fam, flist in sorted(by_family.items()):
    flist = sorted(flist)
    if fam in HELD_OUT:
        for f in flist:
            split_assignment[f.stem.replace('_packets', '')] = 'test'
        continue
    rng.shuffle(flist)
    n = len(flist)
    n_val = max(1, round(n * 0.1))
    n_train = n - n_val
    for f, s in zip(flist, ['train'] * n_train + ['val'] * n_val):
        split_assignment[f.stem.replace('_packets', '')] = s
    print(f"  {fam:12s}: {n:3d} сессий -> train={n_train} val={n_val}")

print(f"  held-out (test only): {sorted(HELD_OUT)} -> {len(by_family.get('pos7', []))+len(by_family.get('pos8', []))} сессий")

OUT_DIR.joinpath('session_split_heldout_pos.json').write_text(
    json.dumps(split_assignment, ensure_ascii=False, indent=2))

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
    out_path = OUT_DIR / f'heldout_pos_{split}.npz'
    np.savez(out_path, packets=packets, label=labels, device=devices, session=sessions)
    n_legit = int((labels == 0).sum())
    n_attack = int((labels == 1).sum())
    print(f"{split:5s}: {len(packets):8d} пакетов (legit={n_legit}, attack={n_attack}) -> {out_path}")
