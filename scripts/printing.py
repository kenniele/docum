"""Печать в два прохода. Оглавление и объём берутся из раскладки Writer."""
from copy import deepcopy
from pathlib import Path
import re
import subprocess
import tempfile

from bs4 import BeautifulSoup, Comment
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH as Align, WD_TAB_ALIGNMENT, WD_TAB_LEADER
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.shared import Mm, Pt
from markdown import markdown
from pypdf import PdfReader

from common import AUTHORS, DOCS, PRINT, ROOT, VERSION, code, expand, require_office

WIDTHS = {
    "tz": [[46,126], [15,55,102], [38,56,29,49], [34,90,48], [25,74,73]],
    "op": [[38,40,94], [19,44,109]],
    "rp": [[34,34,104], [45,62,65], [46,53,73]],
    "pz": [[30,48,44,50], [72,46,54]],
}


def xml(tag, **attrs):
    element = OxmlElement("w:" + tag)
    for k, v in attrs.items():
        element.set(qn("w:" + k), str(v))
    return element


def text(p, value, size=12, bold=False, mono=False, href=None):
    if not mono:
        value = re.sub(r"(\d+) (с|г\.|чел\.-ч|мин|Гбайт)(?=\W|$)", r"\1" + "\u00a0" + r"\2", value)
    run = p.add_run(value)
    run.font.size = Pt(size)
    run.font.name = "Courier New" if mono else "Times New Roman"
    run.bold = bold
    if href:
        if href.startswith("https://"):
            link = xml("hyperlink")
            link.set(qn("r:id"), p.part.relate_to(href, RT.HYPERLINK, is_external=True))
            run.underline = True
        elif href.startswith("#"):
            link = xml("hyperlink", anchor=href[1:])
        else:
            return
        link.append(run._r)
        p._p.append(link)


def covers(d, key, count):
    name, _, authors = DOCS[key]
    approval, title = [t.cell(0, 2).paragraphs for t in d.tables[:2]]
    for p in approval + title:
        if "{" in p.text:
            p.runs[0].text = p.text.format(
                title=name, teacher="В. И. Ермилин", code=code(key),
                pages=count, author=AUTHORS[authors[0]])
    for p in (approval[4], approval[12]):
        p.runs[0].text = "Дата ______________"
    if len(authors) > 1:
        approval[9].runs[0].text = "Разработали"
        approval[10].runs[0].text = "Студенты группы ТРПО23-2"
        approval[9].paragraph_format.space_before = Pt(19)
        approval[13].paragraph_format.space_before = Pt(22)
        for i in authors[1:]:
            a = deepcopy(approval[11]._p)
            a.xpath(".//w:t")[0].text = "___________  " + AUTHORS[i]
            approval[13]._p.addprevious(a)
            approval[13]._p.addprevious(deepcopy(approval[12]._p))
    title[6].runs[0].text += f"     Версия {VERSION}"
    if key != "tz":
        text(d.sections[-1].header.paragraphs[0], "\n" + code(key), 10)
    d.core_properties.author = ", ".join(AUTHORS[i] for i in authors)
    d.core_properties.title = name
    d.core_properties.subject = code(key)
    d.core_properties.version = VERSION


def paragraph(d, align=Align.JUSTIFY, before=0, after=5, spacing=1.1, indent=0, keep=False):
    p = d.add_paragraph()
    p.alignment = align
    pf = p.paragraph_format
    pf.first_line_indent = Mm(indent)
    pf.space_before, pf.space_after = Pt(before), Pt(after)
    pf.line_spacing = spacing
    pf.widow_control = True
    pf.keep_with_next = keep
    return p


def grid(d, rows, widths, vertical=65, horizontal=90):
    t = d.add_table(rows=rows, cols=len(widths))
    t.autofit = False
    t.alignment = 1
    for col, w in zip(t.columns, widths):
        col.width = Mm(w)
    pr = t._tbl.tblPr
    borders = xml("tblBorders")
    for pos in ("top", "bottom", "left", "right", "insideH", "insideV"):
        borders.append(xml(pos, val="single", sz=5, color="909090"))
    pr.append(borders)
    padding = xml("tblCellMar")
    for pos in ("top", "bottom", "left", "right"):
        padding.append(xml(pos, type="dxa", w=vertical if pos in ("top","bottom") else horizontal))
    pr.append(padding)
    return t


