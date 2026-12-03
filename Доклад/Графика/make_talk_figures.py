"""Рисунки доклада ЦУОС 2026 (осень).

Стиль: «стикеры» — реальные фотографии устройств без фона, чёрные стрелки и подписи.
Подписи к рисункам на слайдах, не внутри рисунка. Внутри блоков — только названия.

Источники фотографий (все — свободные лицензии, файлы в stock/):
  router.png        — TP-Link WR841ND, CC BY 4.0, Florian838 (Wikimedia Commons);
  laptop2.png       — Lenovo ThinkPad X1, CC BY-SA 2.0, Intel Free Press;
  phone.png         — Sony Xperia XA2, CC BY-SA 4.0, Tiia Monto;
  esp32_sticker.png — ESP32 DevKit, CC0 (Wikimedia Commons), фон убран по белому;
  hackrf_sticker.png— HackRF One, public domain (Wikimedia Commons), фон убран по белому.
Реальные данные — панели из Рабочая папка/Images/3_dataset_check.png (записи R1/E1).

Запуск: ~/.venvs/cuos/bin/python make_talk_figures.py
"""
import hashlib
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.font_manager as fm
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch
from PIL import Image, ImageOps

HERE = Path(__file__).resolve().parent
STOCK = HERE / "stock"
WORK = HERE / "work"
OUT = HERE / "out"
VAULT = HERE.parent.parent / "Рабочая папка"
DPI = 200

for _f in ("Carlito-Regular.ttf", "Carlito-Bold.ttf", "Carlito-Italic.ttf"):
    fm.fontManager.addfont(f"/usr/share/fonts/truetype/crosextra/{_f}")
plt.rcParams.update({"font.family": "Carlito", "font.size": 13})

BLACK = "#111111"
GREY = "#111111"   # текст и линии — чёрные
BLUE = "#1f6fb4"
# цвета методов: одинаковые в таблице, столбцах и ROC-кривых
METHOD_COLORS = {
    "PARADIS": "#2f8f4e",       # зелёный: не путается с синим детектора
    "Deep SVDD": "#1f6fb4",
    "Автоэнкодер": "#e08a1e",
}
METHOD_LIGHT = {
    "PARADIS": "#d9ecdd",
    "Deep SVDD": "#d3e3f3",
    "Автоэнкодер": "#fae3c8",
}


def canvas(w_in, h_in):
    fig, ax = plt.subplots(figsize=(w_in, h_in))
    fig.subplots_adjust(0, 0, 1, 1)
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 100)
    ax.axis("off")
    return fig, ax


def sticker(ax, fig, path, cx, cy, w, label=None, label_dy=3.5, size=15):
    """Фото без фона по центру; возвращает (x0, x1, y0, y1) в единицах холста."""
    im = Image.open(path)
    iw, ih = im.size
    h = w * (ih / iw) * (fig.get_figwidth() / fig.get_figheight())
    x0, x1, y0, y1 = cx - w / 2, cx + w / 2, cy - h / 2, cy + h / 2
    ax.imshow(im, extent=[x0, x1, y0, y1], aspect="auto", zorder=3,
              interpolation="lanczos")
    if label:
        ax.text(cx, y0 - label_dy, label, ha="center", va="center", fontsize=size,
                color=BLACK, zorder=4)
    return x0, x1, y0, y1


def arrow(ax, p1, p2, style="-|>", lw=1.9):
    ax.add_patch(FancyArrowPatch(p1, p2, arrowstyle=style, mutation_scale=20,
                                 linewidth=lw, color=BLACK,
                                 shrinkA=0, shrinkB=0, zorder=2))


def save(fig, name, pad=0.02):
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / name
    fig.savefig(path, dpi=DPI, facecolor="white", bbox_inches="tight", pad_inches=pad)
    plt.close(fig)
    data = path.read_bytes()
    print(f"{name}: {path.stat().st_size} байт, SHA-256 {hashlib.sha256(data).hexdigest()}")


