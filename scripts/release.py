"""Сборка комплекта, независимая распаковка и проверка контрольных сумм."""
from datetime import datetime, timezone
from hashlib import sha256
from importlib.metadata import version
import json
from pathlib import Path
import platform
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZIP_DEFLATED

from bs4 import BeautifulSoup
from docx import Document
from pypdf import PdfReader

from browser import check as browser
from check import require, verify
from common import DIST, DOCS, PRINT, ROOT, SITE, VERSION, digest, git, require_office, revision, sources
import portable
import portable_check


def output(*args):
    return subprocess.check_output(args, text=True).strip()


def hashes(base, paths):
    return "".join(f"{digest(base / f)}  {f.as_posix()}\n" for f in sorted(paths))


def validate(archive, target):
    with ZipFile(archive) as z:
        names = z.namelist()
        require(len(set(names)) == len(names), "Повторы путей")
        for name in names:
            require(not Path(name).is_absolute() and ".." not in Path(name).parts, name)
        z.extractall(target)
    files = {f.relative_to(target) for f in target.rglob("*") if f.is_file()}
    files.remove(Path("SHA256SUMS"))
    require((target / "SHA256SUMS").read_text() == hashes(target, files), "Нарушена целостность")
    index = json.loads((target / "manifest.json").read_text())
    src = [Path(p) for p in index["sources"]]
    require(index["source_tree_sha256"] == sha256(hashes(target,src).encode()).hexdigest(),
            "У исходников другая контрольная сумма")
    return len(files)


def check_editions(site, printed):
    def compact(value):
        return re.sub(r"[\s\u00ad\u200b]", "", value)

    total = 0
    for key in DOCS:
        article = BeautifulSoup((site / "espd" / key / "index.html").read_text(), "html.parser").article
        for link in article.select("a.headerlink"):
            link.decompose()
        doc = Document(printed / f"{key}.docx")
        pdf = PdfReader(printed / f"{key}.pdf")
        editions = {
            "DOCX": compact("".join(n.text or "" for n in doc._element.xpath("//w:t"))),
            "PDF": compact("".join(page.extract_text() for page in pdf.pages)),
        }
        for item in article.select("h2, h3, h2 ~ p, th, td, pre"):
            value = item.get_text().strip()
            if not value:
                continue
            if item.name == "h2":
                value = value.upper().replace("ПРИЛОЖЕНИЕ А. ", "ПРИЛОЖЕНИЕ А ")
            if value.startswith("Рисунок "):
                number, explanation = value.split(" — ", 1)
                value = explanation + number.replace("Рисунок ", "Рис. ")
            for kind, body in editions.items():
                require(compact(value) in body, f"{key}: текст сайта отсутствует в {kind}: {value[:80]}")
            total += 1
    return total


