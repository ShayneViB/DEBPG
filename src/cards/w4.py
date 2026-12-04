"""样板城市十天预报，由 pipeline/sample_models.py 生成数据。"""
import math
from common import LV, lv, lvtd, fig, gtable, daylab, load

DATA = load("sample_models_january.json")
RESULT = DATA["w4"]
DAILY = RESULT["matrix"]
VN = list(DAILY)
ST = RESULT["days"]
DAYS = [r["date"] for r in ST]
NOTE = "样板城市 2054 年 1 月 22 日 20 时起报，1 月 23 日至 2 月 1 日。"
PN = {"PM25": "PM2.5", "PM10": "PM10", "SO2": "SO2", "NO2": "NO2", "CO": "CO", "O3_8h": "O3"}


def primary(r):
    return "、".join(PN[p] for p in r["prim"]) or ("并列待核" if r.get("review_tie") else "—")


def chips():
    return "<div class='chips'>%s</div>" % "".join("<span class='chip' style='background:%s;color:%s'>%s　RGB %s</span>" % (l[3], l[4], l[2], l[3][4:-1]) for l in LV)

def review_table(role):
    rows = []
    for r in RESULT["cities"]:
        if role == "city" and r["city"] != "样板城市":
            continue
        cells = [r["region"], r["city"], *[f"{r[k]:g}" if r[k] is not None else "缺测"
                                         for k in ("pm25", "pm10", "no2", "o3")]]
        a = r["aqi"]
        aq = lvtd(f"{a:g}", lv(a)[2]) + lvtd(lv(a)[1], lv(a)[2]) if a is not None else "<td colspan='2'>缺测</td>"
        rows.append("<tr>" + "".join(f"<td>{v}</td>" for v in cells) + aq + f"<td>{r['primary']}</td></tr>")
    return gtable(["区域", "城市", "PM2.5", "PM10", "NO2", "O3-8h", "实况 AQI", "级别", "首污"], rows)


def matrix():
    rows = []
    for n, series in DAILY.items():
        days = {r["d"]: r for r in series["days"]}
        cells = []
        for i, date in enumerate(DAYS):
            r = days.get(date)
            if not r or r["aqi"] is None:
                cells.append("<td>缺测</td>")
            else:
                cells.append(lvtd(f"{r['aqi']}<small>{primary(r)}</small>", lv(r["aqi"])[2], "c far" if i >= 7 else "c"))
        rows.append(f"<tr><td>{n}</td>{''.join(cells)}</tr>")
    return gtable(["模式", *map(daylab, DAYS)], rows)


OBS_B = RESULT["obs_before"]
OBS_A = {r["date"]: r for r in RESULT["obs_after"]}


