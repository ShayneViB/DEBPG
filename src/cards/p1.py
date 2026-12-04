# -*- coding: utf-8 -*-
"""指令卡 P1：这轮污染什么时候来、多重、什么时候走？"""
import math
from datetime import datetime, timedelta
import charts
from pipeline.compute import BP, HOUR, stamp
from common import hourlab, lvtd, fig, gtable, daylab, load

DATA = load("sample_models_january.json")
RESULT = DATA["p1"]
MODELS = RESULT["models"]
NOTE = "样板城市 2054 年 1 月 22 日 20 时起报，预报时段为 1 月 23 至 29 日。"


def when(t):
    return hourlab(t) if t else "未确认"


def period(t):
    """00–05 时与前一日晚间归为同一夜间，和分时段预报表一致。"""
    if not t:
        return "未确认"
    dt = datetime.strptime(t, "%Y%m%d%H")
    part = "上午" if 6 <= dt.hour < 12 else "午后" if 12 <= dt.hour < 18 else "夜间"
    if dt.hour < 6:
        dt -= timedelta(days=1)
    return f"{dt.month}月{dt.day}日{part}"


def summary():
    top = max(MODELS, key=lambda n: MODELS[n]["hourly_peak"]["value"])
    peak = MODELS[top]["hourly_peak"]
    ends = [r["end"] for r in MODELS.values() if r["end"]]
    obs = DATA["obs_pm25_24h"]
    state = "污染过程已经开始" if obs > 60 else "实况尚未超过轻度污染线"
    end = f"有 {len(ends)} 个模式给出结束窗口" if ends else "各模式均未给出可以确认的结束时间"
    return (f"<p>{period(DATA['issue'])}，样板城市{state}。近 24 小时 PM2.5 实况均值为 {obs:.1f} μg/m³，"
            f"轻度污染的浓度线为 60 μg/m³。</p>"
            f"<p>各模式滑动峰值的中位数为 {RESULT['median_peak']:.1f} μg/m³，上限为 {RESULT['upper_peak']:.1f} μg/m³。"
            f"小时峰值最高的是 {top}，{period(peak['time'])}达到 {peak['value']:g} μg/m³。</p>"
            f"<p>未来七天，{end}。建议按污染持续安排应急值守，并随新一轮预报更新响应时间。</p>")


def b1_table(format_time=when):
    rows = []
    for name, r in MODELS.items():
        hp, sp = r["hourly_peak"], r["rolling_peak"]
        duration = r["duration"] if r["duration"] is not None else "未确认"
        rows.append(f"<tr><td>{name}</td><td>{format_time(r['start'])}</td><td>{hp['value']:g} / {format_time(hp['time'])}</td>"
                    f"<td>{sp['value']:.1f} / {format_time(sp['time'])}</td>{lvtd(r['peak_level'], r['peak_level'])}"
                    f"<td>{format_time(r['end'])}</td><td>{duration}</td><td>{r['status']}</td></tr>")
    return gtable(["模式", "预报滑动均值首次超过 60", "小时峰值 / 时间", "滑动峰值 / 时间", "峰值级别", "结束", "持续小时", "过程判断"], rows)


def differences():
    labels = {"start": "起始", "hourly_peak": "小时峰值", "rolling_peak": "滑动峰值"}
    rows = [f"<tr><td>{'、'.join(r['models'])}</td><td>{labels[r['field']]}</td><td>{r['hours']:g}</td></tr>"
            for r in RESULT["differences"]]
    return (f"<details><summary>模式间超过半天的时间差（{len(rows)} 项）</summary>"
            + gtable(["模式对", "比较项", "相差小时"], rows) + "</details>")


