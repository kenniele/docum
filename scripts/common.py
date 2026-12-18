"""Общие данные сайта и печати. Команды запускаются из корня проекта."""
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"
SITE = DIST / "site"
PRINT = DIST / "print"
VERSION = (ROOT / "VERSION").read_text().strip()
MAC_APPLICATIONS = Path("/Applications")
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


def find_office():
    override = os.environ.get("SOFFICE")
    if override:
        path = shutil.which(os.path.expanduser(override))
        if not path:
            raise SystemExit(f"SOFFICE указывает на недоступный исполняемый файл: {override}")
        return path

    program = shutil.which("soffice") or shutil.which("libreoffice")
    if program or sys.platform != "darwin":
        return program

    home = Path.home()
    app = "LibreOffice.app/Contents/MacOS/soffice"
    for candidate in (
        MAC_APPLICATIONS / app,
        home / "Applications" / app,
        home / ".cache/codex-runtimes/codex-primary-runtime/dependencies/bin/override/soffice",
    ):
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return str(candidate)
    return None


def require_office():
    program = find_office()
    if not program:
        raise SystemExit(
            "Не найден LibreOffice Writer. Установите его (macOS — brew install --cask libreoffice, "
            "Debian/Ubuntu — apt install libreoffice-writer) или задайте SOFFICE=/путь/к/soffice."
        )
    return program


def expand(s):
    s = s.replace("{{version}}", VERSION)
    if "{{t06}}" in s:
        tests = (ROOT / "examples/flags/client_test.go").read_text()
        start = tests.index("func TestT06ConfirmationAndRecovery(")
        end = tests.index("\n}", start) + 2
        s = s.replace("{{t06}}", "```go\n" + tests[start:end] + "\n```")
    for key, (lang, path) in INCLUDES.items():
        token = "{{" + key + "}}"
        if token in s:
            data = (ROOT / "examples" / path).read_text().rstrip()
            s = s.replace(token, f"```{lang}\n{data}\n```")
    if "{{" in s:
        raise ValueError("Неизвестная вставка в исходном тексте")
    return s


def code(key):
    base = "RU.ПКТРПО232.00010-01"
    if key == "tz":
        return base + "-ТЗ"
    kind = {"op": "13", "rp": "33", "pz": "81"}[key]
    return f"{base} {kind} 01"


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
                                 ".py", ".svg", ".docx", ".html"} or p.name.startswith(".")):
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
