import numpy as np
import torch
import torch.nn as nn
from torch.utils.data import DataLoader, TensorDataset
from sklearn.metrics import classification_report, confusion_matrix, roc_auc_score
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import time

torch.manual_seed(42)
np.random.seed(42)

print("Загрузка данных...")
router = np.load('dataset/router_clean_normed.npy')
esp32  = np.load('dataset/esp32_clean_normed.npy')

# Session-based split
# Автоэнкодер обучается ТОЛЬКО на роутере
# ESP32 используется только для оценки порога и финального теста
N_r = len(router) // 3
N_e = len(esp32)  // 3
PER = 50_000
half = PER // 2

r1 = router[:N_r][:PER]
r2 = router[N_r:2*N_r][:PER]
r3 = router[2*N_r:][:PER]
e3 = esp32[2*N_e:][:PER]

def to_tensor(X):
    arr = np.stack([X.real, X.imag], axis=1).astype(np.float32)
    return torch.tensor(arr)

# Train: только роутер R1 + R2
X_train = to_tensor(np.concatenate([r1, r2]))

# Val: R3 первая половина + E3 первая половина (для подбора порога)
X_val_router = to_tensor(r3[:half])
X_val_esp32  = to_tensor(e3[:half])

# Test: R3 вторая половина + E3 вторая половина
X_test_router = to_tensor(r3[half:])
X_test_esp32  = to_tensor(e3[half:])

print(f"Train (router only): {len(X_train)}")
print(f"Val  — router: {len(X_val_router)}, esp32: {len(X_val_esp32)}")
print(f"Test — router: {len(X_test_router)}, esp32: {len(X_test_esp32)}")

train_loader = DataLoader(
    TensorDataset(X_train), batch_size=512, shuffle=True)

# --- Автоэнкодер ---
class RFAutoencoder(nn.Module):
    def __init__(self):
        super().__init__()
        # Энкодер: 256 -> 32
        self.encoder = nn.Sequential(
            nn.Conv1d(2, 32, kernel_size=7, padding=3),
            nn.BatchNorm1d(32), nn.ReLU(),
            nn.MaxPool1d(2),                          # 128
            nn.Conv1d(32, 64, kernel_size=5, padding=2),
            nn.BatchNorm1d(64), nn.ReLU(),
            nn.MaxPool1d(2),                          # 64
            nn.Conv1d(64, 32, kernel_size=3, padding=1),
            nn.BatchNorm1d(32), nn.ReLU(),
            nn.MaxPool1d(2),                          # 32
        )
        # Декодер: 32 -> 256
        self.decoder = nn.Sequential(
            nn.ConvTranspose1d(32, 64, kernel_size=4, stride=2, padding=1),
            nn.BatchNorm1d(64), nn.ReLU(),            # 64
            nn.ConvTranspose1d(64, 32, kernel_size=4, stride=2, padding=1),
            nn.BatchNorm1d(32), nn.ReLU(),            # 128
            nn.ConvTranspose1d(32, 2,  kernel_size=4, stride=2, padding=1),
            nn.Tanh()                                  # 256, диапазон [-1, 1]
        )

    def forward(self, x):
        z = self.encoder(x)
        return self.decoder(z)

    def reconstruction_error(self, x):
        with torch.no_grad():
            x_hat = self.forward(x)
            return ((x - x_hat) ** 2).mean(dim=[1, 2])  # MSE per sample

device = torch.device('mps' if torch.backends.mps.is_available() else 'cpu')
print(f"\nУстройство: {device}")

model     = RFAutoencoder().to(device)
optimizer = torch.optim.Adam(model.parameters(), lr=1e-3, weight_decay=1e-5)
scheduler = torch.optim.lr_scheduler.ReduceLROnPlateau(
    optimizer, patience=3, factor=0.5)

# --- Обучение ---
best_val_loss = float('inf')
train_losses  = []
EPOCHS = 30

