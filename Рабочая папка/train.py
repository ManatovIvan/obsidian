import numpy as np
import torch
import torch.nn as nn
from torch.utils.data import DataLoader, TensorDataset
from sklearn.model_selection import train_test_split
from sklearn.metrics import classification_report, confusion_matrix
import time

# Воспроизводимость
torch.manual_seed(42)
np.random.seed(42)

# --- Загрузка и балансировка ---
print("Загрузка данных...")
router = np.load('dataset/router_clean.npy')
esp32  = np.load('dataset/esp32_clean.npy')

N = min(len(router), len(esp32), 100_000)  # 100k на класс
idx_r = np.random.choice(len(router), N, replace=False)
idx_e = np.random.choice(len(esp32),  N, replace=False)

X = np.concatenate([router[idx_r], esp32[idx_e]])
y = np.concatenate([np.zeros(N), np.ones(N)])

# Нормализация
X_real = X.real / 127.0
X_imag = X.imag / 127.0
X_norm = np.stack([X_real, X_imag], axis=1).astype(np.float32)

# Train/val/test split по сессиям — 70/15/15
X_train, X_tmp, y_train, y_tmp = train_test_split(
    X_norm, y, test_size=0.3, random_state=42, stratify=y)
X_val, X_test, y_val, y_test = train_test_split(
    X_tmp, y_tmp, test_size=0.5, random_state=42, stratify=y_tmp)

print(f"Train: {len(X_train)}, Val: {len(X_val)}, Test: {len(X_test)}")

def to_loader(X, y, batch_size=512, shuffle=True):
    ds = TensorDataset(torch.tensor(X), torch.tensor(y, dtype=torch.float32))
    return DataLoader(ds, batch_size=batch_size, shuffle=shuffle)

train_loader = to_loader(X_train, y_train)
val_loader   = to_loader(X_val,   y_val,   shuffle=False)
test_loader  = to_loader(X_test,  y_test,  shuffle=False)

# --- Модель ---
class RFFingerCNN(nn.Module):
    def __init__(self):
        super().__init__()
        self.conv = nn.Sequential(
            nn.Conv1d(2, 32, kernel_size=7, padding=3),
            nn.BatchNorm1d(32),
            nn.ReLU(),
            nn.MaxPool1d(2),
            nn.Conv1d(32, 64, kernel_size=5, padding=2),
            nn.BatchNorm1d(64),
            nn.ReLU(),
            nn.MaxPool1d(2),
            nn.Conv1d(64, 128, kernel_size=3, padding=1),
            nn.BatchNorm1d(128),
            nn.ReLU(),
            nn.AdaptiveAvgPool1d(1)
        )
        self.fc = nn.Sequential(
            nn.Linear(128, 64),
            nn.ReLU(),
            nn.Dropout(0.3),
            nn.Linear(64, 1),
            nn.Sigmoid()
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

# --- Обучение ---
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
            pred    = model(xb)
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
        torch.save(model.state_dict(), 'best_model.pt')

# --- Финальный тест ---
print("\nЗагрузка лучшей модели...")
model.load_state_dict(torch.load('best_model.pt'))
model.eval()

all_preds, all_labels = [], []
with torch.no_grad():
    for xb, yb in test_loader:
        xb = xb.to(device)
        pred = model(xb)
        all_preds.extend((pred.cpu() > 0.5).int().tolist())
        all_labels.extend(yb.int().tolist())

print("\nClassification Report:")
print(classification_report(all_labels, all_preds,
                             target_names=['Router', 'ESP32']))
print("Confusion Matrix:")
print(confusion_matrix(all_labels, all_preds))
