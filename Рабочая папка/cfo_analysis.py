import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from sklearn.metrics import classification_report, confusion_matrix, roc_auc_score

np.random.seed(42)

print("Загрузка данных...")
router = np.load('dataset/router_clean.npy')
esp32  = np.load('dataset/esp32_clean.npy')

# Session-based split (те же границы что раньше)
N_r = len(router) // 3
N_e = len(esp32)  // 3
PER = 50_000
half = PER // 2

r1 = router[:N_r][:PER]
r2 = router[N_r:2*N_r][:PER]
r3 = router[2*N_r:][:PER]
e3 = esp32[2*N_e:][:PER]

SAMPLE_RATE = 20e6
LAG = 16  # один период STF

def estimate_cfo(packets, lag=LAG):
    """
    CFO через автокорреляцию с задержкой lag.
    Фаза произведения x[n] * conj(x[n-lag]) пропорциональна CFO.
    """
    # packets shape: (N, 256) complex
    corr  = np.sum(packets[:, lag:] * np.conj(packets[:, :-lag]), axis=1)
    phase = np.angle(corr)
    cfo_hz = phase / (2 * np.pi * lag / SAMPLE_RATE)
    return cfo_hz

print("Оценка CFO...")
cfo_r1 = estimate_cfo(r1)
cfo_r2 = estimate_cfo(r2)
cfo_r3 = estimate_cfo(r3)
cfo_e3 = estimate_cfo(e3)

print(f"\nCFO роутер   R1: mean={cfo_r1.mean()/1e3:+.2f} кГц, std={cfo_r1.std()/1e3:.2f} кГц")
print(f"CFO роутер   R2: mean={cfo_r2.mean()/1e3:+.2f} кГц, std={cfo_r2.std()/1e3:.2f} кГц")
print(f"CFO роутер   R3: mean={cfo_r3.mean()/1e3:+.2f} кГц, std={cfo_r3.std()/1e3:.2f} кГц")
print(f"CFO ESP32    E3: mean={cfo_e3.mean()/1e3:+.2f} кГц, std={cfo_e3.std()/1e3:.2f} кГц")

# Ключевой вопрос: стабилен ли CFO роутера между сессиями?
print(f"\nСмещение CFO роутера R1→R2: {abs(cfo_r1.mean()-cfo_r2.mean())/1e3:.2f} кГц")
print(f"Смещение CFO роутера R1→R3: {abs(cfo_r1.mean()-cfo_r3.mean())/1e3:.2f} кГц")
print(f"Разница CFO роутер vs ESP32: {abs(cfo_r3.mean()-cfo_e3.mean())/1e3:.2f} кГц")

# Classifier: порог по CFO
# Train на R1+R2, threshold подбираем на R3[:half] + E3[:half]
cfo_val_r = cfo_r3[:half]
cfo_val_e = cfo_e3[:half]
cfo_test_r = cfo_r3[half:]
cfo_test_e = cfo_e3[half:]

# Медиана роутера как центр, порог — расстояние от центра
router_median = np.median(np.concatenate([cfo_r1, cfo_r2]))
print(f"\nМедиана CFO роутера (train): {router_median/1e3:+.2f} кГц")

# Подбор порога по val
val_errors  = np.concatenate([np.abs(cfo_val_r - router_median),
                               np.abs(cfo_val_e - router_median)])
val_labels  = np.concatenate([np.zeros(len(cfo_val_r)),
                               np.ones(len(cfo_val_e))])

best_f1, best_thresh = 0, 0
for t in np.percentile(val_errors, np.arange(5, 96, 1)):
    preds = (val_errors > t).astype(int)
    tp = ((preds==1)&(val_labels==1)).sum()
    fp = ((preds==1)&(val_labels==0)).sum()
    fn = ((preds==0)&(val_labels==1)).sum()
    f1 = tp / (tp + 0.5*(fp+fn) + 1e-8)
    if f1 > best_f1:
        best_f1, best_thresh = f1, t

print(f"Оптимальный порог: ±{best_thresh/1e3:.2f} кГц (val F1={best_f1:.3f})")

# Финальный тест
test_errors = np.concatenate([np.abs(cfo_test_r - router_median),
                               np.abs(cfo_test_e - router_median)])
test_labels = np.concatenate([np.zeros(len(cfo_test_r)),
                               np.ones(len(cfo_test_e))])
test_preds  = (test_errors > best_thresh).astype(int)
auc = roc_auc_score(test_labels, test_errors)

print("\n=== РЕЗУЛЬТАТЫ (CFO-based, session split) ===")
print(classification_report(test_labels, test_preds,
                             target_names=['Router', 'Not-Router']))
cm = confusion_matrix(test_labels, test_preds)
print("Confusion Matrix:")
print(cm)
print(f"ROC AUC: {auc:.4f}")
print(f"TP rate: {cm[1,1]/(cm[1,0]+cm[1,1]):.4f}")
print(f"FP rate: {cm[0,1]/(cm[0,0]+cm[0,1]):.4f}")

# Визуализация
fig, axes = plt.subplots(1, 2, figsize=(14, 5))

# CFO по сессиям
axes[0].hist(cfo_r1/1e3, bins=80, alpha=0.5, label='Router R1', density=True)
axes[0].hist(cfo_r2/1e3, bins=80, alpha=0.5, label='Router R2', density=True)
axes[0].hist(cfo_r3/1e3, bins=80, alpha=0.5, label='Router R3', density=True)
axes[0].hist(cfo_e3/1e3, bins=80, alpha=0.5, label='ESP32  E3', density=True, color='red')
axes[0].set_title('CFO по сессиям')
axes[0].set_xlabel('CFO (кГц)')
axes[0].legend()

# Тестовое разделение
axes[1].hist(cfo_test_r/1e3, bins=80, alpha=0.6,
             label='Router (тест)', color='blue', density=True)
axes[1].hist(cfo_test_e/1e3, bins=80, alpha=0.6,
             label='ESP32 (тест)', color='red', density=True)
axes[1].axvline(router_median/1e3, color='black',
                linestyle='--', label=f'Медиана роутера')
axes[1].set_title('CFO: Router vs ESP32 (тест)')
axes[1].set_xlabel('CFO (кГц)')
axes[1].legend()

plt.tight_layout()
plt.savefig('cfo_results.png', dpi=150)
print("\nГрафик сохранён: cfo_results.png")