def spread_chart():
    """多模式预报曲线与实况：左段为起报前 8 天实况柱，右段为未来十天各模式细线、中位数粗线和最低到最高色带。
    预报期实况柱默认隐藏，读者在下方练习作答后揭晓（class reveal）。模式线可点图例显隐（class s-序号）。"""
    W, H, L, R, T, B = 880, 320, 46, 110, 28, 48
    xs = [r["date"] for r in OBS_B] + DAYS
    n = len(xs) - 1
    top = max([r["max"] for r in ST] + [r["aqi"] for r in OBS_B] + [r["aqi"] for r in OBS_A.values()])
    ymax = max(100, 50 * math.ceil(top / 50))
    step = (W - L - R) / (n + 1)
    x = lambda i: L + step * (i + .5)
    y = lambda v: T + (H - T - B) * (1 - v / ymax)
    k0 = len(OBS_B)
    s = ""
    lo = 0
    for l in LV:
        if lo >= ymax: break
        hi = min(l[0], ymax)
        s += "<rect x='%d' y='%.1f' width='%d' height='%.1f' fill='%s' opacity='.07'/><text x='%d' y='%.1f'>%s</text>" % (L, y(hi), W - L - R, y(lo) - y(hi), l[3], L + 8, y(hi) + 16, l[1])
        lo = l[0]
    for v in range(0, ymax + 1, 50):
        s += "<line x1='%d' x2='%d' y1='%.1f' y2='%.1f' stroke='var(--line2)'/><text x='%d' y='%.1f' text-anchor='end'>%d</text>" % (L, W - R, y(v), y(v), L - 8, y(v) + 4, v)
    s += "<text x='%.1f' y='%d' text-anchor='middle'>日期（%s 年）</text><text x='%d' y='12' text-anchor='end'>AQI</text>" % ((L + W - R) / 2, H - 6, DAYS[0][:4], L - 8)
    for i, d in enumerate(xs):
        s += "<text x='%.1f' y='%d' text-anchor='middle'>%s</text>" % (x(i), H - B + 17, daylab(d))
    xi = x(k0 - 0.5)
    s += "<line x1='%.1f' x2='%.1f' y1='%d' y2='%d' stroke='var(--ink)' stroke-dasharray='4 3'/><text x='%.1f' y='%d' text-anchor='end'>← 已知实况</text><text x='%.1f' y='%d'>模式预报 →</text>" % (xi, xi, T, H - B, xi - 6, T + 12, xi + 6, T + 12)
    bw = step * 0.5
    def bar(i, r, cls):
        a = r["aqi"]
        l = lv(a)
        return "<rect class='%s' x='%.1f' y='%.1f' width='%.1f' height='%.1f' fill='%s' stroke='var(--ink)' stroke-width='.5'><title>%s 实况 AQI %d（%s）</title></rect>" % (
            cls, x(i) - bw / 2, y(a), bw, y(0) - y(a), l[3], daylab(r["date"]), a, l[1])
    s += "".join(bar(i, r, "obs") for i, r in enumerate(OBS_B) if r["aqi"] is not None)
    s += "".join(bar(k0 + i, OBS_A[d], "obs reveal after") for i, d in enumerate(DAYS) if d in OBS_A and OBS_A[d]["aqi"] is not None)
    s += "<text class='reveal' x='%.1f' y='%d' style='font-weight:700'>柱：事后实况</text>" % (xi + 6, T + 28)
    band = [(x(k0 + i), y(r["max"])) for i, r in enumerate(ST)] + [(x(k0 + i), y(r["min"])) for i, r in reversed(list(enumerate(ST)))]
    s += "<polygon points='%s' fill='var(--accent)' opacity='.15'/>" % " ".join("%.1f,%.1f" % p for p in band)
    for m, name in enumerate(VN):
        s += "<polyline class='s-%d' fill='none' stroke='var(--ink3)' stroke-width='1.2' points='%s'><title>%s</title></polyline>" % (
            m, " ".join("%.1f,%.1f" % (x(k0 + i), y(r["aqi"])) for i, r in enumerate(DAILY[name]["days"])), name)
    s += "<polyline fill='none' stroke='var(--accent)' stroke-width='2.5' stroke-linejoin='round' points='%s'/>" % " ".join("%.1f,%.1f" % (x(k0 + i), y(r["median"])) for i, r in enumerate(ST))
    s += "".join("<circle cx='%.1f' cy='%.1f' r='3.5' fill='var(--accent)' stroke='var(--surface)' stroke-width='2'/>" % (x(k0 + i), y(r["median"])) for i, r in enumerate(ST))
    s += "<text x='%.1f' y='%.1f' style='fill:var(--accent);font-weight:700'>中位数 %d</text>" % (x(n) + 10, y(ST[-1]["median"]) + 4, ST[-1]["median"])
    for i, r in enumerate(OBS_B):
        tip = "%s　实况 AQI %s（起报前已知）" % (daylab(r["date"]), "缺测" if r["aqi"] is None else "%d，%s" % (r["aqi"], lv(r["aqi"])[1]))
        s += "<rect class='hit' x='%.1f' y='%d' width='%.1f' height='%d' data-tip='%s'/>" % (x(i) - step / 2, T, step, H - T - B, tip)
    for i, r in enumerate(ST):
        o = OBS_A.get(r["date"])
        tip = "%s　中位数 %d，范围 %d–%d；%s" % (daylab(r["date"]), r["median"], r["min"], r["max"], "，".join("%s %d" % (m, DAILY[m]["days"][i]["aqi"]) for m in VN))
        after = "　事后实况 AQI %d（%s）" % (o["aqi"], lv(o["aqi"])[1]) if o and o["aqi"] is not None else ""
        s += "<rect class='hit' x='%.1f' y='%d' width='%.1f' height='%d' data-tip='%s' data-after='%s'/>" % (x(k0 + i) - step / 2, T, step, H - T - B, tip, after)
    legend = "".join("<button type='button' class='lg' data-s='s-%d' aria-pressed='true'>%s</button>" % (m, name) for m, name in enumerate(VN))
    return ("<div class='chart' data-chart='w4'><div class='legend' role='group' aria-label='点模式名显示或隐藏它的预报线'>%s</div>"
            "<div class='cscroll'><svg viewBox='0 0 %d %d' width='100%%' role='img' aria-label='起报前实况与多模式逐日 AQI 预报'>%s</svg></div>"
            "<p class='swipe'>← 左右滑动查看预报段</p><p class='readout' aria-live='polite'>鼠标移到（或点按）某一天，这里显示当天各模式数值。</p></div>") % (legend, W, H, s)


