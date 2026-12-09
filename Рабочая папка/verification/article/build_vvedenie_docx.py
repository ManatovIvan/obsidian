"""Сборка .docx введения ВКР из заметки «Диплом/Введение (черновик).md».

Оформление — ГОСТ 7.32-2017 и методичка УрФУ 2023: поля 30/15/20/20 мм,
Times New Roman 14 пт, интервал 1,5, отступ 1,25 см, выравнивание по ширине,
номера страниц в нижнем колонтитуле по центру.

Ссылки хранилища [[Заметка#^якорь|↗ подпись]] и прямые ссылки Zotero превращаются
в номера [N] по порядку первого упоминания; в конце собирается рабочий список
источников из снимка Zotero. Нумерация рабочая: при сборке рукописи список
пересобирается по ГОСТ Р 7.0.100–2018.

Запуск: python build_vvedenie_docx.py <вход.md> <выход.docx> [корень хранилища]
"""
import datetime
import json
import re
import sys
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH as AL, WD_BREAK
from docx.shared import Pt, Mm, Cm
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

COMB = re.compile(
    r"\[\[([^\]|#]+)(?:#[^\]|]+)?(?:\|([^\]]+))?\]\]"
    r"|\[↗ ([^\]]+)\]\((zotero://[^)]+)\)"
)
KEY_IN_NOTE = re.compile(r"(?:items/|\[)([A-Z0-9]{8})")

# в конечной компиляции список источников — только научные публикации и стандарты;
# показания автора, планы и служебные документы остаются связями в Obsidian
ALLOWED = {"journalArticle", "conferencePaper", "preprint", "book", "standard", "report"}


def initials(first: str) -> str:
    return "".join(p[0] + "." for p in first.replace("-", " ").split() if p)


def fmt_authors(d: dict) -> str:
    names = []
    for c in d.get("creators", []):
        if c.get("lastName"):
            names.append(f"{c['lastName']}, {initials(c.get('firstName', ''))}".strip(", "))
        elif c.get("name"):
            names.append(c["name"])
    if not names:
        return ""
    if len(names) > 3:
        return names[0] + " [и др.]"
    return ", ".join(names)


def dot(s: str) -> str:
    return s if not s or s.endswith(".") else s + "."


def fmt_item(d: dict) -> str:
    """Библиографическая запись из метаданных Zotero (рабочий вариант, близко к ГОСТ)."""
    au = fmt_authors(d)
    title = (d.get("title") or "").strip()
    year = (d.get("date") or "")[:4]
    head = f"{dot(au)} {title}" if au else title
    t = d.get("itemType")
    if t == "journalArticle":
        src = d.get("publicationTitle") or ""
        s = f"{head} // {src}" if src else head
        vol, issue, pages = d.get("volume"), d.get("issue"), d.get("pages")
        tail = year
        if vol:
            tail += f". Т. {vol}"
        if issue:
            tail += f", № {issue}"
        if pages:
            tail += f". С. {pages.replace('-', '–')}"
        return f"{s}. {tail}." if tail else s + "."
    if t == "conferencePaper":
        src = d.get("proceedingsTitle") or d.get("conferenceName") or ""
        s = f"{head} // {src}" if src else head
        place, pub = d.get("place"), d.get("publisher")
        loc = ": ".join(x for x in (place, pub) if x)
        tail = ", ".join(x for x in (loc, year) if x)
        pages = d.get("pages")
        if pages:
            tail += f". С. {pages.replace('-', '–')}"
        return f"{s}. {tail}." if tail else s + "."
    if t == "preprint":
        repo = d.get("repository") or "arXiv"
        aid = d.get("archiveID") or ""
        if aid.lower().startswith("arxiv:"):
            return f"{head}. {aid}, {year}."
        return f"{head}. {repo}: {aid}, {year}."
    if t == "standard":
        num = d.get("number")
        s = head
        if num and num not in title:
            s += f". {num}"
        return f"{s}. {year}." if year else s + "."
    if t == "book":
        place, pub = d.get("place") or "", d.get("publisher") or ""
        loc = ": ".join(x for x in (place, pub) if x)
        s = f"{head}. {loc}, {year}."
        n = d.get("numPages")
        if n:
            s += f" {n} с."
        return s
    if t == "webpage":
        url, acc = d.get("url") or "", d.get("accessDate") or ""
        s = head + (f". {year}" if year else "") + "."
        if url:
            s += f" URL: {url}"
        if acc:
            s += f" (дата обращения: {acc})."
        return s
    if t in ("document", "manuscript"):
        return f"{head}. {year}." if year else f"{head}."
    return f"{head}. {year}."


def load_items(vault: Path) -> dict:
    snaps = sorted((vault / "Рабочая папка" / "verification" / "out").glob("zotero_backup_*.json"))
    if not snaps:
        return {}
    return {d["key"]: d for d in json.loads(snaps[-1].read_text())["items"]}


def key_for_note(note: str, vault: Path, items: dict) -> str | None:
    for p in vault.rglob(note + ".md"):
        k = KEY_IN_NOTE.search(p.read_text(errors="ignore"))
        if k and k.group(1) in items:
            return k.group(1)
    return None


def blocks(body: str):
    """Абзацы и пункты списков: пустая строка или начало пункта разделяют блоки."""
    buf = []

    def flush():
        if buf:
            text = " ".join(buf)
            buf.clear()
            return text
        return None

    for line in body.splitlines():
        s = line.strip()
        if not s:
            t = flush()
            if t:
                yield t
        elif re.match(r"^(\d+[.)]|-)\s", s):
            t = flush()
            if t:
                yield t
            yield s
        else:
            buf.append(s)
    t = flush()
    if t:
        yield t


