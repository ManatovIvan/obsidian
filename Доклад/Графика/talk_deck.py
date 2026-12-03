"""Сборка презентации доклада ЦУОС 2026 (осень) из шаблона конференции.

Содержимое слайдов задано явно ниже и сверяется с планом
`Доклад/План презентации (2026-12-02).md`: заголовки слайдов должны совпадать.
Текст выступления берётся из `Доклад/Текст доклада.md` по меткам ^u… и кладётся
в заметки к слайдам. Рисунки — из `Доклад/Графика/out/` (make_talk_figures.py),
рисунок методик — `variant_A_methods.png`.

Шаблон конференции не переписывается: слайды добавляются в его макетах, поэтому
логотипы УрФУ и ИРИТ-РТФ, цветовая схема и формат 16:9 остаются шаблонными.
Шрифт — Calibri во всей презентации (решение автора, показание BM8EKG3U).

Запуск: ~/.venvs/cuos/bin/python talk_deck.py
"""
import hashlib
import re
from pathlib import Path

from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Cm, Emu, Pt

HERE = Path(__file__).resolve().parent
VAULT = HERE.parent.parent
PLAN = VAULT / "Доклад/План презентации (2026-12-02).md"
SPEECH = VAULT / "Доклад/Текст доклада.md"
FIGDIR = HERE / "out"
TEMPLATE = Path("/home/opencode/projects/cuos-work/zotero/Шаблон презентации.pptx")
OUT = HERE / "Презентация ЦУОС 2026.pptx"

FONT = "Calibri"
BLACK = RGBColor(0x11, 0x11, 0x11)
ACCENT = RGBColor(0x00, 0x70, 0xC0)      # синий шаблона и весенних слайдов
GREY = RGBColor(0x5A, 0x5A, 0x5A)
METHOD_LIGHT = {            # те же цвета, что в make_talk_figures.py
    "Признаки кадра": "d9ecdd",
    "Нейросеть-детектор": "d3e3f3",
    "Автоэнкодер": "fae3c8",
}

SLIDE_W = Cm(33.867)
SLIDE_H = Cm(19.05)
MARGIN = Cm(1.7)
TEXT_W = SLIDE_W - 2 * MARGIN
TITLE_TOP = Cm(2.95)                      # ниже линии и логотипа шаблона

