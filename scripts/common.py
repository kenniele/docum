"""Общие данные сайта и печати. Команды запускаются из корня проекта."""
import hashlib
import os
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"
SITE = DIST / "site"
PRINT = DIST / "print"
VERSION = (ROOT / "VERSION").read_text().strip()
AUTHORS = ["К. А. Поздоровкин", "Н. В. Волков", "Н. Е. Боков"]
ROLES = ["автор требований", "архитектор", "разработчик примера"]
DOCS = {
    "tz": ("Техническое задание", "ТЗ", [0]),
    "pz": ("Пояснительная записка", "ПЗ", [0, 1, 2]),
    "op": ("Описание программы", "ОП", [1]),
    "rp": ("Руководство программиста", "РП", [2]),
}
INCLUDES = {
    "main": ("go", "cmd/demo/main.go"),
    "v7": ("json", "testdata/v7.json"),
    "v8": ("json", "testdata/v8.json"),
    "output": ("text", "testdata/demo.txt"),
}


def expand(s):
    for key, (lang, path) in INCLUDES.items():
        token = "{{" + key + "}}"
        if token in s:
            data = (ROOT / "examples" / path).read_text().rstrip()
            s = s.replace(token, f"```{lang}\n{data}\n```")
    if "{{" in s:
        raise ValueError("Неизвестная вставка в исходном тексте")
    return s


def code(key):
    return "RU.ПКТРПО232.00010-01-" + DOCS[key][1]


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()


def sources():
    paths = [Path(name) for name in (
        ".gitignore", ".github/workflows/docs.yml", "Makefile", "mkdocs.yml",
        "VERSION", "README.md", "requirements.lock",
    )]
    for folder in ("docs", "diagrams", "defense", "examples", "scripts", "templates"):
        for p in (ROOT / folder).rglob("*"):
            rel = p.relative_to(ROOT)
            if p.is_symlink():
                raise ValueError(f"Ссылка вне состава поставки: {p}")
            if not p.is_file() or "__pycache__" in p.parts or p.name == ".DS_Store":
                continue
            if (p.suffix not in {".md", ".go", ".mod", ".json", ".txt", ".css", ".js",
                                 ".py", ".svg", ".docx"} or p.name.startswith(".")):
                raise ValueError(f"Неизвестный файл в исходниках: {p}")
            paths.append(rel)
    return sorted(paths)


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def revision():
    if not (ROOT / ".git").exists() or not git("rev-list", "--all", "-1"):
        return None, None
    return git("rev-parse", "HEAD"), bool(git("status", "--porcelain"))


def anonymize(text):
    for person, role in zip(AUTHORS, ROLES):
        text = text.replace(person, role)
    return text.replace("Преподаватель В. И. Ермилин", "Преподаватель дисциплины")


def public():
    return os.getenv("PUBLIC") == "1"
