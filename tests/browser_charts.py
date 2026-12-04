"""构建后验收。python tests/browser_charts.py 截图目录 [--baseline 旧版dist目录]"""
import argparse
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def visit(browser, directory, output, codes, width, baseline=False):
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(QuietHandler, directory=str(directory)))
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    page = browser.new_page(viewport={"width": width, "height": 930}, reduced_motion="reduce", has_touch=width == 375)
    origin = f"http://127.0.0.1:{server.server_port}/"
    page.route("**/*", lambda route: route.continue_() if route.request.url.startswith(origin) else route.abort())
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    try:
        page.goto(origin, wait_until="load")
        page.locator(".mrole[data-role=city]:visible").first.click()
        for code in codes:
            page.locator(f"a.cardlink[href='#{code}']:visible").first.click()
            art = page.locator(f"article[data-route='{code}']:visible")
            art.wait_for()
            figures = art.locator(".chart:visible")
            assert figures.count() == {"w4": 1, "d1": 2, "d2": 1, "p1": 2, "w1": 2}[code], (code, figures.count())
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            for index, chart in enumerate(figures.all()):
                svg = chart.locator(".cscroll > svg")
                assert svg.is_visible()
                if width == 375:
                    assert chart.locator(".cscroll").evaluate("el => el.scrollWidth > el.clientWidth")
                    assert chart.locator(".swipe").is_visible()
                button = chart.locator(".legend button").first
                if button.count():
                    line = svg.locator("." + button.get_attribute("data-s")).first
                    button.click()
                    assert line.is_hidden()
                    button.click()
                    assert line.is_visible()
                hits = svg.locator(".hit")
                hit = hits.nth(hits.count() // 2)
                if width == 375:
                    hit.tap()
                else:
                    hit.hover()
                assert chart.locator(".readout").inner_text() == hit.get_attribute("data-tip")
                if code != "w4":
                    chart.screenshot(path=output / f"{code}-{index+1}-{width}.png", animations="disabled")
            assert art.locator(".quiz:visible").count() == 1
            quiz = art.locator(".quiz:visible")
            fig = quiz.locator("xpath=ancestor::figure")
            mark = fig.locator(".reveal").first
            assert mark.is_hidden() and quiz.locator(".qfb").is_hidden()
            quiz.locator(".opt[data-ok='0']").first.click()
            assert quiz.locator(".verdict").inner_text().startswith("再想想")
            quiz.locator(".opt[data-ok='1']").click()
            assert quiz.locator(".verdict").inner_text().startswith("答对了") and mark.is_visible()
            if code == "w4":
                fig.locator(".hit").nth(9).hover()
                page.mouse.move(0, 0)
                fig.locator(".chart").screenshot(path=output / ("w4-before.png" if baseline else "w4-after.png"))
            else:
                quiz.screenshot(path=output / f"{code}-quiz-{width}.png")
                if width == 1366:
                    fig.locator(".chart").screenshot(path=output / f"{code}-revealed-{width}.png")
            print(f"{code} {width}px：{figures.count()} 张图，读数、图例、揭晓通过")
            art.locator(".crumb a[href='#home']").click()
        assert not errors, errors
    finally:
        page.close()
        server.shutdown()
        server.server_close()
        thread.join()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--baseline", type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            if args.baseline:
                visit(browser, args.baseline, args.output, ["w4"], 1366, baseline=True)
            visit(browser, ROOT / "dist", args.output, ["w4", "d1", "d2", "w1", "p1"], 1366)
            visit(browser, ROOT / "dist", args.output, ["d1", "d2", "w1", "p1"], 375)
        finally:
            browser.close()
