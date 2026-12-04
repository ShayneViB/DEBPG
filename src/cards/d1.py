# -*- coding: utf-8 -*-
"""指令卡 D1：今天为什么这么高？（每日简报第 1 页）"""
import math
import charts
from common import hourlab as stamp, fig, gtable, load, lv, lvtd
from pipeline.compute import d1_trend
from pipeline.sample_obs import CALM_WIND_MS, HUMID_RH_PCT

DATA = load("sample_d1.json")
HOURS = DATA["hourly"]
NEAR = DATA["near"]


def row(*cells):
    return "<tr>" + "".join(f"<td>{v}</td>" for v in cells) + "</tr>"


def calm_ranges():
    spans = []
    for i, r in enumerate(HOURS):
        if r["calm"]:
            if i == 0 or not HOURS[i-1]["calm"]:
                spans.append([r["time"], r["time"]])
            spans[-1][1] = r["time"]
    return "、".join(f"{stamp(a)}至{stamp(b)}" for a, b in spans)


LAST = HOURS[-1]
PEAK_INDEX = max(range(len(HOURS)), key=lambda i: HOURS[i]["aqi"])
PEAK = HOURS[PEAK_INDEX]
PEAK_START = max(0, PEAK_INDEX - 6)


def regional_cities():
    return [city for city, values in NEAR.items() if city != "样板城市"
            and None not in (values[PEAK_START], values[PEAK_INDEX])
            and values[PEAK_INDEX] > values[PEAK_START]]


def expected():
    first = DATA["first"]
    earliest = "、".join(city for city, t in first.items() if t == HOURS[0]["time"])
    concurrent = [city for city, values in NEAR.items() if city != "样板城市" and
                  any(a is not None and a > 100 and r["aqi"] > 100 for a, r in zip(values, HOURS))]
    recent = "、".join(str(r["aqi"]) for r in HOURS[-6:])
    change, trend = d1_trend([r["aqi"] for r in HOURS])
    gaps = "、".join(f"{n} {PEAK['aqi'] - values[PEAK_INDEX]:+d}" for n, values in NEAR.items()
                    if n != "样板城市" and values[PEAK_INDEX] is not None)
    return (f"<span class='lab'>用本页样板城市实况，AI 应得到</span>"
            f"<p>{stamp(HOURS[0]['time'])}开始统计时，{earliest}的 AQI 都已超过 100，起涨栏记“窗口开始前已超过”；能确认的是首小时已超线，实际起涨时刻未知。"
            f"样板城市在{stamp(PEAK['time'])}达到峰值 {PEAK['aqi']}。最近六个小时依次为 {recent}，"
            f"首尾相差 {change:+g}，整体{trend}，傍晚略有回升。</p>"
            f"<p>{'、'.join(concurrent)}都曾与样板城市在同一小时超过 100。样板城市达到峰值前的六个小时里，"
            f"{'、'.join(regional_cities())}也有上升，呈区域性污染特征。峰时样板城市减各邻市 AQI 为{gaps}，"
            f"明显偏高的判据待确认。逐小时符合静稳高湿条件的有{calm_ranges()}，六小时均值见图表一。</p>"
            f"<p>昨天夜间到今天白天，样板城市凌晨到上午有几段风小、湿度大的时段，AQI 升至 {PEAK['aqi']}，"
            f"午后回落，目前为{lv(LAST['aqi'])[1]}，AQI {LAST['aqi']}，首要污染物为 {LAST['primary']}。</p>"
            "<p>需人工复核监测站点是否齐全，以及周边污染的传输方向。</p>")


def briefing():
    return (f"<p>今天傍晚，本市空气质量为{lv(LAST['aqi'])[1]}，AQI {LAST['aqi']}，首要污染物是 {LAST['primary']}。"
            f"前天夜里，本市 AQI 就已经超过 100，今天上午最高到 {PEAK['aqi']}，午后回落，傍晚又略有回升。"
            f"今天凌晨到上午有几个小时风小、湿度大，污染不容易散，周边也有 {len(regional_cities())} 个城市同期升高，建议和邻市一起跟踪。</p>")


def pack():
    lines = ["time        aqi  pm25  pm10  no2  o3  primary  wind_ms  rh_pct"]
    for r in HOURS[-2:]:
        t = r["time"].replace("-", "").replace(" ", "")
        lines.append(f"{t}  " + "  ".join(str(r[k]) for k in ("aqi","pm25","pm10","no2","o3","primary","wind","rh")))
    lines.extend(["", "time        city  aqi"])
    for n in ("邻市甲", "邻市乙"):
        lines.append(f"{t}  {n}  {NEAR[n][-1]}")
    return "<p>样板城市及周边逐小时实况摘录，气象取样板气象站。</p><pre>" + "\n".join(lines) + "</pre>"


