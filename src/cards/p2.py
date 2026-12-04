# -*- coding: utf-8 -*-
"""指令卡 P2：要不要启动预警？启动哪一级？"""
from itertools import groupby

import charts
from common import LV, daylab, hourlab, lv, fig, gtable, load

JAN = load("sample_models_january.json")
RESULT = JAN["p2"]
METHOD = ("本卡用两项颗粒物最近 24 小时的平均浓度判断预警，小时波动会被平滑。"
          "HJ 633—2026 第 4.2.5 条规定逐时预报使用当前小时的六项污染物浓度，一旦某小时的 AQI 回落至阈值及以下，连续超标就从下次超标重新计时。"
          "样板城市预案未明确持续超标采用哪种算法，口径待向样板城市监测站确认。")
HOUR1_REFERENCE = """按 HJ 633—2026 第 4.2.5 条计算逐时预报时，使用六项污染物的当前 1 小时浓度。表 3 限值按 IAQI 0/50/100/150/200/300/400/500 顺序列出：
SO2：0/150/500/650/800（仅对应至 IAQI 200，高于 800 时 IAQI 按 200 计，表注 b）。
NO2：0/100/200/700/1200/2340/3090/3840。
CO：0/5/10/35/60/90/120/150（mg/m³）。
O3：0/160/200/300/400/800/1000/1200，使用 O3_1h。
PM10：0/50/120/250/350/420/500/600；PM2.5：0/35/60/115/150/250/350/500。两项颗粒物的 1 小时浓度均查日平均限值。
除 CO 外，浓度单位均为 μg/m³。按四舍六入五成双修约浓度（CO 一位小数，其余整数），分段线性插值，分指数向上进位，再取六项最大值。"""


ACTION = "本次起报前已发布橙色预警，随后启动Ⅱ级响应，过程结束后解除。"


def table(role):
    rows = []
    fields = ("max", "H150", "H200", "H300") if role == "city" else ("H_mid", "H_heavy", "H_severe", "N_short")
    headings = (["逐小时 AQI 峰值（按 24 小时滑动平均）", "连续 >150（小时）", "连续 >200（小时）", "连续 >300（小时）"]
                if role == "city" else ["中度及以上最长连续小时（H_mid）", "重度及以上最长连续小时（H_heavy）",
                                        "严重污染最长连续小时（H_severe）", "小时浓度高于 150 的小时数（N_short）"])
    if role == "prov":
        headings.insert(0, "PM2.5 滑动峰值（μg/m³）")
    for name, r in RESULT[role]["models"].items():
        cells = "".join(f"<td>{r[k]:g}</td>" if r[k] is not None else "<td>缺测</td>" for k in fields)
        if role == "prov":
            v = r["rolling_max"]
            cells = (f"<td>{v:.1f}</td>" if v is not None else "<td>缺测</td>") + cells
        rows.append(f"<tr><td>{name}</td>{cells}<td>{r['level'] or '无法计算'}</td></tr>")
    return gtable(["模式", *headings, "最高预警级别"], rows)


def summary(role):
    r = RESULT[role]
    yellow = [n for n, row in r["models"].items() if row["level"] == "黄色"]
    detail = f"其中{'、'.join(yellow)}达到黄色条件。" if role == "prov" and yellow and r["level"] in ("橙色", "红色") else ""
    return (f"<p>样板城市 1 月 22 日 20 时起报，{r['advice']}。未达到该最高级别的 {r['not_reached_n']} 个模式"
            f"为{'、'.join(r['not_reached']) or '无'}。{detail}是否启动由指挥部决定。</p>")


def hour1_comparison():
    levels = RESULT["hour1"]["models"]
    reached = "、".join(f"{n} {r['level']}" for n, r in levels.items() if r["level"] in ("黄色", "橙色", "红色"))
    smooth = RESULT["city"]["models"]["MODELA"]
    return (f"按 1 小时口径，{reached}，其余模式未达到。"
            f"MODELA 连续高于 150 的最长时段从滑动口径的 {smooth['H150']} 小时缩至 {levels['MODELA']['H150']} 小时，"
            f"低于橙色所需的 48 小时；连续高于 200 的 {levels['MODELA']['H200']} 小时也未达橙色所需的 36 小时。")


