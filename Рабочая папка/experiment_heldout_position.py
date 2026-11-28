#!/usr/bin/env python3
"""
Самый жёсткий тест обобщения: CNN (архитектура как v2) обучается БЕЗ единой
сессии из pos7/pos8, тестируется ИСКЛЮЧИТЕЛЬНО на pos7+pos8 (физические
положения, которых модель не видела вообще, ни разу, ни в одном окне).
Если AUC здесь тоже высокий -- это гораздо более сильное доказательство
реального, position-independent RF-отпечатка, чем обычный honest session split
(где каждая позиция всё равно представлена в train хоть одной сессией).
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

print("Загрузка held-out-position датасета...")
tr = np.load('dataset/heldout_pos_train.npz', allow_pickle=True)
va = np.load('dataset/heldout_pos_val.npz', allow_pickle=True)
te = np.load('dataset/heldout_pos_test.npz', allow_pickle=True)

Xtr_raw, ytr = tr['packets'], tr['label'].astype(np.float32)
Xva_raw, yva = va['packets'], va['label'].astype(np.float32)
Xte_raw, yte = te['packets'], te['label'].astype(np.float32)
print(f"train: {len(Xtr_raw)}  val: {len(Xva_raw)}  test (pos7+pos8, НИКОГДА не виденные): {len(Xte_raw)}")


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
    return np.stack([X.real / 127.0, X.imag / 127.0], axis=1).astype(np.float32)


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


N_PER_CLASS_TRAIN = 250_000
N_PER_CLASS_VAL = 40_000
# test: берём ВСЕ доступные legit (их мало, 3584) и столько же attack -- честно
N_PER_CLASS_TEST = None

Xtr_b, ytr_b = balance(Xtr_raw, ytr, N_PER_CLASS_TRAIN, seed=1)
Xva_b, yva_b = balance(Xva_raw, yva, N_PER_CLASS_VAL, seed=2)
n_test = int((yte == 0).sum())
Xte_b, yte_b = balance(Xte_raw, yte, n_test, seed=3)
print(f"Train: {len(Xtr_b)}, Val: {len(Xva_b)}, Test: {len(Xte_b)} (сбалансировано по {n_test}/класс)")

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
        torch.save(model.state_dict(), 'best_model_heldout_pos.pt')

print(f"\nЛучший val_acc: {best_val_acc:.4f}")
model.load_state_dict(torch.load('best_model_heldout_pos.pt'))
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
print("РЕЗУЛЬТАТ: тест ИСКЛЮЧИТЕЛЬНО на pos7+pos8 (положения, никогда не")
print("виденные моделью ни на одном этапе обучения/валидации)")
print("=" * 70)
print(classification_report(labels, preds, target_names=['legit', 'attack']))
print("Confusion matrix:")
print(cm)
print(f"\nTEST AUC (held-out positions) = {auc:.4f}")

json.dump(dict(auc=float(auc), cm=cm.tolist(), best_val_acc=float(best_val_acc),
               n_test_per_class=int(n_test)),
          open('results_heldout_pos.json', 'w'), indent=2)
print("\nСохранено: results_heldout_pos.json")