CARD = dict(
    group="D",
    q="今天为什么这么高？",
    status="初稿",
    levels=["city"],
    lead="每日简报的第 1 页：把过去 48 小时讲清楚——现在什么水平、什么时候升起来的、周边城市是不是也一样高、原因是什么。",
    deliver="过去 48 小时实况回顾和一句原因",
    data_use=["空气质量实况", "周边城市实况", "气象实况"],
    chart_use=["过去 48 小时 AQI 与气象实况图表", "多城市逐小时 AQI 热力带及对比表"],
    internal="版式依据：协作省份庚空气质量形势预测分析第 4–24 页“过去 48 小时空气质量实况”。",
    says=["今天怎么这么高？", "现在什么情况？", "昨晚是不是又污染了？", "周边是不是也这样？"],
    wants=["现在是什么级别、首要污染物是什么。", "从什么时候开始升的，还在升还是已经回落。", "一句能说出口的原因：天气、本地排放，还是外面传来的。"],
    deliverables=[
        ("交付件一", "过去 48 小时实况", "按 6 小时一段（或逐小时曲线）：AQI、PM2.5、首污，配风速、湿度。"),
        ("交付件二", "周边城市对比", "本市与相邻、上风向城市同时段的 AQI，看是不是同步升高。"),
        ("交付件三", "一句原因", "“昨天夜间到今天白天，受……影响，……，目前为……”。"),
    ],
    data=[
        ("全市逐小时实况", "过去 48 小时 AQI 与六项污染物", "实况表、找起涨时间和峰值", True, "基础版具备"),
        ("周边城市逐小时实况", "邻市甲、邻市乙、邻市丙、邻市丁，以及上游城市二、上游城市三、上游城市四等上风向城市", "判断是不是区域性同步升高", True, "取决于数据共享"),
        ("地面气象实况", "逐小时风速、风向、相对湿度、降水", "给出原因", False, "基础版具备"),
    ],
    pack=pack(),
    rules=[
        ("三句话顺序固定", "先说现在（级别、首污、AQI），再说怎么来的（什么时候开始升、峰值在哪），最后说原因。"),
        ("时段用口语写", "“昨天夜间到今天白天”“今天凌晨”，不要写“13日02时至08时”。"),
        ("原因只说一两个", "风小、湿度大、夜间逆温、周边传输、本地排放，挑有数据支持的一到两个说，不要罗列。"),
        ("周边同步看传输", "上风向城市先升、本市后升，或周边普遍同步升高，说明有区域性影响，转到卡 P4。本市单独偏高，优先排查本地排放。"),
        ("注明原始数据", "当天实况未经审核，材料上注明“原始数据”，和审核后的日报可能有出入。"),
    ],
    mistakes=["只报一个日均值，看不出什么时候升起来的。", "把“天气不好”当原因，不说是风小还是湿度大。", "本市高就说“区域传输”，没看周边城市。"],
    prompt="你是一名环境空气质量预报员的助手。我会给你两张表。表一是本市过去 48 小时逐小时实况，列为：time（年月日时）、aqi、pm25、pm10、no2、o3、primary、wind_ms、rh_pct。表二是周边城市同期逐小时数据，列为：time、city、aqi。\n\n请按以下步骤处理：\n1. 报告最新一个小时的 AQI、级别、首要污染物。AQI 以 50、100、150、200、300 为优、良、轻、中、重的含端点上界，超过 300 为严重。\n2. 找出 AQI 首次超过 100 的时刻（起涨时间）和 48 小时内的最高值及出现时间；若窗口首小时已超过 100，写“窗口开始前已超过”，并说明实测只能确认首小时已超线，真实起涨时间未知。列最近连续 6 个小时的 AQI，用末值减首值：正数写整体上升，零写首尾持平，负数写整体回落；中途反转另述，端点缺测写无法判定。\n3. 把 48 小时按 6 小时一段汇总：每段 AQI 平均、PM2.5 平均、风速平均、湿度平均。均值按四舍六入五成双修约：AQI 取整数，其余保留一位小数。\n4. 比较本市和周边城市：哪些城市同时段也超过 100；列出每个城市首次超过 100 的时刻，找出哪个城市最先升高。周边城市与第 2 步同样处理：窗口首小时已超过 100 的写“窗口开始前已超过”，不要填首小时时刻。\n5. 判断原因线索：风速低于 1.5 m/s 且湿度高于 75% 的小时逐一标为“静稳高湿”；以本市 AQI 最高的小时为终点，分别比较各市这个小时与六小时前的 AQI；本市和多数周边城市都升高时标为“区域性”；在峰值小时列出本市与同期有效邻市的 AQI 差值；若给定了本地确认的比较对象和差值门槛，按所给规则标“本地偏高，需排查排放”。未给时只报差值，写“明显偏高的判据待确认”。\n6. 写一句话：“昨天夜间到今天白天，（原因线索），（本市变化），目前为（级别），首要污染物为（污染物）。”\n\n要求：只依据两张表；原因只写有数据支持的；不要推断具体排放源；单列“需要人工复核的事项”。",
    expect=expected(),
    checks=[
        "最新几个小时的实况是否有异常值或缺测，站点是否齐全。",
        "原因是否有气象实况支持，不是凭印象。",
        "周边城市数据的口径是否一致（都是原始数据或都是审核数据）。",
        "有无 AI 看不到的情况：烟花爆竹、秸秆焚烧、施工、重大活动。",
    ],
    say_city=briefing(),
    qa=[
        ("是我们自己排的还是外面来的？", "先看周边是否同步；同步升高说区域性，单独偏高说本地，传输的量化见卡 P4。", "周边城市对比"),
        ("什么时候能降下来？", "转到未来 72 小时分时段预报，说明最早好转的时段和依据。", "卡 D2"),
        ("和昨天预报的对得上吗？", "对得上就简单说；偏差大时说明差在哪，转到卡 D3。", "卡 D3"),
    ],
    skill_in="本市过去 48 小时逐小时实况（time aqi pm25 pm10 no2 o3 primary wind_ms rh_pct）；周边城市同期逐小时数据（time city aqi）。",
    skill_out="当前级别与首污；起涨时间、峰值、近 6 小时趋势；6 小时分段汇总；与周边城市对比；原因线索；一句话回顾；需要人工复核的事项。",
)

