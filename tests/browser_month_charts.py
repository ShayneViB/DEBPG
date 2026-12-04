"""构建后执行 python tests/browser_month_charts.py 截图目录。"""
import sys
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from playwright.sync_api import expect, sync_playwright
from chart_readings import check_stripe
from browser_charts import QuietHandler, ROOT, shot

sys.path.insert(0, str(ROOT))
from pipeline.compute import m1_target


def check_slider(page, art):
    slider = art.locator(".mo_slider input")
    total, elapsed, days, target = slider.evaluate("e => [e.dataset.total,e.dataset.elapsed,e.dataset.days,e.dataset.target].map(Number)")
    # 直接比对浏览器函数和 compute.py，覆盖等于目标、刚超目标及闰年。
    for observed, remaining, n, goal in [([30.0] * 335, 30, 30, 30), ([30.0] * 336, 30.001, 30, 30),
                                         ([32, 32], 29, 4, 30)]:
        expected = m1_target(observed, [], [remaining] * n, goal)["scenarios"]["中性"]
        actual = page.evaluate("args => mo_annualMean(...args)", [sum(observed), len(observed), n, remaining, goal])
        assert abs(actual["mean"] - expected["mean"]) < 1e-10 and actual["meets"] == expected["meets"]
    for value in ("57.2", "57.3", "39", "0"):
        slider.fill(value)
        expected = m1_target([total / elapsed] * elapsed, [], [float(value)] * days, target)["scenarios"]["中性"]
        output = art.locator(".mo_slider output").inner_text()
        shown = f"{expected['mean']:.2f}"
        if float(shown) == target and expected["mean"] != target:
            shown = f"{expected['mean']:.6f}".rstrip("0")
        assert f"全年均值 {shown} μg/m³" in output and ("，达标" in output) == expected["meets"], output
    slider.focus()
    slider.press("ArrowRight")
    assert slider.input_value() == "0.1" and "剩余日均 0.1" in art.locator(".mo_slider output").inner_text()


