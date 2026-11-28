"""Сборка .docx статьи из заметки «Статья/Текст статьи.md» по требованиям ЦУОС (К1–К9, П9–П15, С1–С15)."""
import re, sys
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent.parent))   # roc_chart.py, metrics — в verification/
from docx import Document
from docx.shared import Pt, Mm, Cm
from docx.enum.text import WD_ALIGN_PARAGRAPH as AL
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml.ns import qn
from pathlib import Path
import numpy as np
from pptx.enum.dml import MSO_LINE_DASH_STYLE as DASH
import metrics, roc_chart
HERE = Path(__file__).resolve().parent

SRC = sys.argv[1]; OUT = sys.argv[2]
md = open(SRC, encoding="utf-8").read()
# в результатах и обсуждении номеров источников нет, кроме «согласуется с [2]» (указание автора 2026-10-15, 2026-10-22)
_rd = md.split("## Результаты", 1)[1].split("## Список источников", 1)[0]
_bad = [m for m in re.findall(r"[^\[]\[(\d[\d, ]*)\]", _rd.replace("согласуется с [2]", ""))]
if _bad: sys.exit(f"номера источников в результатах/обсуждении: {_bad}")

def block(label):
    m = re.search(r"(?:^|\n\n)((?:(?!\n\n).)*?)\s*\^" + re.escape(label) + r"\s*(?:\n|$)", md, re.S)
    return m.group(1)

def clean(t):
    t = re.sub(r"\[\[[^\]]*\]\]", "", t)
    t = re.sub(r"\[Zotero[^\]]*\]\([^)]*\)", "", t)
    t = re.sub(r"— Опора:.*$", "", t, flags=re.S)
    t = re.sub(r"— название утверждено.*$", "", t, flags=re.S)
    t = re.sub(r"— перевод.*$", "", t, flags=re.S)
    t = re.sub(r"\(\^u[\d-]+\)", "(табл. 1)" if False else "", t)
    t = re.sub(r"\^u[\d-]+", "", t)
    t = re.sub(r"\s+", " ", t).strip()
    t = re.sub(r"\s+([.,;:)])", r"\1", t)
    t = re.sub(r"\s*—[\s,]*$", "", t)
    return t

doc = Document()
sec = doc.sections[0]
sec.page_height, sec.page_width = Mm(297), Mm(210)
for side in ("left_margin", "right_margin", "top_margin", "bottom_margin"):
    setattr(sec, side, Mm(20))
st = doc.styles["Normal"]
st.font.name = "Times New Roman"; st.font.size = Pt(12)
st.element.rPr.rFonts.set(qn("w:eastAsia"), "Times New Roman")
pf = st.paragraph_format
pf.space_before = Pt(0); pf.space_after = Pt(0); pf.line_spacing = 1.0
from docx.oxml import OxmlElement
lang = OxmlElement("w:lang"); lang.set(qn("w:val"), "ru-RU"); lang.set(qn("w:eastAsia"), "ru-RU"); st.element.rPr.append(lang)
import datetime
cp = doc.core_properties; cp.author = "Манатов И. А."; cp.title = "Статья ЦУОС 2026"; cp.comments = ""; cp.last_modified_by = "Манатов И. А."
cp.created = cp.modified = datetime.datetime.now(); cp.revision = 1

def para(text="", align=AL.JUSTIFY, indent=True, italic=False, bold=False, caps=False):
    p = doc.add_paragraph()
    p.alignment = align
    p.paragraph_format.first_line_indent = Cm(1.25) if indent else Cm(0)
    if text:
        runs(p, text, italic=italic, bold=bold, caps=caps)
    return p

# подстрочные сноски (П12): в заметке — [^id] в тексте и строка «[^id]: текст»; в .docx — сноски Word
FOOTDEF = dict(re.findall(r"^\[\^(\w+)\]: (.+)$", md, re.M))
footnotes = []                                       # тексты сносок по порядку, id в Word = номер + 1

def footref(p, fid):
    footnotes.append(FOOTDEF[fid])
    r = p.add_run(); r.font.superscript = True
    ref = OxmlElement("w:footnoteReference"); ref.set(qn("w:id"), str(len(footnotes)))
    r._r.append(ref)