# ---------------------------------------------------------------- содержимое
SLIDES = [
    {
        "num": 1,
        "title": "СЕТЕВАЯ БЕЗОПАСНОСТЬ: ОБНАРУЖЕНИЕ ПОДМЕНЫ ТОЧКИ ДОСТУПА WI-FI",
        "subtitle": "И. А. Манатов, Д. В. Куц",
        "speech": ["u0-1"],
    },
    {
        "num": 2,
        "title": "Почему в офисе нет Wi-Fi",
        "bullets": [
            "Служба информационной безопасности запрещает Wi-Fi: боятся атаки, "
            "для которой злоумышленнику даже не нужен доступ в офис",
            "Атака деаутентификации: злоумышленник от имени роутера даёт клиентам "
            "команду отключиться; стандарт не требует проверять отправителя "
            "такого кадра",
            "Достаточно ESP32 — платы размером с кредитную карту, менее 500 руб.",
        ],
        "image": "fig_slide2.png",
        "caption": "Атака деаутентификации: поддельный кадр разрывает "
                   "соединение клиента",
        "speech": ["u2-1"],
    },
    {
        "num": 3,
        "title": "Чужой бейджик",
        "bullets": [
            "В каждом кадре Wi-Fi указан MAC-адрес передатчика; атакующий "
            "вписывает в свои кадры адрес роутера",
            "MAC-адрес задаётся программно, а не аппаратно",
            "Обычные системы обнаружения вторжений доверяют MAC-адресу — "
            "поэтому подмену не видят",
        ],
        "image": "fig_slide3.png",
        "caption": "Подмена MAC-адреса: система обнаружения вторжений проверяет "
                   "адрес и пропускает оба кадра",
        "speech": ["u2-2"],
    },
    {
        "num": 4,
        "title": "Подпись, которую нельзя подделать",
        "bullets": [
            "Аппаратура передатчика вносит микроскопические искажения сигнала; "
            "они уникальны и программно не воспроизводятся",
            "Отпечаток измеряется пассивно на приёмнике и применим к уже "
            "выпущенным устройствам",
        ],
        "image": "fig_slide4.png",
        "caption": "IQ-диаграмма реальной записи: облака кадров роутера и ESP32 "
                   "похожи, но не совпадают",
        "speech": ["u3-1"],
    },
    {
        "num": 5,
        "title": "Как это записано",
        "bullets": [
            "Роутер ZyXEL, 13-й канал, 20 МГц; приёмник HackRF One, 2472 МГц",
            "Две платы ESP32: с экраном (CYD) и отладочная (dev. board)",
            "Записи: три без атаки — обучение, 5115 кадров роутера; две с атакой — "
            "проверка",
        ],
        "image": "fig_slide5.png",
        "caption": "Схема: роутер и ESP32 в эфире, приёмник HackRF One, "
                   "запись на компьютер",
        "photo": "photo_stend.jpg",
        "photo_caption": "Фотография стенда: роутер ZyXEL и приёмник HackRF One",
        "speech": ["u3-2"],
    },
    {
        "num": 6,
        "title": "Три способа заметить подделку",
        "bullets": [
            "Все три метода отвечают на один вопрос: насколько кадр не похож "
            "на кадры роутера",
        ],
        "image": "variant_A_methods.png",
        "caption": "Признаки кадра (PARADIS), нейросеть-детектор (Deep SVDD), "
                   "автоэнкодер — оценки на кадрах роутера и ESP32; "
                   "штрих — медиана класса",
        "speech": ["u3-3", "u3-4"],
    },
    {
        "num": 7,
        "title": "Что получилось",
        "table_title": "AUC, запись dev. board",
        "table": [
            ["Метод", "исходный", "сдвиг частоты снят", "уровень выровнен",
             "оба контроля"],
            ["Признаки кадра", "0,999", "0,597", "0,999", "0,577"],
            ["Нейросеть-детектор", "1,000", "0,940", "1,000", "0,902"],
            ["Автоэнкодер", "0,820", "0,822", "0,728", "0,719"],
        ],
        "image": "fig_slide7.png",
        "caption": "AUC, запись отладочной платы, среднее по 10 обучениям",
        "roc": "fig_roc.png",
        "roc_caption": "ROC-кривые того же варианта: одно из 10 обучений",
        "speech": ["u3-5"],
    },
    {
        "num": 8,
        "title": "Заключение",
        "text": [
            "Детектор, обученный только на кадрах роутера, отличил кадры двух плат "
            "ESP32. Различие сохранилось после снятия сдвига частоты и выравнивания "
            "уровня — оно не сводится к этим двум признакам.",
            "Дальше — записи со сменой положений: так можно отделить вклад платы "
            "от вклада места.",
        ],
        "image": "fig_slide8.png",
        "caption": "Реальные записи: амплитуды кадров, распределение мощности "
                   "и IQ-диаграмма",
        "speech": ["u4-1", "u4-2"],
    },
]


def speech_sections():
    """Текст выступления по слайдам: секция «## Слайд N» целиком, без служебных меток."""
    text = SPEECH.read_text(encoding="utf-8")
    out = {}
    for m in re.finditer(r"^## Слайд (\d+)\.[^\n]*\n(.*?)(?=^## Слайд |\Z)", text, re.S | re.M):
        body = re.sub(r"\[\[[^\]]+\]\]", "", m.group(2))
        body = re.sub(r"\^u[\w\-]+", "", body)
        # склеить строки внутри абзаца, пустую строку оставить разделителем
        paras = [re.sub(r"\s*\n\s*", " ", p).strip()
                 for p in re.split(r"\n\s*\n", body) if p.strip()]
        body = "\n\n".join(paras)
        out[int(m.group(1))] = body
    return out


def check_plan():
    """Заголовки слайдов в презентации должны совпадать с планом."""
    text = PLAN.read_text(encoding="utf-8")
    from_plan = {}
    for block in re.split(r"^## Слайд ", text, flags=re.M)[1:]:
        m = re.match(r"(\d+)\.", block)
        if not m:
            continue
        t = re.search(r"\*\*Заголовок:\*\*\s*(.+)", block)
        if t:
            from_plan[int(m.group(1))] = t.group(1).strip().strip("*").split("(")[0].strip()
    problems = []
    for data in SLIDES:
        plan_title = from_plan.get(data["num"])
        if plan_title and plan_title.upper() != data["title"].upper():
            problems.append(f"слайд {data['num']}: в плане «{plan_title}», "
                            f"в сборке «{data['title']}»")
    return problems


