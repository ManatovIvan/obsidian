# Код talk_figures.py

Сгенерировано obsidian_export.py — не править вручную.

Модуль в целом: [[Показание C2BMD93T|↗ Показание C2BMD93T]] · [[Показание E457KSPC|↗ Показание E457KSPC]] · [↗ II Международная научно-практическая кон](zotero://select/library/items/PRQFS4J2) · [[Показание ZUIV6QMQ|↗ Показание ZUIV6QMQ]] · [[Показание F2ZIRCP8|↗ Показание F2ZIRCP8]]

```python
"""Рисунки доклада ЦУОС 2026.

Три рисунка: схема стенда, принцип трёх методов, график AUC.
В рисунках минимум текста, подписи — на слайдах.
Все линии и стрелки соединяют блоки без зазоров и пересечений.

Обоснования строк кода (источники, цитаты, решения) — в хранилище статьи Obsidian,
а не в коде: связи хранятся в _связи/код.json.
"""
import hashlib
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from PIL import Image, ImageOps
from matplotlib.patches import FancyArrowPatch, Rectangle

OUT = Path("out/talk")
DPI = 200

# Фотография стенда, присланная автором (Zotero 7KF833DD): кадрируется под слайд.
PHOTO_SRC = Path("/Users/igr/.minimax/v2/assets/2026/11/11/16-25-45-688-asset_20261111-162545-688_5e29393d241c_2f9d6851-590A56C8-C79D-4A20-99CB-9864C60AF220.JPG")

# Числа из вывода прогона v4 (Вывод W9ZVQNQF).
```

```python
AUC_T2 = {"PARADIS": 0.5768, "Deep SVDD": 0.9017, "Автоэнкодер": 0.7193}
# Числа из того же вывода: в записи CYD все методы разделили полностью.
```
↳ [[Вывод W9ZVQNQF|↗ Вывод W9ZVQNQF]] · [[An introduction to ROC analysis#^343efdiu-8-em2j99s8|↗ Fawcett 2006, с. 8]] ^c-e9d81f

```python
AUC_T1 = 1.0000
```
↳ [[Вывод W9ZVQNQF|↗ Вывод W9ZVQNQF]] · [[An introduction to ROC analysis#^343efdiu-8-em2j99s8|↗ Fawcett 2006, с. 8]] ^c-c97749

```python

BLUE = "#1f6fb4"
ORANGE = "#e08a1e"
GREY = "#e9edf2"
DARK = "#2b3a4a"


def _fig(w=12.8, h=7.2):
    fig, ax = plt.subplots(figsize=(w, h))
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 100)
    ax.axis("off")
    return fig, ax


def _box(ax, x, y, w, h, title, fill=GREY, edge=DARK, size=12):
    ax.add_patch(Rectangle((x, y), w, h, facecolor=fill, edgecolor=edge,
                           linewidth=1.3, zorder=2))
    ax.text(x + w / 2, y + h / 2, title, ha="center", va="center", zorder=3,
            fontsize=size, fontfamily="Times New Roman")


def _arrow(ax, p1, p2, color=DARK, lw=1.4):
    """Стрелка от края к краю: концы примыкают к блокам без зазора."""
    ax.add_patch(FancyArrowPatch(p1, p2, arrowstyle="-|>", mutation_scale=15,
                                 linewidth=lw, color=color, zorder=3,
                                 shrinkA=0, shrinkB=0))


def _save(fig, name):
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / name
    fig.savefig(path, dpi=DPI, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    data = path.read_bytes()
    return f"{name}: {path.stat().st_size} байт, SHA-256 {hashlib.sha256(data).hexdigest()}"


```

```python
def fig_stend():
```
↳ [[Показание ZI5AI2GT|↗ Показание ZI5AI2GT]] · [[Показание AFRD8SPW|↗ Показание AFRD8SPW]] · [[Показание P5JES2UM|↗ Показание P5JES2UM]] · [[Показание ZQSDDIQV|↗ Показание ZQSDDIQV]] · [↗ Фотография стенда  роутер ZyXEL и приёмн](zotero://select/library/items/7KF833DD) · ↩ упоминается: [[План презентации#План презентации (ЦУОС 2026)|План презентации › План презентации (ЦУОС 2026)]] ^c-232935

```python
    """Схема стенда: три передатчика, приёмник SDR, компьютер с детектором."""
    fig, ax = _fig()
    tx = [(4, "Роутер ZyXEL"), (38, "ESP32 CYD"), (72, "ESP32 dev. board")]
    for x, title in tx:
        _box(ax, x, 70, 26, 18, title)
    joint = (51, 56)
    for x, _ in tx:
        ax.plot([x + 13, joint[0]], [70, joint[1]], color=DARK, linewidth=1.4, zorder=2)
    _arrow(ax, joint, (51, 52))
    _box(ax, 36, 32, 30, 20, "HackRF One", fill="#ffffff")
    _arrow(ax, (51, 32), (51, 28))
    _box(ax, 36, 8, 30, 20, "ПК")
    return _save(fig, "fig_stend.png")


```

```python
def fig_methods():
```
↳ [[Wireless device identification with radiometric signatures#^uxhxnmqg-6-r2xbx5zp|↗ Brik 2008, с. 6]] · [[Deep One-Class Classification#^p5cb3pif-4-fi3batzx|↗ Ruff 2018, с. 4]] · [[Physical Layer-Based Device Fingerprinting for Wireless Security  From Theory to Practice#^4wi4s249-6-2zdp597x|↗ Zhang 2025, с. 6]] · ↩ упоминается: [[План презентации#План презентации (ЦУОС 2026)|План презентации › План презентации (ЦУОС 2026)]] ^c-03a3bc

```python
    """Принцип трёх одноклассовых методов: кадр → представление → оценка аномальности."""
    fig, ax = _fig(13.2, 7.2)
    panels = [
        ("PARADIS", ["Кадр", "5 признаков кадра", "Расстояние\nдо сигнатуры роутера",
                     "Сумма расстояний"], "свой кадр близок к сигнатуре"),
        ("Deep SVDD", ["Кадр", "Свёрточная сеть", "Точка\nна гиперсфере",
                       "Расстояние до центра"], "свой кадр близок к центру сферы"),
        ("Автоэнкодер", ["Кадр", "Кодер и декодер", "Восстановленный\nкадр",
                         "Ошибка восстановления"], "свой кадр восстанавливается точно"),
    ]
    bw, bh = 27.0, 11.0
    gap = 4.0
    for i, (name, steps, note) in enumerate(panels):
        x0 = 3.0 + i * 32.5
        ax.text(x0 + bw / 2, 93, name, ha="center", va="center", fontsize=15,
                fontfamily="Times New Roman", fontweight="bold", color=DARK)
        top = 78.0
        for j, step in enumerate(steps):
            y = top - j * (bh + gap) - bh
            _box(ax, x0, y, bw, bh, step, fill="#ffffff" if j == 3 else GREY, size=12)
            if j:
                y_prev = top - (j - 1) * (bh + gap) - bh          # низ верхнего блока
                _arrow(ax, (x0 + bw / 2, y_prev), (x0 + bw / 2, y + bh))  # верх нижнего
        ax.text(x0 + bw / 2, 16, note, ha="center", va="center", fontsize=11,
                fontfamily="Times New Roman", style="italic", color="#444444")
    return _save(fig, "fig_methods.png")


```

```python
def fig_results():
```
↳ [[Вывод W9ZVQNQF|↗ Вывод W9ZVQNQF]] · [[An introduction to ROC analysis#^343efdiu-8-em2j99s8|↗ Fawcett 2006, с. 8]] · ↩ упоминается: [[План презентации#План презентации (ЦУОС 2026)|План презентации › План презентации (ЦУОС 2026)]] ^c-ecdcc0

```python
    """AUC по трём методам: запись CYD (T1) и запись dev. board с обоими контролями (T2)."""
    fig, ax = plt.subplots(figsize=(12.8, 7.2))
    names = list(AUC_T2)
    x = range(len(names))
    width = 0.36
    t1 = [AUC_T1] * len(names)
    t2 = [AUC_T2[n] for n in names]
    b1 = ax.bar([i - width / 2 for i in x], t1, width, label="запись CYD (T1)",
                color=BLUE, edgecolor="black", linewidth=0.8)
    b2 = ax.bar([i + width / 2 for i in x], t2, width,
                label="запись dev. board, оба контроля (T2)", color=ORANGE,
                edgecolor="black", linewidth=0.8)
    for bars in (b1, b2):
        for bar in bars:
            ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 0.015,
                    f"{bar.get_height():.3f}".replace(".", ","), ha="center", va="bottom",
                    fontsize=12, fontfamily="Times New Roman")
    ax.axhline(0.5, color="#555555", linestyle="--", linewidth=1.0)
    ax.text(-0.45, 0.52, "0,5 — угадывание", ha="left", va="bottom",
            fontsize=11, fontfamily="Times New Roman", color="#555555")
    ax.set_xticks(list(x))
    ax.set_xticklabels(names, fontfamily="Times New Roman", fontsize=13)
    ax.set_ylim(0, 1.12)
    ax.set_ylabel("AUC", fontfamily="Times New Roman", fontsize=13)
    ax.tick_params(labelsize=11)
    for label in ax.get_yticklabels():
        label.set_fontfamily("Times New Roman")
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.grid(axis="y", linestyle=":", linewidth=0.7, color="#bbbbbb")
    ax.set_axisbelow(True)
    ax.legend(fontsize=12, prop={"family": "Times New Roman", "size": 12},
              loc="upper center", bbox_to_anchor=(0.5, -0.07), ncol=2, frameon=False)
    return _save(fig, "fig_results.png")


```

```python
def crop_photo():
```
↳ [↗ Фотография стенда  роутер ZyXEL и приёмн](zotero://select/library/items/7KF833DD) ^c-9840dd

```python
    """Кадр фотографии стенда: картон с роутером и приёмником, без ковра."""
    image = ImageOps.exif_transpose(Image.open(PHOTO_SRC))
    crop = image.crop((380, 880, 2680, 3340)).convert("RGB")
    crop.thumbnail((1500, 1500), Image.LANCZOS)
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / "photo_stend.jpg"
    crop.save(path, quality=92)
    data = path.read_bytes()
    return f"{path.name}: {path.stat().st_size} байт, SHA-256 {hashlib.sha256(data).hexdigest()}"


def main():
    lines = ["=== рисунки доклада ЦУОС 2026 ==="]
    for fn in (crop_photo, fig_stend, fig_methods, fig_results):
        lines.append(fn())
    lines.append(f"всего рисунков: {len(lines) - 1}")
    report = "\n".join(lines)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "figures_report.txt").write_text(report + "\n", encoding="utf-8")
    print(report)


if __name__ == "__main__":
    main()
```