def answer(role):
    r = RESULT[role]
    review = "首污以 PM10 或臭氧为主，需人工核实。" if r["primary_review"] else "未触发沙尘或臭氧首污提醒。"
    note = ""
    if role == "city":
        note = (r["upper_note"] or "未触发 H200 达 72 小时的上限提醒。") + "预警原则上提前 48 小时发布。" + hour1_comparison()
    return (summary(role) + table(role) + f"<p>整份缺测剔除：{'、'.join(r['excluded']) or '无'}。"
            f"无法定级：{'、'.join(r['unknown']) or '无'}。{review}{note}</p>")


def longest_segment(values, threshold):
    groups = groupby(enumerate(values), lambda pair: pair[1] is not None and pair[1] > threshold)
    runs = [list(group) for above, group in groups if above]
    if not runs:
        return None
    run = max(runs, key=len)
    return run[0][0], run[-1][0]+1


def timeline(method):
    records = RESULT[method]["timeline"]
    times = sorted({t for record in records.values() for t in record["times"]})
    series = {}
    for name, record in records.items():
        by_time = dict(zip(record["times"], record["values"]))
        series[name] = [by_time.get(t) for t in times]

    prov = method == "prov"
    lines = (115, 150, 250) if prov else (150, 200, 300)
    spans = {name: {v: longest_segment(values, v) for v in lines} for name, values in series.items()}

    def marks(plot, name, values, top, bottom):
        parts = []
        for j, (threshold, run) in enumerate(spans[name].items()):
            if run:
                y = top+4+j*7
                parts.append(plot.strip(*run, "#fff", top=y-2, bottom=y+2,
                                        attrs="stroke='#26261f' stroke-width='1'"))
        return "<g class='reveal pr_mark'>" + "".join(parts) + "</g>"

    def cell(i, value):
        if value is None:
            return "var(--line2)", "24 小时滑动窗口未满" if method in ("city", "prov") and i < 23 else "缺测", None
        if prov:
            g = PM_LEVELS[sum(value > t for t in (35, 60, 115, 150, 250))]
            return g[1], f"PM2.5 滑动均值 {{}} μg/m³（{g[0]}）", value
        return lv(value)[3], f"AQI {{}}（{lv(value)[1]}）", value

    def after(name, i):
        details = [f">{v} 最长段 {run[1]-run[0]} 小时" for v, run in spans[name].items() if run and run[0] <= i < run[1]]
        return "　" + "、".join(details) if details else ""

    body = charts.pr_stripes("pr_p2_"+method, times, series, "各模式 PM2.5 24 小时滑动均值" if prov else "各模式逐小时 AQI",
                             decorate=marks, cell=cell, after=after, grade=not prov,
                             axis="每行一个模式，横向为时间。揭晓后三道细条自上而下对应 " + "、".join(f">{v}" for v in lines) + "。")
    if method in ("city", "prov"):
        body = body.replace("</i>缺测</span>", "</i>缺测或滑动窗口未满</span>")
    rows = []
    for name, values in series.items():
        cells = []
        for run in spans[name].values():
            cells.append(f"{hourlab(times[run[0]])} 至 {hourlab(times[run[1]-1])}（{run[1]-run[0]} 小时）"
                         if run else "0 小时")
        rows.append([name, *cells])
    daily = list(dict.fromkeys(t[:8] for t in times))
    peaks = [[name, *[max((v for t, v in zip(times, values) if t.startswith(d) and v is not None), default="—")
                      for d in daily]] for name, values in series.items()]
    body += charts.pr_raw_table(["每日 PM2.5 滑动均值峰值（μg/m³）" if prov else "每日 AQI 峰值", *map(daylab, daily)], peaks)
    if prov:
        body = PM_KEY + body
        return body + "<div class='pr_answer'>" + charts.pr_raw_table(["最长连续段", *(f">{v}" for v in lines)], rows) + "</div>"
    return body + "<div class='pr_answer'>" + charts.pr_raw_table(["最长连续段", ">150", ">200", ">300"], rows) + "</div>"


def threshold_quiz():
    name = "MODELA"
    duration = RESULT["city"]["models"][name]["H150"]
    rank = int(duration >= 36) + int(duration >= 48)
    options = ["两级均未达到", "只达到黄色门槛", "黄色和橙色门槛均达到"]
    return charts.quiz("pr_p2", f"按 24 小时滑动口径，只检查 {name} 的 AQI 连续大于 150 这一项。"
                       "黄色要求至少 36 小时，橙色要求至少 48 小时。达到哪些门槛？",
                       [(s, i == rank, "逐小时连续计数，等于 150 或缺测即中断。") for i, s in enumerate(options)],
                       f"{name} 最长连续 {duration} 小时，{options[rank]}。这里只核对这一项。")


