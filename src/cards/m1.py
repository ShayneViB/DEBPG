"""指令卡 M1：这个月（今年）目标能不能完成？还有几次过程？"""
from datetime import date, timedelta
from itertools import accumulate
from math import ceil

from charts import Plot, label, mo_chart, mo_select, model_line, number, quiz
from common import daylab, fig, gtable, load
from pipeline.compute import rnd

DATA = load("sample_m1.json")
R = DATA["result"]
SCENARIOS = R["scenarios"]
FORECAST = DATA["forecast"]
TARGET = DATA["target"]
REFERENCE = "无延伸期预报，用近三年同期均值代替，仅作参考"
NOTE = f"样板城市，2054 年 1 月 1 日至 12 月 31 日。实况截至 12 月 1 日，预报于 12 月 1 日 20 时起报。12 月 17–31 日{REFERENCE}。浓度单位为 μg/m³。"


def change(value):
    return f"{'下降' if value < 0 else '上升'} {abs(value):.1f} %" if value else "持平"


def window(start, end):
    return daylab(start) if start == end else f"{daylab(start)}–{daylab(end)}"


def episodes():
    p = R["processes"]
    spans = [window(row["start"], row["end"]) + (" 起，可能延续至中旬" if row["continues"] else "")
             for row in p["near"]]
    spans.extend(f"{label} {count} 次" for label, count in p["extended"].items())
    return f"模式覆盖期预计 {p['count']} 次过程" + ("，" + "、".join(spans) if spans else "")


def table(headers, rows):
    return gtable(headers, ["<tr>" + "".join(f"<td class='l'>{cell}</td>" for cell in row) + "</tr>"
                            for row in rows])


def annual_curve(detail):
    observed = DATA["observed"]
    n = len(observed)
    dates = [date.fromisoformat(row["date"]) for row in observed]
    last = dates[-1]
    dates += [last + timedelta(days=i) for i in range(1, R["n2"] + 1)]
    averages = [total / i for i, total in enumerate(accumulate(row["pm25"] for row in observed), 1)]
    scenarios = {name: [(R["sum"] + i * s["remaining_mean"]) / (n + i) for i in range(R["n2"] + 1)]
                 for name, s in SCENARIOS.items()}
    start = n - 1 if detail else 0
    ticks = 1 if detail else 20
    low = int(min(averages[-1], TARGET)) - 1 if detail else 0
    peak = max(TARGET, *(max(values) for values in scenarios.values()), max(averages[start:]))
    high = ticks * ceil(peak / ticks)
    p = Plot(len(dates) - start, high - low)
    body = label(p.left, 19, "PM2.5 累计均值（μg/m³）")
    for tick in range(low, high + 1, ticks):
        y = p.y(tick - low)
        body += f"<line x1='{p.left}' x2='{p.width-p.right}' y1='{y:.1f}' y2='{y:.1f}' stroke='var(--line2)'/>"
        body += label(p.left - 8, y + 4, tick, "end")
    body += p.line([TARGET - low] * p.count, stroke="var(--ink)", dash="5 4")
    body += label(p.left + 5, p.y(TARGET - low) - 5, f"目标 {TARGET}")
    body += model_line(p, 0, [v - low for v in averages[start:]])
    for i, values in enumerate(scenarios.values(), 1):
        body += model_line(p, i, [v - low for v in values], n - 1 - start)
    for i, d in enumerate(dates[start:], start):
        stamp = daylab(d.isoformat())
        if (detail and (i == start or d.day % 5 == 0)) or (not detail and d.day == 1):
            body += label(p.x(i - start), p.height - 14, stamp, "middle")
        if i < n:
            tip = f"{stamp}　实况日均 {observed[i]['pm25']:g}，累计均值 {averages[i]:.2f} μg/m³"
        else:
            tip = stamp + "　累计均值　" + "，".join(
                f"{name} {v[i - n + 1]:.2f}" for name, v in scenarios.items()) + " μg/m³"
        body += p.hit(i - start, tip)
    return mo_chart("mo_m1_detail" if detail else "mo_m1_year", p, "年内 PM2.5 累计均值", body,
                    names=["实况", *scenarios], model_keys=True,
                    mobile_axis=f"纵轴为累计均值（μg/m³），虚线为年均目标 {TARGET} μg/m³。")


