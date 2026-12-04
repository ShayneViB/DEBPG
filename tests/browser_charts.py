"""构建后验收。python tests/browser_charts.py 截图目录 [--baseline 旧版dist目录]"""
import argparse
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from chart_readings import check_stripe
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def shot(locator, path):
    locator.page.mouse.move(0, 0)
    locator.evaluate("e => window.scrollTo({top:scrollY+e.getBoundingClientRect().top-110,behavior:'instant'})")
    locator.screenshot(path=path, animations="disabled")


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
                    assert svg.bounding_box()["height"] <= 305
                    if code == "p1":
                        assert chart.locator(".mobile-axis").is_visible()
                        if index == 0:
                            for grade in ("60 良/轻", "115 轻/中", "150 中/重"):
                                assert grade in chart.locator(".mobile-axis").inner_text()
                    if code == "w1":
                        fixed = chart.locator(".fixed-rows")
                        before = fixed.bounding_box()
                        chart.locator(".cscroll").evaluate("e => { e.scrollLeft = e.scrollWidth; }")
                        assert fixed.is_visible() and fixed.bounding_box()["x"] == before["x"]
                        assert fixed.locator("text").first.text_content() == "预报 AQI 范围"
                        shot(chart, output / f"w1-{index+1}-横滑行名.png")
                        chart.locator(".cscroll").evaluate("e => { e.scrollLeft = 0; }")
                button = chart.locator(".legend button").first
                if button.count():
                    line = svg.locator("." + button.get_attribute("data-s")).first
                    button.click()
                    assert line.is_hidden()
                    button.click()
                    assert line.is_visible()
                if svg.locator(".stripe-hit").count():
                    check_stripe(chart,width)
                    if width == 375:
                        before = chart.locator(".readout").inner_text()
                        chart.locator(".hour-step [data-step='1']").tap()
                        assert chart.locator(".readout").inner_text() != before
                        chart.locator(".hour-step [data-step='-1']").tap()
                        assert chart.locator(".readout").inner_text() == before
                    shot(chart, output / f"{code}-{index+1}-{width}.png")
                    continue
                hits = svg.locator(".hit")
                hit = hits.nth(hits.count() // 2)
                if width == 375:
                    hit.tap()
                else:
                    hit.hover()
                assert chart.locator(".readout").inner_text() == hit.get_attribute("data-tip")
                if width == 375 and code in ("d1", "d2", "p1"):
                    # 点在轴下而非 rect 上，核对按 x 最近选点，在热力带取最末城市。
                    svg.scroll_into_view_if_needed()
                    rects = svg.evaluate("""svg => {
                        const view = svg.parentElement.getBoundingClientRect(), box = svg.getBoundingClientRect();
                        const point = new DOMPoint(view.x+view.width/2, box.bottom-2);
                        const local = point.matrixTransform(svg.getScreenCTM().inverse());
                        const hits = [...svg.querySelectorAll('.hit')];
                        const lastRow = hits.filter(h => h.getAttribute('y') === hits.at(-1).getAttribute('y'));
                        const centre = h => h.getBBox().x + h.getBBox().width/2;
                        const best = lastRow.reduce((a,b) => Math.abs(centre(a)-local.x) < Math.abs(centre(b)-local.x) ? a : b);
                        return [point.x, point.y, best.dataset.tip];
                    }""")
                    page.touchscreen.tap(rects[0], rects[1])
                    assert chart.locator(".readout").inner_text() == rects[2]
                    chart.locator(".hour-step [data-step='1']").tap()
                    assert chart.locator(".readout").inner_text() != rects[2]
                    chart.locator(".hour-step [data-step='-1']").tap()
                    assert chart.locator(".readout").inner_text() == rects[2]
                if code != "w4":
                    shot(chart, output / f"{code}-{index+1}-{width}.png")
            assert art.locator(".quiz:visible").count() == 1
            quiz = art.locator(".quiz:visible")
            fig = quiz.locator("xpath=ancestor::figure")
            mark = fig.locator(".reveal").first
            assert mark.is_hidden() and quiz.locator(".qfb").is_hidden()
            if code == "d1":
                hidden_column = fig.locator(".calm-detail table").first.locator("th").last
                assert hidden_column.is_hidden()
                table = fig.locator(".calm-detail table").first
                assert table.evaluate("t => !forPaste(t).includes('静稳高湿小时数') && !tableText(t).includes('静稳高湿小时数')")
                assert fig.locator("rect.reveal:visible").count() == 0
            if code == "w1":
                assert art.locator(".bias-row:visible").count() == 0
            if code == "p1":
                warmup = fig.locator(".hit[data-tip^='1/23 06 时']")
                warmup.tap() if width == 375 else warmup.hover()
                assert fig.locator(".readout").inner_text().endswith("滑动窗口未满（非缺测）")
                shot(fig.locator(".chart"), output / f"p1-窗口未满-{width}.png")
                assert fig.locator(".readout").inner_text() == warmup.get_attribute("data-tip")
                event = fig.locator(".hit[data-tip^='1/23 23 时']")
                event.tap() if width == 375 else event.hover()
                assert "（起始）" not in fig.locator(".readout").inner_text()
                assert fig.locator(".start-point:visible").count() == 0
            quiz.locator(".opt[data-ok='0']").first.click()
            if code == "d1":
                assert "13 小时只按高湿统计" in quiz.locator(".verdict").inner_text()
                shot(quiz, output / f"d1-错选-{width}.png")
                assert table.evaluate("t => forPaste(t).includes('静稳高湿小时数') && tableText(t).includes('静稳高湿小时数')")
                assert hidden_column.is_visible() and fig.locator("rect.reveal:visible").count() > 0
            if code == "w1":
                assert all(chart.locator(".bias-row:visible").count() > 0 for chart in figures.all())
                shot(figures.last, output / f"w1-次周揭晓-{width}.png")
            if code == "p1":
                event.tap() if width == 375 else event.hover()
                assert "（起始）" in fig.locator(".readout").inner_text()
                assert fig.locator(".start-point:visible").count() > 0
            assert quiz.locator(".verdict").inner_text().startswith("再想想")
            quiz.locator(".opt[data-ok='1']").click()
            assert quiz.locator(".verdict").inner_text().startswith("答对了") and mark.is_visible()
            if code == "w4":
                fig.locator(".hit").nth(9).hover()
                page.mouse.move(0, 0)
                shot(fig.locator(".chart"), output / ("w4-before.png" if baseline else "w4-after.png"))
            else:
                shot(quiz, output / f"{code}-quiz-{width}.png")
                if width == 1366:
                    shot(fig.locator(".chart"), output / f"{code}-revealed-{width}.png")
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
            visit(browser, ROOT / "dist", args.output, ["w4", "d1", "d2", "w1", "p1"], 375)
        finally:
            browser.close()
