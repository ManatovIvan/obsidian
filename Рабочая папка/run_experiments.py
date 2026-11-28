#!/usr/bin/env python3
"""
Повтор методов v1-v5 из rf_fingerprint_poc.md (PoC от 4 мая) на новом,
многократно большем и channel-diverse датасете (155 сессий вместо 3 на
класс: 8 позиций x 10 сессий + 40 auto + 34 legit + 1 router_only;
honest session-based split через build_dataset.py -> dataset/session_split.json
+ combined_{train,val,test}.npz).

Архитектуры и гиперпараметры НАМЕРЕННО идентичны оригинальным train*.py —
меняется только объём/разнообразие данных, чтобы результат был сравним.

label: 0 = legit (router, тихое окно), 1 = attack (deauth, esp32/cyd)
"""
import json
import os
import time
import numpy as np

QUICK = os.environ.get('QUICK', '0') == '1'
import torch
import torch.nn as nn
from torch.utils.data import DataLoader, TensorDataset, Dataset
from sklearn.model_selection import train_test_split
from sklearn.metrics import classification_report, confusion_matrix, roc_auc_score, roc_curve, auc

torch.manual_seed(42)
np.random.seed(42)
# cuDNN's algorithm heuristic occasionally probes an absurd workspace size on
# this GPU and fails over noisily to a smaller one -- harmless (training
# proceeds and converges normally); disabling cuDNN entirely to silence it
# made training ~10x slower on full-size batches, so leave defaults as-is.

device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
print(f"Устройство: {device}\n")

RESULTS = {}


def log_result(key, **kwargs):
    RESULTS[key] = kwargs
    with open('results_big.json', 'w') as f:
        json.dump(RESULTS, f, ensure_ascii=False, indent=2, default=float)


# ─────────────────────────── данные ───────────────────────────
print("Загрузка honest session-split датасета...")
tr = np.load('dataset/combined_train.npz', allow_pickle=True)
va = np.load('dataset/combined_val.npz', allow_pickle=True)
te = np.load('dataset/combined_test.npz', allow_pickle=True)

Xtr_raw, ytr, sess_tr = tr['packets'], tr['label'].astype(np.float32), tr['session']
Xva_raw, yva, sess_va = va['packets'], va['label'].astype(np.float32), va['session']
Xte_raw, yte, sess_te = te['packets'], te['label'].astype(np.float32), te['session']