def budget_exercise():
    cap = R["cap"]
    candidates = sorted({cap, TARGET, rnd(R["observed_mean"]), rnd(R["F"])})
    fact = (f"（{TARGET} × {R['N']} − {R['sum']:g}）÷ {R['n2']} = "
            f"{(TARGET * R['N'] - R['sum']) / R['n2']:.2f} μg/m³，上限按整数展示约 {cap:g} μg/m³。")
    return quiz("mo_m1", f"已过 {R['n1']} 天实况合计 {R['sum']:g}，全年 {R['N']} 天的年均目标为 "
                f"{TARGET} μg/m³。按目标允许的剩余总量除以剩余天数，剩余日均上限约是多少（取整）？",
                [(f"{v:g} μg/m³", v == cap, "请核对剩余时段允许的总量和天数。") for v in candidates], fact)


def figs():
    budget = table(["目标倒推", "样板城市 PM2.5（μg/m³）"], [
        ("全年目标", f"{R['N']} 天，年均 ≤ {TARGET}"),
        ("1/1 至 12/1 实况", f"{R['n1']} 天，合计 {R['sum']:g}，均值 {R['observed_mean']:.2f}"),
        ("去年已过同期", f"均值 {R['previous_elapsed_mean']:.2f}，今年同比{change(R['observed_change_pct'])}"),
        (f"剩余 {R['n2']} 天日均上限", f"<span class='mo_gated'><b>{R['cap']:g}</b>（按整数展示）</span>，近三年同期均值 {DATA['typical_remaining']:.2f}"),
        ("2053 年全年均值", f"{R['baseline']:.2f}（全年情景同比基准）")])
    scenarios = table(["情景", "剩余均值", "全年均值", "全年同比", "目标判断"], [
        (name, f"{v['remaining_mean']:.2f}", f"{v['mean']:.2f}", change(v["change_pct"]),
         "可完成" if v["meets"] else "未达到目标") for name, v in SCENARIOS.items()])
    near, later = FORECAST[:10], FORECAST[10:]
    outlook = table(["时段", "数据依据", "污染风险"], [
        (window(near[0]["date"], near[-1]["date"]), f"{near[0]['models']} 个模式日均中位数",
         f"{episodes()}。前十天日均中位数最高 {max(d['pm25'] for d in near):g}，单模式最高 {max(d['upper'] for d in near):g}。"),
        (window(later[0]["date"], later[-1]["date"]), f"仍有 {later[0]['models']} 个模式，逐日取中位数",
         f"中旬需跟踪过程发展。中位数范围 {min(d['pm25'] for d in later):g}–{max(d['pm25'] for d in later):g}，单模式最高 {max(d['upper'] for d in later):g}。"),
        ("12/17–12/31", REFERENCE, "用于估算全年均值。这 15 天的过程次数和日期待预报更新。")])
    views = mo_select("查看时段", "period", [("year", "全年"), ("detail", "放大剩余时段")])
    views += "<div data-mo-period='year'>" + annual_curve(False) + "</div>"
    views += "<div data-mo-period='detail' hidden>" + annual_curve(True) + "</div>"
    slider = (f"<div class='mo_slider' data-mo-preview='截至 12/1，已过 {R['n1']} 天实况均值为 "
              f"{R['observed_mean']:.2f} μg/m³。剩余 {R['n2']} 天需逐日跟踪。完成练习可查看目标倒推结果。'>"
              "<label>剩余日均（μg/m³） <input type='range' min='0' "
              f"max='{ceil(max(s['remaining_mean'] for s in SCENARIOS.values()) / 10) * 10}' step='0.1' "
              f"value='{number(R['F'])}' data-total='{R['sum']}' data-elapsed='{R['n1']}' "
              f"data-days='{R['n2']}' data-target='{TARGET}'></label><output></output></div>")
    return [fig("图表一　年内累计均值与目标倒推", R["judgement"], "交付件",
                views + slider + budget_exercise() + budget + scenarios,
                NOTE + "实况段按日累算。情景段假定每天取该情景的剩余均值。滑块按未修约年均值判断达标。", out=True, sample=True),
            fig("图表二　分段展望", "过程按日均 PM2.5 高于 60 识别", "交付件", outlook, NOTE, out=True, sample=True)]


SCENARIO_TEXT = "、".join(f"{k} {v['mean']:.2f}（{'可完成' if v['meets'] else '未达标'}）"
                         for k, v in SCENARIOS.items())