def runs(p, text, italic=False, bold=False, caps=False, size=None):
    for seg in re.split(r"(\[\^\w+\])", text):
        m = re.fullmatch(r"\[\^(\w+)\]", seg)
        if m: footref(p, m.group(1)); continue
        for part in re.split(r"(\*\*[^*]+\*\*|\*[^*]+\*)", seg):
            if not part: continue
            b = part.startswith("**"); i = (not b) and part.startswith("*")
            r = p.add_run(part.strip("*") if (b or i) else part)
            r.bold = bold or b; r.italic = italic or i; r.font.all_caps = caps
            if size: r.font.size = Pt(size)

def labeled(label, text, italic_text, size=None):
    p = para()
    r = p.add_run(label + " "); r.bold = True
    if size: r.font.size = Pt(size)
    r = p.add_run(text); r.italic = italic_text
    if size: r.font.size = Pt(size)

# С1–С3
para(clean(block("u0-1")), AL.LEFT, indent=False, bold=True)
para("Манатов И. А., Куц Д. В.", AL.RIGHT, indent=False, bold=True)
title = re.sub(r"\*\*", "", clean(block("u0-3")))
head, tail = title.split(": ", 1)                     # перенос после двоеточия: «WI-FI» целиком на второй строке,
p = para(head + ":", AL.CENTER, indent=False, bold=True, caps=True)   # дефис обычный (неразрывный Word показывал квадратом)
p.runs[-1].add_break()
runs(p, tail, bold=True, caps=True)
# С4–С6
ab = clean(block("u0-4")).replace("*Аннотация.*", "").strip()
labeled("Аннотация.", ab, True)
kw = clean(block("u0-5")).replace("*Ключевые слова:*", "").strip()
labeled("Ключевые слова:", kw, False)
# С7 — основной текст
body = md.split("## Введение", 1)[1].split("## Список источников", 1)[0]
heads = {"Введение": None}
sections = re.split(r"\n## (.+)\n", "\n## Введение\n" + body)
for i in range(1, len(sections), 2):
    para(sections[i], AL.CENTER, indent=False, bold=True)
    for chunk in re.split(r"\n\n+", sections[i + 1].strip()):
        lab = re.search(r"\^(u\d-\d+)\s*$", chunk)
        if chunk.lstrip().startswith("|"):
            rows = [r for r in chunk.strip().splitlines() if not re.match(r"\|\s*-", r)]
            cells = [[c.strip() for c in r.strip().strip("|").split("|")] for r in rows]
            t = doc.add_table(rows=len(cells), cols=len(cells[0]))
            t.style = "Table Grid"; t.alignment = WD_TABLE_ALIGNMENT.CENTER
            for ri, row in enumerate(cells):
                for ci, val in enumerate(row):
                    cp = t.cell(ri, ci).paragraphs[0]
                    cp.alignment = AL.CENTER if ci else AL.LEFT
                    cp.paragraph_format.first_line_indent = Cm(0)
                    r = cp.add_run(val); r.bold = (ri == 0)
            continue
        if not lab: continue
        if lab.group(1) == "u3-2": continue            # опора таблицы — только в хранилище
        if lab.group(1) == "u3-4":                       # П11: рисунок — диаграмма Word, над подписью
            p = para("", AL.CENTER, indent=False); p.paragraph_format.keep_with_next = True
            z = np.load(HERE.parent / "out" / "roc_v4_T2_s1c1.npz"); y = z["label"]
            ser = []
            for k, name, dash in (("R_B", "Deep SVDD", DASH.SOLID), ("R_C", "Автоэнкодер", DASH.DASH),
                                  ("R_A", "PARADIS", DASH.LONG_DASH_DOT)):
                f, tp = roc_chart.roc_points(z[k], y)
                ser.append((f"{name} ({metrics.auc(z[k], y):.3f})".replace(".", ","), *roc_chart.thin(f, tp), dash))
            ser.append(("Угадывание (0,5)", np.array([0., 1.]), np.array([0., 1.]), DASH.ROUND_DOT))
            roc_chart.add_chart(doc, p, ser, 13, 5, "Доля ложных тревог\n(кадры роутера выше порога)",
                                "Доля обнаружений\n(кадры ESP32\nвыше порога)")   # пояснение на осях — указание автора
            continue
        if lab.group(1) == "u3-5":                       # П11: номер и название под рисунком
            para(clean(chunk), AL.CENTER, indent=False); continue
        txt = clean(chunk)
        if lab.group(1) == "u3-1":                       # П13: название над таблицей по центру
            para(txt, AL.CENTER, indent=False); continue
        txt = txt.replace("(табл. 1)", "(табл. 1)")
        para(txt)