CARD = dict(
    group="P",
    q="这轮污染什么时候来、多重、什么时候走？",
    status="初稿",
    levels=["city", "prov"],
    lead="用逐小时预报把一次污染过程说清楚：起始、峰值、结束、持续多久。",
    deliver="过程要素表：起止时间、峰值、持续时长",
    data_use=["多模式空气质量预报", "气象形势预报", "污染气象诊断指数", "空气质量实况"],
    chart_use=["多模式逐小时浓度曲线", "PM2.5 滑动均值与过程起止", "过程要素表"],
    internal="要素产品清单逐小时多模式预报；佐证为气象形势与诊断指数。依据之一：中国环境监测总站《污染形势回顾交流》（区域业务交流材料）。",
    says=["这轮污染什么时候来？", "最重到什么程度？", "什么时候能走？"],
    wants=["三个时间点：开始、最重、结束，精确到半天。", "峰值有多高，是什么污染物。", "不同模式说法不一时，你倾向哪个。"],
    deliverables=[
        ("交付件一", "过程要素表", "起始时间、峰值时间、峰值浓度、结束时间、持续时长，各模式一行，加一行综合判断。"),
        ("交付件二", "一段过程描述", "三句话：何时起、何时最重、何时结束及原因。"),
        ("备查", "逐小时曲线图", "对照小时浓度和滑动均值，核对模式起止是否同步。"),
    ],
    data=[
        ("多模式逐小时预报", "PM2.5、PM10、O3 等小时浓度，未来 7 天", "找起止和峰值", True, "基础版具备统计与集合模式"),
        ("空气质量实况", "近 48 小时逐小时浓度", "判断过程是否已经开始，模式起报是否偏低", True, "基础版具备"),
        ("气象形势与诊断指数", "见卡 W3", "解释为什么这时候来、这时候走", False, "需加订"),
    ],
    pack="<p>使用 W4 的逐小时模式文件，另附样板城市近 48 小时逐小时实况，字段包括时间及 PM2.5。</p>",
    rules=[
        ("用滑动平均定起止", "小时浓度波动大，起止时间用 24 小时滑动平均浓度判断，再对照小时曲线确认。"),
        ("起始", "24 小时滑动平均首次达到轻度污染对应浓度的时刻。本地另有规定的，以本地规定为准。"),
        ("峰值", "同时报小时峰值和滑动平均峰值，写清各自出现的时间。"),
        ("结束", "滑动平均回落到良及以下，并且此后 24 小时不再反弹。"),
        ("时间精确到半天", "对外表述用“13日夜间”“15日午后”，不要写成“13日22时”这样的精确时刻。"),
        ("没有过程也要说", "各模式均未达到轻度污染时，结论写“未来七日未识别出污染过程”，并报最高值。"),
        ("宁防漏报", "模式分歧大时，结论按中位数写，同时给出“最重可能达到”的上限情景，让领导提前有准备。低报和漏报的后果通常比报重更严重。"),
        ("报持续时长和管理含义", "持续时间长，意味着应急响应要提前启动、持续更久；这一点要在结论后面点明，并转到卡 P2。"),
        ("看预报稳定性", "对比近 3 次起报对本次过程的起止和峰值。前后变化超过半天或一个级别，说明不确定性较大，写进结论。"),
        ("影响范围单独研判", "过程会不会跨省、涉及哪些城市，见卡 P4。"),
    ],
    mistakes=[
        "只报峰值不报持续时间。预警条件看的是持续多少小时。",
        "用单个小时的尖峰当作峰值结论，没有看滑动平均。",
        "把各模式的峰值时间简单平均。模式起落不同步时，平均值没有意义。",
    ],
    prompt="你是一名环境空气质量预报员的助手。我会给你若干个模式的逐小时预报文件，格式为：第一列时间（年月日时），其后依次是 PM25、PM10、CO、NO2、SO2、O3_1h、O3_8h。值为 -999 表示缺测。另提供截至起报的近 48 小时 PM25 实况。先用末时近 24 小时有效均值判断过程是否已开始（高于 60 即达轻度污染），再分别报告模式预报内识别的起点。\n\n请按以下步骤处理：\n1. 取每个模式自预报首小时起连续 168 个钟点（七天），剔除整份缺测的模式并列出名称。\n2. 对每个模式计算 PM25 的 24 小时滑动平均（从预报首小时开始，当前及此前 23 个钟点完整展开，至少 20 个有效小时）。\n3. 对每个模式给出：小时浓度最大值及出现时间；滑动平均最大值及出现时间，并列峰值均取首次。\n4. 按 HJ 633—2026 的 PM2.5 日均限值判断滑动平均所处级别：不高于 35 为优，35 至 60 为良，60 至 115 为轻度，115 至 150 为中度，150 至 250 为重度，高于 250 为严重。\n5. 对每个模式识别污染过程：滑动平均首次高于 60 的时刻为起始；此后回落到不高于 60 且其后 24 小时不再高于 60 的时刻为结束；须有其后完整 24 个有效低值；持续小时数等于结束减开始。缺测中断或预报截尾，写明未确认结束。没有高于 60 的，写“未识别出污染过程”。\n6. 汇总成过程要素表，每个模式一行。\n7. 比较各模式的起始时间和峰值时间，相差超过 12 小时的指出来。\n8. 写三句话的过程描述，时间用“×日上午、午后、夜间”表述：06–11 时为上午，12–17 时为午后，18 时至次日 05 时为夜间（整段归开始日）。\n\n要求：只依据提供的数据；不要解释天气原因；不要把各模式的时间做平均；单列“需要人工复核的事项”。",
    expect=summary() + b1_table(period) + differences(),
    checks=[
        "对照近 48 小时实况：过程是否已经开始，模式起报值是否明显偏低。",
        "各模式峰值时间不一致时，结合卡 M3 的评估结果决定主参考模式。",
        "结束时间要有天气依据，对照卡 W3 的转折日期。",
        "夜间到清晨的高值是否只是边界层压低造成的短时波动。",
        "近 3 次起报对起止时间和峰值的判断是否一致。",
        "是否给出了“最重可能达到”的上限情景。",
    ],
    say_prov="<p>以下为样板城市单市的过程研判。</p>" + summary(),
    say_city=summary(),
    qa=[
        ("会不会提前来？", "说明各模式起始时间的最早和最晚值，并讲清倾向。", "过程要素表"),
        ("峰值会不会更高？", "报各模式峰值的范围；实况已高于模式起报值时，说明存在上调可能。", "实况与起报值对比"),
        ("为什么结束时间一改再改？", "结束取决于冷空气或降水的到达时间，三天以外可能前后差半天到一天。", "卡 W3"),
        ("昨天说 13 日来，今天怎么变成 14 日了？", "说明本次过程由弱冷空气主导，预报稳定性差；给出近 3 次起报的结果，并说明以最新一次为准。", "逐次起报对比"),
    ],
    skill_in="各模式逐小时预报文件及起报前近 48 小时逐小时 PM2.5 实况。",
    skill_out="各模式小时峰值与滑动平均峰值；过程要素表（起始、峰值、结束、持续小时）；模式间时间差异；三句话过程描述；需要人工复核的事项。",
)

