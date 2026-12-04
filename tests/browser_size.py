"""对照两个独立 HTML 文件，用相同身份、视口和选点逐图比对读数并截图。"""
import argparse
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


def visit(browser, baseline, current, output, width, role):
    pages = [browser.new_page(viewport={"width": width, "height": 930},
                              has_touch=width == 375, reduced_motion="reduce") for _ in range(2)]
    errors = []
    for page, file in zip(pages, (baseline, current)):
        page.route("https://**/*", lambda route: route.abort())
        page.context.grant_permissions(["clipboard-read", "clipboard-write"])
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(file.resolve().as_uri())
        page.locator(f".mrole[data-role={role}]:visible").first.click()
    codes = pages[0].locator("a.cardlink:visible").evaluate_all("links => links.map(a => a.dataset.code)")
    for code in codes:
        articles = []
        for page in pages:
            page.locator(f"a.cardlink[data-code={code}]:visible").click()
            article = page.locator("article.card.show")
            assert article.get_attribute("data-code") == code
            articles.append(article)
        selector = ".chart:visible" if code != "A3" else "figure:visible"
        lists = [a.locator(selector).all() for a in articles]
        assert len(lists[0]) == len(lists[1]) > 0
        for j, (old, new) in enumerate(zip(*lists)):
            for name, chart in zip(("改前", "改后"), (old, new)):
                folder = output / name / role
                folder.mkdir(parents=True, exist_ok=True)
                chart.evaluate("e=>window.scrollTo({top:scrollY+e.getBoundingClientRect().top-110,behavior:'instant'})")
                chart.page.mouse.move(0, 0)
                chart.screenshot(path=folder / f"{code}-{width}-{j+1}.png", animations="disabled")
            if code == "A3":
                assert old.inner_text() == new.inner_text()
                continue
            samples = old.locator("svg .hit").evaluate_all("""hits => [0,.5,1].map(k=>{
                const h=hits[Math.floor((hits.length-1)*k)], b=h.getBBox();
                return [b.x+b.width/2,b.y+b.height/2,h.dataset.tip,h.dataset.after];
            })""")
            svg = new.locator(".cscroll > svg")
            for x, y, tip, after in samples:
                for revealed in (False, True):
                    # 练习本身另由各卡专项脚本实点，此处覆盖同一坐标答题前后的完整读数。
                    actual = svg.evaluate("""(svg,[x,y,revealed])=>{
                        svg.closest('figure').classList.toggle('revealed',revealed);
                        const p=new DOMPoint(x,y).matrixTransform(svg.getScreenCTM());
                        const h=[...svg.querySelectorAll('.hit')].find(el=>{
                            const b=el.getBBox();
                            return x>=b.x && x<=b.x+b.width && y>=b.y && y<=b.y+b.height;
                        });
                        (h||svg).dispatchEvent(new MouseEvent('click',{bubbles:true,clientX:p.x,clientY:p.y}));
                        return svg.closest('.chart').querySelector('.readout').textContent;
                    }""", [x,y,revealed])
                    assert actual == tip + (after if revealed else ""), (code,x,y,actual,tip,after)
                svg.evaluate("s=>s.closest('figure').classList.remove('revealed')")
        active = articles[1]
        if code != "A3":
            quiz = active.locator(".quiz:visible")
            expect(quiz.locator(".qfb")).to_be_hidden()
            quiz.locator(".opt[data-ok='1']").click()
            expect(quiz.locator(".verdict")).to_contain_text("答对了")
        button = active.locator(".copyfig:visible").first
        if not button.count():
            button = active.locator(".copy:visible").first
        button.click()
        expect(button).to_have_text("已复制")
        assert pages[1].evaluate("navigator.clipboard.readText()").strip()
        for art in articles:
            art.locator(".crumb a").click()
    for page in pages:
        page.close()
    assert not errors, errors


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("baseline", "current", "output"):
        parser.add_argument(arg, type=Path)
    args = parser.parse_args()
    with sync_playwright() as pw, pw.chromium.launch() as browser:
        for width in (375, 1366):
            for role in ("city","prov"):
                visit(browser, args.baseline, args.current, args.output, width, role)
