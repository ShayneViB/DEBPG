"""业务卡共用的原生 SVG。横坐标以时段中心定位，缺测值在曲线和范围带上留空。"""
from dataclasses import dataclass
import json
from html import escape
from itertools import groupby

from common import LV, lv
from pipeline.compute import rnd


@dataclass(frozen=True)
class Plot:
    count: int
    ymax: float
    width: int = 880
    height: int = 300
    left: int = 58
    right: int = 34
    top: int = 38
    bottom: int = 38

    @property
    def step(self):
        return (self.width - self.left - self.right) / self.count

    def x(self, i):
        return self.left + (i + .5) * self.step

    def y(self, value):
        return self.top + (self.height - self.top - self.bottom) * (1 - value / self.ymax)

    def grid(self, ticks):
        return "".join(
            f"<line x1='{self.left}' x2='{self.width-self.right}' y1='{self.y(v):.1f}' y2='{self.y(v):.1f}' stroke='var(--line2)'/>"
            + label(self.left - 8, self.y(v) + 4, v, "end") for v in ticks)

    def hit(self, i, tip, after="", *, top=None, bottom=None):
        top = self.top if top is None else top
        bottom = self.y(0) if bottom is None else bottom
        return (f"<rect class='hit' x='{self.x(i-.5):.1f}' y='{top:.1f}' width='{self.step:.2f}' "
                f"height='{bottom-top:.1f}' data-tip='{escape(tip)}' data-after='{escape(after)}'/>")

    def strip(self, start, stop, color, *, top=None, bottom=None, attrs=""):
        top = self.top if top is None else top
        bottom = self.y(0) if bottom is None else bottom
        return (f"<rect x='{self.x(start-.5):.1f}' y='{top:.1f}' width='{(stop-start)*self.step:.2f}' "
                f"height='{bottom-top:.1f}' fill='{color}' {attrs}/>")

    def grades(self):
        out, lo = "", 0
        for hi, name, _, color, _ in LV:
            hi = min(hi, self.ymax)
            out += self.strip(0, self.count, color, top=self.y(hi), bottom=self.y(lo), attrs="opacity='.07'")
            out += label(self.left + 8, self.y(hi) + 16, name)
            if hi == self.ymax:
                break
            lo = hi
        return out

    def bar(self, i, value, cls="obs", fraction=.5):
        if value is None:
            return ""
        width = self.step * fraction
        return (f"<rect class='{cls}' x='{self.x(i)-width/2:.1f}' y='{self.y(value):.1f}' width='{width:.1f}' "
                f"height='{self.y(0)-self.y(value):.1f}' fill='{lv(value)[3]}' stroke='var(--ink)' stroke-width='.5'/>")

    def divider(self, i):
        x = self.x(i-.5)
        return (f"<line x1='{x:.1f}' x2='{x:.1f}' y1='{self.top}' y2='{self.y(0):.1f}' stroke='var(--ink)' stroke-dasharray='4 3'/>"
                + label(x - 6, self.top + 12, "← 已知实况", "end") + label(x + 6, self.top + 12, "模式预报 →"))

    def points(self, pairs):
        return " ".join(f"{self.x(i):.1f},{self.y(v):.1f}" for i, v in pairs)

    def line(self, values, cls="", *, start=0, stroke="var(--ink3)", width=1.2, dash="", join="round"):
        out = []
        for valid, group in groupby(enumerate(values, start), lambda p: p[1] is not None):
            if valid:
                points = list(group)
                if len(points) == 1:
                    i, v = points[0]
                    out.append(f"<circle class='{cls}' cx='{self.x(i):.1f}' cy='{self.y(v):.1f}' r='{width}' fill='{stroke}'/>")
                else:
                    out.append(f"<polyline class='{cls}' fill='none' stroke='{stroke}' stroke-width='{width}' "
                               f"stroke-linejoin='{join}' stroke-dasharray='{dash or 'none'}' points='{self.points(points)}'/>")
        return "".join(out)

    def band(self, limits, start=0):
        out = []
        for valid, group in groupby(enumerate(limits, start), lambda p: None not in p[1]):
            if valid:
                span = list(group)
                points = [(i, hi) for i, (_, hi) in span] + [(i, lo) for i, (lo, _) in reversed(span)]
                out.append(f"<polygon points='{self.points(points)}' fill='var(--accent)' opacity='.15'/>")
        return "".join(out)


def label(x, y, text, anchor="start", attrs=""):
    return f"<text x='{x:.1f}' y='{y:.1f}' text-anchor='{anchor}' {attrs}>{escape(str(text))}</text>"


def grade_key():
    entries = [(r[1], r[3]) for r in LV] + [("缺测", "var(--line2)")]
    return "<div class='grade-key'>" + "".join(
        f"<span><i aria-hidden='true' style='background:{color}'></i>{name}</span>" for name, color in entries) + "</div>"


