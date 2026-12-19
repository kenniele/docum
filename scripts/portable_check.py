"""Приёмка автономной защиты напрямую по file:// и печать резервного показа."""
from io import BytesIO
from hashlib import sha256
import os
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

from playwright.sync_api import sync_playwright
from pypdf import PdfReader, PdfWriter

from check import require
from common import DIST, DOCS, ROOT, VERSION
from portable import FILES


def slide(page, pdf, title):
    stream = BytesIO(page.pdf(print_background=True, prefer_css_page_size=True))
    reader = PdfReader(stream)
    require(len(reader.pages) == 1, f"Переполнение страницы {title}")
    pdf.append(reader, outline_item=title)


def check(folder, printed=None):
    results = DIST / "qa" / "portable"
    results.mkdir(parents=True, exist_ok=True)
    reference = (ROOT / "examples/testdata/demo.txt").read_text()
    errors = []
    with TemporaryDirectory(dir=results, prefix="Защита с флешки ") as tmp, sync_playwright() as pw:
        file = Path(tmp) / FILES[0]
        shutil.copyfile(folder / FILES[0], file)
        opts = {"channel": "chrome"} if os.getenv("BROWSER", "chrome") == "chrome" else {}
        browser = pw.chromium.launch(headless=True, **opts)
        ctx = browser.new_context(offline=True, viewport={"width": 1280, "height": 720})
        ctx.on("request", lambda r: errors.append(r.url[:100]) if r.url.startswith(("http:", "https:")) else None)
        page = ctx.new_page()
        page.set_default_timeout(5000)
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        page.on("console", lambda msg: print(msg.text[:240]) if msg.type in ("warning", "error") else None)
        page.goto(file.as_uri())
        require(page.evaluate("""() => [...document.querySelectorAll('a[href^="#"]')]
                    .every(a=>document.getElementById(a.hash.slice(1)))"""), "Неверная автономная ссылка")
        require(page.evaluate("""() => {
                    const ids = [...document.querySelectorAll('[id]')].map(e=>e.id);
                    return ids.length === new Set(ids).size;
                }"""), "Повтор якоря в автономном файле")
        require(page.is_visible("#docs") and page.locator("#docs [data-pdf]").count() == 4,
                "Стартовая страница должна показывать четыре документа")
        page.click("nav a[href='#lab']")
        page.click("#run")
        page.wait_for_function("() => !document.getElementById('run').disabled")
        require("Результат запуска" in page.inner_text("#execution"), "Go не запущен")
        require(page.text_content("#result") == reference, "WebAssembly и Go дали разный вывод")
        page.click("#breakRule")
        page.click("#check")
        page.screenshot(path=results/"error.png", full_page=True)
        require(page.get_attribute("#lab", "data-state") == "fail" and "90 с" in page.inner_text("#preview"),
                "Не обнаружена правка 90 с")
        pdf = PdfWriter()
        if printed:
            slide(page, pdf, "1. Расхождение с требованием R02")
        page.click("#reset")
        page.click("#check")
        require(page.get_attribute("#lab", "data-state") == "pass", "Восстановление R02")
        if printed:
            slide(page, pdf, "2. Проверка после исправления")
            for key, (title, _, _) in DOCS.items():
                pdf.append(printed / f"{key}.pdf", outline_item=title)
            pdf.add_metadata({"/Title": f"Docs as Code. Защита проекта {VERSION}"})
            pdf.write(folder / FILES[2])
        page.fill("#row", "| R02 | <b>текст</b> | 0 |")
        page.click("#check")
        require(page.get_attribute("#lab", "data-state") == "fail" and not page.locator("#preview b").count(),
                "Неверная структура Markdown")
        page.click("#reset")
        page.click("#run")
        page.wait_for_function("() => !document.getElementById('run').disabled")
        require(page.get_attribute("#lab", "data-state") == "pass", "Повторный запуск Go")
        for width, height in ((1280,720), (1024,768), (390,844)):
            page.set_viewport_size(dict(width=width, height=height))
            page.screenshot(path=results/f"lab{width}.png", full_page=True)
            page.click("nav a[href='#matrix']")
            page.click("#matrix table a[href='#tz-R02']")
            require("60 с" in page.inner_text("tr:has(#tz-R02)"), "Матрица и R02")
            page.click("nav a[href='#op-sequence']")
            figures = page.locator("#op button.diagram")
            require(figures.count() == 3, "Схемы")
            for i in range(3):
                figures.nth(i).click()
                require(page.locator("dialog[open] img").evaluate("img => img.naturalWidth===1000"), "SVG")
                page.click("dialog[open] button")
            for key in ["docs", *DOCS, "matrix", "guide", "source", "demo", "home", "glossary", "lab"]:
                page.evaluate("(key) => location.hash = key", key)
                page.wait_for_selector(f"section#{key}:visible")
                require(page.evaluate("document.documentElement.scrollWidth <= innerWidth"), (key,width))
            page.click("#run")
            page.wait_for_function("() => !document.getElementById('run').disabled")
        page.goto(file.as_uri() + "#source")
        page.select_option("#file", "docs/espd/rp.md")
        require("{{main}}" in page.inner_text("#listing"), "Исходник РП")
        page.click("nav a[href='#docs']")
        page.screenshot(path=results/"docs.png", full_page=True)
        for key in DOCS:
            path = (folder/"dist/print" if printed is None else printed) / f"{key}.pdf"
            embedded = page.evaluate("""async key => {
                const raw = atob(document.getElementById('pdf-' + key).textContent);
                const hash = await crypto.subtle.digest('SHA-256', Uint8Array.from(raw, c=>c.charCodeAt(0)));
                return Array.from(new Uint8Array(hash), x=>x.toString(16).padStart(2,'0')).join('');
            }""", key)
            require(embedded == sha256(path.read_bytes()).hexdigest(), f"Вложенный PDF {key}")
        with ctx.expect_page() as opened:
            page.click("#docs [data-pdf=rp]")
        popup = opened.value
        popup.wait_for_url("blob:**", wait_until="commit")
        popup.close()
        page.add_init_script("window.WebAssembly = undefined")
        page.goto(file.as_uri() + "#lab")
        page.reload()
        page.click("#run")
        page.wait_for_selector("#execution:text('Показан эталон')")
        page.click("#breakRule")
        page.click("#check")
        require(page.get_attribute("#lab", "data-state") == "fail", "Проверка без WebAssembly")
        browser.close()
        require(not errors, errors)
    print("START.html по file:// без сети. Проверены Go/WASM, эталон, R02, ссылки, схемы, три размера экрана.")


if __name__ == "__main__":
    check(DIST, DIST / "print")
