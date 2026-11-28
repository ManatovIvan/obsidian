#!/usr/bin/env python3
"""
Доработка v4 (автоэнкодер): в run_experiments.py чекпойнт сохранялся по
минимуму train_loss (как в оригинальном PoC), но реальная разделимость
классов (recon-error separation legit vs attack) максимальна на 1-2 эпохе и
дальше монотонно падает по мере переобучения автоэнкодера на точную
реконструкцию legit. Здесь чекпойнт выбирается по максимуму separation на
val, что соответствует фактической задаче (anomaly detection), а не proxy-
метрике (reconstruction loss).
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

tr = np.load('dataset/combined_train.npz', allow_pickle=True)
va = np.load('dataset/combined_val.npz', allow_pickle=True)
te = np.load('dataset/combined_test.npz', allow_pickle=True)
Xtr_raw, ytr = tr['packets'], tr['label'].astype(np.float32)
Xva_raw, yva = va['packets'], va['label'].astype(np.float32)
Xte_raw, yte = te['packets'], te['label'].astype(np.float32)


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


N_AE_TRAIN = 300_000
rng = np.random.default_rng(21)
idx_legit_tr = np.where(ytr == 0)[0]
idx_legit_tr = rng.choice(idx_legit_tr, min(N_AE_TRAIN, len(idx_legit_tr)), replace=False)
X_ae_train = to_2ch(Xtr_raw[idx_legit_tr])

N_AE_EVAL = 40_000
Xva_ae, yva_ae = balance(Xva_raw, yva, N_AE_EVAL, seed=22)
Xte_ae, yte_ae = balance(Xte_raw, yte, N_AE_EVAL, seed=23)
X_val_router = torch.tensor(to_2ch(Xva_ae[yva_ae == 0]))
X_val_attack = torch.tensor(to_2ch(Xva_ae[yva_ae == 1]))
X_test_router = torch.tensor(to_2ch(Xte_ae[yte_ae == 0]))
X_test_attack = torch.tensor(to_2ch(Xte_ae[yte_ae == 1]))

print(f"Train (legit only): {len(X_ae_train)}")
train_loader = DataLoader(TensorDataset(torch.tensor(X_ae_train)), batch_size=1024, shuffle=True)


class RFAutoencoder(nn.Module):
    def __init__(self):
        super().__init__()
        self.encoder = nn.Sequential(
            nn.Conv1d(2, 32, kernel_size=7, padding=3), nn.BatchNorm1d(32), nn.ReLU(), nn.MaxPool1d(2),
            nn.Conv1d(32, 64, kernel_size=5, padding=2), nn.BatchNorm1d(64), nn.ReLU(), nn.MaxPool1d(2),
            nn.Conv1d(64, 32, kernel_size=3, padding=1), nn.BatchNorm1d(32), nn.ReLU(), nn.MaxPool1d(2),
        )
        self.decoder = nn.Sequential(
            nn.ConvTranspose1d(32, 64, kernel_size=4, stride=2, padding=1), nn.BatchNorm1d(64), nn.ReLU(),
            nn.ConvTranspose1d(64, 32, kernel_size=4, stride=2, padding=1), nn.BatchNorm1d(32), nn.ReLU(),
            nn.ConvTranspose1d(32, 2, kernel_size=4, stride=2, padding=1), nn.Tanh()
        )

    def forward(self, x):
        return self.decoder(self.encoder(x))

    def reconstruction_error(self, x):
        with torch.no_grad():
            x_hat = self.forward(x)
            return ((x - x_hat) ** 2).mean(dim=[1, 2])


ae = RFAutoencoder().to(device)
optimizer = torch.optim.Adam(ae.parameters(), lr=1e-3, weight_decay=1e-5)
scheduler = torch.optim.lr_scheduler.ReduceLROnPlateau(optimizer, patience=3, factor=0.5)
best_sep = -1e9
EPOCHS = 30
history = []
for epoch in range(EPOCHS):
    t0 = time.time()
    ae.train()
    total_loss = 0
    for (xb,) in train_loader:
        xb = xb.to(device)
        optimizer.zero_grad()
        x_hat = ae(xb)
        loss = nn.functional.mse_loss(x_hat, xb)
        loss.backward()
        optimizer.step()
        total_loss += loss.item()
    avg_loss = total_loss / len(train_loader)
    scheduler.step(avg_loss)

    ae.eval()
    with torch.no_grad():
        err_r = ae.reconstruction_error(X_val_router.to(device)).cpu().numpy()
        err_e = ae.reconstruction_error(X_val_attack.to(device)).cpu().numpy()
    sep = (err_e.mean() - err_r.mean()) / (err_r.std() + err_e.std() + 1e-8)
    print(f"  Epoch {epoch+1:2d}/{EPOCHS} | train_loss={avg_loss:.5f} | sep={sep:.3f} | {time.time()-t0:.1f}s")
    history.append(dict(epoch=epoch+1, train_loss=avg_loss, sep=float(sep)))
    if sep > best_sep:
        best_sep = sep
        torch.save(ae.state_dict(), 'best_autoencoder_bestsep.pt')

print(f"\nЛучший val sep: {best_sep:.3f} (отбор чекпойнта ПО SEPARATION, не по loss)")
ae.load_state_dict(torch.load('best_autoencoder_bestsep.pt'))
ae.eval()
with torch.no_grad():
    err_val_r = ae.reconstruction_error(X_val_router.to(device)).cpu().numpy()
    err_val_e = ae.reconstruction_error(X_val_attack.to(device)).cpu().numpy()
all_errors = np.concatenate([err_val_r, err_val_e])
all_labels_v = np.concatenate([np.zeros(len(err_val_r)), np.ones(len(err_val_e))])
thresholds = np.percentile(all_errors, np.arange(10, 91, 1))
best_f1, best_thresh = 0, 0
for t in thresholds:
    preds = (all_errors > t).astype(int)
    tp = ((preds == 1) & (all_labels_v == 1)).sum()
    fp = ((preds == 1) & (all_labels_v == 0)).sum()
    fn = ((preds == 0) & (all_labels_v == 1)).sum()
    f1 = tp / (tp + 0.5 * (fp + fn) + 1e-8)
    if f1 > best_f1:
        best_f1, best_thresh = f1, t

with torch.no_grad():
    err_test_r = ae.reconstruction_error(X_test_router.to(device)).cpu().numpy()
    err_test_e = ae.reconstruction_error(X_test_attack.to(device)).cpu().numpy()
all_test_errors = np.concatenate([err_test_r, err_test_e])
all_test_labels = np.concatenate([np.zeros(len(err_test_r)), np.ones(len(err_test_e))])
all_test_preds = (all_test_errors > best_thresh).astype(int)
auc = roc_auc_score(all_test_labels, all_test_errors)
cm = confusion_matrix(all_test_labels, all_test_preds)
print(f"\nTEST ROC AUC (checkpoint selected by best val separation) = {auc:.4f}")
print(cm)
json.dump(dict(auc=float(auc), cm=cm.tolist(), best_sep=float(best_sep), best_thresh=float(best_thresh),
               history=history), open('results_v4_bestsep.json', 'w'), indent=2)
print("Сохранено: results_v4_bestsep.json")
