import matplotlib.pyplot as plt
import numpy as np

fig, axes = plt.subplots(1, 2, figsize=(12, 5))
fig.patch.set_facecolor('white')
fig.suptitle('Радиочастотный отпечаток: каждое устройство имеет уникальную "подпись" сигнала',
    fontsize=13, color='#333333', y=1.02)

t = np.linspace(0, 4*np.pi, 500)

for ax, title, color, noise_seed, iq_imb, freq_off in [
    (axes[0], 'Wi-Fi роутер', '#0070C0', 42, 0.04, 0.02),
    (axes[1], 'ESP32 (атакующий)', '#C0392B', 7, 0.18, 0.08)
]:
    np.random.seed(noise_seed)
    i_signal = (1 + iq_imb) * np.cos(t + freq_off*t + 0.05*np.random.randn(len(t)).cumsum()/50)
    q_signal = (1 - iq_imb) * np.sin(t + freq_off*t + 0.05*np.random.randn(len(t)).cumsum()/50)

    ax.plot(t[:200], i_signal[:200], color=color, lw=1.8, alpha=0.9, label='I-канал')
    ax.plot(t[:200], q_signal[:200], color=color, lw=1.8, alpha=0.5, linestyle='--', label='Q-канал')
    ax.set_title(title, fontsize=12, fontweight='bold', color=color, pad=10)
    ax.set_xlabel('Время', fontsize=10)
    ax.set_ylabel('Амплитуда IQ-сигнала', fontsize=10)
    ax.legend(fontsize=9)
    ax.grid(True, alpha=0.3)
    ax.set_facecolor('#FAFAFA')
    for spine in ax.spines.values():
        spine.set_edgecolor('#CCCCCC')

#axes[0].text(0.5, -0.22, 'Незначительный IQ-дисбаланс',
#    transform=axes[0].transAxes, ha='center', fontsize=10, color='#0070C0', style='italic')
#axes[1].text(0.5, -0.22, 'Выраженный IQ-дисбаланс — аппаратный артефакт',
#    transform=axes[1].transAxes, ha='center', fontsize=10, color='#C0392B', style='italic')

plt.tight_layout()
plt.savefig('fig_rfprint.png', dpi=180, bbox_inches='tight', facecolor='white')
#plt.show()