def table(d, node, widths, small):
    rows = node.select("tr")
    t = grid(d, len(rows), widths)
    for i, row in enumerate(rows):
        props = t.rows[i]._tr.get_or_add_trPr()
        props.append(xml("cantSplit"))
        if i == 0:
            props.append(xml("tblHeader"))
        cells = row.find_all(["th", "td"])
        if len(cells) != len(widths):
            raise ValueError(f"Столбцы: {cells}")
        for cell, w, item in zip(t.rows[i].cells, widths, cells):
            cell.width = Mm(w)
            cell.vertical_alignment = 1
            if i == 0:
                cell._tc.get_or_add_tcPr().append(xml("shd", fill="E8EBED"))
            p = cell.paragraphs[0]
            p.paragraph_format.keep_with_next = i == 0
            p.paragraph_format.line_spacing = 1.03
            text(p, item.get_text(), 10 if small else 11, bold=i == 0)


def registration(d):
    d.add_page_break()
    widths = [8, 20, 20, 20, 20, 20, 25, 25, 15, 12]
    t = grid(d, 28, widths, vertical=0, horizontal=30)
    for i, row in enumerate(t.rows):
        row.height = Mm([10, 8, 17][i] if i < 3 else 8)
        for cell, w in zip(row.cells, widths):
            cell.width = Mm(w)

    def label(i, j, last_i, last_j, value, size=9):
        cell = t.cell(i, j)
        if (i, j) != (last_i, last_j):
            cell = cell.merge(t.cell(last_i, last_j))
        cell.vertical_alignment = 1
        p = cell.paragraphs[0]
        p.alignment = Align.CENTER
        p.paragraph_format.line_spacing = 1.0
        text(p, value, size, bold=i == 0)

    label(0, 0, 0, 9, "Лист регистрации изменений", 13)
    label(1, 0, 2, 0, "Изм.", 8)
    label(1, 1, 1, 4, "Номера листов (страниц)")
    for j, value in enumerate(["изменён-\nных", "заменён-\nных", "новых", "аннулиро-\nванных"], 1):
        label(2, j, 2, j, value)
    for j, value in enumerate(["Всего листов (страниц) в докум.", "№ документа",
                               "Входящий № сопроводи-\nтельного докум. и дата", "Подп.", "Дата"], 5):
        label(1, j, 2, j, value)


def toc(d, headings, pages):
    p = paragraph(d, Align.CENTER, before=16, after=12, keep=True)
    p.paragraph_format.page_break_before = True
    text(p, "СОДЕРЖАНИЕ", 14, True)
    for item in headings:
        if item["id"] == "abstract":
            continue
        top = item.name == "h2"
        p = paragraph(d, Align.LEFT, before=3 if top else 0, after=3)
        pf = p.paragraph_format
        pf.left_indent = Mm(0 if top else 7)
        pf.tab_stops.add_tab_stop(Mm(169), WD_TAB_ALIGNMENT.RIGHT, WD_TAB_LEADER.DOTS)
        text(p, item.get_text(), 12, top, href="#" + item["id"])
        text(p, "\t" + str(pages.get(item["id"], 0)))


def render(key, tmp, count=0, pages=None):
    d = Document(ROOT / "templates/espd.docx")
    covers(d, key, count)
    data = expand((ROOT / "docs/espd" / (key + ".md")).read_text())
    soup = BeautifulSoup(markdown(data, extensions=["tables", "fenced_code", "attr_list"]), "html.parser")
    headings = soup.select("h2, h3")
    need_toc = True
    pending_break = False
    table_no = 0
    bookmark = 0
    for node in soup.children:
        if isinstance(node, Comment):
            pending_break |= node.strip() == "page"
            continue
        if not node.name or node.name == "h1" or node.get_text().startswith("Учебное обозначение документа"):
            continue
        if node.name in ("h2", "h3"):
            if need_toc and node["id"] != "abstract":
                toc(d, headings, pages or {})
                need_toc = False
                pending_break = True
            main = node.name == "h2"
            title = node.get_text()
            if node["id"] == "appendix":
                label, title = title.split(". ", 1)
                p = paragraph(d, Align.RIGHT, after=6, keep=True)
                p.paragraph_format.page_break_before = True
                text(p, label.upper(), 12, True)
                pending_break = False
            previous = node.find_previous_sibling()
            adjacent = previous and previous.name == "h2"
            before = 0 if pending_break or adjacent or node["id"] == "appendix" else 52
            p = paragraph(d, Align.CENTER if main else Align.LEFT, before,
                          42 if main else 39, 1.08, indent=0 if main else 9, keep=True)
            p.style = "Heading 1" if main else "Heading 2"
            p.paragraph_format.page_break_before = pending_break
            pending_break = False
            if main:
                title = title.upper()
            bookmark += 1
            p._p.append(xml("bookmarkStart", id=bookmark, name=node["id"]))
            text(p, title, 14 if main else 13, True)
            p._p.append(xml("bookmarkEnd", id=bookmark))
        elif node.name == "table":
            table(d, node, WIDTHS[key][table_no], key == "tz" and table_no >= 2)
            table_no += 1
        elif node.name == "pre":
            listing = node.get_text().expandtabs(4).rstrip()
            p = paragraph(d, Align.LEFT, 3, 7, 1.0, 0)
            p.paragraph_format.keep_together = True
            text(p, listing, 10.5, mono=True)
        elif node.find("img"):
            name = Path(node.img["src"]).stem
            png = tmp / f"{name}.png"
            if not png.exists():
                subprocess.run(["rsvg-convert", "-w", "2200", ROOT / "docs/assets" / (name+".svg"),
                                "-o", png], check=True)
            p = paragraph(d, Align.CENTER, 3, 4, 1, keep=True)
            shape = p.add_run().add_picture(str(png), width=Mm(171))
            shape._inline.docPr.set("descr", node.img["alt"])
        elif node.name == "p":
            if node.get_text().startswith("Рисунок "):
                number, explanation = node.get_text().split(" — ", 1)
                text(paragraph(d, Align.LEFT, 2, 2, 1.08, keep=True), explanation, 11)
                text(paragraph(d, Align.CENTER, 0, 5, 1.08), number.replace("Рисунок ", "Рис. "), 11)
                continue
            caption = node.get_text().startswith("Таблица ")
            p = paragraph(d, Align.LEFT if caption else Align.JUSTIFY, 3 if caption else 0, 5,
                          1.08 if caption else 1.1, 0 if caption else 9,
                          keep=caption)
            for span in node.children:
                text(p, span.get_text(), 11 if caption else 12, span.name == "strong",
                     href=span.get("href") if span.name == "a" else None)
        else:
            raise ValueError(node)
    registration(d)
    d.save(PRINT / f"{key}.docx")
    return headings