BUDGET_TEXT = (f"截至 12 月 1 日，样板城市已过 {R['n1']} 天 PM2.5 均值 {R['observed_mean']:.2f} μg/m³，"
               f"同比{change(R['observed_change_pct'])}。要完成年均 {TARGET} 的目标，剩余 {R['n2']} 天日均上限约 {R['cap']:g}。")
OUTLOOK_TEXT = (f"三种情景年均预估为{SCENARIO_TEXT}。中性情景较去年全年{change(SCENARIOS['中性']['change_pct'])}，"
                f"{R['judgement']}。{episodes()}。12 月 17–31 日{REFERENCE}。")
BRIEF = (f"本市前 {R['n1']} 天 PM2.5 均值为 {R['observed_mean']:.2f}，同比{change(R['observed_change_pct'])}。"
         f"余{R['n2']}天日均上限约{R['cap']:g}，年均预估{SCENARIOS['偏好']['mean']:.2f}–"
         f"{SCENARIOS['偏差']['mean']:.2f}，均超目标{TARGET}。{episodes()}。17日起{REFERENCE}。")
EXAMPLES = DATA["pack_examples"]
PACK = ("<p>样板城市年度样例节选，实际计算使用全部日期。各行浓度单位为 μg/m³。</p><pre>"
        + "\n".join(f"{label}  {a['date']} {a['pm25']:g} … {b['date']} {b['pm25']:g}"
                    for label, a, b in [("本年实况", *EXAMPLES[:2]), ("去年全年", *EXAMPLES[2:])])
        + f"\n模式日均中位数  {FORECAST[0]['date']} {FORECAST[0]['pm25']:g} … {FORECAST[-1]['date']} {FORECAST[-1]['pm25']:g}"
        + f"\n历史参考  2051–2053 年 12 月 17–31 日逐年逐日实况\n目标 {TARGET}  时段 20540101–20541231</pre>")