def fig_slide2():
    """Схема атаки: клиент — роутер — ESP32.

    Подписи устройств — над устройствами, пояснения — в свободных полосах,
    стрелки идут от края к краю, не пересекая подписей.
    """
    fig, ax = canvas(11.2, 6.4)
    # роутер сверху по центру
    rx0, rx1, ry0, ry1 = sticker(ax, fig, STOCK / "router.png", 54, 74, 22)
    ax.text(54, ry1 + 4, "роутер", ha="center", va="center", fontsize=15)
    # клиент слева снизу: ноутбук и телефон
    lx0, lx1, ly0, ly1 = sticker(ax, fig, STOCK / "laptop2.png", 22, 26, 30, "клиент")
    sticker(ax, fig, STOCK / "phone.png", 5.5, 40, 6.5, label_dy=2.5)
    # ESP32 справа снизу
    ex0, ex1, ey0, ey1 = sticker(ax, fig, STOCK / "esp32_sticker.png", 86, 30, 21, "ESP32")

    # нормальный обмен: от низа роутера к верху ноутбука
    arrow(ax, (rx0 + 8, ry0), (lx1 - 3, ly1), style="<|-|>")

    # поддельный кадр: от ESP32 к клиенту, ниже ноутбука
    arrow(ax, (ex0, 21), (lx1 + 1.5, 21))
    ax.text(57, 14.5, "поддельный кадр деаутентификации", fontsize=13.5,
            ha="center", va="center")
    save(fig, "fig_slide2.png")


def fig_slide3():
    """Один и тот же MAC-адрес у роутера и ESP32; IDS проверяет только его."""
    fig, ax = canvas(11.2, 6.0)
    # бейджик -> устройство -> стрелка в IDS, сверху вниз
    rx0, rx1, ry0, ry1 = sticker(ax, fig, STOCK / "router.png", 22, 70, 19, "роутер",
                                 label_dy=3.0)
    ex0, ex1, ey0, ey1 = sticker(ax, fig, STOCK / "esp32_sticker.png", 22, 26, 16, "ESP32",
                                 label_dy=3.0)
    mac = "28:28:5d:e0:6c:c6"
    for cy in (93, 6.0):
        ax.add_patch(FancyBboxPatch((5, cy - 3.2), 34, 6.4, boxstyle="round,pad=0.3",
                                    facecolor="#f4f4f4", edgecolor=GREY, linewidth=1.1,
                                    zorder=4))
        ax.text(22, cy, f"MAC {mac}", ha="center", va="center", fontsize=11.5,
                color=BLACK, zorder=5)

    # IDS справа
    ax.add_patch(FancyBboxPatch((68, 33), 27, 34, boxstyle="round,pad=0.5",
                                facecolor="white", edgecolor=BLACK, linewidth=1.7, zorder=3))
    ax.text(81.5, 50, "IDS", ha="center", va="center", fontsize=24, color=BLACK, zorder=4)

    arrow(ax, (rx1, 66), (68, 60))
    arrow(ax, (ex1, 31), (68, 39))
    ax.text(50, 53, "адрес совпал —", ha="center", va="center", fontsize=13)
    ax.text(50, 47.5, "оба кадра пропущены", ha="center", va="center", fontsize=13)
    save(fig, "fig_slide3.png")