def quiz():
    """先判断再揭晓：同一天三种结论写法，选完揭晓预报期实况。数据全部来自 RESULT，不手写数值。"""
    six = ST[:6]
    ex = ST[1]                      # 例题日：分歧最大的前几天之一，图表三与汇报范例也用它
    exi = 1
    top = max(VN, key=lambda m: DAILY[m]["days"][exi]["aqi"])
    top_v = DAILY[top]["days"][exi]["aqi"]
    over_med = sum(OBS_A[r["date"]]["aqi"] > r["median"] for r in six)
    in_range = sum(r["lo"] <= OBS_A[r["date"]]["aqi"] <= r["hi"] for r in ST)
    over_max = [daylab(r["date"]) for r in ST if OBS_A[r["date"]]["aqi"] > r["max"]]
    mid = [r for r in ST if lv(OBS_A[r["date"]]["aqi"])[2] == "中" and r["level"] == "轻"]
    tail_low = sum(OBS_A[r["date"]]["aqi"] < r["median"] for r in ST[6:])
    o = OBS_A[ex["date"]]["aqi"]
    fact = ("%s 事后实况 AQI %d（%s）。前 6 天实况有 %d 天高于模式中位数；10 天里实况落在“中位数上下各 10”范围内的只有 %d 天；%s"
            "结论写成轻度、实况却达到中度的有 %s。后 4 天有 %d 天实况低于中位数，按最高模式写会连续报高。") % (
        daylab(ex["date"]), o, lv(o)[1], over_med, in_range, ("超过所有模式最高值的有 %s；" % "、".join(over_max)) if over_max else "",
        "、".join(daylab(r["date"]) for r in mid) or "无", tail_low)
    span = "%d–%d" % (ex["lo"], ex["hi"])
    opts = [
        ("a", "%s：%s污染，AQI %s" % (daylab(ex["date"]), lv(ex["median"])[1][:2], span), False,
         "只写中位数范围。这一天各模式最高与最低相差超过 50，按本卡规则必须补写最重可能达到的级别。"),
        ("b", "%s：%s污染，AQI %s；模式分歧大，最重可能达到%s（AQI %d）" % (daylab(ex["date"]), lv(ex["median"])[1][:2], span, lv(top_v)[1], top_v), True,
         "这是本卡的写法（宁防漏报）：主结论按中位数，不夸大；各模式最高与最低相差超过 50 时，补写最重可能达到的级别。"),
        ("c", "%s：%s，AQI %d–%d（按最高的 %s）" % (daylab(ex["date"]), lv(top_v)[1], top_v - 10, top_v + 10, top), False,
         "只按最高模式写。最高模式常常偏高，连续这样写会报高、失去可信度。"),
    ]
    btns = "".join("<button type='button' class='opt' data-ok='%d' data-fb='%s'><b>%s</b>%s</button>" % (ok, fb, k.upper(), t) for k, t, ok, fb in opts)
    return ("<div class='quiz' data-reveal='w4'><h4>先判断再揭晓</h4>"
            "<p>%s 这一天，模式中位数 %d，各模式从 %d 到 %d，最高是 %s。下面三种写法，你会怎么写？选完后图上会显示这 10 天的事后实况。</p>"
            "<div class='opts'>%s</div><div class='qfb' hidden><p class='verdict'></p><p>%s</p></div></div>") % (
        daylab(ex["date"]), ex["median"], ex["min"], ex["max"], top, btns, fact)


def final_table():
    head = "".join(f"<th colspan='3' class='{'far' if i >= 7 else ''}'>{daylab(r['date'])}（第{i+1}天）</th>"
                   for i, r in enumerate(ST))
    cells = []
    for i, r in enumerate(ST):
        cls = "lv far" if i >= 7 else "lv"
        cells.append(f"<td>{r['lo']}–{r['hi']}</td>" + lvtd(r['level'], r['level'], cls) + f"<td>{primary(r)}</td>")
    return ("<div class='scroll'><table class='g'><tr><th rowspan='2'>城市</th>" + head + "</tr><tr>" +
            "<th>AQI范围</th><th>级别</th><th>首污</th>" * len(ST) + "</tr><tr><td>样板城市</td>" +
            "".join(cells) + "</tr></table></div>")


