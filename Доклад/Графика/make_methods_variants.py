"""Два варианта рисунка «Принцип трёх методов» на реальных данных v4 (s1c1, запись dev. board).

A  — три панели: распределения оценок методов у роутера и ESP32 (реальные 3625 кадров).
Б+Г — композиция: реальные кадры (карточки с данными из frames_E3.csv) → три оценки → шкала.

Данные: Рабочая папка/verification/out/roc_v4_T2_s1c1.npz, frames_E3.csv.
Выход: variant_A_methods.png, variant_BG_methods.png (200 dpi, 16:9).
"""
import csv
import hashlib
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.font_manager as fm
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "Рабочая папка" / "verification" / "out"
HERE = Path(__file__).resolve().parent

for f in ("Carlito-Regular.ttf", "Carlito-Bold.ttf", "Carlito-Italic.ttf"):
    p = Path("/usr/share/fonts/truetype/crosextra") / f
    if p.exists():
        fm.fontManager.addfont(str(p))
plt.rcParams.update({"font.family": "Carlito", "font.size": 12,
                     "axes.edgecolor": "#888888", "axes.linewidth": 0.8})

ROUTER = "#2f5d8a"   # роутер
ATTACK = "#c0392b"   # ESP32
BLACK = "#1a1a1a"
GREY = "#8a8a8a"

NAMES = {"R_A": ("Признаки кадра", "PARADIS"), "R_B": ("Нейросеть-детектор", "Deep SVDD"),
         "R_C": ("Автоэнкодер", "ошибка восстановления")}


def auc(labels, scores):
    """AUC как вероятность, что кадр ESP32 получит оценку выше кадра роутера."""
    order = np.argsort(scores, kind="mergesort")
    ranks = np.empty(len(scores), float)
    ranks[order] = np.arange(1, len(scores) + 1)
    # средние ранги для совпадений
    _, inv, cnt = np.unique(scores, return_inverse=True, return_counts=True)
    sums = np.zeros(len(cnt))
    np.add.at(sums, inv, ranks)
    ranks = (sums / cnt)[inv]
    n1 = int((labels == 1).sum()); n0 = len(labels) - n1
    return (ranks[labels == 1].sum() - n1 * (n1 + 1) / 2) / (n1 * n0)


def load():
    d = np.load(OUT / "roc_v4_T2_s1c1.npz", allow_pickle=True)
    label = d["label"].astype(int)
    rows = [r for r in csv.DictReader(open(OUT / "frames_E3.csv", encoding="utf-8"))
            if r.get("fromds") in ("0", "1")]
    assert len(rows) == len(label), (len(rows), len(label))
    return label, {k: d[k].astype(float) for k in ("R_A", "R_B", "R_C")}, rows


def variant_a(label, scores):
    """Три панели: как оценка каждого метода разделяет кадры роутера и ESP32.

    Шкалы у методов разные, поэтому у каждой панели своя подпись оси X с единицами
    и направлением («больше — дальше от роутера»). По Y — доля кадров класса,
    она общая для всех панелей. Хвосты обрезаны по p1..p99, обрезка подписана.
    """
    specs = {
        "R_A": ("Признаки кадра",
                "оценка PARADIS, усл. ед.  →  дальше от роутера"),
        "R_B": ("Нейросеть-детектор",
                "расстояние до центра Deep SVDD, отн. ед.  →  дальше от роутера"),
        "R_C": ("Автоэнкодер",
                "ошибка восстановления кадра, MSE  →  больше ошибка"),
    }
    fig, axes = plt.subplots(1, 3, figsize=(13.6, 4.9))
    fig.subplots_adjust(left=0.06, right=0.99, top=0.80, bottom=0.19, wspace=0.28)
    for ax, key in zip(axes, ("R_A", "R_B", "R_C")):
        s = scores[key]
        lo, hi = np.percentile(s, [1, 99])
        inside0 = s[(label == 0) & (s >= lo) & (s <= hi)]
        inside1 = s[(label == 1) & (s >= lo) & (s <= hi)]
        bins = np.linspace(lo, hi, 26)
        ax.hist(inside0, bins=bins, weights=np.full(len(inside0), 1.0 / (label == 0).sum()),
                color=ROUTER, alpha=0.78, label="кадры роутера", edgecolor="none")
        ax.hist(inside1, bins=bins, weights=np.full(len(inside1), 1.0 / (label == 1).sum()),
                color=ATTACK, alpha=0.55, label="кадры ESP32", edgecolor="none")
        title, xlabel = specs[key]
        ax.set_title(title, fontsize=15, color=BLACK, pad=8, weight="bold")
        ax.set_xlabel(xlabel, fontsize=10.5, color="#333333", labelpad=7)
        ax.set_ylabel("доля кадров класса", fontsize=10.5, color="#333333", labelpad=6)
        ax.tick_params(axis="both", labelsize=8.5, colors="#555555")
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
        for cls, color in ((0, ROUTER), (1, ATTACK)):
            m = np.median(s[label == cls])
            if lo <= m <= hi:
                ax.axvline(m, color=color, linewidth=1.3, linestyle=(0, (4, 3)), alpha=0.95, zorder=5)
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper center", bbox_to_anchor=(0.5, 1.06),
               ncol=2, frameon=False, fontsize=12.5,
               title="штриховая линия — медиана класса", title_fontsize=9.5)
    fig.text(0.5, 0.012, "хвосты за пределами 1–99-го процентилей не показаны (74 кадра из 3625); "
                         "оценки первого из 10 обучений, запись dev. board",
             ha="center", fontsize=8.8, color="#777777")
    fig.savefig(HERE / "variant_A_methods.png", dpi=200, facecolor="white", bbox_inches="tight")
    plt.close(fig)