print(f"train: {len(Xtr_raw)}  val: {len(Xva_raw)}  test: {len(Xte_raw)}")
print(f"train sessions: {len(set(sess_tr))}  val sessions: {len(set(sess_va))}  "
      f"test sessions: {len(set(sess_te))}\n")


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
    def __init__(self, in_ch=2):
        super().__init__()
        self.conv = nn.Sequential(
            nn.Conv1d(in_ch, 32, kernel_size=7, padding=3),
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


def train_cnn(model, train_loader, val_loader, epochs, ckpt_path, weight_decay=0.0):
    optimizer = torch.optim.Adam(model.parameters(), lr=1e-3, weight_decay=weight_decay)
    criterion = nn.BCELoss()
    scheduler = torch.optim.lr_scheduler.ReduceLROnPlateau(optimizer, patience=3, factor=0.5)
    best_val_acc = 0
    history = []
    for epoch in range(epochs):
        t0 = time.time()
        model.train()
        train_loss, train_correct, n_train = 0, 0, 0
        for xb, yb in train_loader:
            xb, yb = xb.to(device, non_blocking=True), yb.to(device, non_blocking=True)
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
        dt = time.time() - t0
        print(f"  Epoch {epoch+1:2d}/{epochs} | train_loss={train_loss/len(train_loader):.4f} "
              f"acc={train_acc:.4f} | val_loss={val_loss/len(val_loader):.4f} acc={val_acc:.4f} | {dt:.1f}s")
        history.append(dict(epoch=epoch+1, train_loss=train_loss/len(train_loader), train_acc=train_acc,
                             val_loss=val_loss/len(val_loader), val_acc=val_acc))
        if val_acc > best_val_acc:
            best_val_acc = val_acc
            torch.save(model.state_dict(), ckpt_path)
    return best_val_acc, history


def evaluate(model, loader):
    model.eval()
    probs, labels = [], []
    with torch.no_grad():
        for xb, yb in loader:
            xb = xb.to(device)
            p = model(xb).cpu().numpy()
            probs.extend(p.tolist())
            labels.extend(yb.numpy().tolist())
    probs, labels = np.array(probs), np.array(labels)
    preds = (probs > 0.5).astype(int)
    cm = confusion_matrix(labels, preds)
    report = classification_report(labels, preds, target_names=['legit', 'attack'], output_dict=True)
    rocauc = roc_auc_score(labels, probs)
    return dict(cm=cm.tolist(), report=report, auc=float(rocauc)), probs, labels


# ═══════════════════════ v1: CNN, RANDOM split (больше пакетов) ═══════════════════════
print("=" * 70)
print("v1: CNN, random split (baseline, ожидаемо завышенный результат)")
print("=" * 70)
X_all = np.concatenate([Xtr_raw, Xva_raw, Xte_raw])
y_all = np.concatenate([ytr, yva, yte])
N_PER_CLASS_V1 = 2_000 if QUICK else 300_000
Xb, yb = balance(X_all, y_all, N_PER_CLASS_V1)
Xn = to_2ch(Xb)
X_train, X_tmp, y_train, y_tmp = train_test_split(Xn, yb, test_size=0.3, random_state=42, stratify=yb)
X_val, X_test, y_val, y_test = train_test_split(X_tmp, y_tmp, test_size=0.5, random_state=42, stratify=y_tmp)
print(f"Train: {len(X_train)}, Val: {len(X_val)}, Test: {len(X_test)}")

model = RFFingerCNN().to(device)
best_val_acc, hist = train_cnn(model, to_loader(X_train, y_train), to_loader(X_val, y_val, shuffle=False),
                                epochs=(2 if QUICK else 20), ckpt_path='best_model_big_v1.pt')
model.load_state_dict(torch.load('best_model_big_v1.pt'))
res, probs, labels = evaluate(model, to_loader(X_test, y_test, shuffle=False))
print(f"\nTEST AUC = {res['auc']:.4f}, best_val_acc={best_val_acc:.4f}")
print(confusion_matrix(labels, (probs > 0.5).astype(int)))
log_result('v1_cnn_random', n_per_class=N_PER_CLASS_V1, best_val_acc=best_val_acc, **res, history=hist)


# ═══════════════════════ v2: CNN, SESSION split (honest, много сессий) ═══════════════════════
print("\n" + "=" * 70)
print("v2: CNN, session split (honest, 155 сессий вместо 3)")
print("=" * 70)
N_PER_CLASS_V2 = 2_000 if QUICK else 250_000
Xtr_b, ytr_b = balance(Xtr_raw, ytr, N_PER_CLASS_V2, seed=1)
Xva_b, yva_b = balance(Xva_raw, yva, N_PER_CLASS_V2 // 4, seed=2)
Xte_b, yte_b = balance(Xte_raw, yte, N_PER_CLASS_V2 // 4, seed=3)
print(f"Train: {len(Xtr_b)}, Val: {len(Xva_b)}, Test: {len(Xte_b)}")
print(f"Train баланс: {ytr_b.mean():.3f} (0.5 = идеал)")

train_loader = to_loader(to_2ch(Xtr_b), ytr_b)
val_loader = to_loader(to_2ch(Xva_b), yva_b, shuffle=False)
test_loader = to_loader(to_2ch(Xte_b), yte_b, shuffle=False)

model = RFFingerCNN().to(device)
best_val_acc, hist = train_cnn(model, train_loader, val_loader, epochs=(2 if QUICK else 20), ckpt_path='best_model_big_v2.pt')
model.load_state_dict(torch.load('best_model_big_v2.pt'))
res, probs, labels = evaluate(model, test_loader)
print(f"\nЛучший val_acc: {best_val_acc:.4f}")
print(f"TEST AUC = {res['auc']:.4f}")
print(confusion_matrix(labels, (probs > 0.5).astype(int)))
log_result('v2_cnn_session', n_per_class_train=N_PER_CLASS_V2, best_val_acc=best_val_acc, **res, history=hist)


# ═══════════════════════ v3: CNN + FFT features + phase augmentation ═══════════════════════
print("\n" + "=" * 70)
print("v3: CNN + FFT/amp/phase признаки + аугментация фазовым сдвигом (session split)")
print("=" * 70)


def compute_features_batch(X_complex):
    fft = np.fft.fft(X_complex, axis=1)
    fft_shift = np.fft.fftshift(fft, axes=1)
    fft_mag = np.log1p(np.abs(fft_shift)).astype(np.float32)
    inst_amp = np.abs(X_complex).astype(np.float32)
    inst_phase = (np.angle(X_complex) / np.pi).astype(np.float32)
    return np.stack([fft_mag, inst_amp, inst_phase], axis=1)


class AugmentedDataset(Dataset):
    def __init__(self, X_iq, y, augment=False):
        self.X = X_iq
        self.y = torch.tensor(y, dtype=torch.float32)
        self.do_augment = augment

    def __len__(self):
        return len(self.X)

    def __getitem__(self, idx):
        x = self.X[idx:idx + 1].copy()
        if self.do_augment:
            phase = np.random.uniform(0, 2 * np.pi)
            x = x * np.exp(1j * phase)
        features = compute_features_batch(x)[0]
        return torch.tensor(features), self.y[idx]


N_PER_CLASS_V3 = 1_000 if QUICK else 150_000  # per-sample FFT в __getitem__ дороже, поменьше для скорости
Xtr_b3, ytr_b3 = balance(Xtr_raw, ytr, N_PER_CLASS_V3, seed=11)
Xva_b3, yva_b3 = balance(Xva_raw, yva, N_PER_CLASS_V3 // 4, seed=12)
Xte_b3, yte_b3 = balance(Xte_raw, yte, N_PER_CLASS_V3 // 4, seed=13)
print(f"Train: {len(Xtr_b3)}, Val: {len(Xva_b3)}, Test: {len(Xte_b3)}")

train_loader = DataLoader(AugmentedDataset(Xtr_b3, ytr_b3, augment=True), batch_size=1024, shuffle=True, num_workers=4)
val_loader = DataLoader(AugmentedDataset(Xva_b3, yva_b3, augment=False), batch_size=1024, shuffle=False, num_workers=4)
test_loader = DataLoader(AugmentedDataset(Xte_b3, yte_b3, augment=False), batch_size=1024, shuffle=False, num_workers=4)


class RFFingerCNN_V3(nn.Module):
    def __init__(self):
        super().__init__()
        self.conv = nn.Sequential(
            nn.Conv1d(3, 32, kernel_size=7, padding=3),
            nn.BatchNorm1d(32), nn.ReLU(), nn.MaxPool1d(2),
            nn.Conv1d(32, 64, kernel_size=5, padding=2),
            nn.BatchNorm1d(64), nn.ReLU(), nn.MaxPool1d(2),
            nn.Conv1d(64, 128, kernel_size=3, padding=1),
            nn.BatchNorm1d(128), nn.ReLU(),
            nn.Conv1d(128, 128, kernel_size=3, padding=1),
            nn.BatchNorm1d(128), nn.ReLU(),
            nn.AdaptiveAvgPool1d(1)
        )
        self.fc = nn.Sequential(
            nn.Linear(128, 64), nn.ReLU(), nn.Dropout(0.4),
            nn.Linear(64, 1), nn.Sigmoid()
        )

    def forward(self, x):
        return self.fc(self.conv(x).squeeze(-1)).squeeze(-1)


model = RFFingerCNN_V3().to(device)
best_val_acc, hist = train_cnn(model, train_loader, val_loader, epochs=(2 if QUICK else 25),
                                ckpt_path='best_model_big_v3.pt', weight_decay=1e-4)
model.load_state_dict(torch.load('best_model_big_v3.pt'))
res, probs, labels = evaluate(model, test_loader)
print(f"\nЛучший val_acc: {best_val_acc:.4f}")
print(f"TEST AUC = {res['auc']:.4f}")
print(confusion_matrix(labels, (probs > 0.5).astype(int)))
log_result('v3_cnn_fft_aug', n_per_class_train=N_PER_CLASS_V3, best_val_acc=best_val_acc, **res, history=hist)


# ═══════════════════════ v4: One-class autoencoder (train only on legit) ═══════════════════════
print("\n" + "=" * 70)
print("v4: One-class autoencoder, train only on legit (session split)")
print("=" * 70)

N_AE_TRAIN = 2_000 if QUICK else 300_000
rng = np.random.default_rng(21)
idx_legit_tr = np.where(ytr == 0)[0]
idx_legit_tr = rng.choice(idx_legit_tr, min(N_AE_TRAIN, len(idx_legit_tr)), replace=False)
X_ae_train = to_2ch(Xtr_raw[idx_legit_tr])

N_AE_EVAL = 1_000 if QUICK else 40_000
Xva_ae, yva_ae = balance(Xva_raw, yva, N_AE_EVAL, seed=22)
Xte_ae, yte_ae = balance(Xte_raw, yte, N_AE_EVAL, seed=23)
X_val_router = torch.tensor(to_2ch(Xva_ae[yva_ae == 0]))
X_val_attack = torch.tensor(to_2ch(Xva_ae[yva_ae == 1]))
X_test_router = torch.tensor(to_2ch(Xte_ae[yte_ae == 0]))
X_test_attack = torch.tensor(to_2ch(Xte_ae[yte_ae == 1]))

print(f"Train (legit only): {len(X_ae_train)}")
print(f"Val — legit: {len(X_val_router)}, attack: {len(X_val_attack)}")
print(f"Test — legit: {len(X_test_router)}, attack: {len(X_test_attack)}")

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
best_val_loss = float('inf')
EPOCHS = 2 if QUICK else 30
ae_history = []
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
    print(f"  Epoch {epoch+1:2d}/{EPOCHS} | train_loss={avg_loss:.5f} | "
          f"err_legit={err_r.mean():.4f}+-{err_r.std():.4f} | err_attack={err_e.mean():.4f}+-{err_e.std():.4f} | "
          f"sep={sep:.3f} | {time.time()-t0:.1f}s")
    ae_history.append(dict(epoch=epoch+1, train_loss=avg_loss, sep=float(sep)))
    if avg_loss < best_val_loss:
        best_val_loss = avg_loss
        torch.save(ae.state_dict(), 'best_autoencoder_big.pt')

ae.load_state_dict(torch.load('best_autoencoder_big.pt'))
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
print(f"\nОптимальный порог: {best_thresh:.5f} (val F1={best_f1:.3f})")

with torch.no_grad():
    err_test_r = ae.reconstruction_error(X_test_router.to(device)).cpu().numpy()
    err_test_e = ae.reconstruction_error(X_test_attack.to(device)).cpu().numpy()
all_test_errors = np.concatenate([err_test_r, err_test_e])
all_test_labels = np.concatenate([np.zeros(len(err_test_r)), np.ones(len(err_test_e))])
all_test_preds = (all_test_errors > best_thresh).astype(int)
auc_v4 = roc_auc_score(all_test_labels, all_test_errors)
cm_v4 = confusion_matrix(all_test_labels, all_test_preds)
print(f"\nTEST ROC AUC: {auc_v4:.4f}")
print(cm_v4)
log_result('v4_autoencoder', best_thresh=float(best_thresh), auc=float(auc_v4), cm=cm_v4.tolist(),
           err_legit_mean=float(err_test_r.mean()), err_attack_mean=float(err_test_e.mean()), history=ae_history)


# ═══════════════════════ v5: CFO-based детектор ═══════════════════════
print("\n" + "=" * 70)
print("v5: CFO-based детектор (session split, та же логика что в PoC)")
print("=" * 70)

SAMPLE_RATE = 20e6
LAG = 16


def estimate_cfo(packets, lag=LAG):
    corr = np.sum(packets[:, lag:] * np.conj(packets[:, :-lag]), axis=1)
    return np.angle(corr) / (2 * np.pi * lag / SAMPLE_RATE)


N_CFO = 2_000 if QUICK else 100_000
rng = np.random.default_rng(31)
idx_legit_tr = np.where(ytr == 0)[0]
idx_legit_tr = rng.choice(idx_legit_tr, min(N_CFO, len(idx_legit_tr)), replace=False)
cfo_train_legit = estimate_cfo(Xtr_raw[idx_legit_tr])
router_median = np.median(cfo_train_legit)
print(f"Медиана CFO легитимного трафика (train, {len(idx_legit_tr)} пакетов): {router_median/1e3:+.2f} кГц, "
      f"std={cfo_train_legit.std()/1e3:.2f} кГц")

Xva_cfo, yva_cfo = balance(Xva_raw, yva, 2_000 if QUICK else 40_000, seed=32)
Xte_cfo, yte_cfo = balance(Xte_raw, yte, 2_000 if QUICK else 40_000, seed=33)

cfo_val = estimate_cfo(Xva_cfo)
cfo_test = estimate_cfo(Xte_cfo)

val_errors = np.abs(cfo_val - router_median)
val_labels = yva_cfo
best_f1, best_thresh = 0, 0
for t in np.percentile(val_errors, np.arange(5, 96, 1)):
    preds = (val_errors > t).astype(int)
    tp = ((preds == 1) & (val_labels == 1)).sum()
    fp = ((preds == 1) & (val_labels == 0)).sum()
    fn = ((preds == 0) & (val_labels == 1)).sum()
    f1 = tp / (tp + 0.5 * (fp + fn) + 1e-8)
    if f1 > best_f1:
        best_f1, best_thresh = f1, t
print(f"Оптимальный порог: ±{best_thresh/1e3:.2f} кГц (val F1={best_f1:.3f})")

test_errors = np.abs(cfo_test - router_median)
test_labels = yte_cfo
test_preds = (test_errors > best_thresh).astype(int)
auc_v5 = roc_auc_score(test_labels, test_errors)
cm_v5 = confusion_matrix(test_labels, test_preds)
print(f"\nTEST ROC AUC: {auc_v5:.4f}")
print(cm_v5)
log_result('v5_cfo', router_median_khz=float(router_median/1e3), best_thresh_khz=float(best_thresh/1e3),
           auc=float(auc_v5), cm=cm_v5.tolist())

# ═══════════════════════ сводка ═══════════════════════
print("\n" + "=" * 70)
print("ИТОГОВАЯ СВОДКА (session split, 155 сессий)")
print("=" * 70)
for k in ['v1_cnn_random', 'v2_cnn_session', 'v3_cnn_fft_aug', 'v4_autoencoder', 'v5_cfo']:
    if k in RESULTS:
        print(f"  {k:20s} AUC = {RESULTS[k]['auc']:.4f}")
print("\nРезультаты сохранены в results_big.json")
