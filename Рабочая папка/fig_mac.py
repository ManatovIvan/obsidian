import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

fig, ax = plt.subplots(figsize=(12, 5.5))
ax.set_xlim(0, 12); ax.set_ylim(0, 6); ax.axis('off')
fig.patch.set_facecolor('white')

# Легитимный роутер
rect = FancyBboxPatch((0.3, 3.5), 3, 2.0, boxstyle="round,pad=0.15",
    facecolor='#E8F4FD', edgecolor='#0070C0', linewidth=2)
ax.add_patch(rect)
ax.text(1.8, 5.1, 'Легитимный роутер', ha='center', fontsize=12, fontweight='bold', color='#0070C0')
ax.text(1.8, 4.5, 'MAC: AA:BB:CC:DD:EE:FF', ha='center', fontsize=11,
    fontfamily='monospace', color='#333',
    bbox=dict(boxstyle='round,pad=0.2', facecolor='#D5E8F0', edgecolor='#0070C0'))
ax.text(1.8, 3.85, 'Идентификатор подлинный', ha='center', fontsize=10, color='#27AE60')

# ESP32
rect2 = FancyBboxPatch((0.3, 1.0), 3, 2.0, boxstyle="round,pad=0.15",
    facecolor='#FDECEA', edgecolor='#C0392B', linewidth=2)
ax.add_patch(rect2)
ax.text(1.8, 2.7, 'ESP32 (атакующий)', ha='center', fontsize=12, fontweight='bold', color='#C0392B')
ax.text(1.8, 2.1, 'MAC: AA:BB:CC:DD:EE:FF', ha='center', fontsize=11,
    fontfamily='monospace', color='#333',
    bbox=dict(boxstyle='round,pad=0.2', facecolor='#FADBD8', edgecolor='#C0392B'))
ax.text(1.8, 1.4, 'Идентификатор скопирован', ha='center', fontsize=10, color='#C0392B')
#ax.text(1.8, 0.9, 'Стоимость устройства < 500 руб.', ha='center', fontsize=10, color='#7D3C98')

# IDS
rect3 = FancyBboxPatch((7.5, 2.0), 4, 2.4, boxstyle="round,pad=0.15",
    facecolor='#F9F9F9', edgecolor='#888', linewidth=1.5)
ax.add_patch(rect3)
ax.text(9.5, 3.7, 'Традиционный IDS', ha='center', fontsize=12, fontweight='bold', color='#555')
ax.text(9.5, 3.1, 'Проверяет MAC-адрес', ha='center', fontsize=11, color='#555')
ax.text(9.5, 2.5, 'AA:BB:CC:DD:EE:FF — знаю, пропускаю', ha='center', fontsize=10, color='#555', style='italic')
#ax.text(9.5, 2.1, '    ✓', ha='center', fontsize=10, color='#C0392B', fontweight='bold')

# Стрелки
ax.annotate("", xy=(7.4, 4.0), xytext=(3.45, 4.5),
    arrowprops=dict(arrowstyle="->", color='#0070C0', lw=2))
ax.annotate("", xy=(7.4, 2.5), xytext=(3.45, 2.0),
    arrowprops=dict(arrowstyle="->", color='#C0392B', lw=2, linestyle='dashed'))

#ax.text(5.8, 4.2, 'MAC одинаковый —', ha='center', fontsize=11, color='#7D3C98', fontweight='bold')
#ax.text(5.8, 3.8, 'IDS не различает!', ha='center', fontsize=11, color='#7D3C98', fontweight='bold')

ax.set_title('Подмена MAC-адреса: традиционная защита не видит разницы',
    fontsize=13, pad=15, color='#333333')

plt.tight_layout()
plt.savefig('fig_mac.png', dpi=180, bbox_inches='tight', facecolor='white')
#plt.show()
