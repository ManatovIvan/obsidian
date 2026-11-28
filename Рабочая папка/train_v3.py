import numpy as np
import torch
import torch.nn as nn
from torch.utils.data import DataLoader, TensorDataset
from sklearn.metrics import classification_report, confusion_matrix
import time

torch.manual_seed(42)
np.random.seed(42)

print("Загрузка данных...")
router = np.load('dataset/router_clean_normed.npy')
esp32  = np.load('dataset/esp32_clean_normed.npy')

# Session-based split (та же схема что в v2)
N_r = len(router) // 3
N_e = len(esp32)  // 3
PER_SESSION = 50_000
half = PER_SESSION // 2

r1 = router[:N_r][:PER_SESSION]
r2 = router[N_r:2*N_r][:PER_SESSION]
r3 = router[2*N_r:][:PER_SESSION]
e1 = esp32[:N_e][:PER_SESSION]
e2 = esp32[N_e:2*N_e][:PER_SESSION]
e3 = esp32[2*N_e:][:PER_SESSION]

X_train = np.concatenate([r1, r2, e1, e2])
y_train = np.concatenate([np.zeros(len(r1)+len(r2)),
                           np.ones(len(e1)+len(e2))])
X_val  = np.concatenate([r3[:half], e3[:half]])
y_val  = np.concatenate([np.zeros(half), np.ones(half)])
X_test = np.concatenate([r3[half:], e3[half:]])
y_test = np.concatenate([np.zeros(len(r3[half:])), np.ones(len(e3[half:]))])

print(f"Train: {len(X_train)}, Val: {len(X_val)}, Test: {len(X_test)}")

def compute_features(X):
    """
    Вместо сырых IQ используем:
    1. Амплитудный спектр (FFT) — устойчив к фазовым сдвигам канала
    2. Мгновенную амплитуду и фазу — несут информацию об IQ-дисбалансе
    """
    # FFT амплитудный спектр (логарифмический масштаб)
    fft = np.fft.fft(X, axis=1)
    fft_shift = np.fft.fftshift(fft, axes=1)
    fft_mag = np.log1p(np.abs(fft_shift)).astype(np.float32)

    # Мгновенная амплитуда
    inst_amp = np.abs(X).astype(np.float32)

    # Мгновенная фаза (нормализованная)
    inst_phase = np.angle(X).astype(np.float32) / np.pi

    # Три канала: [fft_mag, inst_amp, inst_phase]
    return np.stack([fft_mag, inst_amp, inst_phase], axis=1)

def augment(X_iq):
    """Аугментация: случайный фазовый сдвиг — имитирует изменение канала"""
    phase = np.random.uniform(0, 2*np.pi, size=(len(X_iq), 1))
    return X_iq * np.exp(1j * phase)

class AugmentedDataset(torch.utils.data.Dataset):
    def __init__(self, X_iq, y, augment=False):
        self.X = X_iq
        self.y = torch.tensor(y, dtype=torch.float32)
        self.do_augment = augment

    def __len__(self):
        return len(self.X)

    def __getitem__(self, idx):
        x = self.X[idx:idx+1].copy()
        if self.do_augment:
            phase = np.random.uniform(0, 2*np.pi)
            x = x * np.exp(1j * phase)
        features = compute_features(x)[0]
        return torch.tensor(features), self.y[idx]

train_ds = AugmentedDataset(X_train, y_train, augment=True)
val_ds   = AugmentedDataset(X_val,   y_val,   augment=False)
test_ds  = AugmentedDataset(X_test,  y_test,  augment=False)

train_loader = DataLoader(train_ds, batch_size=512, shuffle=True,  num_workers=0)
val_loader   = DataLoader(val_ds,   batch_size=512, shuffle=False, num_workers=0)
test_loader  = DataLoader(test_ds,  batch_size=512, shuffle=False, num_workers=0)

class RFFingerCNN(nn.Module):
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
            nn.Linear(128, 64), nn.ReLU(),
            nn.Dropout(0.4),
            nn.Linear(64, 1), nn.Sigmoid()
        )
    def forward(self, x):
        return self.fc(self.conv(x).squeeze(-1)).squeeze(-1)

device = torch.device('mps' if torch.backends.mps.is_available() else 'cpu')
print(f"Устройство: {device}")

model     = RFFingerCNN().to(device)
optimizer = torch.optim.Adam(model.parameters(), lr=1e-3, weight_decay=1e-4)
criterion = nn.BCELoss()
scheduler = torch.optim.lr_scheduler.ReduceLROnPlateau(
    optimizer, patience=3, factor=0.5)

best_val_acc = 0
EPOCHS = 25

for epoch in range(EPOCHS):
    t0 = time.time()
    model.train()
    train_loss, train_correct = 0, 0
    for xb, yb in train_loader:
        xb, yb = xb.to(device), yb.to(device)
        optimizer.zero_grad()
        pred = model(xb)
        loss = criterion(pred, yb)
        loss.backward()
        optimizer.step()
        train_loss    += loss.item()
        train_correct += ((pred > 0.5) == yb).sum().item()

    model.eval()
    val_loss, val_correct = 0, 0
    with torch.no_grad():
        for xb, yb in val_loader:
            xb, yb = xb.to(device), yb.to(device)
            pred        = model(xb)
            val_loss    += criterion(pred, yb).item()
            val_correct += ((pred > 0.5) == yb).sum().item()

    train_acc = train_correct / len(X_train)
    val_acc   = val_correct   / len(X_val)
    scheduler.step(val_loss)

    print(f"Epoch {epoch+1:2d}/{EPOCHS} | "
          f"train_loss={train_loss/len(train_loader):.4f} acc={train_acc:.4f} | "
          f"val_loss={val_loss/len(val_loader):.4f} acc={val_acc:.4f} | "
          f"{time.time()-t0:.1f}s")

    if val_acc > best_val_acc:
        best_val_acc = val_acc
        torch.save(model.state_dict(), 'best_model_v3.pt')

print(f"\nЛучший val_acc: {best_val_acc:.4f}")
model.load_state_dict(torch.load('best_model_v3.pt'))
model.eval()

all_preds, all_labels, all_probs = [], [], []
with torch.no_grad():
    for xb, yb in test_loader:
        xb = xb.to(device)
        prob = model(xb).cpu()
        all_probs.extend(prob.tolist())
        all_preds.extend((prob > 0.5).int().tolist())
        all_labels.extend(yb.int().tolist())

print("\n=== РЕЗУЛЬТАТЫ (session-based split + FFT features + augmentation) ===")
print(classification_report(all_labels, all_preds,
                             target_names=['Router', 'ESP32']))
cm = confusion_matrix(all_labels, all_preds)
print("Confusion Matrix:")
print(cm)
print(f"\nTP rate (ESP32 detection): {cm[1,1]/(cm[1,0]+cm[1,1]):.3f}")
print(f"FP rate (false alarms):    {cm[0,1]/(cm[0,0]+cm[0,1]):.3f}")