print("\nОбучение автоэнкодера на данных роутера...\n")
for epoch in range(EPOCHS):
    t0 = time.time()
    model.train()
    total_loss = 0
    for (xb,) in train_loader:
        xb = xb.to(device)
        optimizer.zero_grad()
        x_hat = model(xb)
        loss  = nn.functional.mse_loss(x_hat, xb)
        loss.backward()
        optimizer.step()
        total_loss += loss.item()

    avg_loss = total_loss / len(train_loader)
    train_losses.append(avg_loss)
    scheduler.step(avg_loss)

    # Ошибка реконструкции на val router vs val esp32
    model.eval()
    with torch.no_grad():
        err_r = model.reconstruction_error(
            X_val_router.to(device)).cpu().numpy()
        err_e = model.reconstruction_error(
            X_val_esp32.to(device)).cpu().numpy()

    sep = (err_e.mean() - err_r.mean()) / (err_r.std() + err_e.std() + 1e-8)
    print(f"Epoch {epoch+1:2d}/{EPOCHS} | "
          f"train_loss={avg_loss:.5f} | "
          f"err_router={err_r.mean():.4f}±{err_r.std():.4f} | "
          f"err_esp32={err_e.mean():.4f}±{err_e.std():.4f} | "
          f"sep={sep:.3f} | {time.time()-t0:.1f}s")

    if avg_loss < best_val_loss:
        best_val_loss = avg_loss
        torch.save(model.state_dict(), 'best_autoencoder.pt')

# --- Подбор порога по val ---
print("\nПодбор порога по валидационной выборке...")
model.load_state_dict(torch.load('best_autoencoder.pt'))
model.eval()

with torch.no_grad():
    err_val_r = model.reconstruction_error(
        X_val_router.to(device)).cpu().numpy()
    err_val_e = model.reconstruction_error(
        X_val_esp32.to(device)).cpu().numpy()

# Перебираем пороги, ищем максимальный F1
all_errors = np.concatenate([err_val_r, err_val_e])
all_labels = np.concatenate([np.zeros(len(err_val_r)),
                              np.ones(len(err_val_e))])
thresholds = np.percentile(all_errors, np.arange(10, 91, 1))

best_f1, best_thresh = 0, 0
for t in thresholds:
    preds = (all_errors > t).astype(int)
    tp = ((preds == 1) & (all_labels == 1)).sum()
    fp = ((preds == 1) & (all_labels == 0)).sum()
    fn = ((preds == 0) & (all_labels == 1)).sum()
    f1 = tp / (tp + 0.5*(fp+fn) + 1e-8)
    if f1 > best_f1:
        best_f1, best_thresh = f1, t

print(f"Оптимальный порог: {best_thresh:.5f} (val F1={best_f1:.3f})")

# --- Финальный тест ---
print("\nОценка на тестовой выборке...")
with torch.no_grad():
    err_test_r = model.reconstruction_error(
        X_test_router.to(device)).cpu().numpy()
    err_test_e = model.reconstruction_error(
        X_test_esp32.to(device)).cpu().numpy()

all_test_errors = np.concatenate([err_test_r, err_test_e])
all_test_labels = np.concatenate([np.zeros(len(err_test_r)),
                                   np.ones(len(err_test_e))])
all_test_preds  = (all_test_errors > best_thresh).astype(int)

auc = roc_auc_score(all_test_labels, all_test_errors)

print("\n=== РЕЗУЛЬТАТЫ (one-class, session-based split) ===")
print(classification_report(all_test_labels, all_test_preds,
                             target_names=['Router (легитимный)',
                                           'Not-Router (атака)']))
cm = confusion_matrix(all_test_labels, all_test_preds)
print("Confusion Matrix:")
print(cm)
print(f"\nROC AUC:                   {auc:.4f}")
print(f"TP rate (атаки пойманы):   {cm[1,1]/(cm[1,0]+cm[1,1]):.4f}")
print(f"FP rate (ложные тревоги):  {cm[0,1]/(cm[0,0]+cm[0,1]):.4f}")
print(f"\nRouter  — ошибка реконструкции: {err_test_r.mean():.5f} ± {err_test_r.std():.5f}")
print(f"ESP32   — ошибка реконструкции: {err_test_e.mean():.5f} ± {err_test_e.std():.5f}")

# --- Визуализация ---
fig, axes = plt.subplots(1, 2, figsize=(12, 4))

axes[0].plot(train_losses)
axes[0].set_title('Train Loss (MSE)')
axes[0].set_xlabel('Epoch')
axes[0].set_ylabel('MSE')

axes[1].hist(err_test_r, bins=80, alpha=0.6,
             label='Router (легитимный)', color='blue', density=True)
axes[1].hist(err_test_e, bins=80, alpha=0.6,
             label='ESP32 (атака)', color='red', density=True)
axes[1].axvline(best_thresh, color='black', linestyle='--',
                label=f'Порог = {best_thresh:.4f}')
axes[1].set_title('Распределение ошибки реконструкции')
axes[1].set_xlabel('Reconstruction Error (MSE)')
axes[1].legend()

plt.tight_layout()
plt.savefig('autoencoder_results.png', dpi=150)
print("\nГрафик сохранён: autoencoder_results.png")