def prepare_panels():
    """Вырезает панели из рисунка статьи 3_dataset_check.png (4 панели 2x2).

    Верхний ряд — амплитуды кадров роутера и ESP32, нижний — распределение мощности
    и IQ-диаграмма; это реальные записи R1/E1, тот же рисунок, что на весеннем слайде 7.
    """
    WORK.mkdir(parents=True, exist_ok=True)
    src = Image.open(VAULT / "Images/3_dataset_check.png").convert("RGB")
    w, h = src.size
    boxes = {
        "panel_amp_router": (0, 0, w // 2, h // 2),
        "panel_amp_esp32": (w // 2, 0, w, h // 2),
        "panel_power": (0, h // 2, w // 2, h),
        "panel_iq": (w // 2, h // 2, w, h),
    }
    for name, box in boxes.items():
        src.crop(box).save(WORK / f"{name}.png")


def fig_slide4():
    """Реальная IQ-диаграмма записи: облака роутера и ESP32 перекрываются."""
    im = Image.open(WORK / "panel_iq.png").convert("RGB")
    a = np.array(im)
    mask = a.min(axis=2) < 245          # всё, что не белый фон
    ys, xs = np.where(mask)
    im = im.crop((xs.min(), ys.min(), xs.max() + 1, ys.max() + 1))
    fig, ax = canvas(7.6, 5.3)
    ax.imshow(im, extent=[0, 100, 0, 100], aspect="auto", interpolation="lanczos")
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 100)
    save(fig, "fig_slide4.png")


def fig_slide5():
    """Схема стенда: роутер и ESP32 -> HackRF One -> компьютер."""
    fig, ax = canvas(7.6, 6.2)
    # подписи сверху у верхних устройств и снизу у нижних — стрелки идут в обходах
    rx0, rx1, ry0, ry1 = sticker(ax, fig, STOCK / "router.png", 18, 72, 21)
    ex0, ex1, ey0, ey1 = sticker(ax, fig, STOCK / "esp32_sticker.png", 17, 30, 18)
    hx0, hx1, hy0, hy1 = sticker(ax, fig, STOCK / "hackrf_sticker.png", 55, 55, 32)
    cx0, cx1, cy0, cy1 = sticker(ax, fig, STOCK / "laptop2.png", 87, 22, 22)
    ax.text(18, ry1 + 4, "роутер ZyXEL", ha="center", va="center", fontsize=15)
    ax.text(17, ey0 - 4, "ESP32", ha="center", va="center", fontsize=15)
    ax.text(55, hy1 + 4, "HackRF One", ha="center", va="center", fontsize=15)
    ax.text(87, cy0 - 4, "компьютер", ha="center", va="center", fontsize=15)
    arrow(ax, (rx1, 76), (hx0 + 2, 68))
    arrow(ax, (ex1, 34), (hx0 + 2, 46))
    arrow(ax, (hx0 + 16, hy0), (cx0 + 6, cy1))
    save(fig, "fig_slide5.png")


def fig_slide7():
    """AUC в записи dev. board с обоими контролями."""
    fig, ax = plt.subplots(figsize=(9.6, 4.5))
    fig.subplots_adjust(left=0.085, right=0.985, top=0.90, bottom=0.19)
    names = ["признаки\nкадра", "нейросеть-\nдетектор", "авто-\nэнкодер"]
    vals = [0.577, 0.902, 0.719]
    colors = [METHOD_COLORS["PARADIS"], METHOD_COLORS["Deep SVDD"],
              METHOD_COLORS["Автоэнкодер"]]
    bars = ax.bar(names, vals, width=0.58, color=colors, edgecolor=BLACK, linewidth=0.8)
    for b, v in zip(bars, vals):
        ax.text(b.get_x() + b.get_width() / 2, v + 0.02,
                f"{v:.3f}".replace(".", ","), ha="center", va="bottom", fontsize=16)
    ax.axhline(0.5, color=GREY, linestyle="--", linewidth=1.0)
    ax.set_ylim(0, 1.10)
    ax.set_ylabel("AUC", fontsize=14)
    ax.tick_params(labelsize=13.5)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.grid(axis="y", linestyle=":", linewidth=0.7, color="#bbbbbb")
    ax.set_axisbelow(True)
    save(fig, "fig_slide7.png")


def fig_slide8():
    """Реальные записи целиком: амплитуды кадров, мощность, IQ-диаграмма.

    Рисунок статьи (3_dataset_check.png, 1800x1200) обрезается по белому полю.
    """
    im = Image.open(VAULT / "Images/3_dataset_check.png").convert("RGB")
    a = np.array(im)
    mask = (a.min(axis=2) < 245)
    ys, xs = np.where(mask)
    im = im.crop((xs.min(), ys.min(), xs.max() + 1, ys.max() + 1))
    fig, ax = canvas(11.0, 7.3)
    ax.imshow(im, extent=[0, 100, 0, 100], aspect="auto", interpolation="lanczos")
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 100)
    save(fig, "fig_slide8.png")


def fig_roc():
    """ROC-кривые записи dev. board с обоими контролями по реальным оценкам.

    Оценки — Рабочая папка/verification/out/roc_v4_T2_s1c1.npz, первое из 10 обучений
    (тот же файл, по которому построен рисунок 1 статьи). AUC подписан на графике.
    """
    data = np.load(VAULT / "verification/out/roc_v4_T2_s1c1.npz", allow_pickle=True)
    y = data["label"].astype(int)
    series = [("Признаки кадра", "R_A", "-", METHOD_COLORS["PARADIS"]),
              ("Нейросеть-детектор", "R_B", "-", METHOD_COLORS["Deep SVDD"]),
              ("Автоэнкодер", "R_C", "-", METHOD_COLORS["Автоэнкодер"])]

    def curve(y, s):
        order = np.argsort(-s, kind="mergesort")
        y = y[order]
        tp = np.cumsum(y)
        fp = np.cumsum(1 - y)
        tpr = np.concatenate([[0], tp / tp[-1]])
        fpr = np.concatenate([[0], fp / fp[-1]])
        return fpr, tpr

    def auc(y, s):
        order = np.argsort(s, kind="mergesort")
        s, y = s[order], y[order]
        ranks = np.empty(len(s), float)
        i = 0
        while i < len(s):
            j = i
            while j + 1 < len(s) and s[j + 1] == s[i]:
                j += 1
            ranks[i:j + 1] = (i + j) / 2 + 1
            i = j + 1
        n1, n0 = y.sum(), (1 - y).sum()
        return (ranks[y == 1].sum() - n1 * (n1 + 1) / 2) / (n1 * n0)

    fig, ax = plt.subplots(figsize=(5.4, 4.6))
    fig.subplots_adjust(left=0.15, right=0.97, top=0.95, bottom=0.15)
    ax.plot([0, 1], [0, 1], color="#999999", linewidth=1.0, linestyle=(0, (4, 3)),
            label="угадывание")
    for name, key, ls, color in series:
        sc = data[key].astype(float)
        fpr, tpr = curve(y, sc)
        a = auc(y, sc)
        ax.plot(fpr, tpr, linestyle=ls, color=color, linewidth=2.0, label=name)
    ax.set_xlim(-0.01, 1.01)
    ax.set_ylim(-0.01, 1.01)
    ax.set_xlabel("доля ложных тревог", fontsize=12)
    ax.set_ylabel("доля обнаружений", fontsize=12)
    ax.tick_params(labelsize=11)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    ax.grid(linestyle=":", linewidth=0.6, color="#cccccc")
    ax.set_axisbelow(True)
    ax.legend(fontsize=10.5, loc="lower right", frameon=False)
    save(fig, "fig_roc.png")


def prepare_photo():
    """Фотография стенда: поворот в горизонталь и обрезка по содержимому."""
    src = ImageOps.exif_transpose(Image.open(STOCK / "photo_stend.jpg")).convert("RGB")
    im = src.rotate(90, expand=True)          # роутер слева снизу, как в весенней версии
    im.thumbnail((1600, 1600), Image.LANCZOS)
    im.save(OUT / "photo_stend.jpg", quality=92)


def main():
    prepare_panels()
    prepare_photo()
    for fn in (fig_slide2, fig_slide3, fig_slide4, fig_slide5, fig_slide7,
              fig_roc, fig_slide8):
        fn()


if __name__ == "__main__":
    main()
