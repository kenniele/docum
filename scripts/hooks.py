"""Вставки из исполняемой модели и метаданные Markdown."""
import re
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as c


def on_config(config):
    config.theme.static_templates.discard("404.html")
    commit, dirty = c.revision()
    label = commit[:12] if commit else "без Git"
    if dirty:
        label += " с изменениями"
    config.copyright = f"Версия {c.VERSION} · {label}"
    return config


def on_page_markdown(markdown, page, config, files):
    path = page.file.src_uri
    if path.startswith("espd/"):
        key = Path(path).stem
        title, _, indexes = c.DOCS[key]
        authors = ", ".join(c.AUTHORS[i] for i in indexes)
        head, body = markdown.split("\n", 1)
        if key == "tz":
            body = body.replace(f"Учебное обозначение документа — {c.code(key)}.", "")
            body = re.sub(r"^(\*\*)([FIS]\d\d)\.", r'<span id="\2"></span>\1\2.', body, flags=re.M)
            body = re.sub(r"^\| ([RT]\d\d)(?= )", r'| <span id="\1"></span>\1', body, flags=re.M)
        markdown = (f"# {title}\n\n{c.code(key)} · Версия {c.VERSION} · {authors}\n\n"
                    f"**Содержание**\n\n[TOC]\n\n{body}")
    markdown = c.expand(markdown)
    return c.anonymize(markdown) if c.public() else markdown


def on_files(files, config):
    # Поиск настроен на русский и английский. Лишние словари и исходные
    # карты сторонней темы могут содержать адреса авторов библиотек.
    keep = {"lunr.multi.min.js", "lunr.ru.min.js", "lunr.stemmer.support.min.js"}
    for f in list(files):
        if f.src_uri.endswith(".map") or (
            "/lunr/" in f.src_uri and Path(f.src_uri).name not in keep
        ):
            files.remove(f)
    return files
