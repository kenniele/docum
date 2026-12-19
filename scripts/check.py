"""Проверка структуры, контрактов, локальных ресурсов и якорей после MkDocs."""
from pathlib import Path
import json
import re
import subprocess
from urllib.parse import unquote, urlsplit

from bs4 import BeautifulSoup
from common import AUTHORS, DOCS, ROOT, SITE, VERSION, code, public

COVERAGE = {
    "F01": "01", "F02": "02", "F03": "07", "F04": "03", "F05": "07",
    "R01": "03", "R02": "04 06", "R03": "05", "R04": "06 07",
    "I01": "01 02", "I02": "08", "S01": "09",
}
MODEL = {3, 4, 5, 6, 9}


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def check_expiry(docs, demo):
    tz = docs["tz"]

    def row(key):
        return tz.find(id=key).find_parent("tr").find_all("td")[-1].get_text(" ", strip=True)

    times = {int(t): value for t, value in re.findall(r"^(\d+) с +([^\s]+)$", demo, re.M)}
    require(times.get(59) == "true/snapshot/7" and times.get(60) == "false/default/0"
            and times.get(61) == "false/snapshot/8", "R02: неверный переход в демонстрации")
    require("строго меньше 60 с" in row("R02") and "от 60 с" in row("R02"),
            "R02: снимок пригоден строго до 60 с, с 60 с действует резерв")
    for t in (59, 60):
        require(f"В {t} с получено {times[t]}" in row("T04"), f"T04: расхождение с демо в {t} с")
    require("В 60 с действует версия 7" in row("T06") and "В 110 с действует резерв" in row("T06")
            and f"В 111 с получено {times[61]}" in row("T06"), "T06: повтор в 50 с сдвигает срок до 110 с")
    for key, section in (("pz", "algorithm"), ("op", "cache"), ("rp", "features")):
        body = docs[key].find(id=section).find_next_siblings()
        paragraphs = []
        for node in body:
            if node.name in ("h2", "h3"):
                break
            paragraphs.append(node.get_text(" ", strip=True))
        require("строго меньше 60 с" in " ".join(paragraphs), f"R02: проверить порог в {key}#{section}")


def check_references(docs):
    for key, article in docs.items():
        sections = article.select("h2")
        for header, (anchor, title) in zip(sections[-2:], (
            ("terms", "Перечень терминов"), ("abbreviations", "Перечень сокращений"),
        )):
            require(header.get("id") == anchor and header.get_text(strip=True) == title,
                    f"{key}: отсутствует {title}")
            names = []
            for entry in header.find_next_siblings():
                if entry.name == "h2":
                    break
                label = entry.find("strong")
                require(label and " — " in entry.get_text(), f"{key}: {entry.get_text()}")
                names.append(label.get_text())
            expected = sorted(set(names), key=lambda s: (s[0].isascii(), s.casefold().replace("ё", "е")))
            require(names and names == expected, f"{key}: порядок или повторы в {title}")
        body = " ".join(n.get_text() for n in article.find(id="terms").find_previous_siblings())
        needed = set(re.findall(r"(?<!\w)(?:ГОСТ|ЕСПД|ТЗ|API|DOCX|FK|GET|HTML|HTTPS?|JSON|PDF|PK|PUT|SDK|SHA-256|SQL|UTC|UTF-8)\b", body))
        require(needed.issubset(names), f"{key}: нет расшифровки {needed.difference(names)}")
    rp = docs["rp"]
    require(not rp.select('a[href*="../tz/"], a[href*="../op/"]')
            and not re.search(r"\b(ТЗ|R02|F05)\b", rp.text), "Руководство зависит от другого документа")
    tz = docs["tz"]
    table = tz.find(id="docs").find_next("table")
    for key, (title, _, _) in DOCS.items():
        require(any(title in row.text and code(key) in row.text for row in table.select("tr")),
                f"ТЗ, раздел 5: {title} и обозначение")
    for case, words in {"T01": ("Go", "HTTPS", "PUT", "GET", "JSON", "UTF-8"),
                        "T02": ("PostgreSQL", "аудит")}.items():
        row = tz.find(id=case).find_parent("tr").text
        require(all(word in row for word in words), f"{case}: неполная проверка I01")


