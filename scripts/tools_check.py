"""Системные зависимости для разных режимов сборки."""
from shutil import which
import platform
import sys

print(platform.system(), platform.machine(), "Python", platform.python_version())
missing = [x for x in ("git","go","gofmt","cc","rsvg-convert") if not which(x)]
if not (which("soffice") or which("libreoffice")):
    missing.append("LibreOffice")
if missing:
    print("Отсутствуют", ", ".join(missing))
    print("macOS — xcode-select --install, brew install go librsvg, brew install --cask libreoffice")
    print("Linux — git build-essential golang-go librsvg2-bin libreoffice-writer. См. README.md")
if sys.version_info < (3,11):
    sys.exit("Для сборки используйте Python 3.11 или новее")
print("Для make release нужен Chrome или Chromium Playwright. Инструкции приведены в README.md.")