def process_chart(raw=False):
    observed = {} if raw else {r["time"]: r["value"] for r in RESULT["observed"]}
    series = {}
    for name, row in MODELS.items():
        means = row["moving_mean"]
        series[name] = dict(zip(means, (None if v == -999 else v for v in row["hours"]))) if raw else means
    forecast = sorted(set().union(*series.values()))
    start, end = stamp(min(observed) if observed else forecast[0]), stamp(forecast[-1])
    times = [(start + i*HOUR).strftime("%Y%m%d%H") for i in range((end-start)//HOUR+1)]
    thresholds = BP["PM25"][2:5]
    peak = max(v for model in series.values() for v in model.values() if v is not None)
    # 首个小时也计入窗口。首个可计算小时以前的空白不同于展开后有效资料不足。
    window = 24
    ready = {name: (stamp(min(model)) + (window-1)*HOUR).strftime("%Y%m%d%H") for name, model in series.items()}
    levels = ("良/轻", "轻/中", "中/重")
    limits = [f"{limit} {grade}" for limit, grade in zip(thresholds, levels)]
    top = max(peak, *thresholds, *(v for v in observed.values() if v is not None))
    ymax = 50 * math.ceil(top/50)
    plot = charts.Plot(len(times), ymax, height=325, top=44, right=76)
    s = charts.label(plot.left, 18, "PM2.5（μg/m³）") + plot.grid(range(0, ymax+1, 50))
    if not raw:
        for limit, text in zip(thresholds, limits):
            y = plot.y(limit)
            s += (f"<line x1='{plot.left}' x2='{plot.width-plot.right}' y1='{y:.1f}' y2='{y:.1f}' "
                  "stroke='var(--ink3)' stroke-dasharray='4 3'/>") + charts.label(plot.width-plot.right+5, y+4, text)
        s += plot.line([observed.get(t) for t in times], stroke="var(--ink)", width=3)
        s += plot.divider(times.index(DATA["issue"])+1)
        first = times.index(forecast[0])
        last = min(first + window - 1, len(times))
        centre = plot.x((first + last - 1)/2)
        s += plot.strip(first, last, "var(--ink3)", attrs="opacity='.06'")
        s += charts.label(centre, plot.y(0)-40, "24 小时滑动", "middle")
        s += charts.label(centre, plot.y(0)-25, "窗口未满，", "middle")
        s += charts.label(centre, plot.y(0)-10, "暂无滑动值", "middle")
    for i, (name, values) in enumerate(series.items()):
        s += charts.model_line(plot, i, [values.get(t) for t in times])
        if raw:
            continue
        for key in ("start", "end"):
            t = MODELS[name][key]
            if not t:
                continue
            x, y = plot.x(times.index(t)), plot.y(values[t])
            if key == "start":
                s += (f"<g class='s-{i}'><circle class='reveal start-point' cx='{x:.1f}' cy='{y:.1f}' r='3.5' fill='var(--surface)' "
                      f"stroke='{charts.STROKES[i]}' stroke-width='2'/></g>")
            else:
                s += f"<rect class='s-{i}' x='{x-3:.1f}' y='{y-3:.1f}' width='6' height='6' fill='{charts.STROKES[i]}'/>"
    sample = next((name for name, row in MODELS.items() if row["start"]), None)
    if raw:
        leader = max(MODELS, key=lambda name: MODELS[name]["hourly_peak"]["value"])
        peak = MODELS[leader]["hourly_peak"]
        x = plot.x(times.index(peak["time"]))
        s += charts.label(x, plot.y(peak["value"])-7, f"{leader} 峰值 {peak['value']:g}", "middle",
                          f"class='s-{list(MODELS).index(leader)}'")
    elif sample:
        sample_start = MODELS[sample]["start"]
        x = plot.x(times.index(sample_start))
        s += f"<g class='s-{list(MODELS).index(sample)}'><g class='reveal'><line x1='{x:.1f}' x2='{x:.1f}' y1='{plot.top}' y2='{plot.y(0):.1f}' stroke='var(--ink)'/>"
        s += charts.label(x+5, plot.top-6, f"{sample} 起始 {when(sample_start)}") + "</g></g>"
    for i, t in enumerate(times):
        if t.endswith("00"):
            s += charts.label(plot.x(i), plot.y(0)+22, daylab(t), "middle")
        after = []
        if t < forecast[0]:
            detail = (f"实况滑动均值 {charts.number(observed[t])} μg/m³" if t in observed else
                      "起报后至预报首小时之间无记录")
        elif not raw and t < min(ready.values()):
            detail = "滑动窗口未满（非缺测）"
        else:
            parts = []
            for name, model in series.items():
                value = "滑动窗口未满（非缺测）" if not raw and t < ready[name] else charts.number(model.get(t))
                parts.append(f"{name} {value}")
                if not raw:
                    for field, title in (("start", "起始"), ("end", "结束")):
                        if MODELS[name][field] == t:
                            after.append(f"{name}（{title}）")
            detail = "，".join(parts) + "　单位 μg/m³"
        s += plot.hit(i, f"{hourlab(t)}　{detail}", "　" + "，".join(after) if after else "")
    key = "p1-hourly" if raw else "p1"
    axis = f"纵轴 PM2.5（μg/m³），刻度 " + "、".join(str(v) for v in range(0, ymax+1, 50))
    if not raw:
        axis += "。限值 " + "、".join(limits)
    return charts.chart(key, plot, "多模式小时浓度" if raw else "逐小时 PM2.5 滑动均值与过程起止", s, series,
                        model_keys=True, mobile_axis=axis)


def start_quiz():
    name, row = next(((n, r) for n, r in MODELS.items() if r["start"]), next(iter(MODELS.items())))
    start = row["start"]
    first = min(row["moving_mean"])
    peak = row["hourly_peak"]["time"]
    times = sorted({t for t in (first, start, peak) if t})
    if not start:
        times.append(None)
    limit = BP["PM25"][2]
    if start:
        value = charts.number(row["moving_mean"][start])
        fact = f"{name} 在 {when(start)} 的有效滑动均值为 {value} μg/m³，首次高于 {limit}。按模式预报窗口判定，实际污染可能更早。"
    else:
        fact = f"{name} 预报序列未出现高于 {limit} μg/m³ 的有效滑动均值。"
    return charts.quiz("p1", f"仅根据 {name} 的预报序列，最早能确认过程开始的是哪一刻？",
                       [(when(t), t == start, "按预报内首个超线的有效滑动均值判定起点。") for t in times], fact)


def figs():
    obs = RESULT["observed"]
    return [fig("图表一　PM2.5 滑动均值与过程起止", "比较各模式过程窗口", "自用", process_chart() + start_quiz(),
                NOTE + f"左侧黑线为 {hourlab(obs[0]['time'])} 至 {hourlab(obs[-1]['time'])} 的已知实况滑动均值。"
                "模式从自身首小时独立计算，窗口未满留空。横虚线对应 60、115、150 μg/m³。圆点为各模式起始，方点为已确认结束。", sample=True),
            fig("逐小时预报　各模式 PM2.5 浓度", "核对小时峰值", "自用", process_chart(raw=True),
                NOTE + "各线为原始小时浓度（μg/m³），点模式名可单独对照。", sample=True),
            fig("图表二　过程要素表", "按模式核对起止与持续时长", "交付件", b1_table(),
                NOTE + "起始取预报序列首个超过 60 的有效滑动均值；首个可计算时刻以前的起点不能据此确定。", out=True, sample=True)]
