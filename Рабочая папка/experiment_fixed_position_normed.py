#!/usr/bin/env python3
"""
Реалистичный сценарий: роутер+HackRF закреплены НЕПОДВИЖНО (одна "боевая"
установка). Honest session split ВНУТРИ этой одной геометрии
(auto_* + legit_* + router_only_01, см. build_dataset_fixed_position.py).
Если AUC высокий -- это именно то, что нужно для реального развёртывания:
калибруем модель один раз на месте, дальше она надёжно отличает настоящий
трафик роутера от поддельного, независимо от дня/времени записи.
"""
import json
import time
import numpy as np
import torch
import torch.nn as nn
from torch.utils.data import DataLoader, TensorDataset
from sklearn.metrics import classification_report, confusion_matrix, roc_auc_score

torch.manual_seed(42)
np.random.seed(42)
device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
print(f"Устройство: {device}")

tr = np.load('dataset/fixedpos_train.npz', allow_pickle=True)
va = np.load('dataset/fixedpos_val.npz', allow_pickle=True)
te = np.load('dataset/fixedpos_test.npz', allow_pickle=True)
Xtr_raw, ytr, sess_tr = tr['packets'], tr['label'].astype(np.float32), tr['session']
Xva_raw, yva, sess_va = va['packets'], va['label'].astype(np.float32), va['session']
Xte_raw, yte, sess_te = te['packets'], te['label'].astype(np.float32), te['session']
print(f"train: {len(Xtr_raw)} ({len(set(sess_tr))} сессий)  "
      f"val: {len(Xva_raw)} ({len(set(sess_va))} сессий)  "
      f"test: {len(Xte_raw)} ({len(set(sess_te))} сессий)")


def balance(X, y, n_per_class, seed=42):
    rng = np.random.default_rng(seed)
    idx0 = np.where(y == 0)[0]
    idx1 = np.where(y == 1)[0]
    n = min(n_per_class, len(idx0), len(idx1))
    sel0 = rng.choice(idx0, n, replace=False)
    sel1 = rng.choice(idx1, n, replace=False)
    sel = np.concatenate([sel0, sel1])
    rng.shuffle(sel)
    return X[sel], y[sel]


def to_2ch(X):
    """Энергетическая нормализация (как v2-v5 в исходном PoC) вместо деления
    на 127 -- каждый пакет приводится к единичной энергии, чтобы решающая
    граница не зависела от абсолютной амплитуды (gain/сессия/день)."""
    energy = np.sqrt(np.mean(np.abs(X) ** 2, axis=1, keepdims=True)) + 1e-8
    Xn = X / energy
    return np.stack([Xn.real, Xn.imag], axis=1).astype(np.float32)


def to_loader(X, y, batch_size=1024, shuffle=True):
    ds = TensorDataset(torch.tensor(X), torch.tensor(y, dtype=torch.float32))
    return DataLoader(ds, batch_size=batch_size, shuffle=shuffle)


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


N_PER_CLASS_TRAIN = 200_000
N_PER_CLASS_EVAL = 40_000

Xtr_b, ytr_b = balance(Xtr_raw, ytr, N_PER_CLASS_TRAIN, seed=1)
Xva_b, yva_b = balance(Xva_raw, yva, N_PER_CLASS_EVAL, seed=2)
Xte_b, yte_b = balance(Xte_raw, yte, N_PER_CLASS_EVAL, seed=3)
print(f"Train: {len(Xtr_b)}, Val: {len(Xva_b)}, Test: {len(Xte_b)}")

train_loader = to_loader(to_2ch(Xtr_b), ytr_b)
val_loader = to_loader(to_2ch(Xva_b), yva_b, shuffle=False)
test_loader = to_loader(to_2ch(Xte_b), yte_b, shuffle=False)

model = RFFingerCNN().to(device)
optimizer = torch.optim.Adam(model.parameters(), lr=1e-3)
criterion = nn.BCELoss()
scheduler = torch.optim.lr_scheduler.ReduceLROnPlateau(optimizer, patience=3, factor=0.5)

best_val_acc = 0
EPOCHS = 20
for epoch in range(EPOCHS):
    t0 = time.time()
    model.train()
    train_loss, train_correct, n_train = 0, 0, 0
    for xb, yb in train_loader:
        xb, yb = xb.to(device), yb.to(device)
        optimizer.zero_grad()
        pred = model(xb)
        loss = criterion(pred, yb)
        loss.backward()
        optimizer.step()
        train_loss += loss.item()
        train_correct += ((pred > 0.5) == yb).sum().item()
        n_train += len(yb)

    model.eval()
    val_loss, val_correct, n_val = 0, 0, 0
    with torch.no_grad():
        for xb, yb in val_loader:
            xb, yb = xb.to(device), yb.to(device)
            pred = model(xb)
            val_loss += criterion(pred, yb).item()
            val_correct += ((pred > 0.5) == yb).sum().item()
            n_val += len(yb)

    train_acc = train_correct / n_train
    val_acc = val_correct / n_val
    scheduler.step(val_loss)
    print(f"  Epoch {epoch+1:2d}/{EPOCHS} | train_loss={train_loss/len(train_loader):.4f} acc={train_acc:.4f} | "
          f"val_loss={val_loss/len(val_loader):.4f} acc={val_acc:.4f} | {time.time()-t0:.1f}s")
    if val_acc > best_val_acc:
        best_val_acc = val_acc
        torch.save(model.state_dict(), 'best_model_fixedpos_normed.pt')

print(f"\nЛучший val_acc: {best_val_acc:.4f}")
model.load_state_dict(torch.load('best_model_fixedpos_normed.pt'))
model.eval()
probs, labels = [], []
with torch.no_grad():
    for xb, yb in test_loader:
        xb = xb.to(device)
        p = model(xb).cpu().numpy()
        probs.extend(p.tolist())
        labels.extend(yb.numpy().tolist())
probs, labels = np.array(probs), np.array(labels)
preds = (probs > 0.5).astype(int)
auc = roc_auc_score(labels, probs)
cm = confusion_matrix(labels, preds)

print("\n" + "=" * 70)
print("РЕЗУЛЬТАТ: фиксированная установка (router+HackRF неподвижны),")
print("honest session split, test -- сессии не виденные при обучении")
print("=" * 70)
print(classification_report(labels, preds, target_names=['legit', 'attack']))
print("Confusion matrix:")
print(cm)
print(f"\nTEST AUC (fixed position, honest session split) = {auc:.4f}")

json.dump(dict(auc=float(auc), cm=cm.tolist(), best_val_acc=float(best_val_acc)),
          open('results_fixedpos_normed.json', 'w'), indent=2)
print("\nСохранено: results_fixedpos_normed.json")
