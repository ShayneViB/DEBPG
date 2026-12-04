# -*- coding: utf-8 -*-
"""指令卡 D2：明天、后天怎么样？哪个时段最差？（每日简报第 2 页）"""
import math
from statistics import median

import charts
from common import hourlab, daylab, lvtd, fig, gtable, load

DATA = load("sample_models_january.json")
RESULT = DATA["d2"]
ROWS = RESULT["rows"]
WORST = {tuple(pair) for pair in RESULT["worst"]}
POLS = {"PM25": "PM2.5", "PM10": "PM10", "O3_8h": "O3-8h"}

CARD = dict(
    group="D",
    q="明天、后天怎么样？哪个时段最差？",
    status="初稿",
    levels=["city"],
    lead="每日简报的第 2 页：把未来 72 小时按上午、下午、夜间分开报，标出最差的时段。一期只做全市，不分区县。",
    deliver="未来 72 小时分时段预报表和一段分时段描述",
    data_use=["多模式空气质量预报", "气象形势预报"],
    chart_use=["多模式逐小时 PM2.5 曲线", "72 小时分时段预报表"],
    internal="版式依据：协作省份庚空气质量形势预测分析第 54 页“未来 36 小时空气污染风险预报”、第 103 页“未来 3 天分段预报描述”。数据与卡 W4 使用同一份逐小时预报数据包。",
    says=["明天怎么样？", "后天会不会污染？", "哪个时段最差？", "明早上班的时候空气怎么样？"],
    wants=["明天、后天各是什么级别。", "一天里哪个时段最差，大概多高。", "有没有需要提前提醒的时段，比如早高峰、夜间。"],
    deliverables=[
        ("交付件一", "72 小时分时段预报表", "3 天 × 上午、下午、夜间：PM2.5 浓度范围、级别、首要污染物，标出最差时段。"),
        ("交付件二", "一段分时段描述", "按时间顺序写：哪天哪个时段、什么原因、预计什么水平；重点写最差时段。"),
        ("与日预报对上", "时段和全天要一致", "分时段的最高级别不能低于当天的日预报，最低不能高于日预报。"),
    ],
    data=[
        ("多模式逐小时预报", "未来 72 小时 PM2.5、PM10、O3 等逐小时浓度", "按时段汇总", True, "基础版具备统计与集合模式"),
        ("空气质量实况", "近 24 小时逐小时浓度", "判断起报值是否偏高或偏低", True, "基础版具备"),
        ("气象形势预报", "地面风场、湿度的逐 3 小时预报", "解释时段差异：夜间静稳、午后边界层抬升", False, "需加订"),
    ],
    pack="<p>与 W4 使用同一份数据包：每个模式一个逐小时预报文本文件，不需要另外导出。</p><p class='note'>时段划分：上午 06–12 时，下午 12–18 时，夜间 18 时至次日 06 时。</p>",
    rules=[
        ("时段固定三段", "上午 06–12 时、下午 12–18 时、夜间 18 时至次日 06 时。全站统一，不要每次换分法。"),
        ("先浓度，再级别", "每个时段取各模式时段平均浓度的中位数定级别，再给出各模式的最低到最高作为范围。"),
        ("时段级别是风险提示", "PM2.5 时段均值对照日均限值估算级别，只用于提示哪段风险高，不是正式 AQI，不能拿来和日均考核比。"),
        ("和日预报对上", "当天日预报为“良-轻”时，分时段不应出现中度；有出现的，要么调日预报，要么在描述里说明是短时。"),
        ("最差时段要说原因", "夜间到清晨常因边界层压低、湿度升高而偏高；午后边界层抬升通常好转，O3 季节相反。"),
        ("臭氧季看午后", "首要污染物为 O3 时，最差时段一般在下午，按 O3 小时浓度另做一行。"),
    ],
    mistakes=["把小时峰值当成时段级别，夸大风险。", "分时段和日预报对不上，领导问起说不清。", "只报明天，不报后天，第三天的转折漏掉。"],
    prompt="你是一名环境空气质量预报员的助手。我会给你若干个模式的逐小时预报文件，格式为：第一列时间（年月日时），其后依次是 PM25、PM10、CO、NO2、SO2、O3_1h、O3_8h。值为 -999 表示缺测。我可能还会给你当天的日预报结论。\n\n请按以下步骤处理：\n1. 剔除整份缺测的模式。\n2. 从起报次日开始取三个自然日；上午 [06,12)、下午 [12,18)、夜间 [18,次日06)，第三夜取到第四天 05 时。\n3. 分别按有效小时求各模式 PM25、PM10、O3_8h 时段均值，附有效小时数。臭氧优先取有效 8 小时产品，窗口至少有 6 个有效小时（起报首小时之前没有数据，8 小时窗口要到起报后第 8 个钟点才完整；窗口不完整或有效小时少于 6 个时，该小时的臭氧视为缺测，即使输入给了 O3_8h 值也不采用）。各模式等权，偶数取中间两项均值，另给最小、最大值。\n4. 按中位数对照 HJ 633—2026 的 PM2.5 日均限值定级别：不高于 35 为优，35 至 60 为良，60 至 115 为轻度，115 至 150 为中度，150 至 250 为重度，高于 250 为严重。说明这是时段风险提示，不是正式 AQI。\n5. PM10 按日均限值，O3_8h 按 8 小时限值对照中位数。分指数 0/50/100/150/200/300/400/500 对应 PM10 日均浓度 0/50/120/250/350/420/500/600；O3_8h 浓度 0/100/160/215/265/800 对应分指数至 300，高于 800 按 300 计。按未修约的中位浓度线性插值，分指数向上进位；超过颗粒物末档取 500。以 50、100、150、200、300 为优、良、轻、中、重各级上界，超过 300 为严重。级别最高者入表，同级按 PM25、PM10、O3_8h 顺序选。\n6. 输出 9 行的分时段预报表：日期、时段、浓度范围（最小到最大）、中位数、级别、首要污染物。\n7. 按本卡现行写法，标出入选污染物浓度中位数最高的全部时段为“最差时段”。\n8. 如果给了日预报，逐日检查分时段的最高、最低级别是否与日预报一致，不一致的列出来。\n9. 按时间顺序写一段分时段描述，每天一到两句，最差时段要写原因（数据中没有气象信息时写“原因待预报员填写”）。\n\n要求：只依据提供的数据；不要编写天气原因；单列“需要人工复核的事项”。",
    expect="",
    checks=[
        "最差时段按浓度比较，跨污染物时可能与级别排序不同，待样板城市监测站确认。",
        "最差时段是否与近 24 小时实况的日变化规律一致（本地通常是夜间到清晨最高）。",
        "分时段的级别是否与当天的日预报对得上。",
        "最差时段的原因是否有气象依据：夜间静稳、湿度升高、上游传输。",
        "O3 季节是否把午后单独看了。",
    ],
    say_city="",
    qa=[
        ("明早上班时怎么样？", "报上午时段的级别和浓度范围；夜间到清晨偏高时提醒早高峰。", "分时段预报表"),
        ("夜里会不会更重？", "看夜间时段的中位数和最高值，说明是否只是短时。", "分时段预报表"),
        ("为什么全天是良，夜间却是轻度？", "日预报看的是 24 小时平均，夜间短时偏高不一定拉高全天级别。", "时段级别是风险提示"),
    ],
    skill_in="每个模式一个逐小时预报文本文件（与 W4 相同）；可选：当天的日预报结论。",
    skill_out="未来 3 天 × 3 个时段的浓度范围、中位数、级别和首要污染物；最差时段；与日预报的一致性检查；分时段描述；需要人工复核的事项。",
)

