"""独立展开图内数组，供数据核对和浏览器点击断言使用。"""
import json
import re


def reading_rows(markup):
    payload = re.search(r"<script type='application/json' class='stripe-data'>(.*?)</script>", markup, re.S)
    data = json.loads(payload[1])
    return unpack(data)


def unpack(data):
    return [[(format_point(data, row, i), data["details"][row[3][i]] if row[3] else "")
             for i in range(len(row[1]))]
            for row in data["rows"]]


def format_point(data, row, i):
    name, values, kinds, _ = row
    fields = values[i] if isinstance(values[i], list) else [values[i]]
    summary = data["formats"][kinds[i]].format(*fields)
    return "　".join(part for part in (data["times"][i], name, summary) if part)


def check_stripe(chart, width, row_index=0, fraction=.5):
    rows = unpack(json.loads(chart.locator(".stripe-data").text_content()))
    index = int((len(rows[row_index])-1) * fraction)
    row = chart.locator(".stripe-hit").nth(row_index)
    args = [index, len(rows[row_index])]
    x, y = row.evaluate("""async (row,[index,count]) => {
        const scroll=row.closest('.cscroll');
        row.scrollIntoView({block:'center',inline:'nearest',behavior:'instant'});
        const centre=()=>{ const b=row.getBoundingClientRect();
            return [b.x+b.width*(index+.5)/count,b.y+b.height/2]; };
        const frame=scroll.getBoundingClientRect();
        scroll.scrollLeft += centre()[0] - frame.left - frame.width*.7;
        await new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)));
        return centre();
    }""",args)
    if width == 375:
        chart.page.touchscreen.tap(x,y)
    else:
        chart.page.mouse.move(x,y)
    expected = rows[row_index][index][0]
    assert chart.locator(".readout").inner_text() == expected
    return expected