def legend(names, model_keys=False, dashes=None):
    buttons = ""
    for i, name in enumerate(names):
        swatch = ""
        if model_keys:
            styles = dashes or DASHES
            dash = styles[i % len(styles)] or "none"
            swatch = (f"<svg class='keyline' width='22' height='8' aria-hidden='true'><line x1='0' x2='22' "
                      f"y1='4' y2='4' stroke='{STROKES[i % len(STROKES)]}' stroke-width='2' stroke-dasharray='{dash}'/></svg>")
        buttons += f"<button type='button' class='lg' data-s='s-{i}' aria-pressed='true'>{swatch}{escape(name)}</button>"
    return f"<div class='legend' role='group' aria-label='点图例显示或隐藏对应序列'>{buttons}</div>" if buttons else ""


def chart(key, plot, title, body, names=(), swipe="← 左右滑动查看全部时段",
          hint="鼠标移到或点按图中时段，查看对应数值。", *, model_keys=False, grade_legend=False,
          dashes=None, fixed_rows="", mobile_axis="", reveal_group="", readings=None):
    fixed = (f"<svg class='fixed-rows' width='{plot.left}' height='{plot.height}' aria-hidden='true'>"
             f"{fixed_rows}</svg>") if fixed_rows else ""
    axis = f"<p class='mobile-axis'>{escape(mobile_axis)}</p>" if mobile_axis else ""
    nudge = ("<div class='hour-step'><button type='button' data-step='-1' aria-label='上一小时'>上一小时</button>"
             "<button type='button' data-step='1' aria-label='下一小时'>下一小时</button></div>") if plot.count > 24 else ""
    scroll = (f"<div class='cscroll' tabindex='0' aria-label='{escape(title)}'><svg viewBox='0 0 {plot.width} {plot.height}' "
              f"width='100%' role='img' aria-label='{escape(title)}'>{body}</svg></div>")
    if fixed:
        scroll = f"<div class='chart-frame'>{scroll}{fixed}</div>"
    data = ""
    if readings is not None:
        payload = json.dumps(readings, separators=(",", ":"), ensure_ascii=False).replace("<", "\\u003c")
        data = f"<script type='application/json' class='stripe-data'>{payload}</script>"
    group = f" data-reveal-group='{escape(reveal_group)}'" if reveal_group else ""
    return (f"<div class='chart' data-chart='{key}'{group}>{legend(names, model_keys, dashes)}{grade_key() if grade_legend else ''}"
            f"{scroll}{axis}<p class='swipe'>{swipe}</p><p class='readout' aria-live='polite'>{hint}</p>{nudge}{data}</div>")


def quiz(key, question, options, fact):
    buttons = "".join(
        f"<button type='button' class='opt' data-ok='{int(ok)}' data-fb='{escape(feedback)}'>"
        f"<b>{chr(65+i)}</b>{escape(title)}</button>" for i, (title, ok, feedback) in enumerate(options))
    return (f"<div class='quiz' data-reveal='{key}'><h4>先判断再揭晓</h4><p>{escape(question)}</p>"
            f"<div class='opts'>{buttons}</div><div class='qfb' aria-live='polite' hidden><p class='verdict'></p>"
            f"<p>{escape(fact)}</p></div></div>")


# 模式线样也用于图例。国标色专用于空气质量级别。
STROKES = ("#254e44", "#975d32", "#3b607b", "#80515f", "#555e35", "#314956", "#715437")
DASHES = ("", "", "", "6 3", "6 3", "2 2", "8 3 2 3")


def model_line(plot, i, values, start=0):
    return plot.line(values, f"s-{i}", start=start, stroke=STROKES[i % len(STROKES)],
                     dash=DASHES[i % len(DASHES)], width=1.7)


def number(value, digits=1):
    if value is None:
        return "缺测"
    formatted = f"{rnd(value, digits):.{digits}f}"
    return formatted.rstrip("0").rstrip(".") if digits else formatted


def wk_button(key, title, selected):
    return (f"<button type='button' class='wk_choice' data-wk-pick='{escape(key)}' "
            f"aria-pressed='{str(selected).lower()}'>{escape(title)}</button>")


def wk_panel(key, content, selected):
    hidden = "" if selected else " hidden"
    return f"<div data-wk-panel='{escape(key)}'{hidden}>{content}</div>"


def wk_picker(label_text, choices):
    """每组使用独立的按钮和面板，同一张卡的其他图保持当前选择。"""
    buttons, panels = [], []
    for i, (key, title, content) in enumerate(choices):
        buttons.append(wk_button(key, title, i == 0))
        panels.append(wk_panel(key, content, i == 0))
    return (f"<div class='wk_picker'><div class='wk_choices' role='group' aria-label='{escape(label_text)}'>"
            + "".join(buttons) + "</div>" + "".join(panels) + "</div>")