PM_LEVELS = [(l[1], l[3]) for l in LV]   # 按 PM2.5 日均限值 35/60/115/150/250 分段，颜色沿用国标六级
PM_KEY = "<div class='pr_key'>" + "".join(f"<span><i style='background:{c}'></i>{n}</span>" for n, c in PM_LEVELS) +          "<span>（按 PM2.5 浓度 35、60、115、150、250 μg/m³ 分段）</span></div>"


def prov_quiz():
    name = "MODELA"
    r = RESULT["prov"]["models"][name]
    rank = int(r["H_mid"] >= 48 and r["N_short"] > 0) + int(r["H_mid"] >= 72 and r["N_short"] > 0)
    options = ["两项均未达到", "只达到黄色这一项", "黄色和橙色这两项均达到"]
    return charts.quiz("pr_p2p", f"按省级条件，只检查 {name} 的“中度污染持续”这一项：PM2.5 滑动均值连续高于 115 μg/m³，"
                       "黄色要求至少 48 小时、橙色至少 72 小时（同时须出现小时浓度高于 150）。看图回答达到哪些？",
                       [(o, i == rank, "逐小时连续计数，等于 115 或缺测即中断；本例小时浓度高于 150 的有 %d 小时。" % r["N_short"]) for i, o in enumerate(options)],
                       f"{name} 中度及以上最长连续 {r['H_mid']} 小时，{options[rank]}。这里只核对这一项，重度条件另看。")


def figs(role=None, share=lambda markup: markup):
    city = role == "city"
    note = "2054 年 1 月 22 日 20 时起报，取 1 月 23 至 29 日。"
    if city:
        note += METHOD
    else:
        note += "按省级征求意见稿对样板城市单市核算。H_mid、H_heavy、H_severe 为中度及以上、重度及以上、严重污染的最长连续小时数，N_short 为小时 PM2.5 高于 150 的小时数。"
    role = "city" if city else "prov"
    body = table(role) + summary(role)
    if city:
        conditions = {"黄色": "H200 ≥ 24 或 H150 ≥ 36", "橙色": "H200 ≥ 36 或 H150 ≥ 48",
                      "红色": "H200 ≥ 48 且 H300 ≥ 24"}
        rows = []
        for color, condition in conditions.items():
            names = [n for n, r in RESULT[role]["models"].items() if r["level"] == color]
            rows.append(f"<tr><td>{color}</td><td>{condition}</td><td>{'、'.join(names) or '无'}</td></tr>")
        body += gtable(["级别", "市预案连续小时条件", "最高判为该级的模式"], rows)
    if city:
        compare = share(charts.pr_switch("逐小时 AQI 口径", [
            ("24 小时滑动平均", timeline("city")), ("1 小时浓度", timeline("hour1"))]))
        body = compare + threshold_quiz() + "<div class='pr_answer'>" + body + hour1_comparison() + "</div>"
        note += (" 图中按地市 AQI 门槛作对照，正式口径待样板城市监测站确认。"
                 "揭晓后细条自上而下标出连续超过 150、200、300 的最长段，并列取首段。")
    else:
        body = timeline("prov") + prov_quiz() + "<div class='pr_answer'>" + body + "</div>"
        note += " 揭晓后细条自上而下标出 PM2.5 滑动均值连续高于 115、150、250 μg/m³ 的最长段。"
    return [fig("图表一　逐小时 AQI 与启动条件对照表" + ("（样板城市预案）" if city else "（省级条件）"),
                "逐模式列出达到的最高级别", "交付件", body, note + ACTION, out=True, sample=True)]