def past_table():
    rows = [row(f"{stamp(r['start'])}至{stamp(r['end'])}", int(r["aqi"]), lv(r["aqi"])[1], r["pm25"],
                r["primary"], r["wind"], r["rh"], r["calm"]) for r in DATA["groups"]]
    detail = [row(stamp(r["time"]), r["aqi"], r["pm25"], r["wind"], r["rh"], "静稳高湿" if r["calm"] else "—") for r in HOURS]
    return ("<div class='calm-detail'>" + gtable(["时段（含首尾）", "平均 AQI", "均值级别", "平均 PM2.5", "逐时首污", "平均风速", "平均湿度", "静稳高湿小时数"], rows)
            + "<details><summary>查看样板城市逐小时实况和静稳高湿标记</summary>"
            + gtable(["时刻", "AQI", "PM2.5", "风速", "湿度", "标记"], detail) + "</details></div>")


def near_table():
    rows = []
    for i, r in enumerate(HOURS):
        cells = [lvtd(v[i], lv(v[i])[2], "c") if v[i] is not None else "<td>缺测</td>" for v in NEAR.values()]
        rows.append(f"<tr><td>{stamp(r['time'])}</td>{''.join(cells)}</tr>")
    summary = []
    for city, values in NEAR.items():
        first = DATA["first"][city]
        cells = [lvtd(values[i], lv(values[i])[2], "c") if values[i] is not None else "<td>缺测</td>"
                 for i in (PEAK_START, PEAK_INDEX, -1)]
        valid = sum(v is not None for v in values)
        crossed = stamp(first) if first else ("未超过" if valid == len(values) else "有效记录未见")
        summary.append(f"<tr><td>{city}</td><td>{crossed}</td>{''.join(cells)}<td>{valid}/{len(values)}</td></tr>")
    head = ["城市", "首次观测到 AQI > 100", stamp(HOURS[PEAK_START]["time"]), stamp(PEAK["time"]),
            stamp(LAST["time"]), "有效小时"]
    return (gtable(head, summary) + "<details><summary>查看八市完整 48 小时 AQI 对比</summary>"
            + gtable(["时刻", *NEAR], rows) + "</details>")