def figs(role=None):
    return [
        fig("图表〇　昨日空气质量回顾", "回顾本市实况" if role == "city" else "回顾数据包覆盖的城市",
            "交付件", review_table(role), "2054 年 1 月 21 日城市日均实况，AQI 使用存档值，浓度单位 μg/m³。", out=True, sample=True),
        fig("图表一　多模式逐日 AQI 等级矩阵", "看各模式是否一致", "自用", matrix(), NOTE + "格内列 AQI 和首污。", sample=True),
        fig("图表二　多模式预报曲线与实况", "看模式分歧和最近实况", "自用", spread_chart() + quiz(),
            NOTE + "柱为实况日均 AQI，按国标六级上色；色带为各模式最高到最低，粗线为中位数，细线为各模式（点上方模式名可显示或隐藏，隐藏不改变色带和中位数）。鼠标移到或点按某一天，图下显示当天数值。", sample=True),
        fig("图表三　未来十天空气质量预报结论与刷色表", "样板城市级预报", "交付件", final_table(),
            NOTE + "范围取中位数上下各 10。第 8 至 10 天仅作趋势参考。", out=True, sample=True),
    ]


def _review():
    lines = []
    for name, r in RESULT["regions"].items():
        levels = "、".join(f"{l} {n} 个" for l, n in r["levels"].items())
        pols = "、".join(PN.get(p, p) for p in r["primary"])
        lines.append(f"{name}为{levels}，AQI {r['min']:g}–{r['max']:g}，{'、'.join(r['highest'])}最高，首污有{pols or '无'}")
    return "<p>1 月 21 日，按数据包覆盖的城市回顾。" + "。".join(lines) + "。</p>"


def _forecast():
    paragraphs = []
    levels = {entry[2]: entry[1] for entry in LV}
    for r in RESULT["segments"]:
        start, end = r["start"], r["end"]
        date = f"{int(start[4:6])}月{int(start[6:8])}日"
        if start != end:
            date += f"至{int(end[4:6])}月{int(end[6:8])}日"
        upper = f"。分歧较大，最重可能达到{lv(r['upper'])[1]}（AQI {r['upper']}）" if r["upper"] is not None else ""
        grade = "至".join(levels[code] for code in r["level"].split("-"))
        paragraphs.append(f"<p>{date}，样板城市预计为{grade}，AQI 为 {r['lo']}–{r['hi']}，首要污染物为 {primary(r)}{upper}。</p>")
    return "".join(paragraphs)


def _ai_out():
    dates = "、".join(daylab(d) for d in RESULT["divergence"])
    return (f"<p>{len(VN)} 个模式参与，模式差值超过 50 的日期为{dates or '无'}。"
            f"与前一次起报的共同预报日相比，AQI 中位数平均变化 {RESULT['overall_change']:+.1f}。</p>" + _forecast())


# ---------- 第 5 步：话术部件 ----------
S5_BEFORE = """<h3>一段结论的五个部件</h3><div class="anat">
<div><i>①</i><b>时段</b>按扩散条件的转折切分，一周分 2 到 4 段。</div>
<div><i>②</i><b>形势与扩散条件</b>一个主导因素，加一个定性判断。</div>
<div><i>③</i><b>分区域的级别</b>先说重的区域，再说其余；可能更重的城市和日期单独点出。</div>
<div><i>④</i><b>AQI 范围与首要污染物</b>每段都写 AQI 范围；首污按多数意见写一项。</div>
<div><i>⑤</i><b>管理含义</b>结论之后补一句：持续时间长对应预警提前量，传输明显对应联动范围，见卡 P2、P4。</div></div>
<div class="say"><span class="lab">句式</span><p><span class="slot">×日（至×日）</span>，<span class="slot">主导天气因素</span>，扩散条件<span class="slot">较好／一般／转差／较差</span>，预测空气质量为<span class="slot">级别</span>，AQI 为<span class="slot">范围</span>，首要污染物为<span class="slot">污染物</span>。</p></div>
<div class="say"><span class="lab">实际范例：样板城市监测站 2054 年 11 月 13 日周会商结论（节选）</span><p>11月14日，空气湿度增大，有利于污染物的吸湿增长，偏东风有所加强，可能受到上游污染传输影响，预测空气质量为中度-重度污染，AQI为185-215。</p><p>11月16日，继续受降水过程和偏西气流影响，湿清除条件和扩散条件较好，预测空气质量为良，AQI为65-95。</p><p>关注重点：13-15日污染过程，17日、19日前后上游起沙情况，以及降水的调整。</p></div>
<div class="say"><span class="lab">模式与订正说明（放在模式预报页或结论前）</span><p>今日各模式一致性较好，13–15 日均预报轻至中度污染、14 日有重度污染风险；与上次起报相比，对整体有所调高。<span class="note">（参照样板城市监测站 2054-11-13 第 19 页）</span></p></div>
<div class="say"><span class="lab">关注重点（刷色表下固定一行）</span><p>写两三件需要盯住的事：可能的污染过程、各模式分歧大的日期、需要核实的上游起沙或降水调整。</p></div>
<div class="say"><span class="lab">管理含义（示例文字，接在结论之后）</span><p>本轮过程持续约 2 天，建议提前 48 小时研判预警（卡 P2）；前期偏东风，区域四污染向区域一汇聚，建议与邻市乙、协作省份乙南部同步沟通（卡 P4）。剩余时段完成月度目标的压力见卡 M1。</p></div>
<div class="say"><span class="lab">宁防漏报（模式分歧大时）</span><p>结论按各模式中位数写，再补一句上限情景：“若静稳持续时间长于预期，<span class="slot">×日</span>最重可能达到<span class="slot">更高级别</span>。”</p></div>
<h3>实况回顾</h3>""" + _review()

