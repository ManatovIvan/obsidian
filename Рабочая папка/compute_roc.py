import numpy as np
import torch
import torch.nn as nn
from torch.utils.data import DataLoader, TensorDataset
from sklearn.model_selection import train_test_split
from sklearn.metrics import roc_curve, auc
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

torch.manual_seed(42)
np.random.seed(42)

# ─── Архитектуры (совпадают с оригинальными скриптами) ───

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

class RFAutoencoder(nn.Module):
    def __init__(self):
        super().__init__()
        self.encoder = nn.Sequential(
            nn.Conv1d(2, 32, kernel_size=7, padding=3),
            nn.BatchNorm1d(32), nn.ReLU(), nn.MaxPool1d(2),
            nn.Conv1d(32, 64, kernel_size=5, padding=2),
            nn.BatchNorm1d(64), nn.ReLU(), nn.MaxPool1d(2),
            nn.Conv1d(64, 32, kernel_size=3, padding=1),
            nn.BatchNorm1d(32), nn.ReLU(), nn.MaxPool1d(2),
        )
        self.decoder = nn.Sequential(
            nn.ConvTranspose1d(32, 64, kernel_size=4, stride=2, padding=1),
            nn.BatchNorm1d(64), nn.ReLU(),
            nn.ConvTranspose1d(64, 32, kernel_size=4, stride=2, padding=1),
            nn.BatchNorm1d(32), nn.ReLU(),
            nn.ConvTranspose1d(32, 2,  kernel_size=4, stride=2, padding=1),
            nn.Tanh()
        )
    def forward(self, x):
        return self.decoder(self.encoder(x))
    def reconstruction_error(self, x):
        with torch.no_grad():
            return ((x - self.forward(x)) ** 2).mean(dim=[1, 2])

# ─── Устройство ───
device = torch.device('mps' if torch.backends.mps.is_available() else 'cpu')
print(f"Device: {device}")

# ─── Загрузка данных ───
print("Loading data...")
router   = np.load('dataset/router_clean.npy')
esp32    = np.load('dataset/esp32_clean.npy')
router_n = np.load('dataset/router_clean_normed.npy')
esp32_n  = np.load('dataset/esp32_clean_normed.npy')

N_r  = len(router_n) // 3
N_e  = len(esp32_n)  // 3
PER  = 50_000
half = PER // 2

# Тестовая выборка для session-based экспериментов (v2, v4, v5)
r3 = router_n[2*N_r:][:PER]
e3 = esp32_n[2*N_e:][:PER]
X_test_sess = np.concatenate([
    np.stack([r3[half:].real, r3[half:].imag], axis=1).astype(np.float32),
    np.stack([e3[half:].real, e3[half:].imag], axis=1).astype(np.float32)
])
y_test_sess = np.concatenate([
    np.zeros(len(r3[half:])),
    np.ones(len(e3[half:]))
])

# Тестовая выборка для random split (v1)
N = min(len(router), len(esp32), 100_000)
idx_r = np.random.choice(len(router), N, replace=False)
idx_e = np.random.choice(len(esp32),  N, replace=False)
X_all = np.concatenate([router[idx_r], esp32[idx_e]])
y_all = np.concatenate([np.zeros(N), np.ones(N)])
X_norm = np.stack([X_all.real / 127.0, X_all.imag / 127.0], axis=1).astype(np.float32)
_, X_tmp, _, y_tmp = train_test_split(
    X_norm, y_all, test_size=0.3, random_state=42, stratify=y_all)
_, X_test_v1, _, y_test_v1 = train_test_split(
    X_tmp, y_tmp, test_size=0.5, random_state=42, stratify=y_tmp)

curves = {}

def get_probs(model, X):
    ds     = TensorDataset(torch.tensor(X))
    loader = DataLoader(ds, batch_size=512, shuffle=False)
    probs  = []
    model.eval()
    with torch.no_grad():
        for (xb,) in loader:
            probs.extend(model(xb.to(device)).cpu().tolist())
    return np.array(probs)

# ─── v1: CNN random split ───
print("Computing v1 (CNN random split)...")
try:
    m = RFFingerCNN().to(device)
    m.load_state_dict(torch.load('best_model.pt', map_location=device))
    probs = get_probs(m, X_test_v1)
    fpr, tpr, _ = roc_curve(y_test_v1, probs)
    curves['v1'] = (fpr, tpr, auc(fpr, tpr))
    print(f"  AUC = {curves['v1'][2]:.4f}")
except Exception as ex:
    print(f"  FAILED: {ex}")