def inspect(key, headings):
    reader = PdfReader(PRINT / (key + ".pdf"))
    pages = reader.pages
    def flatten(items):
        for item in items:
            if isinstance(item, list):
                yield from flatten(item)
            else:
                yield item

    outline = list(flatten(reader.outline))
    if len(headings) != len(outline):
        raise ValueError((key, len(headings), [i.title for i in outline]))
    numbers = {h["id"]: reader.get_destination_page_number(o) for h, o in zip(headings, outline)}
    return len(pages)-1, numbers


def main():
    PRINT.mkdir(parents=True, exist_ok=True)
    program = require_office()
    print(f"LibreOffice — {program}", flush=True)
    with tempfile.TemporaryDirectory() as work:
        tmp = Path(work)
        info = {}
        for step in range(3):
            headings = {k: render(k, tmp, *info.get(k, ())) for k in DOCS}
            for k in DOCS:
                (PRINT / f"{k}.pdf").unlink(missing_ok=True)
            subprocess.run([program, "-env:UserInstallation=" + (tmp / "profile").as_uri(),
                            "--headless", "--convert-to", "pdf", "--outdir", PRINT,
                            *(PRINT / f"{k}.docx" for k in DOCS)], check=True, timeout=100)
            current = {k: inspect(k, headings[k]) for k in DOCS}
            if info == current:
                break
            info = current
        else:
            raise ValueError("Разбивка на страницы не стабилизировалась")
        for key, (count, numbers) in info.items():
            reader = PdfReader(PRINT / (key+".pdf"))
            for i, pg in enumerate(reader.pages):
                s = pg.extract_text().strip()
                if abs(float(pg.mediabox.width)-595)>1 or abs(float(pg.mediabox.height)-842)>1:
                    raise ValueError(f"{key} формат листа {i}")
                if i == 1 and f"Листов {count}" not in s:
                    raise ValueError(f"{key} на титуле указан неверный объём")
                if i >= 2 and (not re.match(rf"^{i}\b", s) or len(s)<80 or "\ufffd" in s):
                    raise ValueError(f"{key} проверить лист {i}: {s[:65]}")
                if i >= 2 and key != "tz" and code(key) not in s:
                    raise ValueError(f"{key} нет обозначения на листе {i}")
            abstract = reader.pages[2].extract_text()
            if (numbers.get("abstract") != 2 or "АННОТАЦИЯ" not in abstract or
                    VERSION not in abstract or "СОДЕРЖАНИЕ" in abstract):
                raise ValueError(f"{key} аннотация с номером издания должна занимать лист 2")
            toc_page = reader.pages[3]
            printed = [int(x) for x in re.findall(r"\.{3,}\s*(\d+)", toc_page.extract_text())]
            expected = [n for section, n in numbers.items() if section != "abstract"]
            if (expected[0] != 4 or printed != expected or
                    len(toc_page.get("/Annots", [])) < len(expected)):
                raise ValueError(f"{key} проверить оглавление: {printed} и {expected}")
            if "Лист регистрации изменений" not in reader.pages[-1].extract_text():
                raise ValueError(f"{key} проверить лист регистрации изменений")
            print(f"{key}: {count} листов + ЛУ, проверено разделов — {len(numbers)}")


if __name__ == "__main__":
    main()