CARD = dict(
    group="M", q="这个月（今年）目标能不能完成？还有几次过程？", status="初稿", levels=["city", "prov"],
    lead="先算出剩余时段允许的 PM2.5 均值，再看各预报情景能否达到目标。",
    deliver="目标倒推表、分段展望、一段说明",
    data_use=["延伸期预报", "天气分型", "空气质量实况", "历史同期实况", "多模式空气质量预报"],
    chart_use=["年内累计均值与目标线", "目标倒推表", "分段展望"],
    internal="要素产品清单延伸期预报、天气分型产品；历史同期数据见数据资产清单。依据之一：中国环境监测总站《污染形势回顾交流》（区域业务交流材料）。",
    says=["这个月的目标还能不能完成？", "到月底还有几次过程？", "年底的指标还能不能完成？"],
    wants=["剩余时段大概有几次过程，各在什么时候。", "时段均值预计是多少，同比是升是降。", "要完成目标，剩下的日子平均不能超过多少。"],
    deliverables=[("交付件一", "目标倒推表", "已过均值、剩余日均上限、三种情景的均值与判断。"),
                  ("交付件二", "分段展望", "前十天给过程日期，之后按旬说明可能的过程，并标出预报截止日期。"),
                  ("交付件三", "一段说明", "报告同比和达标压力，提出需要跟踪的过程及下一次复核安排。")],
    data=[("本年实况与考核目标", "逐日 PM2.5、目标值、起止日期", "计算剩余时段日均上限", True, "实况来自基础版，目标由使用单位提供"),
          ("多模式空气质量预报", "同次起报的逐小时 PM2.5", "按日取可用模式日均中位数，同时保留单模式上限", True, "样板城市样例覆盖 15 天"),
          ("延伸期预报", "余下考核日期的逐日 PM2.5", "接续模式预报", False, "样板城市样例未提供"),
          ("历史同期实况", "去年完整考核期、前三年同月同日 PM2.5", "分别用于同比、预报覆盖期以后的参考均值", True, "基础版历史实况"),
          ("天气分型", "预报天气型与历史频率", "核对气象条件变化", False, "样板城市样例未提供")],
    pack=PACK,
    rules=[("目标倒推", "从目标允许的浓度合计中扣除已过合计，除以剩余天数。"),
           ("情景估算", "剩余均值分别乘 0.85、1 和 1.15，按剩余天数加权计算全年或全月均值。"),
           ("过程识别", "日均 PM2.5 高于 60 的连续日构成一次过程，中间仅隔一个有效清洁日时合并。前十天给日期，之后按旬提示。"),
           ("同比", "已过实况与去年已过同期比较，情景均值与去年完整考核期比较。核实站点和沙尘处理口径。"),
           ("历史参考", REFERENCE + "。只能用于情景估算，该段实际污染过程有待预报更新。")],
    mistakes=["只报形势不利，未给剩余日均上限。", "把历史同期的高值当成未来过程的日期。", "从浓度同比直接推断排放变化。"],
    prompt="""你是一名环境空气质量预报员的助手，请根据输入的目标、考核时段、截至日、本期实况、去年同期实况、剩余逐日预报和历史同期实况研判。
1. 按起止日期（含首尾）展开考核期和去年同期，遇月末各用当年的实际月末。以截至日划分已过 n1 天和剩余 n2 天，N=n1+n2。计算已过合计、均值，并与去年已过同期均值计算同比（本期减去年，再除以去年）。缺日期或无效值要标明。
2. 剩余日均上限 =（目标值 × N − 已过合计）÷ n2，按四舍六入五成双展示整数。若时段已结束且资料完整，用全期实况均值直接判断已完成或未完成。
3. 起报次日为第 1 天。前 10 天按自然日计算各模式 PM2.5 日均（至少 20 个有效小时，均值修约至整数），逐日取有效模式的中位数，偶数取中间两项均值。第 11–15 天仍有模式的日期照算。已有中位数直接使用，同时报告可用的单模式上限。后续有延伸期逐日预报则优先使用。
4. 最后一个预报日期之后如无延伸期预报，用近三年同期均值代替，仅作参考。若整段未提供预报，从首个剩余日开始替代。逐日取目标日以前连续三个年份同月同日实况的算术平均，不提前修约；少任一年则该日缺测。实况和预报覆盖期内部（含首尾）的缺测不可替代。分列缺测和替代日期；任一应有数据仍缺测，暂不给完成判断。
5. 以预报和历史替代的全部剩余日等权计算均值 F，偏好、中性、偏差的剩余均值分别为 0.85F、F、1.15F。各情景全期均值 =（已过合计 + 情景剩余均值 × n2）÷ N，与去年完整考核期均值算同比。按未修约均值 ≤ 目标判断各情景能否完成；偏差也能完成写“大概率完成”，中性超过目标写“完成难度大”，其余写“需重点盯住剩余的过程”。
6. 在有预报的日期中，连续日均 PM2.5 高于 60 为一次过程，两段仅隔一个有效清洁日时合并；缺测日不合并。前十天给起止日期；跨第十天的仅列到当天并说明可能延续，之后起始的按开始旬计数。历史替代段只报资料范围，该段未来过程次数待定。
7. 写不超过 150 字的汇报，说明上限、三情景区间、同比、预报覆盖期过程和管理建议。写明历史替代及其局限。0.85 和 1.15 是示例系数，需按本地历史误差复核；不要推断排放变化，单列需要人工复核的事项。""",
    expect=f"<span class='lab'>按真实业务数据（已脱敏）计算</span><p>{BUDGET_TEXT}</p><p>{OUTLOOK_TEXT}</p>",
    checks=["目标值和时段是否与考核口径一致。", "接入延伸期预报后重算。", "情景系数是否经过本地预报历史误差验证。",
            "核对两年站点和沙尘日处理口径。", "涉及气象归因时，核对天气分型或同期气象评估。"],
    say_city=f"<p>{BRIEF}建议提前核查重点排放源。</p>",
    say_prov=f"<p>{BRIEF}建议指导样板城市逐日跟踪余量。</p>",
    qa=[("能确定下旬有几次过程吗？", "目前预报到 12 月 16 日。后续只有历史同期参考，待延伸期预报接入后再研判。", "分段展望"),
        ("是天气原因还是排放原因？", "仅凭实况与情景均值无法归因，需补充气象和源解析资料。", "天气分型频率"),
        ("剩余时段需要控制到多少？", f"<span class='mo_gated'>剩余日均上限约 {R['cap']:g} μg/m³，随每日实况滚动重算。</span>", "目标倒推表")],
    skill_in="本期及去年同期逐日 PM2.5，目标、时段、截至日，逐日预报或模式小时值，预报覆盖以后的近三年同日实况。",
    skill_out="剩余日均上限、三种情景的均值与是否完成、已过及全期同比、预报覆盖期过程、替代日期和管理建议、必须人工复核的事项。",
)