def seg_table():
    rows = []
    for r in ROWS:
        p = r["primary"]
        if p is None:
            rows.append(f"<tr><td>{daylab(r['date'])}</td><td>{r['period']}</td><td colspan='5'>缺测</td></tr>")
            continue
        mark = " · 最差" if (r["date"], r["period"]) in WORST else ""
        samples = "、".join(f"{n} {v[p]['n']}" for n, v in r["models"].items())
        rows.append(f"<tr><td>{daylab(r['date'])}</td><td>{r['period']}{mark}</td>"
                    f"<td>{r['min']:.1f}–{r['max']:.1f}</td><td>{r['median']:.1f}</td>"
                    f"{lvtd(r['level'], r['level'])}<td>{POLS[p]}</td><td>{samples}</td></tr>")
    return gtable(["日期", "时段", "浓度范围（μg/m³）", "中位数", "风险级别", "污染物", "有效小时数"], rows)


def summary():
    lines = []
    names = {"优": "优", "良": "良", "轻": "轻度污染", "中": "中度污染", "重": "重度污染", "严重": "严重污染"}
    for date in RESULT["daily_levels"]:
        day = [r for r in ROWS if r["date"] == date]
        levels = [names.get(r["level"], "缺测") for r in day]
        description = (f"三个时段均为{levels[0]}" if len(set(levels)) == 1 else
                       "，".join(f"{r['period']}为{level}" for r, level in zip(day, levels)))
        lines.append(f"<p>{int(date[4:6])}月{int(date[6:8])}日，预计{description}。</p>")
    for r in ROWS:
        if (r["date"], r["period"]) in WORST:
            lines.append(f"<p>{int(r['date'][4:6])}月{int(r['date'][6:8])}日{r['period']}浓度中位数最高，"
                         f"{POLS[r['primary']]} 为 {r['median']:.1f} μg/m³。建议在该时段到来前提醒公众合理安排户外活动，并加密跟踪颗粒物浓度。</p>")
    return "".join(lines)


