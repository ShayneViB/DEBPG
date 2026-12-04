"""构建后从首页验收 P2–P5。python tests/browser_process_charts.py 截图目录"""
import argparse
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from playwright.sync_api import expect, sync_playwright

from chart_readings import check_stripe
from browser_charts import QuietHandler, ROOT, shot


def check_chart(chart, width):
    svg = chart.locator(".cscroll > svg")
    assert svg.is_visible()
    if width == 375:
        assert 285 <= svg.bounding_box()["height"] <= 305
        assert chart.locator(".mobile-axis").is_visible()
        assert chart.locator(".cscroll").evaluate("el => el.scrollWidth > el.clientWidth")
    stripes = svg.locator(".stripe-hit")
    if stripes.count():
        expected = check_stripe(chart,width,stripes.count()-1,1)
    else:
        hits = svg.locator(".hit")
        hit = hits.first if chart.get_attribute("data-chart") == "pr_p4_source" else hits.last
        hit.evaluate("h => h.scrollIntoView({block:'center', inline:'center', behavior:'instant'})")
        box = hit.bounding_box()
        x, y = box["x"] + box["width"]/2, box["y"] + box["height"]/2
        if width == 375:
            chart.page.touchscreen.tap(x, y)
        else:
            chart.page.mouse.move(x, y)
        expect(chart.locator(".readout")).to_have_text(hit.get_attribute("data-tip"))
        expected = hit.get_attribute("data-tip")
    button = chart.locator("button.lg").first
    button.click()
    assert button.get_attribute("aria-pressed") == "false"
    assert svg.locator(".off").count()
    if width == 375 and chart.locator(".hour-step").count():
        chart.locator('.hour-step [data-step="-1"]').tap()
        assert chart.locator(".readout").inner_text() != expected
        if stripes.count():
            assert chart.evaluate("c=>!stripeSelections.get(c).hit.closest('.off')")
        else:
            assert svg.locator(".hit.selected").evaluate("el => !el.closest('.off')")
    button.click()
    chart.locator(".cscroll").evaluate("e => { e.scrollLeft = 0; }")


def copied(page, figure):
    page.evaluate("navigator.clipboard.writeText('')")
    button = figure.locator(".copyfig")
    button.click()
    expect(button).to_have_text("已复制")
    page.wait_for_function("async () => (await navigator.clipboard.readText()).length > 0")
    return page.evaluate("navigator.clipboard.readText()")


def visit(browser, origin, output, width, role):
    page = browser.new_page(viewport={"width": width, "height": 930}, has_touch=width == 375, reduced_motion="reduce")
    page.context.grant_permissions(["clipboard-read", "clipboard-write"], origin=origin)
    page.route("**/*", lambda route: route.continue_() if route.request.url.startswith(origin) else route.abort())
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    try:
        page.goto(origin)
        page.locator(f".mrole[data-role='{role}']:visible").first.click()
        for code in ("p2", "p3", "p4", "p5"):
            page.locator(f"a.cardlink[href='#{code}']:visible").first.click()
            article = page.locator(f"article[data-route='{code}']:visible")
            article.wait_for()
            quiz = article.locator(".quiz:visible")
            figure = quiz.locator("xpath=ancestor::figure")
            assert quiz.count() == 1 and quiz.locator(".qfb").is_hidden()
            assert article.locator(".pr_answer:visible,.step[data-step='3'] .say:visible,.copysay:visible").count() == 0
            charts = article.locator(".chart[data-chart^='pr_']:visible")
            assert charts.count() == (2 if code in ("p4", "p5") else 1)
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            select = article.locator(".pr_switch select:visible")
            for mode in range(2 if select.count() else 1):
                if select.count():
                    select.select_option(str(mode))
                for i, chart in enumerate(charts.all(), 1):
                    check_chart(chart, width)
                    if role == "city":
                        shot(chart, output / f"{code}-{width}-{mode+1}-{i}.png")
            if select.count():
                select.select_option("0")
            before = copied(page, figure)
            assert before.strip() and all(text not in before for text in ("最高预警级别", "最早可解除", "满足条数", "供体（按占比降序）")), (code, before[:200])
            quiz.locator(".opt[data-ok='0']").first.click()
            assert quiz.locator(".verdict").inner_text().startswith("再想想")
            quiz.locator(".opt[data-ok='1']").click()
            assert quiz.locator(".verdict").inner_text().startswith("答对了")
            assert figure.locator(".pr_answer:visible").count()
            assert article.locator(".step[data-step='3'] .say:visible").count()
            assert copied(page, figure) != before
            if role == "city":
                shot(quiz, output / f"{code}-{width}-练习.png")
                if code in ("p2", "p3"):
                    shot(charts.first, output / f"{code}-{width}-揭晓.png")
            article.locator(".crumb a[href='#home']").click()
            print(f"{code} {role} {width} 通过", flush=True)
        assert not errors, errors
    finally:
        page.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    output = parser.parse_args().output
    output.mkdir(parents=True, exist_ok=True)
    with ThreadingHTTPServer(("127.0.0.1", 0), partial(QuietHandler, directory=str(ROOT / "dist"))) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with sync_playwright() as pw:
                with pw.chromium.launch() as browser:
                    for width in (375, 1366):
                        for role in ("city", "prov"):
                            visit(browser, f"http://127.0.0.1:{server.server_port}", output, width, role)
        finally:
            server.shutdown()
            thread.join()