# С8 — список источников
para("Список источников", AL.CENTER, indent=False, bold=True)
refs = md.split("## Список источников", 1)[1].split("\n## ", 1)[0]
for line in refs.splitlines():
    m = re.match(r"(\d+)\. (.*?)( — \[Zotero.*)?$", line)
    if m: para(f"{m.group(1)}. {m.group(2)}", AL.LEFT)
# С9
para("Информация об авторах", AL.CENTER, indent=False, bold=True)
para(clean(block("u5-1")))
para(clean(block("u5-2")))
# С10–С13
para("Manatov I. A., Kuts D. V.", AL.RIGHT, indent=False, bold=True)
para(re.sub(r"\*\*", "", clean(block("u6-2"))), AL.CENTER, indent=False, bold=True, caps=True)
labeled("Abstract.", clean(block("u6-3")).replace("*Abstract.*", "").strip(), True, size=11)   # правка редактора п. 14
labeled("Keywords:", clean(block("u6-4")).replace("*Keywords:*", "").strip(), False)
# С14; С15 (английский список источников) не выводится — правка редактора п. 13: источники один раз
para("Information about the authors", AL.CENTER, indent=False, bold=True)
para(clean(block("u6-5")))
para(clean(block("u6-7")))
# заголовки и название таблицы не остаются в конце страницы: держатся со следующим абзацем
for p in doc.paragraphs:
    if p.alignment == AL.CENTER and p.text.strip() and not p.text.startswith("Рисунок"):
        p.paragraph_format.keep_with_next = True
# часть footnotes.xml: разделители (id −1, 0) и сноски 1..N, кегль 10
if footnotes:
    from docx.opc.part import Part
    from docx.opc.packuri import PackURI
    from docx.opc.constants import RELATIONSHIP_TYPE as RT
    from xml.sax.saxutils import escape
    W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    rpr = '<w:rPr><w:rFonts w:ascii="Times New Roman" w:hAnsi="Times New Roman" w:cs="Times New Roman"/><w:sz w:val="20"/>'
    body = "".join(
        f'<w:footnote w:id="{i}"><w:p><w:pPr><w:jc w:val="both"/></w:pPr>'
        f'<w:r>{rpr}<w:vertAlign w:val="superscript"/></w:rPr><w:footnoteRef/></w:r>'
        f'<w:r>{rpr}</w:rPr><w:t xml:space="preserve"> {escape(txt)}</w:t></w:r></w:p></w:footnote>'
        for i, txt in enumerate(footnotes, 1))
    xml = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:footnotes xmlns:w="{W}">'
           '<w:footnote w:type="separator" w:id="-1"><w:p><w:r><w:separator/></w:r></w:p></w:footnote>'
           '<w:footnote w:type="continuationSeparator" w:id="0"><w:p><w:r><w:continuationSeparator/></w:r></w:p></w:footnote>'
           + body + '</w:footnotes>')
    part = Part(PackURI("/word/footnotes.xml"),
                "application/vnd.openxmlformats-officedocument.wordprocessingml.footnotes+xml", xml.encode(), doc.part.package)
    doc.part.relate_to(part, RT.FOOTNOTES)
    fpr = OxmlElement("w:footnotePr")
    for i in ("-1", "0"):
        f = OxmlElement("w:footnote"); f.set(qn("w:id"), i); fpr.append(f)
    st_el = doc.settings.element; comp = st_el.find(qn("w:compat"))   # по схеме footnotePr стоит перед compat
    comp.addprevious(fpr) if comp is not None else st_el.append(fpr)
doc.save(OUT)
print("сохранено", OUT)
