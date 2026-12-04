"""python tests/browser_wk_charts.py 截图目录。用临时端口从首页验证三张卡。"""
import sys
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from playwright.sync_api import sync_playwright
from browser_charts import ROOT, QuietHandler, shot


def clipboard(page, figure):
    button = figure.locator("button.copyfig")
    page.wait_for_function("b => b.textContent === '复制图表内容'", arg=button.element_handle())
    button.click()
    page.wait_for_function("b => b.textContent === '已复制'", arg=button.element_handle())
    return page.evaluate("""async () => {
      const item = (await navigator.clipboard.read())[0];
      return Promise.all(['text/plain','text/html'].map(async k => (await item.getType(k)).text()));
    }""")


def check_chart(chart, width):
    svg = chart.locator(".cscroll > svg")
    hit = svg.locator(".hit").nth(1)
    if width == 375:
        assert 290 <= svg.bounding_box()["height"] <= 305
        assert chart.locator(".cscroll").evaluate("e => e.scrollWidth > e.clientWidth")
        assert chart.locator(".mobile-axis").is_visible()
        chart.page.mouse.move(0, 0)
        hit.tap()
    else:
        hit.hover()
    actual = chart.locator(".readout").inner_text()
    expected = hit.get_attribute("data-tip")
    assert actual == expected, (actual, expected)


def visit(browser, origin, width, output):
    context = browser.new_context(viewport={"width":width,"height":930}, reduced_motion="reduce",
                                  has_touch=width == 375,permissions=["clipboard-read","clipboard-write"])
    page = context.new_page()
    page.set_default_timeout(8000)
    errors = []
    page.on("pageerror",lambda e:errors.append(str(e)))
    page.route("**/*",lambda r:r.continue_() if r.request.url.startswith(origin) else r.abort())
    try:
        page.goto(origin)
        page.locator(".mrole[data-role=city]:visible").first.click()
        for code,answer in (("w2","3 天"),("w3","1/25"),("d3","稳定")):
            page.locator(f"a.cardlink[href='#{code}']:visible").first.click()
            art = page.locator(f"article[data-route='{code}']:visible")
            q = art.locator(".quiz:visible")
            fig = q.locator("xpath=ancestor::figure")
            assert not q.locator(".qfb").is_visible() and not art.locator(".wk_solution:visible").count()
            assert not art.locator(".copysay:visible").count()
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            if code == "w2":
                old_clip = clipboard(page,fig)[0]
                assert "旧标准污染天数" in old_clip and "新标准污染天数" not in old_clip
                fig.get_by_role("button",name="新标准",exact=True).click()
                shot(fig.locator(".wk_choices"),output/f"W2-标准切换-{width}.png")
                before = clipboard(page,fig)
                assert "新标准污染天数" in before[0] and "答题后揭晓" in before[0]
                assert "旧标准污染天数" not in before[0] and "wk_solution" not in before[1]
                wx = art.locator("details").filter(has=art.page.locator("[data-chart='wk_w2_met']"))
                wx.locator("summary").click()
                check_chart(wx.locator(".chart"),width)
                shot(wx.locator(".chart"),output/f"W2-事后气象-{width}.png")
            elif code == "w3":
                check_chart(fig.locator(".chart:visible"),width)
                fig.get_by_role("button",name="降水",exact=True).click()
                assert not art.locator(".reveal:visible").count()
                assert "不利 / 有利" not in clipboard(page,fig)[0]
                compare = art.locator("figure").filter(has_text="图表四　当时的预报与实况对照")
                compare.get_by_role("button",name="湿度",exact=True).click()
                comparison = compare.locator(".chart:visible")
                check_chart(comparison,width)
                toggle = comparison.get_by_role("button",name="站点实况")
                toggle.click()
                assert comparison.locator("svg .s-1:visible").count() == 0
                toggle.click()
                shot(comparison,output/f"W3-预报实况-{width}.png")
                assert "扩散暂判" not in clipboard(page,compare)[0]
            else:
                fig.get_by_role("button",name="1/25",exact=True).press("Enter")
                assert "1/25" in fig.locator(".chart:visible svg[role=img]").get_attribute("aria-label")
                fig.locator("td[data-wk-pick$='01-24']").nth(1).click()
                shot(fig.locator(".wk_picker>.scroll"),output/f"D3-目标日选择-{width}.png")
                before = clipboard(page,fig)
                assert all("188" not in value for value in before)
                assert not fig.locator(".reveal:visible").count()
            selected = fig.locator(".chart:visible").first
            check_chart(selected,width)
            shot(selected,output/f"{code.upper()}-答题前-{width}.png")
            q.locator(".opt[data-ok='0']").first.click()
            assert q.locator(".verdict").inner_text().startswith("再想想")
            q.locator(".opt[data-ok='1']").filter(has_text=answer).click()
            assert q.locator(".verdict").inner_text().startswith("答对了")
            assert q.locator(".qfb").is_visible() and art.locator(".copysay:visible").count()
            after = clipboard(page,fig)[0]
            if code == "w2":
                assert "答题后揭晓" not in after and "新标准污染天数" in after
            elif code == "w3":
                assert "不利 / 有利" in after and fig.locator(".reveal:visible").count()
                assert "扩散暂判" in selected.locator(".readout").inner_text()
            else:
                assert "188" in after and fig.locator(".reveal:visible").count() == 1
            shot(selected,output/f"{code.upper()}-揭晓-{width}.png")
            shot(q,output/f"{code.upper()}-练习-{width}.png")
            print(f"{code.upper()} {width}px 图表、读数、练习、复制通过",flush=True)
            art.locator(".crumb a[href='#home']").click()
        assert not errors, errors
    finally:
        context.close()


if __name__ == "__main__":
    output = Path(sys.argv[1])
    output.mkdir(parents=True,exist_ok=True)
    server = ThreadingHTTPServer(("127.0.0.1",0),partial(QuietHandler,directory=str(ROOT/"dist")))
    thread = Thread(target=server.serve_forever,daemon=True)
    thread.start()
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            for width in (375,1366):
                visit(browser,f"http://127.0.0.1:{server.server_port}/",width,output)
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join()