def fit_font(text, width_cm, start, minimum, max_lines=2):
    """Подбирает кегль так, чтобы заголовок уложился в width_cm за max_lines строк."""
    for size in range(start, minimum - 1, -1):
        char_w = size * 0.48 / 72 * 2.54      # средняя ширина знака Calibri
        per_line = width_cm / char_w
        lines, cur = 1, 0
        for word in text.split():
            need = len(word) + (1 if cur else 0)
            if cur + need > per_line:
                lines += 1
                cur = len(word)
            else:
                cur += need
        if lines <= max_lines:
            return size
    return minimum


def style_run(run, size, bold=False, color=BLACK, italic=False):
    run.font.name = FONT
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.italic = italic
    run.font.color.rgb = color
    rPr = run._r.get_or_add_rPr()
    ns = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
    for tag in ("latin", "ea", "cs"):
        el = rPr.find(f"{ns}{tag}")
        if el is None:
            from lxml import etree
            el = etree.SubElement(rPr, f"{ns}{tag}")
        el.set("typeface", FONT)


def add_text(slide, left, top, width, height, lines, size, bold=False,
             align=PP_ALIGN.LEFT, color=BLACK, spacing=8, line_spacing=0.95):
    box = slide.shapes.add_textbox(Emu(int(left)), Emu(int(top)), Emu(int(width)),
                                   Emu(int(height)))
    tf = box.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = MSO_ANCHOR.TOP
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    for i, line in enumerate(lines):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        p.space_after = Pt(spacing)
        p.line_spacing = line_spacing
        for part in re.split(r"(\*\*.+?\*\*)", line):
            if not part:
                continue
            strong = part.startswith("**") and part.endswith("**")
            run = p.add_run()
            run.text = part[2:-2] if strong else part
            style_run(run, size, bold=bold or strong, color=color)
    return box


def add_caption(slide, center_x, top, max_w, text):
    """Подпись под рисунком: по центру рисунка, ширина ограничена полями слайда."""
    width = min(max_w, TEXT_W)
    left = center_x - width / 2
    left = max(MARGIN, min(left, SLIDE_W - MARGIN - width))
    add_text(slide, left, top, width, Cm(1.0), [text], 13,
             align=PP_ALIGN.CENTER, color=BLACK)


def add_picture_fit(slide, path, top, max_w, max_h, left=None):
    with Image.open(path) as im:
        iw, ih = im.size
    width = max_w
    height = width * ih / iw
    if height > max_h:
        height = max_h
        width = height * iw / ih
    if left is None:
        left = (SLIDE_W - width) / 2
    pic = slide.shapes.add_picture(str(path), Emu(int(left)), Emu(int(top)),
                                   width=Emu(int(width)), height=Emu(int(height)))
    return pic, int(width), int(height)


def set_title(slide, text, size=30):
    title = slide.shapes.title
    title.text_frame.text = text
    size = fit_font(text, 29.8, start=size, minimum=22, max_lines=2)
    for para in title.text_frame.paragraphs:
        para.alignment = PP_ALIGN.LEFT
        para.line_spacing = 0.92
        for run in para.runs:
            style_run(run, size, bold=True, color=ACCENT)
    tf = title.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_top = tf.margin_bottom = 0
    title.left, title.top = Emu(MARGIN), Emu(TITLE_TOP)
    title.width = Emu(TEXT_W)
    char_w = size * 0.48 / 72 * 2.54
    lines = max(1, int(len(text) / (29.8 / char_w)) + 1)
    title.height = Emu(int(Cm(0.66 * lines * size / 30 + 0.45)))
    return title.top + title.height