def local_chart():
    count = len(HOURS)
    ymax = 50 * math.ceil(max(r["aqi"] for r in HOURS) / 50)
    wind_max = max(1, math.ceil(max(r["wind"] for r in HOURS)))
    aqi = charts.Plot(count, ymax, height=405, top=34, bottom=216)
    met = charts.Plot(count, wind_max, height=405, top=242, bottom=42)
    humidity = charts.Plot(count, 100, height=405, top=242, bottom=42)
    s = charts.label(aqi.left, 17, "本市 AQI") + aqi.grid(range(0, ymax+1, 50))
    s += charts.label(met.left, 224, "风速（m/s，左轴）") + charts.label(met.width-met.right, 224, "相对湿度（%，右轴）", "end")
    s += met.grid(range(wind_max+1))
    for v in (0, 25, 50, 75, 100):
        s += charts.label(met.width-met.right+4, humidity.y(v)+4, v)
    # 两条阈值线与各自的纵轴和图例使用相同颜色。
    for axis, value, unit, color, anchor in ((met, CALM_WIND_MS, "m/s", charts.STROKES[0], "start"),
                                              (humidity, HUMID_RH_PCT, "%", charts.STROKES[1], "end")):
        y = axis.y(value)
        end_x = axis.width - axis.right
        s += (f"<line class='reference' x1='{axis.left}' x2='{end_x}' y1='{y:.1f}' y2='{y:.1f}' "
              f"stroke='{color}' stroke-dasharray='2 4'/>")
        x = axis.left + 4 if anchor == "start" else end_x - 4
        s += charts.label(x, y-4, f"{value} {unit}", anchor, f"style='fill:{color}'")
    hits = []
    for i, r in enumerate(HOURS):
        if r["calm"]:
            s += aqi.strip(i, i+1, "var(--ink3)", bottom=met.y(0), attrs="opacity='.13' class='reveal'")
        s += aqi.bar(i, r["aqi"], fraction=.72)
        if i % 8 == 0:
            s += charts.label(met.x(i), met.y(0)+20, stamp(r["time"]), "middle")
        tip = f"{stamp(r['time'])}　AQI {r['aqi']}　风速 {r['wind']} m/s　湿度 {r['rh']} %"
        hits.append(aqi.hit(i, tip, "　静稳高湿" if r["calm"] else "　未满足静稳高湿条件", bottom=met.y(0)))
    s += met.line([r["wind"] for r in HOURS], "s-0", stroke=charts.STROKES[0], width=2)
    s += humidity.line([r["rh"] for r in HOURS], "s-1", stroke=charts.STROKES[1], dash="5 2", width=2)
    calm = sum(r["calm"] for r in HOURS)
    s += charts.label(aqi.width-aqi.right, 18, f"静稳高湿共 {calm} 小时", "end", "class='reveal'")
    return charts.chart("d1", met, "本市逐小时 AQI、风速和湿度", s + "".join(hits), ("风速", "湿度"),
                        model_keys=True, dashes=("", "5 2"))


def calm_quiz():
    total = sum(r["calm"] for r in HOURS)
    calm = sum(r["wind"] < CALM_WIND_MS for r in HOURS)
    humid = sum(r["rh"] > HUMID_RH_PCT for r in HOURS)
    counts = sorted({total, calm, humid})
    question = f"过去 {len(HOURS)} 小时里，有多少小时同时满足风速小于 {CALM_WIND_MS} m/s 且湿度高于 {HUMID_RH_PCT} %？"
    explanation = f"{humid} 小时只按高湿统计，{calm} 小时只按静稳统计，两者重合的才算。"
    return charts.quiz("d1", question, [(f"{n} 小时", n == total, "两个条件在同一小时满足。" if n == total else explanation)
                                       for n in counts], f"同时达标的共有 {total} 小时，图上底纹和表中标记已揭晓。")


def city_chart():
    plot = charts.Plot(len(HOURS), 1, height=58 + 27*len(NEAR), left=84, right=30, top=12, bottom=46)
    s = ""
    for j, (city, series) in enumerate(NEAR.items()):
        top = plot.top + 27*j
        s += charts.label(plot.left-8, top+17, city, "end")
        for i, v in enumerate(series):
            color = lv(v)[3] if v is not None else "var(--line2)"
            s += plot.strip(i, i+1, color, top=top, bottom=top+24)
            tip = f"{stamp(HOURS[i]['time'])}　{city}　" + (f"AQI {v}（{lv(v)[1]}）" if v is not None else "缺测")
            s += plot.hit(i, tip, top=top, bottom=top+24)
    for i in range(0, len(HOURS), 8):
        s += charts.label(plot.x(i), plot.y(0)+20, stamp(HOURS[i]["time"]), "middle")
    return charts.chart("d1-cities", plot, "多城市逐小时 AQI 国标色带", s, grade_legend=True)


def figs():
    note = "样板城市橙色预警响应启动前及启动时刻，2054 年 1 月 22 日 19 时至 24 日 18 时。"
    return [fig("图表一　过去 48 小时实况", "六小时均值与逐小时气象线索", "交付件", local_chart() + calm_quiz() + past_table(),
                note + "上格 AQI 柱按级别上色，下格对照风速和湿度，灰色底纹为静稳高湿小时。AQI 为数据库逐小时实况。PM2.5 单位 μg/m³，样板气象站风速单位 m/s、相对湿度单位 %。逐小时风速低于 1.5 且湿度高于 75 % 标为静稳高湿。", out=True, sample=True),
            fig("图表二　周边城市逐时对比", "同一小时逐城比较 AQI", "交付件", city_chart() + near_table(),
                note + "横向读各城变化，纵向对照同一小时。灰格为缺测，窗口开始时已超线的城市无法确认实际起涨先后。", out=True, sample=True)]