def verify(site, redacted):
    site = site.resolve()
    pages = {f: BeautifulSoup(f.read_text(), "html.parser") for f in site.rglob("*.html")}
    require(len(pages) == 8, "Ожидаются 8 страниц")
    counter = 0
    for f, doc in pages.items():
        ids = [t["id"] for t in doc.select("[id]")]
        require(len(ids) == len(set(ids)), f"Повтор id в {f}")
        for t in doc.select("a[href],link[href],img[src],script[src],source[src]"):
            raw = t.get("src", t.get("href"))
            u = urlsplit(raw)
            if t.name == "a" and u.scheme == "https":
                continue
            require(not (u.scheme or u.netloc or u.path.startswith("/")), (f, raw))
            obj = (f.parent / unquote(u.path)).resolve() if u.path else f
            if obj.is_dir():
                obj /= "index.html"
            require(obj.is_relative_to(site) and obj.is_file(), (f, raw))
            if u.fragment:
                require(obj in pages and pages[obj].find(id=unquote(u.fragment)), (f, raw))
            counter += 1
    search = json.loads((site / "search/search_index.json").read_text())
    require("ru" in search["config"]["lang"], "Нет русского индекса")
    if redacted:
        for f in site.rglob("*"):
            if f.is_file() and f.suffix in {".html",".json",".svg",".js",".css",".xml"}:
                s = f.read_text()
                if f.suffix == ".json":
                    s = json.dumps(json.loads(s), ensure_ascii=False)
                require(not re.search(r"Ермилин|Поздоровкин|Волков|Боков|[\w.+-]+@[\w-]+\.\w+", s, re.I),
                        f"Персональные данные в {f}")
    docs = {k: pages[site / "espd" / k / "index.html"].article for k in DOCS}
    check_references(docs)
    for k, expected in zip(DOCS, [8, 5, 7, 5]):
        el = docs[k]
        sections = [h.text.split()[0] for h in el.select("h2") if h.text[0].isdigit()]
        require(sections == [f"{i}." for i in range(1, expected+1)], (k, sections))
        captions = [p for p in el.select("p") if p.text.startswith("Таблица ")]
        require(len(captions) == len(el.select("table")) and
                all(p.text.startswith(f"Таблица {i} — ") for i, p in enumerate(captions, 1)),
                f"Нумерация таблиц в {k}")
        require(el.select_one(".toc a") and code(k) in el.p.text and VERSION in el.p.text, k)
        if not redacted:
            require(all(AUTHORS[i] in el.p.text for i in DOCS[k][2]), k)
        for word in ("checkout.new_flow","test","prod","false","true","default","snapshot","60 с","5 с","1 с","7 с"):
            require(word in el.text, f"{word} отсутствует в {k}")
    tz = docs["tz"]
    for k, article in docs.items():
        abstract = article.select_one("h2#abstract + p")
        require(abstract and f"Издание {VERSION}." in abstract.text, f"Номер издания в {k}")
    for k in ("tz", "op", "rp"):
        for status in ("400", "401", "403", "409", "503"):
            require(status in docs[k].text, (k, status))
    require(len(docs["op"].select("img")) == 3, "Схемы")
    require(tz.select_one("#appendix") and all(tz.find("h3",string=re.compile(rf"^4\.{n}\. ")) for n in range(1,9)),
            "Подразделы ТЗ")
    rows = pages[site/"traceability/index.html"].select("article tbody tr")
    require(len(rows) == len(COVERAGE), "Число требований")
    seen = set()
    for row in rows:
        key = row.td.text.strip()
        seen.add(key)
        links = [a["href"] for a in row.select("a")]
        require(links[0].endswith(f"tz/#{key}") and any("/op/#" in a or "/pz/#" in a for a in links), key)
        require(key == "F02" or any("/rp/#" in a for a in links), key)
        for suffix in COVERAGE[key].split():
            case = "T"+suffix
            level = "модель" if int(suffix) in MODEL else "система"
            require(any(a.endswith("tz/#"+case) for a in links) and level in row.text, (key,case))
            tr = tz.find(id=case).find_parent("tr")
            require(key in tr.text and level in tr.text.lower(), (case,key))
    require(seen == COVERAGE.keys(), "Неполная матрица")
    base = ROOT / "examples"
    demo = subprocess.check_output(["go","run","./cmd/demo"], cwd=base)
    require(demo == (base/"testdata/demo.txt").read_bytes(), "Вывод демо отличается от эталона")
    check_expiry(docs, demo.decode())
    for key in ("tz", "op", "rp"):
        samples = [p.get_text().strip() for p in docs[key].select("code.language-json")]
        require((base/"testdata/v7.json").read_text().strip() in samples, f"Снимок версии 7 в {key}")
    for article in [docs["rp"], pages[site/"demo/index.html"].article]:
        samples = [p.get_text().rstrip("\n")+"\n" for p in article.select("pre code")]
        require(demo.decode() in samples, "Неверная расшифровка демонстрации")
    listing = docs["rp"].select_one("code.language-go").get_text().rstrip()
    require(listing == (base/"cmd/demo/main.go").read_text().expandtabs(4).rstrip(), "Код в РП отличается")
    print(f"Проверено {len(pages)} страниц, {counter} локальных ссылок и ресурсов, 12 требований, 9 сценариев")
    return counter


if __name__ == "__main__":
    import sys
    verify(Path(sys.argv[1]) if len(sys.argv)>1 else SITE, public())