def add_table(slide, rows, top, size=15, total_w=None, left=None):
    n_rows, n_cols = len(rows), len(rows[0])
    total_w = total_w or Cm(29.4)
    height = Cm(1.0) * n_rows
    if left is None:
        left = (SLIDE_W - total_w) / 2
    shape = slide.shapes.add_table(n_rows, n_cols, Emu(int(left)),
                                   Emu(int(top)), Emu(int(total_w)), Emu(int(height)))
    table = shape.table
    first = int(total_w * 0.28)
    widths = [first] + [int((total_w - first) / (n_cols - 1))] * (n_cols - 1)
    for i, w in enumerate(widths):
        table.columns[i].width = Emu(int(w))
    for r, row in enumerate(rows):
        table.rows[r].height = Cm(1.0)
        for c, value in enumerate(row):
            cell = table.cell(r, c)
            cell.text = value
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            cell.margin_left = cell.margin_right = Cm(0.12)
            cell.margin_top = cell.margin_bottom = Cm(0.02)
            for para in cell.text_frame.paragraphs:
                para.alignment = PP_ALIGN.LEFT if c == 0 else PP_ALIGN.CENTER
                for run in para.runs:
                    style_run(run, size, bold=(r == 0))
    # строки методов — своим цветом, как столбцы диаграммы и кривые на ROC
    for r, row in enumerate(rows[1:], start=1):
        fill = METHOD_LIGHT.get(row[0])
        if not fill:
            continue
        for c in range(n_cols):
            cell = table.cell(r, c)
            cell.fill.solid()
            cell.fill.fore_color.rgb = RGBColor.from_string(fill)
    # строка заголовка — светлая, текст чёрный, как и весь остальной текст
    for c in range(n_cols):
        cell = table.cell(0, c)
        cell.fill.solid()
        cell.fill.fore_color.rgb = RGBColor(0xC9, 0xDC, 0xEF)
    return height