def variant_bg(label, scores, rows):
    fig = plt.figure(figsize=(13.2, 5.2))
    ax = fig.add_axes([0, 0, 1, 1]); ax.set_xlim(0, 100); ax.set_ylim(0, 100); ax.axis("off")

    i_router = int(np.where(label == 0)[0][0])
    i_attack = int(np.where(label == 1)[0][0])
    keys = ("R_A", "R_B", "R_C")

    # три «карточки кадров»: реальные данные из frames_E3.csv
    def frame_card(cx, cy, i, color, who):
        r = rows[i]
        ax.add_patch(FancyBboxPatch((cx - 10.5, cy - 6.2), 21, 12.4,
                                    boxstyle="round,pad=0.35", facecolor="#f7f8fa",
                                    edgecolor=color, linewidth=1.6))
        ax.text(cx, cy + 4.4, who, ha="center", va="center", fontsize=13, weight="bold", color=color)
        ax.text(cx, cy + 1.3, f"кадр №{r['a']}, {r['name'] or '?'}",
                ha="center", va="center", fontsize=10.5, color=BLACK)
        ax.text(cx, cy - 2.0, f"CFO {float(r['cfo_hz'])/1000:.1f} кГц,  мощность {float(r['power']):.0f}",
                ha="center", va="center", fontsize=9.5, color="#555555")

    frame_card(16, 88, i_router, ROUTER, "Роутер (настоящий)")
    frame_card(16, 45, i_attack, ATTACK, "ESP32 (чужой)")

    # оценки трёх методов для этих кадров
    ax.text(41, 96.5, "оценка каждого метода", ha="center", fontsize=11.5, color="#555555")
    for x, key in zip((41, 60, 79), keys):
        title, _ = NAMES[key]
        ax.text(x, 92.2, title, ha="center", va="center", fontsize=11, weight="bold", color=BLACK)
        for cy, i, c in ((88, i_router, ROUTER), (45, i_attack, ATTACK)):
            v = scores[key][i]
            ax.text(x, cy, f"{v:.3g}", ha="center", va="center", fontsize=19, color=c, weight="bold")
            ax.add_patch(FancyBboxPatch((x - 7, cy - 4.2), 14, 8.4,
                                        boxstyle="round,pad=0.25", facecolor="white",
                                        edgecolor="#d0d0d0", linewidth=1))
            ax.text(x, cy, f"{v:.3g}", ha="center", va="center", fontsize=19, color=c, weight="bold")

    # стрелки от карточки к оценкам (только для двух рядов, веер)
    for cy in (88, 45):
        for x in (41, 60, 79):
            ax.add_patch(FancyArrowPatch((27.3, cy), (x - 7.6, cy), arrowstyle="-|>",
                                         mutation_scale=13, linewidth=1.2, color="#777777",
                                         shrinkA=0, shrinkB=0))

    # вывод-шкала
    ax.add_patch(FancyBboxPatch((8, 12), 84, 13, boxstyle="round,pad=0.4",
                                facecolor="#fbfbfb", edgecolor="#bdbdbd", linewidth=1.2))
    ax.text(12, 23.3, "Вывод: чем дальше оценка от «роутера» — тем больше кадр похож на чужой.",
            ha="left", va="center", fontsize=12.5, color=BLACK, weight="bold")
    ax.text(12, 17.6, "У ESP32 оценки дальше по всем трём методам — но запас разный: "
                      "у автоэнкодера оценки почти совпадают.", ha="left", va="center",
            fontsize=10.5, color="#444444")

    fig.savefig(HERE / "variant_BG_methods.png", dpi=200, facecolor="white", bbox_inches="tight")
    plt.close(fig)


def main():
    label, scores, rows = load()
    variant_a(label, scores)
    variant_bg(label, scores, rows)
    for n in ("variant_A_methods.png", "variant_BG_methods.png"):
        p = HERE / n
        print(f"{n}: {p.stat().st_size} байт, SHA-256 {hashlib.sha256(p.read_bytes()).hexdigest()[:16]}")


if __name__ == "__main__":
    main()