# ─── v2: CNN session split ───
print("Computing v2 (CNN session split)...")
try:
    m = RFFingerCNN().to(device)
    m.load_state_dict(torch.load('best_model_v2.pt', map_location=device))
    probs = get_probs(m, X_test_sess)
    fpr, tpr, _ = roc_curve(y_test_sess, probs)
    curves['v2'] = (fpr, tpr, auc(fpr, tpr))
    print(f"  AUC = {curves['v2'][2]:.4f}")
except Exception as ex:
    print(f"  FAILED: {ex}")

# ─── v4: Autoencoder ───
print("Computing v4 (Autoencoder)...")
try:
    ae = RFAutoencoder().to(device)
    ae.load_state_dict(torch.load('best_autoencoder.pt', map_location=device))
    ae.eval()
    ds     = TensorDataset(torch.tensor(X_test_sess))
    loader = DataLoader(ds, batch_size=512, shuffle=False)
    errors = []
    with torch.no_grad():
        for (xb,) in loader:
            errors.extend(ae.reconstruction_error(xb.to(device)).cpu().tolist())
    fpr, tpr, _ = roc_curve(y_test_sess, np.array(errors))
    curves['v4'] = (fpr, tpr, auc(fpr, tpr))
    print(f"  AUC = {curves['v4'][2]:.4f}")
except Exception as ex:
    print(f"  FAILED: {ex}")

# ─── v5: CFO estimator ───
print("Computing v5 (CFO estimator)...")
try:
    r3_raw = router[2*N_r:][:PER]
    e3_raw = esp32[2*N_e:][:PER]

    def estimate_cfo(packets, lag=16):
        corr = np.sum(packets[:, lag:] * np.conj(packets[:, :-lag]), axis=1)
        return np.angle(corr) / (2 * np.pi * lag / 20e6)

    r1_raw = router[:N_r][:PER]
    r2_raw = router[N_r:2*N_r][:PER]
    router_median = np.median(np.concatenate([
        estimate_cfo(r1_raw), estimate_cfo(r2_raw)
    ]))

    err_r  = np.abs(estimate_cfo(r3_raw[half:]) - router_median)
    err_e  = np.abs(estimate_cfo(e3_raw[half:]) - router_median)
    scores = np.concatenate([err_r, err_e])
    labels = np.concatenate([np.zeros(len(err_r)), np.ones(len(err_e))])
    fpr, tpr, _ = roc_curve(labels, scores)
    curves['v5'] = (fpr, tpr, auc(fpr, tpr))
    print(f"  AUC = {curves['v5'][2]:.4f}")
except Exception as ex:
    print(f"  FAILED: {ex}")

# ─── Plot ───
print("\nPlotting...")
fig, ax = plt.subplots(figsize=(7, 6))
fig.patch.set_facecolor('white')
ax.set_facecolor('white')

ax.plot([0, 1], [0, 1], color='#cccccc', linewidth=1.2,
        linestyle='--', label='Random classifier (AUC = 0.50)')

styles = {
    'v1': ('#185FA5', '-',  2.5, 'CNN, random split'),
    'v2': ('#D85A30', '-',  2.0, 'CNN, session split'),
    'v4': ('#888888', '--', 1.8, 'Autoencoder, session split'),
    'v5': ('#bbbbbb', ':',  1.8, 'CFO estimator, session split'),
}

for key, (color, ls, lw, label) in styles.items():
    if key not in curves:
        print(f"Skipping {key} — not computed")
        continue
    fpr, tpr, roc_auc = curves[key]
    ax.plot(fpr, tpr, color=color, linestyle=ls, linewidth=lw,
            label=f'{label}  (AUC = {roc_auc:.2f})')

ax.set_xlabel('False Positive Rate', fontsize=12)
ax.set_ylabel('True Positive Rate', fontsize=12)
ax.set_title('ROC curves — все эксперименты', fontsize=13, fontweight='bold')
ax.legend(loc='lower right', fontsize=9.5, framealpha=0.95)
ax.set_xlim([0, 1])
ax.set_ylim([0, 1])
ax.grid(True, color='#eeeeee', linewidth=0.8)
ax.tick_params(labelsize=10)

plt.tight_layout()
plt.savefig('roc_curves_final.png', dpi=180, bbox_inches='tight',
            facecolor='white')
print("Saved: roc_curves_final.png")
plt.savefig('roc_curves_final.svg', bbox_inches='tight', facecolor='white')
print("Saved: roc_curves_final.svg")