S5_AFTER = """<h3>换季时的写法</h3><div class="season">
<div class="box"><h4>臭氧季（通常 5 至 9 月）</h4><ul><li>“扩散条件”换成“光化学条件”：气温、日照、湿度、是否受副高控制。</li><li>污染集中在午后，可写“午后至傍晚”这样的时段。</li><li>首要污染物写 O3，并附 O3 浓度范围刷色。</li></ul>
<div class="say"><span class="lab">示例文字，非实际预报</span><p>×日至×日，<span class="bad">受副热带高压控制，晴热少云，午后最高气温超过 35℃，光化学反应条件有利</span>。区域一地区以良至轻度污染为主，<span class="bad">部分城市×日午后可能出现中度污染</span>；区域二、区域三以良为主。首要污染物主要为O3。</p></div></div>
<div class="box"><h4>沙尘过程（多见于春季，西北各省有沙尘会商机制）</h4><ul><li>写清沙尘的来向、影响区域和大致时段。</li><li>首要污染物写 PM10，说明沙尘过后空气质量会较快好转。</li><li>沙尘造成的重污染，按预案以发布健康防护提示为主，不按 PM2.5 过程建议启动应急减排；判别方法见卡 P5。</li></ul>
<div class="say"><span class="lab">示例文字，非实际预报</span><p>×日午后至夜间，<span class="bad">受上游沙尘传输影响，区域二地区可能出现浮尘天气，区域一北部局地受影响</span>。区域二以轻度至中度污染为主；区域一、区域三以良为主。首要污染物主要为PM10。<span class="good">×日起冷空气过境，沙尘影响减弱</span>，空气质量将逐步好转。</p></div></div></div>
<p class="note">书面材料中，不利条件和较重污染用红色加粗，有利条件用绿色加粗，其余保持黑色。一段话里标色不超过两处。</p>
<h3>规范用词</h3><div class="scroll"><table class="t"><tr><th>要表达的意思</th><th>规范写法</th><th>不要这样写</th></tr>
<tr><td>扩散条件的五档</td><td>较好、一般、有所转差、较差、持续转差</td><td>很好、不太行、比较糟糕</td></tr>
<tr><td>主导因素</td><td>受高空槽东移影响；受冷空气影响；转为高压后部；气压场较弱；偏南气流主导；受降水影响</td><td>天气不好；天气帮忙</td></tr>
<tr><td>一个级别</td><td>以良为主；以中度污染为主</td><td>AQI 大概一百多</td></tr>
<tr><td>跨两个级别</td><td>以良至轻度污染为主；以轻至中度污染为主</td><td>良或者轻度、中度都有可能</td></tr>
<tr><td>局部更重</td><td>局地可能出现轻度污染；部分城市×日可能出现重度污染；可能出现短时重度污染</td><td>个别地方会很差</td></tr>
<tr><td>首要污染物</td><td>首要污染物主要为PM2.5；主要为PM2.5或PM10</td><td>主要是颗粒物</td></tr>
<tr><td>臭氧季的条件</td><td>光化学反应条件有利；受副热带高压控制，晴热少云</td><td>太阳大、天太热</td></tr>
<tr><td>沙尘</td><td>受上游沙尘传输影响，可能出现浮尘天气；沙尘影响减弱</td><td>刮沙子了</td></tr>
<tr><td>把握不大</td><td>各模式对×日的判断分歧较大，将于×日会商后更新</td><td>应该、估计、差不多</td></tr></table></div>
"""

