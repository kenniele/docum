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
    "I01": "01", "I02": "08", "S01": "09",
}
MODEL = {3, 4, 5, 6, 9}


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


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
    for k, expected in zip(DOCS, [8, 5, 7, 5]):
        el = docs[k]
        sections = [int(h.text.split()[0]) for h in el.select("h2") if h.text[0].isdigit()]
        require(sections == list(range(1,expected+1)), (k, sections))
        require(el.select_one(".toc a") and code(k) in el.p.text and VERSION in el.p.text, k)
        if not redacted:
            require(all(AUTHORS[i] in el.p.text for i in DOCS[k][2]), k)
        for word in ("checkout.new_flow","test","prod","false","true","default","snapshot","60 с","5 с","1 с","7 с"):
            require(word in el.text, f"{word} отсутствует в {k}")
    tz = docs["tz"]
    for k in ("op", "rp"):
        require(docs[k].select_one("#abstract"), k)
        for status in ("400","401","403","409","503"):
            require(status in docs[k].text, (k,status))
    require(len(docs["op"].select("img")) == 3, "Схемы")
    require(tz.select_one("#appendix") and all(tz.find("h3",string=re.compile(rf"^4\.{n} ")) for n in range(1,9)),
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