CARD["say_city"] = summary()
CARD["expect"] = summary() + seg_table() + "".join(
    f"<p>{daylab(d)} 人工日预报为{RESULT['daily_levels'][d]}，与分时段风险范围不一致，请复核。</p>"
    for d in RESULT["mismatches"])



def forecast_chart():
    times = RESULT["hourly"]["times"]
    models = RESULT["hourly"]["models"]
    values = [[series[i] for series in models.values() if series[i] is not None] for i in range(len(times))]
    ymax = max(50, 50 * math.ceil(max((max(v) for v in values if v), default=0) / 50))
    plot = charts.Plot(len(times), ymax, top=52)
    s = charts.label(plot.left, 14, "PM2.5（μg/m³）")
    # 由表中每一段的实际日期定位。夜间最后一格为次日 05 时。
    boundaries = {"上午": ("06", 6), "下午": ("12", 6), "夜间": ("18", 12)}
    periods = {}
    for r in ROWS:
        hour, length = boundaries[r["period"]]
        i = times.index(r["date"] + hour)
        name = f"{daylab(r['date'])} {r['period']}"
        stop = i + length
        periods.update(dict.fromkeys(range(i, stop), name))
        s += plot.strip(i, stop, {"上午": "#faf7e9", "下午": "#eee5ce", "夜间": "#e1e6e2"}[r["period"]])
        s += charts.label(plot.x((i+stop-1)/2), plot.top-7, r["period"], "middle")
        if (r["date"], r["period"]) in WORST:
            s += plot.strip(i, stop, "none", attrs="class='reveal' stroke='var(--ink)' stroke-width='2'")
            s += charts.label(plot.x((i+stop-1)/2), plot.top-23, "最差时段", "middle", "class='reveal'")
        if r["period"] == "上午":
            s += charts.label(plot.x(i), plot.y(0)+20, hourlab(times[i]))
    s += plot.grid(range(0, ymax+1, 50))
    s += plot.band([(min(v), max(v)) if v else (None, None) for v in values])
    for i, series in enumerate(models.values()):
        s += charts.model_line(plot, i, series)
    mids = [median(v) if v else None for v in values]
    s += plot.line(mids, stroke="var(--ink)", width=3)
    for i, t in enumerate(times):
        details = "，".join(f"{name} {charts.number(series[i])}" for name, series in models.items())
        limits = f"{charts.number(min(values[i]))}–{charts.number(max(values[i]))}" if values[i] else "缺测"
        tip = f"{hourlab(t)}（{periods[i]}）　中位数 {charts.number(mids[i])}，范围 {limits} μg/m³；{details}"
        s += plot.hit(i, tip)
    return charts.chart("d2", plot, "多模式逐小时 PM2.5 预报", s, models, model_keys=True)


def period_quiz():
    answers = [f"{daylab(d)}{p}" for d, p in sorted(WORST)]
    correct = "、".join(answers)
    alternatives = [f"{daylab(r['date'])}{r['period']}" for r in ROWS if (r["date"], r["period"]) not in WORST]
    options = sorted([alternatives[0], correct, alternatives[-1]])
    peak = next(r for r in ROWS if (r["date"], r["period"]) in WORST)
    fact = f"{correct}的时段主导污染物浓度中位数最高，为 {peak['median']:.1f} μg/m³。图上方框标出对应时段。"
    return charts.quiz("d2", "按各模式的时段均值计算主导污染物的浓度中位数，哪个时段的中位数最高？",
                       [(t, t == correct, "先求各模式的时段均值，再比较表中主导污染物的中位数。") for t in options], fact)


def figs():
    times = RESULT["hourly"]["times"]
    note = (f"样板城市 {times[0][:4]} 年 {hourlab(times[0])} 至 {hourlab(times[-1])}。"
            "底色区分上午、下午和跨日夜间。粗黑线为逐小时模式中位数，阴影为同小时最低至最高值。"
            "点模式名可显隐曲线，隐藏不改变色带和中位数。最差时段按分时段表判定。")
    return [fig("逐小时预报　多模式 PM2.5", "比较同一时刻的模式分歧", "自用", forecast_chart() + period_quiz(), note, sample=True),
            fig("图表一　未来三天分时段预报表", "按时段比较模式浓度与风险级别", "交付件", seg_table(),
                "样板城市 2054 年 1 月 22 日 20 时起报，展示 1 月 23 至 25 日，最后一个夜间延至 26 日 05 时。级别只作风险提示。"
                "起报时样板城市 PM2.5 实况为 %g μg/m³。" % DATA["obs_last"]["PM25"], out=True, sample=True)]
