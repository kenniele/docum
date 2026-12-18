"""Показ учебного проекта с флешки. HTML содержит документы, снимки и программу Go."""
from base64 import b64encode
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup
from jinja2 import Environment, FileSystemLoader, StrictUndefined
from pypdf import PdfReader

from common import DIST, DOCS, PRINT, ROOT, SITE, VERSION, code

TEMPLATES = ROOT / "templates"
EXAMPLES = ROOT / "examples"
STANDARDS = {"tz": "19.201-78", "op": "19.402-78", "pz": "19.404-79", "rp": "19.504-79"}
PAGES = {f"/espd/{key}/": key for key in DOCS}
PAGES.update({"/traceability/": "matrix", "/demo/": "demo", "/glossary/": "glossary", "/": "home"})
FILES = ("START.html", "START.txt", "SHOW.pdf")


def encode(path):
    return b64encode(path.read_bytes()).decode("ascii")


def article(path, key):
    node = BeautifulSoup((SITE / path.strip("/") / "index.html").read_text(), "html.parser").article
    for target in node.select("[id]"):
        target["id"] = key + "-" + target["id"]
    for a in node.select("a[href]"):
        url = urlsplit(urljoin(path, a["href"]))
        if url.scheme == "https":
            a["target"], a["rel"] = "_blank", "noopener noreferrer"
            continue
        a["href"] = "#" + PAGES[url.path] + ("-" + url.fragment if url.fragment else "")
    for img in node.select("img[src]"):
        svg = SITE / urljoin(path, img["src"]).lstrip("/")
        img["src"] = "data:image/svg+xml;base64," + encode(svg)
    for table in node.find_all("table"):
        table.wrap(BeautifulSoup('<div class="scroll"></div>', "html.parser").div)
    return node.decode_contents()


def build(target):
    root = Path(subprocess.check_output(["go", "env", "GOROOT"], text=True).strip())
    runtime = root / "lib/wasm/wasm_exec.js"
    if not runtime.exists():
        runtime = root / "misc/wasm/wasm_exec.js"
    license_path = root / "LICENSE"
    if not license_path.exists():
        license_path = root.parent / "LICENSE"
    with TemporaryDirectory() as work:
        binary = Path(work) / "demo.wasm"
        subprocess.run(["go", "build", "-buildvcs=false", "-trimpath", "-ldflags=-s -w",
                        "-o", binary, "./cmd/demo"], cwd=EXAMPLES,
                       env=dict(os.environ, GOOS="js", GOARCH="wasm", CGO_ENABLED="0",
                                GOCACHE=str(DIST / "cache/go")), check=True)
        wasm = encode(binary)
    docs = {k: dict(name=title, standard=STANDARDS[k], code=code(k),
                    sheets=len(PdfReader(PRINT / f"{k}.pdf").pages) - 1)
            for k, (title, _, _) in DOCS.items()}
    files = [f"docs/espd/{k}.md" for k in DOCS] + [
        "examples/cmd/demo/main.go", "examples/flags/client.go", "examples/flags/client_test.go",
        "scripts/check.py", "Makefile", ".github/workflows/docs.yml"]
    sources = {f: (ROOT / f).read_text() for f in files}
    lines = sources["docs/espd/tz.md"].splitlines()
    line, = [i for i, t in enumerate(lines) if t.startswith("| R02 |")]
    template = Environment(loader=FileSystemLoader(TEMPLATES), autoescape=True,
                           undefined=StrictUndefined).get_template("portable.html")
    rendered = template.render(
        pages={k: article(p, k) for p, k in PAGES.items()}, docs=docs, sources=sources,
        pdfs={k: encode(PRINT / f"{k}.pdf") for k in DOCS}, line=line + 1, row=lines[line],
        version=VERSION, runtime=runtime.read_text(), license=license_path.read_text(),
        wasm=wasm, reference=(EXAMPLES / "testdata/demo.txt").read_text(),
        snapshots={f"testdata/v{i}.json": (EXAMPLES / f"testdata/v{i}.json").read_text()
                   for i in [7, 8]},
        css=(TEMPLATES / "portable.css").read_text(), js=(TEMPLATES / "portable.js").read_text(),
        interaction=(ROOT / "docs/assets/interactive.js").read_text().replace("img[src$='.svg']", "img"),
        style=(ROOT / "docs/assets/site.css").read_text())
    target.mkdir(exist_ok=True, parents=True)
    (target / "START.html").write_text(rendered, encoding="utf-8")
    (target / "START.txt").write_text((ROOT / "defense/start.txt").read_text(),
                                      encoding="utf-8-sig", newline="\r\n")


if __name__ == "__main__":
    build(DIST)