def report(meta, links, chrome, count, cases, blocks):
    uname = platform.mac_ver()[0] or platform.release()
    program = require_office()
    docs = []
    for key, (title, _, _) in DOCS.items():
        sheets = len(PdfReader(PRINT / f"{key}.pdf").pages) - 1
        docs.append(f"- {title} — [PDF](print/{key}.pdf), [DOCX](print/{key}.docx), "
                    f"[Markdown](../docs/espd/{key}.md). По титулу {sheets} л. и отдельный лист утверждения.")
    revision_id = meta["git_commit"] or "истории Git нет"
    dirty = {None:"не определено", True:"есть", False:"нет"}[meta["dirty"]]
    return f"""# Отчёт о локальной сборке {VERSION}

Сборка {meta['built_at_utc']} UTC. Ревизия `{revision_id}`. Локальные изменения — {dirty}.
Контрольная сумма дерева исходников SHA-256 — `{meta['source_tree_sha256']}`.

## Среда и проверки

{'macOS' if platform.system() == 'Darwin' else platform.system()} {uname}, {platform.machine()}. {output('go','version')}. Python {platform.python_version()}, MkDocs {version('mkdocs')}, Material {version('mkdocs-material')}, python-docx {version('python-docx')}. {' '.join(output(program,'--version').split()[:2])}. {output('rsvg-convert','--version').splitlines()[0]}. Браузер Chromium {chrome}.

Команда `make release` выполнила следующие проверки.

- `make check`. Пройдены `go vet ./...`, `go test -count=1 ./...` и `go test -race -count=1 ./...` в [модуле примера](../examples/go.mod). Выполнен также прогон с выводом имён тестов и детектором гонок. Детектор не сообщил о гонках.
- `go run ./cmd/demo` из examples. Пять строк совпадают побайтно с [эталоном](../examples/testdata/demo.txt). Тот же вывод и полный исходник проверены в [руководстве](site/espd/rp/index.html). При сравнении кода учитывается раскрытие табуляции.
- `mkdocs build --strict --clean --site-dir dist/site`. На восьми страницах проверены внутренние ссылки, якоря и ресурсы. Число проверок — {links}. [Матрица](site/traceability/index.html) связывает 12 требований и 9 сценариев. Проверены алфавитные перечни терминов и сокращений, обозначения в разделе 5 ТЗ и охват I01 сценариями T01 и T02. Условие R02 сверено с разделами четырёх документов. Проверены результаты T04 на границе 60 с и отдельная последовательность T06. Снимок версии 7 в ТЗ, описании программы и руководстве совпадает с файлом примера.
- `make public`. Отдельная сборка с ролями прошла проверку страниц, поискового индекса и отсутствия фамилий участников и преподавателя. В архив входит именная редакция.
- [Автономная версия](../START.html) проверена прямо из файла в отдельной папке с отключённой сетью на 1280 × 720, 1024 × 768 и 390 × 844. Программа cmd/demo собрана в WebAssembly. Проверены пять строк её вывода, правка R02 на 90 с, возврат к 60 с, обработка неверной строки и режим без WebAssembly. [Запасной PDF](../SHOW.pdf) содержит два состояния демонстрации и четыре печатных документа.
- `make print`. Сформированы четыре пары DOCX и PDF. Проверены формат A4, номера листов, объём на титуле, отдельные листы аннотации и содержания, номер издания и наличие листа регистрации изменений. Страницы в оглавлениях сверены с закладками PDF. Для печати используйте PDF. В другом редакторе замена шрифтов в DOCX может повлиять на разбивку.
- Сопоставлены тексты сайта, DOCX и PDF. Проверено наличие в обоих печатных форматах {blocks} фрагментов сайта, включая заголовки, абзацы, ячейки таблиц и листинги. При сравнении учтены различия в пробелах, переносах, оформлении заголовков и подписей к рисункам.
- Архив извлечён во временный каталог. Сверены состав дерева и суммы SHA-256. Число файлов с проверенной суммой — {count}. Сайт распакованной копии открыт по HTTP под префиксом на 1440 × 960 и 390 × 844. Проверены запрос «снимок», переход на R02, три схемы с возвратом и три положения переключателя. Внешние запросы блокировались, попыток загрузить внешние ресурсы не обнаружено.

## Результаты модели

Условия — локальные JSON, управляемое время, резерв false для формы заказа. Ниже указаны ожидаемые результаты и фактический исход проверки равенства.

- T03. Пустой кеш и неизвестный ключ дают false/default/0, загруженный флаг даёт true/snapshot/7. Совпало.
- T04. В 59 с действует версия 7, в 60 с источник default и версия 0. Совпало.
- T05. Четыре отклонённых обновления в 50 с не изменяют момент подтверждения. Резерв наступил в 60 с.
- T06. После повтора в 50 с граница переносится на 110 с. В 111 с получено false/snapshot/8. Совпало.
- T09. Восемь горутин читают и записывают данные. Значение согласуется с чётностью версии, доступны возраст и последняя ошибка. Расхождений нет.

```text
{cases}
```

## Состав и запуск

{chr(10).join(docs)}

Для защиты откройте [START.html](../START.html) в браузере. Рядом находятся [краткая инструкция](../START.txt), [выступление](../defense/talk.md) и [ответы](../defense/questions.md). Полная версия [сайта MkDocs](site/index.html) с поиском доступна через локальный HTTP-сервер по [инструкции](../README.md).

## Границы проверки

[Открытая документация](https://kenniele.github.io/docum/) выпускается отдельным запуском из main. Для сверки публикации сопоставьте первые 12 знаков ревизии внизу страницы с git_commit в manifest.json и проверьте задание deploy в [GitHub Actions](https://github.com/kenniele/docum/actions/workflows/docs.yml). Команда make release проверяет локальную поставку.

Внешние библиографические ссылки не входят в автоматическую проверку сайта. T01, T02, T07 и T08 требуют работающего API, PostgreSQL и сетевого стенда. Скорость доставки, нагрузка и экономия времени приведены как проектные оценки. Формальный нормоконтроль, коллективное утверждение и подписи не выполнялись.
"""