def main(src: Path, out: Path, vault: Path) -> None:
    md = src.read_text(encoding="utf-8")
    body = md.split("\n", 1)[1] if md.startswith("# ") else md
    items = load_items(vault)

    order: list[tuple[str, str | None]] = []
    numbers: dict[str, int] = {}

    def number_for(label: str, key: str | None) -> int:
        if label not in numbers:
            numbers[label] = len(order) + 1
            order.append((label, key))
        return numbers[label]

    def sub(text: str) -> str:
        def cite(label: str, key: str | None) -> str:
            if not key or key not in items or items[key].get("itemType") not in ALLOWED:
                return ""
            return f"[{number_for(label, key)}]"

        def repl(m):
            if m.group(1):          # wiki-ссылка
                note = m.group(1).strip()
                return cite(note, key_for_note(note, vault, items))
            key = m.group(4).rsplit("/", 1)[-1]   # прямая ссылка Zotero
            d = items.get(key, {})
            label = d.get("shortTitle") or d.get("title") or m.group(3)
            return cite(label, key)

        text = COMB.sub(repl, text)
        text = re.sub(r"\s+([,.;:])", r"\1", text)
        text = re.sub(r"\.{2,}", ".", text)
        return re.sub(r"[ \t]{2,}", " ", text)

    doc = Document()
    sec = doc.sections[0]
    sec.page_height, sec.page_width = Mm(297), Mm(210)
    sec.left_margin, sec.right_margin = Mm(30), Mm(15)
    sec.top_margin = sec.bottom_margin = Mm(20)

    st = doc.styles["Normal"]
    st.font.name = "Times New Roman"
    st.font.size = Pt(14)
    st.element.rPr.rFonts.set(qn("w:eastAsia"), "Times New Roman")
    pf = st.paragraph_format
    pf.space_before = Pt(0)
    pf.space_after = Pt(0)
    pf.line_spacing = 1.5
    pf.first_line_indent = Cm(1.25)

    lang = OxmlElement("w:lang")
    lang.set(qn("w:val"), "ru-RU")
    st.element.rPr.append(lang)

    cp = doc.core_properties
    cp.author = "Манатов И. А."
    cp.title = "Введение (магистерская диссертация)"
    cp.created = cp.modified = datetime.datetime.now()
    cp.revision = 1

    footer = sec.footer.paragraphs[0]
    footer.alignment = AL.CENTER
    footer.paragraph_format.first_line_indent = Cm(0)
    fld = OxmlElement("w:fldSimple")
    fld.set(qn("w:instr"), "PAGE")
    run = OxmlElement("w:r")
    t = OxmlElement("w:t")
    t.text = "1"
    run.append(t)
    fld.append(run)
    footer._p.append(fld)

    head = doc.add_paragraph()
    head.alignment = AL.CENTER
    head.paragraph_format.first_line_indent = Cm(0)
    head.paragraph_format.space_after = Pt(12)
    r = head.add_run("ВВЕДЕНИЕ")
    r.bold = True

    def add(text: str):
        p = doc.add_paragraph()
        p.alignment = AL.JUSTIFY
        text = sub(text)
        # в docx один номер на источник в абзаце: точные постраничные ссылки остаются в Obsidian
        for n in set(re.findall(r"\[(\d+)\]", text)):
            token = f"[{n}]"
            pos = [m.start() for m in re.finditer(re.escape(token), text)]
            for at in reversed(pos[1:]):
                text = text[:at] + text[at + len(token):]
        text = re.sub(r"\s+([,.;:])", r"\1", text)
        text = re.sub(r"\.{2,}", ".", text)
        text = re.sub(r"[ \t]{2,}", " ", text)
        for part in re.split(r"(\*\*[^*]+\*\*)", text):
            if not part:
                continue
            if part.startswith("**") and part.endswith("**"):
                r = p.add_run(part[2:-2])
                r.bold = True
            else:
                p.add_run(part)
        return p

    for b in blocks(body):
        if b.startswith("- "):
            b = "– " + b[2:]
        add(b)

    full = "\n".join(p.text for p in doc.paragraphs)
    if "⟦" in full or "[[" in full or "**" in full:
        raise SystemExit("во входном файле остались маркеры разметки")

    if order:
        brk = doc.add_paragraph()
        brk.add_run().add_break(WD_BREAK.PAGE)
        h = doc.add_paragraph()
        h.alignment = AL.CENTER
        h.paragraph_format.first_line_indent = Cm(0)
        h.paragraph_format.space_after = Pt(12)
        r = h.add_run("СПИСОК ИСПОЛЬЗОВАННЫХ ИСТОЧНИКОВ")
        r.bold = True
        for i, (label, key) in enumerate(order, 1):
            p = doc.add_paragraph()
            p.alignment = AL.JUSTIFY
            entry = fmt_item(items[key]) if key and key in items else f"{label}. — Рабочий документ."
            p.add_run(f"{i}. {entry}")

    doc.save(out)
    print("сохранено", out, "| источников:", len(order))


if __name__ == "__main__":
    src = Path(sys.argv[1]).resolve()
    out = Path(sys.argv[2]).resolve()
    vault = Path(sys.argv[3]).resolve() if len(sys.argv) > 3 else src.parent.parent
    main(src, out, vault)