CARD = dict(
    group="P",
    q="要不要启动预警？启动哪一级？",
    status="初稿",
    levels=["city", "prov"],
    lead="把预报结果逐条对照预案里的启动条件，给出“达到哪一级、依据是什么”的建议。",
    deliver="预警建议和逐条对照表",
    data_use=["多模式空气质量预报", "重污染天气应急预案", "空气质量实况"],
    chart_use=["逐小时 AQI 与连续超标时间条", "启动条件对照表"],
    internal="依据：《样板省重污染天气应急预案（征求意见稿）》。",
    says=["要不要启动预警？", "启动哪一级？", "够不够条件？"],
    wants=["明确的建议：启动、不启动，或者再观察一天。", "每一条启动条件是否满足，差多少。", "建议有预案条文作依据，经得起追问。"],
    deliverables=[
        ("交付件一", "启动条件对照表", "预案的每一级条件一行：要求什么、预报是多少、是否满足。"),
        ("交付件二", "一句建议", "“建议启动×色预警”或“暂不满足启动条件，建议×日再研判”。"),
        ("注意", "只提建议", "是否启动由应急指挥机构决定，本卡只提供技术依据。"),
    ],
    data=[
        ("多模式逐小时预报", "PM2.5 等小时浓度，未来 7 天", "计算滑动平均和持续小时数", True, "基础版具备"),
        ("本地现行应急预案", "预警分级和启动条件的条文", "对照的标准", True, "由使用单位提供正式文本"),
        ("近 48 小时实况", "逐小时浓度", "判断是否已经处于污染中", True, "基础版具备"),
    ],
    pack="<p>与 W4、P1 使用同一份逐小时预报数据包。另需把本地预案的启动条件抄进提示词，本卡已按下面两份文件写好。</p>",
    rules=[
        (
            "省级口径：看 PM2.5 浓度",
            "黄色：PM2.5 日均浓度达到重度污染，或中度污染持续 48 小时及以上且可能出现短时重度污染。橙色：重度污染持续 48 小时，或中度污染持续 72 小时及以上且可能出现短时重度污染。红色：重度污染持续 72 小时且严重污染持续 24 小时及以上。",
        ),
        (
            "地市级口径：看 AQI",
            "黄色：AQI 大于 200 持续 24 小时及以上，或大于 150 持续 36 小时及以上。橙色：大于 200 持续 36 小时及以上，或大于 150 持续 48 小时及以上。红色：大于 200 持续 48 小时及以上且大于 300 持续 24 小时及以上。",
        ),
        (
            "日均按滑动平均",
            "PM2.5 日均浓度按 24 小时滑动平均计算，可跨自然日。污染水平按 2026 版标准判定：中度 115 至 150，重度 150 至 250，严重高于 250（μg/m³）。",
        ),
        ("短时重度污染", "一天中部分小时的 PM2.5 浓度大于 150 μg/m³。"),
        ("三天以上按上限", "预测过程达到 3 天及以上时，按预报结果的上限确定预警级别。"),
        ("只针对 PM2.5", "臭氧和沙尘造成的污染不适用重污染预警。首要污染物不是 PM2.5 时，先停下来核实。"),
    ],
    mistakes=["用自然日的日均值去套“持续 48 小时”，漏掉跨日的过程。", "拿 2012 版的限值判断重度污染。", "沙尘天气 PM10 很高时建议启动预警。"],
    prompt="你是一名环境空气质量预报员的助手。我会给你若干个模式的逐小时预报文件，格式为：第一列时间（年月日时），其后依次是 PM25、PM10、CO、NO2、SO2、O3_1h、O3_8h。值为 -999 表示缺测。\n\n请按以下步骤，对每个模式分别判断是否达到重污染天气预警启动条件：\n1. 取预报首小时起七天，剔除整份缺测模式；另列无法计算级别的模式。\n2. 计算 PM25 的 24 小时滑动平均。窗口须覆盖当前及此前 23 个钟点，至少 20 个有效小时，按有效值求均值；窗口未展开或有效值不足记缺测，并中断连续时长。\n3. 按 HJ 633—2026 判定滑动平均的污染水平：中度为高于 115 且不高于 150，重度为高于 150 且不高于 250，严重为高于 250（μg/m³）。\n4. 统计：滑动平均连续处于中度及以上的最长小时数 H_mid；连续处于重度及以上的最长小时数 H_heavy；连续处于严重的最长小时数 H_severe；小时浓度高于 150 的小时数 N_short。\n5. 对照省级条件逐条判断：\n   黄色：H_heavy 不少于 1；或 H_mid 不少于 48 且 N_short 大于 0。\n   橙色：H_heavy 不少于 48；或 H_mid 不少于 72 且 N_short 大于 0。\n   红色：H_heavy 不少于 72 且 H_severe 不少于 24。\n6. 输出对照表：每个模式一行，列出 H_mid、H_heavy、H_severe、N_short 和达到的最高预警级别。\n7. 给出综合建议（宁防漏报）：只要有模式达到某一级别，就写“有×个模式达到×色条件（列出模式名），建议研判启动×色预警”，取各模式中最高的级别作为最重情景，并说明达到的模式数和未达到的模式数；都未达到时，写“暂不满足启动条件”。\n8. 若一个模式逐日首污票中 PM10 或 O3 超过半数，且此类模式超过参与模式的半数，提醒“可能不适用重污染预警，请人工核实”。\n\n要求：只依据提供的数据和上述条件；不要自行修改条件；说明这些条件摘自征求意见稿，使用者应以本单位持有的正式预案为准；单列“需要人工复核的事项”。",
    expect=answer("prov"),
    checks=[
        "启动条件是否与本单位持有的正式预案一致。本卡省级条件摘自征求意见稿。",
        "预报的首要污染物是否为 PM2.5，有无沙尘影响。",
        "只有少数模式达到条件时，这几个模式近期表现如何（见卡 M3）；不要因为多数模式未达到就放弃预警研判。",
        "近 48 小时实况是否已高于模式起报值，需不需要上调。",
        "预案对发布提前量的要求：省级征求意见稿为城市预警原则上提前 48 小时以上。",
        "周边城市和上级是否已发布区域预警。",
    ],
    say_prov=summary("prov"),
    say_city=summary("city"),
    qa=[
        ("差一点够条件，启不启？", "如实报差多少小时或多少浓度，并说明模式的不确定范围；不要替决策者把结论说死。", "对照表"),
        ("为什么省里和市里说法不一样？", "省级文件按 PM2.5 浓度判定，市级文件按 AQI 判定，两个口径可能得出不同级别。", "两份预案"),
        ("启动了结果没那么重怎么办？", "说明预报存在不确定性，按预案可以提前调整或解除，做法见卡 P3。", "卡 P3"),
    ],
    skill_in="每个模式一个逐小时预报文本文件（与 W4 相同）；本地预案的启动条件（已写入步骤，可替换）。",
    skill_out="各模式的 H_mid、H_heavy、H_severe、N_short 与达到的最高预警级别；综合建议；首要污染物提醒；需要人工复核的事项。",
)