def mo_chart(key, plot, title, body, **options):
    """月卡按日或按模式读图，沿用共用选点、图例和移动端滚动。"""
    html = chart(key, plot, title, body, **options)
    return html.replace("上一小时", "上一天").replace("下一小时", "下一天")


def mo_select(label_text, name, options):
    items = "".join(f"<option value='{escape(key)}'>{escape(title)}</option>" for key, title in options)
    return f"<label>{escape(label_text)} <select data-mo-select='{name}'>{items}</select></label>"


def pr_switch(title, choices):
    options = "".join(f"<option value='{i}'>{escape(name)}</option>" for i, (name, _) in enumerate(choices))
    if all(panel == choices[0][1] for _, panel in choices):
        return (f"<div class='pr_switch'><label>{escape(title)} <select>{options}</select></label>"
                f"<div>{choices[0][1]}</div></div>")
    panels = "".join(f"<div class='pr_panel'{'' if i == 0 else ' hidden'}>{panel}</div>"
                     for i, (_, panel) in enumerate(choices))
    return (f"<div class='pr_switch'><label>{escape(title)} <select>{options}</select></label>"
            f"{panels}</div>")


def pr_ticks(plot, times, every):
    from common import hourlab
    return "".join(label(plot.x(i), plot.y(0)+22, hourlab(times[i]), "middle")
                   for i in range(every//2, len(times), every))


def pr_stripes(key, times, series, title, *, axis, decorate=None, cell=None, after=None, grade=True, plot=None):
    """逐小时热力带。各行共享同一时轴，灰色表示缺值，装饰和热区按行显隐。"""
    from common import hourlab
    compact_labels = plot is not None
    plot = plot or Plot(len(times), 1, left=116, right=24, top=22, bottom=38)
    height = (plot.y(0)-plot.top)/len(series)
    body, fixed, rows = [], [], []
    formats, details = {}, {}

    def format_id(pool, value):
        return pool.setdefault(value, len(pool))

    # 两组交错的小时虚线叠成透明度遮罩，合并色块后仍能看见原图细微的小时分界。
    mask_id = f"hours-{key}"
    span = plot.width - plot.left - plot.right
    phase = f"{plot.step:.5f}"
    body.append(f"<defs><mask id='{mask_id}' maskUnits='userSpaceOnUse' x='{plot.left}' y='0' "
                f"width='{span}' height='{plot.height}'>"
                f"<g stroke='white' stroke-width='{plot.height}' stroke-dasharray='{phase} {phase}'>"
                f"<path d='M{plot.left} {plot.height/2:g}h{span}'/>"
                f"<path d='M{plot.left} {plot.height/2:g}h{span}' stroke-dashoffset='{phase}'/>"
                "</g></mask></defs>")

    for j, (name, values) in enumerate(series.items()):
        top = plot.top + height*j
        bottom = top + height - (3 if compact_labels else 4)
        row_label = label(plot.left-8, top+17 if compact_labels else (top+bottom)/2+4, name, "end", f"class='s-{j}'")
        fixed.append(row_label)
        colors, numbers, kinds, notes = [], [], [], []
        for i, value in enumerate(values):
            if cell:
                color, pattern, number = cell(i, value)
            elif value is None:
                color, pattern, number = "var(--line2)", "缺测", None
            else:
                color, pattern, number = lv(value)[3], f"AQI {{}}（{lv(value)[1]}）", value
            colors.append((color, pattern))
            numbers.append(number)
            kinds.append(format_id(formats, pattern))
            notes.append(format_id(details, after(name, i) if after else ""))
        row = [row_label, f"<g mask='url(#{mask_id})'>"]
        start = 0
        for (color, _), cells in groupby(colors):
            stop = start + sum(1 for _ in cells)
            row.append(plot.strip(start, stop, color, top=top, bottom=bottom))
            start = stop
        row.append("</g>")
        if decorate:
            row.append(decorate(plot, name, values, top, bottom))
        row.append(plot.strip(0, len(values), "transparent", top=top, bottom=bottom,
                              attrs=f"class='stripe-hit' data-row='{j}' data-count='{len(values)}'"))
        body.append(f"<g class='s-{j}'>" + "".join(row) + "</g>")
        rows.append([name, numbers, kinds, notes if after else []])
    if compact_labels:
        body.extend(label(plot.x(i), plot.y(0)+20, hourlab(times[i]), "middle") for i in range(0,len(times),8))
    else:
        body.append(pr_ticks(plot, times, 24 if len(times) > 96 else 12))
    payload = dict(times=[hourlab(t) for t in times], formats=list(formats), details=list(details), rows=rows)
    return chart(key, plot, title, "".join(body), [] if compact_labels else list(series), grade_legend=grade,
                 fixed_rows="" if compact_labels else "".join(fixed), mobile_axis=axis, readings=payload)


def pr_raw_table(headers, rows):
    from common import gtable
    return gtable(headers, ["<tr>" + "".join(f"<td>{escape(str(v))}</td>" for v in row) + "</tr>"
                            for row in rows])
