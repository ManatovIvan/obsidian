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

# Session-based split
# R1, R2, E1, E2 — train (66%)
# R3 первая половина, E3 первая половина — val
# R3 вторая половина, E3 вторая половина — test
#
# router_clean содержит R1+R2+R3 конкатенированные
# esp32_clean содержит E1+E2+E3 конкатенированные
# Разбиваем по трети

N_r = len(router) // 3  # примерный размер одной сессии роутера
N_e = len(esp32)  // 3  # примерный размер одной сессии esp32

# Берём не больше 60k на сессию чтобы сбалансировать
PER_SESSION = 50_000

r1 = router[:N_r][:PER_SESSION]
r2 = router[N_r:2*N_r][:PER_SESSION]
r3 = router[2*N_r:][:PER_SESSION]

e1 = esp32[:N_e][:PER_SESSION]
e2 = esp32[N_e:2*N_e][:PER_SESSION]
e3 = esp32[2*N_e:][:PER_SESSION]

half = PER_SESSION // 2

X_train = np.concatenate([r1, r2, e1, e2])
y_train = np.concatenate([np.zeros(len(r1)+len(r2)),
                           np.ones(len(e1)+len(e2))])

X_val   = np.concatenate([r3[:half], e3[:half]])
y_val   = np.concatenate([np.zeros(half), np.ones(half)])

X_test  = np.concatenate([r3[half:], e3[half:]])
y_test  = np.concatenate([np.zeros(len(r3[half:])), np.ones(len(e3[half:]))])

print(f"Train: {len(X_train)}, Val: {len(X_val)}, Test: {len(X_test)}")
print(f"Train баланс: {y_train.mean():.3f} (0.5 = идеал)")

def prepare(X):
    return np.stack([X.real, X.imag], axis=1).astype(np.float32)

def to_loader(X, y, batch_size=512, shuffle=True):
    ds = TensorDataset(torch.tensor(prepare(X)),
                       torch.tensor(y, dtype=torch.float32))
    return DataLoader(ds, batch_size=batch_size, shuffle=shuffle,
                      num_workers=0)

train_loader = to_loader(X_train, y_train)
val_loader   = to_loader(X_val,   y_val,   shuffle=False)
test_loader  = to_loader(X_test,  y_test,  shuffle=False)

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
            nn.Linear(128, 64), nn.ReLU(),
            nn.Dropout(0.3),
            nn.Linear(64, 1), nn.Sigmoid()
        )
    def forward(self, x):
        return self.fc(self.conv(x).squeeze(-1)).squeeze(-1)

device = torch.device('mps' if torch.backends.mps.is_available() else 'cpu')
print(f"Устройство: {device}")

model     = RFFingerCNN().to(device)
optimizer = torch.optim.Adam(model.parameters(), lr=1e-3)
criterion = nn.BCELoss()
scheduler = torch.optim.lr_scheduler.ReduceLROnPlateau(
    optimizer, patience=3, factor=0.5)

best_val_acc = 0
EPOCHS = 20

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
        torch.save(model.state_dict(), 'best_model_v2.pt')

print(f"\nЛучший val_acc: {best_val_acc:.4f}")
print("Загрузка лучшей модели...")
model.load_state_dict(torch.load('best_model_v2.pt'))
model.eval()

all_preds, all_labels = [], []
with torch.no_grad():
    for xb, yb in test_loader:
        xb = xb.to(device)
        pred = model(xb)
        all_preds.extend((pred.cpu() > 0.5).int().tolist())
        all_labels.extend(yb.int().tolist())

print("\n=== РЕЗУЛЬТАТЫ НА ТЕСТОВОЙ ВЫБОРКЕ (session-based split) ===")
print(classification_report(all_labels, all_preds,
                             target_names=['Router', 'ESP32']))
cm = confusion_matrix(all_labels, all_preds)
print("Confusion Matrix:")
print(cm)
print(f"\nTP rate (ESP32 detection): {cm[1,1]/(cm[1,0]+cm[1,1]):.3f}")
print(f"FP rate (false alarms):    {cm[0,1]/(cm[0,0]+cm[0,1]):.3f}")
