# Код talk_deck.py

Сгенерировано obsidian_export.py — не править вручную.

Модуль в целом: [[Показание C2BMD93T|↗ Показание C2BMD93T]] · [[Показание E457KSPC|↗ Показание E457KSPC]] · [↗ II Международная научно-практическая кон](zotero://select/library/items/PRQFS4J2) · [↗ Шаблон презентации ЦУОС 2026 (УрФУ, ИРИТ](zotero://select/library/items/5N6F4V4C)

```python
"""Сборка презентации доклада ЦУОС 2026 из шаблона конференции.

Текст слайдов, графика и ссылки на родителей берутся из хранилища Obsidian:
  Доклад/План презентации.md   — что на слайде (заголовок, пункты, таблица, файл графики);
  Доклад/Текст доклада.md       — фрагменты речи, которые кладутся в заметки к слайдам;
  Доказательства/Код/…         — код, которым построены рисунки (через файл плана).

Шаблон конференции не переписывается: добавляются слайды в его макетах, поэтому
логотипы УрФУ и ИРИТ-РТФ, цветовая схема и размер слайда остаются шаблонными.
"""
import hashlib
import re
from pathlib import Path

from pptx import Presentation
from pptx.util import Cm, Pt
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN

VAULT = Path("/Users/igr/obsidian")
```

```python
PLAN = VAULT / "Доклад/План презентации.md"
```
↳ [[Показание E457KSPC|↗ Показание E457KSPC]] ^c-7ed707

```python
SPEECH = VAULT / "Доклад/Текст доклада.md"
```
↳ [[Показание E457KSPC|↗ Показание E457KSPC]] ^c-46df2c

```python
TEMPLATE = Path("/Users/igr/Downloads/Шаблон презентации.pptx")
```
↳ [↗ Шаблон презентации ЦУОС 2026 (УрФУ, ИРИТ](zotero://select/library/items/5N6F4V4C) · [[Показание C2BMD93T|↗ Показание C2BMD93T]] · ↩ упоминается: [[План презентации#План презентации (ЦУОС 2026)|План презентации › План презентации (ЦУОС 2026)]] ^c-ac12df

```python
FIGDIR = Path("/Users/igr/.minimax/work/out/talk")
ARTICLE_FIG = VAULT / "Статья/Рисунок 1.png"
```

```python
OUT = Path("/Users/igr/.minimax/work/out/talk/Презентация ЦУОС 2026.pptx")
```
↳ [[Показание E457KSPC|↗ Показание E457KSPC]] ^c-d1850a

```python

FONT = "Times New Roman"
BLACK = RGBColor(0, 0, 0)


def parse_plan():
    text = PLAN.read_text(encoding="utf-8")
    slides = []
    for block in re.split(r"^### ", text, flags=re.M)[1:]:
        head, rest = block.split("\n", 1)
        m = re.match(r"Слайд (\d+)\.\s*(.*?)(?:\s*\^s\d+)?\s*$", head.strip())
        if not m:
            continue
        num, name = int(m.group(1)), m.group(2).strip()

        def field(key):
            mm = re.search(rf"\*\*{key}:\*\*\s*(.+?)(?=\n\*\*[А-Яа-я]|\n\*\*Таблица|\n\n|\Z)",
                           rest, re.S)
            return mm.group(1).strip() if mm else ""

        bullets = []
        bm = re.search(r"\*\*Пункты:\*\*\n(.*?)(?=\n\*\*|\n\n|\Z)", rest, re.S)
        if bm:
            bullets = [re.sub(r"^[-*]\s*", "", l).strip()
                       for l in bm.group(1).splitlines() if l.strip().startswith(("-", "*"))]
        table = []
        tm = re.search(r"\*\*(Таблица.*?)\*\*\n\n(\|.*?)(?=\n\*\*|\n\n|\Z)", rest, re.S)
        table_title = ""
        if tm:
            table_title = tm.group(1)
            rows = [l.strip() for l in tm.group(2).splitlines() if l.strip().startswith("|")]
            table = [[c.strip() for c in r.strip("|").split("|")] for r in rows
                     if not re.fullmatch(r"\|[\s:\-|]+\|", r)]
        graphics = field("Графика")
        image = ""
        head = graphics.split(" — ")[0].strip()
        if re.search(r"\.(png|jpg|jpeg)$", head, re.I):
            image = head
        caption = graphics[len(image):].lstrip(" —-") if image else graphics
        caption = re.sub(r"\[\[[^\]]+\]\]", "", caption).strip(" ·")
        caption = re.sub(r"\([\s·]*\)", "", caption).strip(" ·")
        speech = field("Текст выступления")
        # фотография рядом со схемой
        photo_line = field("Фото")
        photo, photo_caption = "", ""
        if photo_line:
            head = photo_line.split(" — ")[0].strip()
            if re.search(r"\.(png|jpg|jpeg)$", head, re.I):
                photo = head
                photo_caption = photo_line[len(photo):].lstrip(" —-")
                photo_caption = re.sub(r"\[\[[^\]]+\]\]", "", photo_caption).strip(" ·")
                photo_caption = re.sub(r"\([\s·]*\)", "", photo_caption).strip(" ·")
        # абзацный текст вместо пунктов
        text_paras = []
        tm2 = re.search(r"\*\*Текст:\*\*\n(.*?)(?=\n\*\*[А-Яа-я]|\Z)", rest, re.S)
        if tm2:
            text_paras = [p.strip() for p in tm2.group(1).split("\n\n") if p.strip()]
        width_field = field("Ширина графики")
        try:
            image_width = float(width_field.replace(",", ".").replace(" см", "").strip())
        except ValueError:
            image_width = 29.9
        slides.append({
            "num": num, "name": name,
            "title": field("Заголовок"), "subtitle": field("Подзаголовок"),
            "bullets": bullets, "table_title": table_title, "table": table,
            "image": image, "caption": caption, "speech": speech,
            "photo": photo, "photo_caption": photo_caption,
            "text": text_paras, "image_width": image_width,
        })
    return slides


def speech_paragraphs():
    text = SPEECH.read_text(encoding="utf-8")
    out = {}
    for para in text.split("\n\n"):
        for lm in re.finditer(r"\^(u[\w\-]+)", para):
            body = re.sub(r"\[\[[^\]]+\]\]", "", para)
            body = re.sub(r"\s+", " ", body).strip()
            out[lm.group(1)] = body
    return out


def add_textbox(slide, left, top, width, height, lines, size, bold=False,
                align=PP_ALIGN.JUSTIFY):
    """Текстовый блок; **фрагмент** внутри строки рисуется полужирным."""
    box = slide.shapes.add_textbox(left, top, width, height)
    tf = box.text_frame
    tf.word_wrap = True
    for i, line in enumerate(lines):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        p.space_after = Pt(4)
        for part in re.split(r"(\*\*.+?\*\*)", line):
            if not part:
                continue
            strong = part.startswith("**") and part.endswith("**")
            run = p.add_run()
            run.text = part[2:-2] if strong else part
            run.font.name = FONT
            run.font.size = Pt(size)
            run.font.bold = bold or strong
            run.font.color.rgb = BLACK
    return box


def fit_picture(slide, path, top, max_w, max_h, left=None):
    from PIL import Image  # Pillow идёт вместе с matplotlib
    with Image.open(path) as im:
        w, h = im.size
    ratio = w / h
    width = max_w
    height = int(width / ratio)
    if height > max_h:
        height = max_h
        width = int(height * ratio)
    if left is None:
        left = int((Cm(33.87) - width) / 2)
    slide.shapes.add_picture(str(path), left, top, width=width, height=height)
    return height, width


def main():
    slides = parse_plan()
    speech = speech_paragraphs()
    prs = Presentation(str(TEMPLATE))

    # удаляем образцовые слайды шаблона (мастер, макеты и логотипы остаются)
    sldIdLst = prs.slides._sldIdLst
    for sldId in list(sldIdLst):
        rId = sldId.get(
            "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id")
        prs.part.drop_rel(rId)
        sldIdLst.remove(sldId)

    title_layout = prs.slide_layouts[0]
    title_only = prs.slide_layouts[5]

    for data in slides:
        if data["num"] == 1:
            slide = prs.slides.add_slide(title_layout)
            slide.placeholders[0].text_frame.text = data["title"]
            slide.placeholders[1].text_frame.text = data["subtitle"]
            for ph in slide.placeholders:
                if ph.placeholder_format.idx in (0, 1):
                    for para in ph.text_frame.paragraphs:
                        for run in para.runs:
                            run.font.name = FONT
                            run.font.color.rgb = BLACK
            continue

        slide = prs.slides.add_slide(title_only)
        title = slide.placeholders[0]
        title.text_frame.text = data["title"]
        for para in title.text_frame.paragraphs:
            for run in para.runs:
                run.font.name = FONT
                run.font.color.rgb = BLACK
                run.font.size = Pt(28)
        # размеры задаются оба: унаследованный плейсхолдер без явной ширины
        # получает ширину 0 и заголовок не виден
        layout_title = title_only.placeholders[0]
        title.left, title.top = layout_title.left, layout_title.top
        title.width, title.height = layout_title.width, Cm(2.6)

        top = Cm(4.6)
        bullets = []
        for b in data["bullets"]:
            clean = re.sub(r"\[\[[^\]]+\]\]", "", b).strip()
            clean = re.sub(r"\([\s·]*\)", "", clean).strip()
            if len(clean) > 12:
                bullets.append(clean)
        if data["text"]:
            # абзацный текст: заключение и подобные слайды
            paras = []
            for p in data["text"]:
                clean = re.sub(r"\[\[[^\]]+\]\]", "", p).strip()
                clean = re.sub(r"\([\s·]*\)", "", clean).strip()
                if clean:
                    paras.append(clean)
            lines = sum(max(1, -(-len(p) // 105)) for p in paras)
            add_textbox(slide, Cm(2.0), top, Cm(29.9), Cm(0.9 * lines + 0.6), paras, 17)
            top = top + Cm(0.9 * lines + 1.0)
        elif bullets:
            lines = sum(max(1, -(-len(b) // 95)) for b in bullets)
            size = 16 if lines > 6 else 18
            height = Cm(0.62 * lines + 0.3)
            add_textbox(slide, Cm(2.0), top, Cm(29.9), height, bullets, size)
            top = top + height + Cm(0.3)
        if data["table"]:
            rows, cols = len(data["table"]), len(data["table"][0])
            add_textbox(slide, Cm(2.0), top, Cm(29.9), Cm(0.8),
                        [data["table_title"]], 12, bold=True, align=PP_ALIGN.CENTER)
            table_top = top + Cm(0.9)
            shape = slide.shapes.add_table(rows, cols, Cm(2.0), table_top, Cm(29.9),
                                           Cm(0.8) * rows)
            table = shape.table
            for r, row in enumerate(data["table"]):
                for c, value in enumerate(row):
                    cell = table.cell(r, c)
                    cell.text = value
                    for para in cell.text_frame.paragraphs:
                        para.alignment = PP_ALIGN.CENTER
                        for run in para.runs:
                            run.font.name = FONT
                            run.font.size = Pt(11)
            top = table_top + Cm(0.8 * rows + 0.4)
        image_path = None
        if data["image"]:
            candidate = FIGDIR / data["image"]
            if candidate.exists():
                image_path = candidate
            elif ARTICLE_FIG.name == data["image"]:
                image_path = ARTICLE_FIG
        photo_path = None
        if data["photo"]:
            candidate = FIGDIR / data["photo"]
            if candidate.exists():
                photo_path = candidate
        if image_path and photo_path:
            # схема слева, фотография справа; подписи — на одной линии под картинками
            max_h = int(Cm(18.0) - top)
            h1, w1 = fit_picture(slide, image_path, top, Cm(19.5), max_h, left=Cm(1.6))
            h2, w2 = fit_picture(slide, photo_path, top, Cm(11.0), max_h, left=Cm(21.6))
            cap_top = top + max(h1, h2) + Cm(0.2)
            add_textbox(slide, Cm(1.6), cap_top, Cm(19.5), Cm(1.0),
                        [data["caption"]], 13, align=PP_ALIGN.CENTER)
            add_textbox(slide, Cm(21.6), cap_top, Cm(11.0), Cm(1.0),
                        [data["photo_caption"]], 13, align=PP_ALIGN.CENTER)
        elif image_path:
            max_h = int(Cm(18.4) - top - Cm(1.2))
            width = Cm(data["image_width"])
            height, w = fit_picture(slide, image_path, top, width, max_h)
            left = int((Cm(33.87) - w) / 2)
            # подпись к рисунку — отдельной строкой на слайде, не внутри рисунка
            add_textbox(slide, left, top + height + Cm(0.15), w, Cm(1.0),
                        [data["caption"]], 13, align=PP_ALIGN.CENTER)

        note_lines = []
        for lab in re.findall(r"\^(u[\w\-]+)", data["speech"]):
            if lab in speech:
                note_lines.append(speech[lab])
        if note_lines:
            slide.notes_slide.notes_text_frame.text = "\n\n".join(note_lines)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(OUT))
    data = OUT.read_bytes()
    print(f"презентация: {OUT} ({len(data)} байт, SHA-256 {hashlib.sha256(data).hexdigest()})")
    print(f"слайдов: {len(prs.slides)}")


if __name__ == "__main__":
    main()
```
