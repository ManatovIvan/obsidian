#!/usr/bin/env python3
"""
Инференс обученной fixed-position модели на СВЕЖЕЙ, только что записанной
живой сессии (никогда не участвовавшей в train/val/test ни одного прогона).
Настоящая end-to-end проверка "работает ли это в деле", а не просто held-out
метрика на заранее нарезанном датасете.
"""
import sys
import numpy as np
import torch
import torch.nn as nn
from sklearn.metrics import classification_report, confusion_matrix, roc_auc_score

session_npz = sys.argv[1] if len(sys.argv) > 1 else None
ckpt = sys.argv[2] if len(sys.argv) > 2 else 'best_model_fixedpos.pt'
if session_npz is None:
    print("usage: infer_live.py <session_packets.npz> [checkpoint.pt]")
    sys.exit(1)

device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')


class RFFingerCNN(nn.Module):
    def __init__(self):
        super().__init__()
        self.conv = nn.Sequential(
            nn.Conv1d(2, 32, kernel_size=7, padding=3),
            nn.BatchNorm1d(32), nn.ReLU(), nn.MaxPool1d(2),
            nn.Conv1d(32, 64, kernel_size=5, padding=2),
            nn.BatchNorm1d(64), nn.ReLU(), nn.MaxPool1d(2),
            nn.Conv1d(64, 128, kernel_size=3, padding=1),
            nn.BatchNorm1d(128), nn.ReLU(), nn.AdaptiveAvgPool1d(1)
        )
        self.fc = nn.Sequential(
            nn.Linear(128, 64), nn.ReLU(), nn.Dropout(0.3),
            nn.Linear(64, 1), nn.Sigmoid()
        )

    def forward(self, x):
        return self.fc(self.conv(x).squeeze(-1)).squeeze(-1)


model = RFFingerCNN().to(device)
model.load_state_dict(torch.load(ckpt, map_location=device))
model.eval()

d = np.load(session_npz, allow_pickle=True)
packets, labels, devices = d['packets'], d['label'].astype(np.float32), d['device']
print(f"Сессия: {session_npz}  (чекпойнт: {ckpt})")
print(f"Пакетов: {len(packets)}  legit={int((labels==0).sum())}  attack={int((labels==1).sum())}")

if 'normed' in ckpt:
    energy = np.sqrt(np.mean(np.abs(packets) ** 2, axis=1, keepdims=True)) + 1e-8
    pn = packets / energy
    X = np.stack([pn.real, pn.imag], axis=1).astype(np.float32)
    print("(энергетическая нормализация пакетов -- чекпойнт *_normed)")
else:
    X = np.stack([packets.real / 127.0, packets.imag / 127.0], axis=1).astype(np.float32)
with torch.no_grad():
    probs = model(torch.tensor(X).to(device)).cpu().numpy()
preds = (probs > 0.5).astype(int)

print("\nClassification report:")
print(classification_report(labels, preds, target_names=['legit', 'attack']))
print("Confusion matrix:")
print(confusion_matrix(labels, preds))
if len(np.unique(labels)) > 1:
    print(f"\nAUC = {roc_auc_score(labels, probs):.4f}")

print("\nПо устройству:")
for dev in np.unique(devices):
    mask = devices == dev
    acc = (preds[mask] == labels[mask]).mean()
    print(f"  {dev:12s}: n={mask.sum():5d}  acc={acc:.4f}  mean_prob_attack={probs[mask].mean():.4f}")