# ---------- 地市级写法：《样板城市重污染天气应急预案（2024 年修订）》 ----------
CARD.update(
    internal_city="依据：《样板城市重污染天气应急预案（2024 年修订）》3.2、3.3 节。",
    data_city=[
        ("多模式逐小时预报", "PM2.5、PM10 等逐小时浓度，未来 7 天", "算逐小时 AQI 和连续超标小时数", True, "基础版具备"),
        ("样板城市重污染天气应急预案", "2024 年修订", "启动条件和发布要求", True, "见标准与规范页的示例条件"),
        ("近 48 小时实况", "逐小时 AQI", "判断是否已经处于污染中，起报值是否偏低", True, "基础版具备"),
        ("省级区域预警信息", "省应急指挥部办公室的区域预警或提示函", "区域预警与本市预警的衔接", False, "由上级下发"),
    ],
    data_note_city=METHOD,
    pack_city="<p>与 W4、P1 使用同一份逐小时预报数据包。样板城市预案的启动条件已写进下面的提示词，其他城市替换为本市预案条文即可。</p>",
    rules_city=[
        ("统一看 AQI", "样板城市预案统一以 AQI 为预警分级指标，看预测 AQI 超过 150、200、300 的持续小时数。"),
        ("黄、橙、红三级", "黄色：AQI&gt;200 持续 24 小时及以上，或 AQI&gt;150 持续 36 小时及以上。橙色：AQI&gt;200 持续 36 小时及以上，或 AQI&gt;150 持续 48 小时及以上。红色：AQI&gt;200 持续 48 小时及以上，且 AQI&gt;300 持续 24 小时及以上（两条同时满足）。"),
        ("72 小时以上按上限", "预测出现 72 小时及以上重污染过程时，按预报结果的上限确定预警级别。"),
        ("提前 48 小时", "预警信息原则上提前 48 小时发布。达到条件但来不及提前的，组织紧急会商后及时发布。"),
        ("两次过程按一次算", "前后两次重污染过程间隔不到 36 小时，按一次过程从高级别启动。"),
        ("接到区域预警时", "本市预测超过区域预警等级的，按本市实际发布；未达到的，按区域预警级别报备并发布。"),
        ("沙尘、臭氧另行处理", "臭氧造成的重污染发布健康提示，加强 VOCs 和 NOx 日常监管；沙尘等不可控因素造成的发布健康防护提示，可视情况加强扬尘管控。首要污染物不是 PM2.5 时先核实，判别见卡 P5。"),
        ("计算口径待确认", METHOD),
    ],
    mistakes_city=["用自然日的日均 AQI 去数“持续 36 小时”，漏掉跨日的过程。", "黄、橙两级的两个条件是“或”，红色是“且”，看反了。", "预测过程超过 72 小时，却按中位数而不是上限定级。", "沙尘天气 PM10 很高时直接建议启动应急减排。"],
    prompt_city="你是一名环境空气质量预报员的助手。我会给你若干个模式的逐小时预报文件，格式为：第一列时间（年月日时），其后依次是 PM25、PM10、CO、NO2、SO2、O3_1h、O3_8h。值为 -999 表示缺测。\n\n请按《样板城市重污染天气应急预案（2024 年修订）》，对每个模式分别判断是否达到预警启动条件：\n1. 取预报首小时起七天，剔除整份缺测模式；另列无法计算级别的模式。\n2. 本表默认对 PM25、PM10 分别计算 24 小时滑动平均（窗口完整且至少 20 个有效小时），均值不预先修约，分指数向上取整，缺任一项即中断连续时长。按 HJ 633—2026 日均限值计算分指数，取较大者作为逐小时 AQI。限值（分指数 0/50/100/150/200/300/400/500 对应的浓度）：PM25：0/35/60/115/150/250/350/500；PM10：0/50/120/250/350/420/500/600。\n3. 统计 AQI 大于 150、大于 200、大于 300 的最长连续小时数，记为 H150、H200、H300。\n4. 对照启动条件，取达到的最高一级：\n   红色：H200 不少于 48 且 H300 不少于 24；\n   橙色：H200 不少于 36，或 H150 不少于 48；\n   黄色：H200 不少于 24，或 H150 不少于 36。\n5. 输出对照表：每个模式一行，列出逐小时 AQI 最大值、H150、H200、H300 和达到的最高预警级别。\n6. 如果有模式预测 AQI 大于 200 的过程持续 72 小时及以上，提醒“按预案应按预报结果上限确定预警级别”，并给出各模式中最高的级别。\n7. 给出综合建议（宁防漏报）：只要有模式达到某一级别，就写“有×个模式达到×色条件（列出模式名），建议研判启动×色预警”，取各模式中最高的级别作为最重情景，并说明达到的模式数和未达到的模式数；都未达到时，写“暂不满足启动条件”。同时说明预案要求原则上提前 48 小时发布。\n8. 若模式内逐日首污票、模式间票数均超过半数为 PM10 或 O3，提醒“可能为沙尘或臭氧污染，按预案以发布健康提示为主，请人工核实”。\n\n要求：只依据提供的数据和上述条件；不要自行修改条件；另按 HJ 633—2026 第 4.2.5 条，以六项 1 小时浓度复算作对照，颗粒物用日均限值；CO 修约一位，其余取整数，分指数向上取整。口径待向样板城市监测站确认；单列“需要人工复核的事项”。" + "\n\n" + HOUR1_REFERENCE,
    expect_city=answer("city"),
    checks_city=[
        "AQI 计算口径是否与市站一致：逐小时值还是 24 小时滑动平均。",
        "预测过程是否达到 72 小时；达到时是否按上限定级。",
        "首要污染物是否为 PM2.5，有无沙尘或臭氧影响。",
        "只有少数模式达到条件时，这几个模式近期表现如何（见卡 M3）；不要因为多数模式未达到就放弃预警研判。",
        "近 48 小时实况是否已高于模式起报值，需不需要上调。",
        "距离过程开始是否还有 48 小时；来不及时按预案组织紧急会商。",
        "省应急指挥部是否已发布区域预警或提示函。",
    ],
    skill_out_city="各模式的逐小时 AQI 最大值、H150、H200、H300 与达到的最高预警级别；72 小时以上按上限的提醒；综合建议；首要污染物提醒；需要人工复核的事项。",
    skill_in_city="每个模式一个逐小时预报文本文件（与 W4 相同）；启动条件已按《样板城市重污染天气应急预案（2024 年修订）》写入步骤，其他城市可替换。",
)