def chart_check(chart, width):
    svg = chart.locator(".cscroll > svg")
    assert svg.is_visible()
    if width == 375:
        assert 295 <= svg.bounding_box()["height"] <= 305
        assert chart.locator(".mobile-axis").is_visible() and chart.locator(".swipe").is_visible()
        assert chart.locator(".cscroll").evaluate("e => e.scrollWidth > e.clientWidth")
    legend = chart.locator(".legend button").first
    if legend.count():
        line = svg.locator("." + legend.get_attribute("data-s")).first
        legend.click()
        assert line.is_hidden()
        legend.click()
        assert line.is_visible()
    if svg.locator(".stripe-hit").count():
        check_stripe(chart,width)
        return
    hits = svg.locator(".hit")
    hit = hits.nth(hits.count() // 2)
    hit.evaluate("""async e => {
        e.scrollIntoView({block:'center', inline:'center', behavior:'instant'});
        await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
    }""")
    if width == 375:
        hit.tap()
    else:
        hit.hover()
    actual = chart.locator(".readout").inner_text()
    assert actual == hit.get_attribute("data-tip"), (chart.get_attribute("data-chart"), actual, hit.get_attribute("data-tip"))
    if width == 375 and chart.get_attribute("data-chart") == "mo_m1_year":
        x, y, expected = svg.evaluate("""svg => {
            const box = svg.parentElement.getBoundingClientRect();
            const x = Math.round(box.left + box.width/2), y = Math.round(box.bottom - 4);
            const dist = h => Math.abs(x - (h.getBoundingClientRect().left + h.getBoundingClientRect().width/2));
            const hit = [...svg.querySelectorAll('.hit')].reduce((a,b) => dist(a) <= dist(b) ? a : b);
            return [x,y,hit.dataset.tip];
        }""")
        chart.page.touchscreen.tap(x,y)
        expect(chart.locator(".readout")).to_have_text(expected)


def copy(page, button):
    expect(button).not_to_have_text("已复制")
    button.click()
    expect(button).to_have_text("已复制")
    return page.evaluate("""async () => {
        const item = (await navigator.clipboard.read())[0];
        return await Promise.all(['text/plain','text/html'].map(async type => (await item.getType(type)).text()));
    }""")


def visit(browser, origin, width, output):
    ctx = browser.new_context(viewport={"width": width, "height": 930}, has_touch=width == 375,
                              permissions=["clipboard-read", "clipboard-write"], reduced_motion="reduce")
    errors = []
    page = ctx.new_page()
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.route("**/*", lambda route: route.continue_() if route.request.url.startswith(origin) else route.abort())
    try:
        page.goto(origin, wait_until="domcontentloaded", timeout=60000)
        page.locator(".mrole[data-role=city]:visible").first.click()
        for card in ("m1", "m2", "m3"):
            page.locator(f"a.cardlink[href='#{card}']:visible").first.click()
            art = page.locator(f"article[data-route='{card}']:visible")
            art.wait_for()
            quiz = art.locator(".quiz:visible")
            assert quiz.count() == 1 and quiz.locator(".qfb").is_hidden()
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            selector = art.locator("select").first
            for value in selector.locator("option").evaluate_all("els => els.map(e=>e.value)"):
                selector.select_option(value)
                for i, chart in enumerate(art.locator(".chart:visible").all()):
                    chart_check(chart, width)
                    if value == selector.locator("option").first.get_attribute("value") or card != "m2":
                        shot(chart, output / f"{card.upper()}-{value}-{i+1}-{width}.png")
                if card == "m3":
                    model = art.locator("select[data-mo-select=model]:visible")
                    for name in model.locator("option").evaluate_all("els => els.map(e=>e.value)"):
                        model.select_option(name)
                        selected = art.locator("[data-mo-model]:visible")
                        assert selected.get_attribute("data-mo-model") == name
                        chart_check(selected.locator(".chart"), width)
            selector.select_option(index=0)
            if card == "m1":
                check_slider(page, art)
                art.locator(".mo_slider input").fill("57.3")
                shot(art.locator(".mo_slider"), output / f"M1-滑块-{width}.png")
                assert "约 57" not in art.inner_text()
            assert not art.locator(".reveal:visible").count()
            before = copy(page, art.locator(".copysay:visible"))
            assert "完成练习" in before[0]
            table_before = copy(page, art.locator(".copyfig:visible").first)
            assert "<table" in table_before[1] and table_before[0]
            if card == "m1":
                assert all("按整数展示" not in content for content in table_before)
            if card == "m3":
                assert all("主参考" not in content for content in table_before)
            quiz.locator("[data-ok='0']").first.click()
            assert "再想想" in quiz.locator(".qfb").inner_text()
            quiz.locator("[data-ok='1']").click()
            assert "答对了" in quiz.locator(".qfb").inner_text()
            assert ("约 57" if card == "m1" else "偏高 9 天" if card == "m2" else "MODELA") in quiz.locator(".qfb").inner_text()
            after = copy(page, art.locator(".copysay:visible"))
            assert after != before and "完成练习" not in after[0]
            if card == "m1":
                assert "按整数展示" in copy(page, art.locator(".copyfig:visible").first)[0]
            else:
                if card == "m3":
                    assert "主参考" in copy(page, art.locator(".copyfig:visible").first)[0]
                chart = art.locator(".chart:visible").nth(1 if card == "m2" else 0)
                hit = chart.locator(".hit:not([data-after=''])").first
                hit.tap() if width == 375 else hit.hover()
                assert chart.locator(".readout").inner_text() == hit.get_attribute("data-tip") + hit.get_attribute("data-after")
                shot(chart, output / f"{card.upper()}-揭晓-{width}.png")
            shot(quiz, output / f"{card.upper()}-练习-{width}.png")
            page.locator("a[href='#home']:visible").first.click()
        assert not errors, errors
    finally:
        ctx.close()


if __name__ == "__main__":
    output = Path(sys.argv[1])
    output.mkdir(parents=True, exist_ok=True)
    with ThreadingHTTPServer(("127.0.0.1", 0), partial(QuietHandler, directory=str(ROOT / "dist"))) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch()
                for width in (375, 1366):
                    visit(browser, f"http://127.0.0.1:{server.server_port}/", width, output)
                browser.close()
        finally:
            server.shutdown()
    print("375 / 1366 OK")