def _prompt(role, prov_cmp):
    """第 4 步提示词。地市版多一步“与省站对照”；省级自己就是省站，没有这一步。"""
    steps = [
        "回顾（给了实况表时才写）：各区域以什么级别为主、AQI 区间、最高的城市、首要污染物。",
        "模式与订正说明，一句话：各模式是否一致，分歧大的是哪几天；给了上次起报结果时，说明这次整体调高还是调低。",
        "十天结论：第 7 步的分时段结论，加逐日刷色表（日期、AQI 范围、级别、首要污染物）。",
        "关注重点，一行：可能的污染过程、分歧大的日期、需要核实的沙尘；降水等气象调整留给预报员补充。",
    ] + (["与省站对照（给了省站结论时才写）：相差一个级别以上的日期单独列出，提醒预报员准备理由。"] if prov_cmp else []) + [
        "需要人工复核的事项。",
    ]
    extra = "、省站对本区域的结论" if prov_cmp else ""
    return """你是ROLE环境空气质量预报员的助手。我会提供：
- 若干模式的逐小时预报文件：time（年月日时） PM25 PM10 CO NO2 SO2 O3_1h O3_8h；CO 单位 mg/m³，其余 μg/m³；-999 为缺测。
- 可选：昨日各城市实况表、上次起报结果EXTRA。

只依据我提供的数据。拿不准的地方直接说明，不要补充数据中没有的天气原因。

一、计算（逐步展示结果，供核对）
1. 缺测：整份为 -999 的模式列出名称并剔除，不参与后续统计。
2. 日均：PM25、PM10、SO2、NO2、CO 取当日至少 20 个有效小时的平均；8 小时窗口至少 6 个有效小时（起报首小时之前没有数据，8 小时窗口要到起报后第 8 个钟点才完整；窗口不完整或有效小时少于 6 个时，该小时的臭氧视为缺测，即使输入给了 O3_8h 值也不采用）；O3 取当日 08 至 24 时（含次日 00 时） O3_8h 的最大值。按 HJ 663—2026 第 6.1.2 条，17 个候选窗中至少 14 个有效；不足 14 个时仅最大值超过二级限值 160 μg/m³ 有效，否则记缺测，不参与 AQI 和首污。浓度按四舍六入五成双修约到整数，CO 保留 1 位。
3. AQI：按 HJ 633—2026 表 3 线性插值计算分指数，向上进位取整；AQI 取各分指数最大值。AQI>50 时标首要污染物，并列时全部列出。AQI 以 50、100、150、200、300 为优、良、轻、中、重的含端点上界，超过 300 为严重。
   分指数 0/50/100/150/200/300/400/500 对应浓度：
   PM25 0/35/60/115/150/250/350/500
   PM10 0/50/120/250/350/420/500/600
   SO2  0/50/150/475/800/1600/2100/2620
   NO2  0/40/80/180/280/565/750/940
   CO   0/2/4/14/24/36/48/60
   O3_8h 0/100/160/215/265/800（高于 800 时分指数按 300 计，HJ 633—2026 表 3 注 c）
4. 列出“模式 × 日期”的 AQI 与首要污染物表。
5. 逐日给出各模式最小值、中位数、最大值（模式数为偶数时取中间两值平均，四舍六入五成双取整）；标出最大与最小相差超过 50 的日期。

二、初稿
6. 逐日：AQI 范围取中位数上下各 10（下限不低于 0）；级别跨两级时写简称，如“优-良”“良-轻”“轻-中”；首要污染物按各模式多数意见写一项，单模式并列首污各计一票，仅两项并列且各获有效模式数的一半时写两项，其余并列标待复核。
7. 级别和首要污染物都相同的相邻日期合并为一个时段，每个时段一句：
   “×日至×日，【扩散条件：待预报员填写】。空气质量以（级别）为主，AQI（范围）；首要污染物主要为（污染物）。”
   - 首要污染物为 O3 的时段，改为【光化学条件：待预报员填写】。
   - 该时段内有分歧超过 50 的日期，补一句“最重可能达到（最大值对应级别）”。
   - 有本地差值阈值时才标“明显”，未提供仅列相邻日差值供核实。PM10 明显高于前后几天、且 PM2.5/PM10 比值明显偏低时，注明“可能受沙尘影响，请人工核实”，不要自行判定为沙尘。

三、汇报材料（按此顺序输出）
""".replace("ROLE", role).replace("EXTRA", extra) + "\n".join("%d. %s" % (i + 8, t) for i, t in enumerate(steps))

