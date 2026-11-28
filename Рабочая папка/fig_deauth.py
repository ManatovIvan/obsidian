import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch
import numpy as np

fig, ax = plt.subplots(figsize=(12, 5.5))
ax.set_xlim(0, 12); ax.set_ylim(0, 6); ax.axis('off')
fig.patch.set_facecolor('white')

def box(ax, x, y, w, h, color, label, sublabel=""):
    rect = FancyBboxPatch((x-w/2, y-h/2), w, h,
        boxstyle="round,pad=0.1", facecolor=color, edgecolor='#333', linewidth=1.5)
    ax.add_patch(rect)
    ax.text(x, y + 0.15, label, ha='center', va='center', fontsize=13, fontweight='bold', color='white')
    if sublabel:
        ax.text(x, y - 0.35, sublabel, ha='center', va='center', fontsize=10, color='#dddddd')

box(ax, 1.5, 3, 2.3, 1.5, '#0070C0', 'Клиент', 'Легитимный')
box(ax, 5.975, 3, 2.35, 1.5, '#0070C0', 'Роутер', 'AP')
box(ax, 10.5, 3, 2.1, 1.5, '#C0392B', 'ESP32', 'Атакующий')

ax.annotate("", xy=(4.75, 3.3), xytext=(2.7, 3.3),
    arrowprops=dict(arrowstyle="<->", color='#0070C0', lw=2))
ax.text(3.75, 3.65, 'Нормальная\nсвязь', ha='center', fontsize=10, color='#0070C0')

ax.annotate("", xy=(2.7, 2.7), xytext=(9.4, 2.7),
    arrowprops=dict(arrowstyle="->", color='#C0392B', lw=2.5,
                    connectionstyle="arc3,rad=-0.25"))
ax.annotate("", xy=(7.25, 3.3), xytext=(9.4, 3.3),
    arrowprops=dict(arrowstyle="<-", color='#C0392B', lw=2.5))#,
                    #connectionstyle="arc3,rad=0.25"))

ax.text(6.0, 1.3, 'Поддельный кадр деаутентификации  (от имени роутера)',
    ha='center', fontsize=11, color='#C0392B', fontweight='bold',
    bbox=dict(boxstyle='round,pad=0.3', facecolor='#FDECEA', edgecolor='#C0392B'))

ax.set_title('Атака деаутентификации: злоумышленник разрывает легитимное соединение',
    fontsize=13, pad=15, color='#333333')

plt.tight_layout()
plt.savefig('fig_deauth.png', dpi=180, bbox_inches='tight', facecolor='white')
#plt.show()
