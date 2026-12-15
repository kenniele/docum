"""Проверка сайта по HTTP из изолированного профиля Chrome."""
from contextlib import contextmanager
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import threading
from urllib.parse import urlparse

from playwright.sync_api import sync_playwright
from common import DIST, SITE


class Silent(SimpleHTTPRequestHandler):
    def copyfile(self, source, outputfile):
        try:
            super().copyfile(source, outputfile)
        except (BrokenPipeError, ConnectionResetError):
            pass  # Браузер покинул страницу до конца загрузки.

    def log_message(self, *args):
        pass


@contextmanager
def serve(site):
    with ThreadingHTTPServer(("127.0.0.1", 0), partial(Silent, directory=site.parent)) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}/{site.name}/"
        finally:
            server.shutdown()
            thread.join()


def check(site=SITE, address=None):
    results = DIST / "qa"
    results.mkdir(parents=True, exist_ok=True)
    with serve(site) as url, sync_playwright() as pw:
        url = address or url
        opts = {"channel": "chrome"} if os.getenv("BROWSER", "chrome") == "chrome" else {}
        browser = pw.chromium.launch(headless=True, **opts)
        print(f"Chrome {browser.version} · префикс {urlparse(url).path}")
        errors = []
        for width, height in [(1440, 960), (390, 844)]:
            ctx = browser.new_context(viewport={"width": width, "height": height},
                                      service_workers="block", locale="ru-RU")
            def restrict(route):
                if route.request.url.startswith(url):
                    route.continue_()
                else:
                    errors.append(route.request.url)
                    route.abort()
            ctx.route("**/*", restrict)
            page = ctx.new_page()
            page.set_default_timeout(7000)
            page.on("pageerror", lambda exc: errors.append(str(exc)))
            page.on("response", lambda r: errors.append((r.url,r.status)) if r.status >= 400 else None)
            for path in ["", "espd/tz/", "espd/pz/", "espd/op/", "espd/rp/", "glossary/",
                         "demo/", "traceability/"]:
                page.goto(url + path, wait_until="load")
                page.wait_for_selector("article h1")
                if page.evaluate("document.documentElement.scrollWidth > window.innerWidth"):
                    raise ValueError(f"{path} шире экрана {width}")
                if not path:
                    page.screenshot(path=results / f"home{width}.png", full_page=True)
                    for i, value in enumerate(["true/snapshot/7","false/default/0","false/snapshot/8"]):
                        page.locator(".time-controls button").nth(i).click()
                        assert page.locator(".decision code").inner_text() == value
                    if width < 600:
                        page.locator('label.md-header__button[for="__search"]').click()
                    query = page.locator(".md-search__input")
                    query.click()
                    page.wait_for_function("""() => document.querySelector('.md-search-result__meta')
                        .textContent.includes('Начните')""")
                    query.press_sequentially("снимок", delay=80)
                    query.press("End")
                    try:
                        page.wait_for_selector(".md-search-result__link")
                    finally:
                        print(width, errors, page.locator(".md-search-result__meta").text_content())
                        page.screenshot(path=results / f"search{width}.png")
                    page.keyboard.press("Escape")
                elif path == "espd/op/":
                    figures = page.locator("article button.diagram")
                    assert figures.count() == 3
                    for i in range(3):
                        btn = figures.nth(i)
                        btn.click()
                        assert page.locator("dialog[open] img").evaluate("img => img.naturalWidth === 1000")
                        page.locator("dialog[open] button").click()
                        assert btn.evaluate("b => document.activeElement === b")
                    page.locator("#sequence").scroll_into_view_if_needed()
                    page.screenshot(path=results / f"scheme{width}.png")
                elif path == "traceability/":
                    page.locator('article table a[href$="#R02"]').click()
                    page.wait_for_url("**/#R02")
                    page.wait_for_selector("tr:has(#R02)")
                    assert "60 с" in page.locator("tr:has(#R02)").inner_text()
                    page.screenshot(path=results / f"req{width}.png")
            ctx.close()
        browser.close()
        if errors:
            raise ValueError(errors)
        print("Проверены 8 страниц при 1440 и 390 px, поиск, R02, три схемы и состояния. Внешних запросов нет.")
        return browser.version


if __name__ == "__main__":
    import sys
    check(address=sys.argv[1] if len(sys.argv)>1 else None)