def pack():
    fields = ("time", "PM25", "PM10", "CO", "NO2", "SO2", "O3_1h", "O3_8h")
    lines = [" ".join(fields)] + [" ".join(str(row[k]) for k in fields) for row in DATA["sample"]]
    return ("<p>样板城市 MODELA 文件 modela_2054012220_d03_C001.txt 前两行。"
            "CO 单位 mg/m³，其余浓度 μg/m³，缺测为 -999。</p><pre>" + "\n".join(lines) +
            "</pre><p>回顾使用 obs_day.csv，含日期、城市编码、日均浓度、AQI 和首要污染物。</p>")


CARD = dict(
    group="W",
    q="未来十天空气质量怎么样？",
    status="可试用",
    levels=["city", "prov"],
    lead="每周会商的结论页：把多模式预报读成十天的结论，每一段写清原因、级别、AQI 范围和首要污染物，配刷色表和关注重点。前面的回顾、同期、气象页见首页的“每周会商”。",
    deliver="十天预报结论、模式与订正说明、刷色表、关注重点",
    data_use=["多模式空气质量预报", "空气质量实况", "气象实况", "气象形势预报", "沙尘预报", "模式评估结果"],
    chart_use=["昨日回顾表", "模式 × 日期等级矩阵", "多模式分歧图", "十天结论刷色表"],
    internal="要素产品清单第 1、2、4、5、39、40 项；佐证数据为第 7 至 10 项。样板城市样例于 2054 年 1 月 22 日 20 时起报。交付件版式参照《样板省空气质量趋势预报》汇报材料。",
    notice=("真实业务数据（已脱敏）", "七个模式同一城市、同一起报。省级版实况回顾覆盖包内城市，十天预报为样板城市单市。"),
    says=["未来一周空气质量怎么样？", "未来十天有没有污染过程？", "这几天的预报给我报一下。", "和省里说的一样吗？"],
    wants=["哪几天好、哪几天差，有没有需要提前部署的污染过程。", "变好或变差的原因，一句话能说清。", "一段可以直接转述给上级的话。"],
    deliverables=[
        ("交付件一", "十天预报结论", "逐日一句或按时段合并，每段写原因、扩散条件、级别、AQI 范围、首要污染物。"),
        ("交付件二", "刷色表与关注重点", "十天逐日级别色块、AQI 范围、首污；表下一行写需要盯住的过程和不确定因素。"),
        ("交付件三", "模式与订正说明", "一句话：模式一致性如何，相对上次起报调高还是调低，为什么。"),
    ],
    data=[
        ("多模式空气质量预报", "逐小时，未来 10 天，六项污染物", "算出每个模式每天的 AQI、级别、首要污染物", True, "基础版具备统计与集合模式；数值模式需已订购"),
        ("空气质量实况", "本月以来城市日均、昨日日均、今天最新小时", "写回顾页；核对起报当天模式是否偏高或偏低", True, "基础版具备"),
        ("气象实况", "自动气象站日均：温度、风速风向、相对湿度、降水", "回顾页的气象部分", False, "基础版具备"),
        ("沙尘预报", "含沙尘的 PM10、PM2.5 及其中沙尘浓度", "春季或上游有沙尘时，判断是否写沙尘过程", False, "需加订"),
        ("气象形势预报", "500hPa 高度场 + 850hPa 风场、地面气压场、24 小时变温、相对湿度 + 风场", "写出每个时段“扩散条件”那半句话", False, "需加订；做法见卡 W3"),
        ("近 7 至 15 天各模式评估结果", "", "判断今天该信哪个模式", False, "见卡 M3"),
    ],
    data_note="只有两项必选数据时，本卡仍然可以做完，但结论里“扩散条件”一句只能写“暂无气象资料支撑”，不能凭印象填写。",
    pack=pack(),
    rules=[
        ("配色只用标准色", "六个级别的 RGB 值见下方色块，不要自行调色，也不要用渐变。" + chips()),
        ("日均口径", "PM2.5、PM10、SO2、NO2、CO 取当日 24 小时平均；臭氧取当日 08 至 24 时（含次日 00 时）的 8 小时滑动平均最大值；不足 14 个有效窗且未超标时记缺测。"),
        ("先修约，再算指数", "浓度按“四舍六入五成双”修约到整数，CO 保留 1 位；分指数和 AQI 一律向上进位取整。"),
        ("新标准的 PM2.5 分级更严", "日均 35 对应 50，60 对应 100，115 对应 150。沿用旧版限值会把轻度污染误判成良。"),
        ("首要污染物", "AQI 大于 50 才标注；并列最大时全部列出，写作“PM2.5,PM10”。"),
        ("臭氧季", "首要污染物为 O3 时，结论表的“首污”列写 O3，并另附未来十天 O3 日最大 8 小时浓度范围刷色，按 O3 分指数定色。"),
        ("沙尘过程", "受沙尘影响的日期在结论表中用级别色块照常标注，在首污后加注“沙尘”。沙尘造成的重污染以健康防护提示为主，判别方法见卡 P5。"),
        ("首污不要一律写两项", "十天每天都写“PM2.5/PM10”等于没报。按各模式多数意见写主要的一项；确实拿不准的日子才写两项。"),
        ("和省站结论对一下", "本市结论与省站对本区域的判断相差一个级别以上时，汇报前要能说出理由，如本地观测、模式表现或地形影响。"),
        ("缺测处理", "整份缺测的模式剔除，部分缺测保留，逐日按有效模式统计。"),
    ],
    mistakes=["把不同站点或不同起报时间的模式放进同一张矩阵比较。", "结论表只写一个 AQI 数。预报应给范围，本卡带宽取 20。", "级别只写文字不上色，或者上了色却不写文字。两者都要有，打印成黑白也能看懂。"],
    prompt_city=_prompt("地市级", True),
    prompt_prov=_prompt("省级", False),
    expect=review_table("city") + _ai_out() + final_table(),
    expect_prov=_review() + _ai_out() + final_table(),
    checks=[
        "用形势预报核实各时段的扩散条件和预报高值原因，只将有依据的天气因素写入对外结论。",
        "抽查任意一天的 AQI：用总站的计算工具或手算核对一格，确认 AI 用的是 2026 版限值。",
        "模式分歧大的日期，中位数只是折中，不是判断。该信哪个模式，要结合近期评估结果（卡 M3）和天气形势（卡 W3）决定。",
        "今天的实况与各模式起报值相比偏高还是偏低，后几天是否需要整体上调或下调。",
        "补上 AI 看不到的信息：沙尘、秸秆焚烧、烟花爆竹、重大活动管控、周边城市的预警动向。",
        "AI 标注“可能受沙尘影响”的日期，用沙尘预报、卫星云图或上游城市实况核实后再决定是否写入。",
        "逐句检查结论里有没有数据包中不存在的说法，有就删掉。",
        "对照省站本周对本区域的结论，相差一个级别以上的日期，准备好理由。",
        "每段结论是否都有 AQI 范围；首要污染物是否十天一律写了两项。",
    ],
    s5_before=S5_BEFORE,
    s5_before_city=S5_BEFORE.split("<h3>实况回顾</h3>")[0] + "<h3>样板城市昨日实况</h3>" + review_table("city"),
    say_prov="<p>样板城市单市预报如下。</p>" + _forecast() + "<p>建议将样板城市列为重点跟踪城市，加密通报 24 至 25 日颗粒物变化，支持市级响应研判。</p>",
    say_city=_forecast() + "<p>建议提前安排 24 至 25 日的应急值守，结合最新实况滚动研判是否需要调整响应措施。</p>",
    s5_after=S5_AFTER,
    qa=[
        ("有多大把握？", "前 3 天把握较大，第 4 至 7 天供参考，7 天以后只看趋势。各模式一致的日子把握更大。", "图表二的色带宽度"),
        ("和省里说的一样吗？", "先说一致的部分，再说差在哪天、差多少；有差异时给出本地依据。", "省站周会商结论"),
        ("和上周说的怎么不一样？", "说明这次起报模式的变化和天气预报的调整，如“今日模式一致性更好，对整体有所调高”。", "模式与订正说明，卡 D3"),
        ("哪天最差？", "直接报日期、AQI 范围、级别和首要污染物。", "图表三"),
        ("为什么会变差？", "只说一个主导因素，例如“转为高压后部，风小湿度大”。", "卡 W3 的形势图"),
        ("要不要启动预警？", "先对照启动条件再回答，不凭感觉。", "卡 P2"),
        ("为什么和手机上的预报不一样？", "我们用的是多模式并经人工订正，发布口径以本单位为准。", "图表一"),
    ],
    skill_in="每个模式一个逐小时预报文本文件（time PM25 PM10 CO NO2 SO2 O3_1h O3_8h，缺测 -999）；可选：昨日各城市实况表。",
    skill_out="回顾要点；模式 × 日期 AQI 表；逐日最小、中位、最大；未来十天初稿（AQI 范围、级别、首污）；分时段结论（扩散条件留空，分歧大时补上限情景）；模式与订正说明；关注重点；需要人工复核的事项。",
)