def main():
    src = sources()
    commit, dirty = revision()
    if commit and not dirty:
        require(set(git("ls-files").splitlines()) == {str(p) for p in src}, "Сверьте состав Git")
    metadata = {
        "version": VERSION, "git_commit": commit, "dirty": dirty,
        "built_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
        "source_tree_sha256": sha256(hashes(ROOT,src).encode()).hexdigest(),
        "sources": [str(p) for p in src], "checksums": "SHA256SUMS",
        "scope": "Учебная модель Go и документация для преподавателя",
    }
    links = verify(SITE, False)
    verify(DIST/"public", True)
    log = subprocess.check_output(["go","test","-race","-count=1","-v","./flags"],
                                  cwd=ROOT/"examples", text=True)
    cases = "\n".join(s for s in log.splitlines() if s.startswith("--- PASS: TestT"))
    require(cases.count("--- PASS:") == 5, "Не найдены результаты всех пяти сценариев")
    assets = [f.relative_to(ROOT) for f in SITE.rglob("*") if f.is_file() and f.name != ".DS_Store"]
    prints = [Path("dist/print") / (k+ext) for k in DOCS for ext in (".pdf",".docx")]
    payload = src + assets + prints
    with TemporaryDirectory(dir=DIST) as work:
        tmp = Path(work)
        stage = tmp / "package"
        for name in payload:
            file = ROOT / name
            require(not file.is_symlink() and file.is_file(), name)
            (stage / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(file, stage / name)
        (stage/"manifest.json").write_text(json.dumps(metadata, ensure_ascii=False, indent=2)+"\n")
        portable.build(stage)
        portable_check.check(stage, stage/"dist/print")
        payload.extend(Path(f) for f in portable.FILES)
        archive = tmp/"submission.zip"

        def pack(files):
            (stage/"SHA256SUMS").write_text(hashes(stage,files))
            with ZipFile(archive, "w", ZIP_DEFLATED, compresslevel=9) as z:
                for p in sorted(files + [Path("SHA256SUMS")]):
                    z.write(stage/p, str(p))

        payload.append(Path("manifest.json"))
        pack(payload)
        first = tmp/"first"
        validate(archive, first)
        blocks = check_editions(first/"dist/site", first/"dist/print")
        chrome = browser(first/"dist/site")
        payload.append(Path("dist/report.md"))
        (stage/"dist/report.md").write_text(report(metadata, links, chrome, len(payload), cases, blocks))
        pack(payload)
        final = tmp/"final"
        total = validate(archive, final)
        require(total == len(payload), "Итоговый состав изменился")
        browser(final/"dist/site")
        portable_check.check(final)
        require(subprocess.check_output(["go","run","./cmd/demo"], cwd=final/"examples") ==
                (final/"examples/testdata/demo.txt").read_bytes(), "Повторный запуск не совпал")
        require(revision() == (commit, dirty) and hashes(ROOT,src) == hashes(final,src),
                "Исходники изменились во время сборки")
        for name in ("manifest.json", "SHA256SUMS"):
            shutil.copyfile(final/name, DIST/name)
        shutil.copyfile(final/"dist/report.md", DIST/"report.md")
        with ZipFile(tmp/"defense.zip", "w", ZIP_DEFLATED) as z:
            for name in portable.FILES:
                shutil.copyfile(final/name, DIST/name)
                z.write(final/name, name)
        with ZipFile(tmp/"defense.zip") as z:
            require(all(z.read(name) == (final/name).read_bytes() for name in portable.FILES),
                    "Архив для показа расходится с полной поставкой")
        (tmp/"defense.zip").replace(DIST/"defense.zip")
        archive.replace(DIST/"submission.zip")
    sha = digest(DIST/"submission.zip")
    (DIST/"submission.zip.sha256").write_text(f"{sha}  submission.zip\n")
    (DIST/"defense.zip.sha256").write_text(f"{digest(DIST/'defense.zip')}  defense.zip\n")
    print(f"Готово: dist/submission.zip, файлов проверено — {total}, SHA-256 {sha}")


if __name__ == "__main__":
    main()