def main():
    problems = check_plan()
    if problems:
        raise SystemExit("расхождение с планом:\n  " + "\n  ".join(problems))

    speech = speech_sections()
    prs = Presentation(str(TEMPLATE))
    sldIdLst = prs.slides._sldIdLst
    for sldId in list(sldIdLst):
        rId = sldId.get("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id")
        prs.part.drop_rel(rId)
        sldIdLst.remove(sldId)

    title_layout = prs.slide_layouts[0]
    title_only = prs.slide_layouts[5]

    for data in SLIDES:
        if data["num"] == 1:
            slide = prs.slides.add_slide(title_layout)
            # у шаблона на титуле два поля-заглушки («Тема презентации», «Автор»);
            # оба заменяются собственными рамками, иначе остаётся «Click to add text»
            for ph in list(slide.placeholders):
                ph._element.getparent().remove(ph._element)
            size = fit_font(data["title"], 22.2, start=38, minimum=26, max_lines=3)
            add_text(slide, Cm(8.1), Cm(4.7), Cm(22.4), Cm(4.8), [data["title"]],
                     size, bold=True, color=ACCENT, line_spacing=0.95)
            add_text(slide, Cm(8.1), Cm(11.6), Cm(22.4), Cm(1.5),
                     [data["subtitle"]], 20)
            slide.notes_slide.notes_text_frame.text = speech.get(data["num"], "")
            continue

        slide = prs.slides.add_slide(title_only)
        title_bottom = set_title(slide, data["title"])
        top = title_bottom + Cm(0.45)
        caption_h = Cm(1.15) if data.get("caption") else Cm(0)
        img_path = FIGDIR / data["image"] if data.get("image") else None
        has_img = bool(img_path and img_path.exists())

        if "table" in data:
            # таблица справа вверху, рядом с заголовком; ниже — гистограмма AUC и ROC
            tbl_w = Cm(18.6)
            tbl_left = SLIDE_W - MARGIN - tbl_w
            add_table(slide, data["table"], Cm(3.05), size=13,
                      total_w=tbl_w, left=tbl_left)
            img_top = Cm(7.2)
            max_h = SLIDE_H - img_top - Cm(1.15)
            gap = Cm(0.7)
            with Image.open(img_path) as im:
                r1 = im.size[0] / im.size[1]
            with Image.open(FIGDIR / data["roc"]) as im:
                r2 = im.size[0] / im.size[1]
            h = min(max_h, int((TEXT_W - gap) / (r1 + r2)))
            w1, w2 = int(h * r1), int(h * r2)
            left = MARGIN
            add_picture_fit(slide, img_path, img_top, w1, h, left=left)
            add_picture_fit(slide, FIGDIR / data["roc"], img_top, w2, h,
                            left=left + w1 + gap)
            add_caption(slide, left + w1 / 2, img_top + h + Cm(0.05), w1,
                        data["caption"])
            add_caption(slide, left + w1 + gap + w2 / 2, img_top + h + Cm(0.05),
                        w2, data["roc_caption"])

        elif "text" in data:
            # заключение: текст слева, рисунок справа
            text_w = Cm(14.6)
            add_text(slide, MARGIN, top, text_w, Cm(13.0), data["text"], 17,
                     align=PP_ALIGN.JUSTIFY, spacing=12)
            if has_img:
                left = MARGIN + text_w + Cm(0.7)
                pic_w = SLIDE_W - left - MARGIN
                max_h = SLIDE_H - top - caption_h - Cm(0.6)
                pic, w, h = add_picture_fit(slide, img_path, top, pic_w, max_h,
                                            left=left)
                if data.get("caption"):
                    add_caption(slide, left + pic_w / 2, top + h + Cm(0.08),
                                pic_w, data["caption"])

        elif has_img and len(data["bullets"]) == 1:
            # один пункт — текст сверху, рисунок во всю ширину под ним
            add_text(slide, MARGIN, top, TEXT_W, Cm(2.2), data["bullets"], 18,
                     spacing=10)
            img_top = top + Cm(2.35)
            max_h = SLIDE_H - img_top - caption_h - Cm(0.55)
            pic, w, h = add_picture_fit(slide, img_path, img_top, TEXT_W, max_h)
            if data.get("caption"):
                    add_caption(slide, SLIDE_W / 2, img_top + h + Cm(0.08), w,
                                data["caption"])

        elif data.get("photo"):
            # текст над картинками, схема и горизонтальная фотография — рядом
            add_text(slide, MARGIN, top, TEXT_W, Cm(2.7), data["bullets"], 14,
                     spacing=5)
            img_top = top + Cm(2.8)
            max_h = SLIDE_H - img_top - Cm(1.25)
            gap = Cm(0.8)
            # сначала схема, потом фото; обе одинаковой высоты, по центру
            with Image.open(img_path) as im:
                r1 = im.size[0] / im.size[1]
            with Image.open(FIGDIR / data["photo"]) as im:
                r2 = im.size[0] / im.size[1]
            h = min(max_h, int((TEXT_W - gap) / (r1 + r2)))
            w1, w2 = int(h * r1), int(h * r2)
            total = w1 + w2 + gap
            left = int((SLIDE_W - total) / 2)
            add_picture_fit(slide, img_path, img_top, w1, h, left=left)
            add_picture_fit(slide, FIGDIR / data["photo"], img_top, w2, h,
                            left=left + w1 + gap)
            add_caption(slide, left + w1 / 2, img_top + h + Cm(0.05), w1,
                        data["caption"])
            add_caption(slide, left + w1 + gap + w2 / 2, img_top + h + Cm(0.05),
                        w2, data["photo_caption"])

        elif has_img:
            # пункты слева, рисунок справа
            text_w = Cm(11.8)
            size = 17 if len(data["bullets"]) <= 2 else 16
            add_text(slide, MARGIN, top, text_w, Cm(12.5), data["bullets"], size,
                     spacing=12)
            left = MARGIN + text_w + Cm(0.6)
            pic_w = SLIDE_W - left - MARGIN
            max_h = SLIDE_H - top - caption_h - Cm(0.6)
            pic, w, h = add_picture_fit(slide, img_path, top, pic_w, max_h, left=left)
            if data.get("caption"):
                add_caption(slide, left + pic_w / 2, top + h + Cm(0.08),
                            pic_w, data["caption"])

        slide.notes_slide.notes_text_frame.text = speech.get(data["num"], "")

    OUT.parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(OUT))
    raw = OUT.read_bytes()
    print(f"презентация: {OUT} ({len(raw)} байт, SHA-256 {hashlib.sha256(raw).hexdigest()})")
    print(f"слайдов: {len(prs.slides)}")


if __name__ == "__main__":
    main()
