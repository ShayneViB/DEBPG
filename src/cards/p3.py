# -*- coding: utf-8 -*-
"""指令卡 P3：什么时候可以解除？"""
import charts
from common import hourlab, fig, gtable, load
from .p1 import period
from .p2 import HOUR1_REFERENCE

DATA = load("sample_models_november.json")
METHOD = ("HJ 633—2026 第 4.2.5 条按六项污染物 1 小时浓度计算逐时预报，颗粒物用表 3 日平均限值。"
          "本表沿用颗粒物 24 小时滑动平均，口径待向样板城市监测站确认。")


def when(t):
    return hourlab(t) if t else "未确认"


OBS = ("先将近 96 小时实况排成连续钟点。地市报告末时滑动 AQI（默认颗粒物 24 小时均值）和污染级别，"
       "省级报告末时 PM2.5 的 24 小时滑动均值。按最近六个钟点首尾差报上升、回落或持平。"
       "末时值与解除参考线比较：地市 AQI≤150，省级 PM2.5≤115 μg/m³。缺少末值时是否达线未知，六个钟点有缺值时趋势未知。")
WINDOW = ("从实况末时的下一钟点开始计预报时效，重叠取实况，空档补缺。空档钟点既无实况也无预报，只补缺、不计算滑动值，也不能作为 T0；T0 从预报首小时起找，有空档时七天覆盖记为不完整（seven_days_verified 为 false）。判断解除用的“持续 36 小时”只从预报中的 T0 起算，实况里已有的低值小时不计入（解除依据的是“预测”改善持续 36 小时）；T0 后第 1 至第 36 小时内再超线就是反弹，即使实况此前已低了很久。滑动窗完整展开后至少有 20 个有效小时。"
          "用前 72 小时判断解除。T0 为首次回落，地市取 AQI≤150，省级取 PM2.5 滑动均值<115。"
          "T0 算第 1 小时，至第 36 小时均不超线且无缺测才确认可解除；此间超线报反弹，并列反弹后首次回落时间。"
          "遇反弹或缺测后继续找首个完整的 36 小时窗口。预报接续实况低值段时，反弹间隔包含相连的实况低值小时。省级从首次严格低于 115 的钟点起算，此前等于 115 的小时不占用窗口，此后等于 115 可延续低值段。连续 36 个低值小时之后再次超线已属下一次过程，解除仍需预报连续达线 36 小时。")
OUTPUT = ("建议按以下顺序取第一条成立的，照抄引号里的原句：任一模式有反弹或本次过程须合并，写“存在反弹风险，建议维持”；实况未达到解除参考线，写“暂不满足条件”，若有模式预计达到降级条件写“暂不满足解除条件，有模式预计达到降级条件”；实况已达线且超过半数参与模式在首次回落后连续 36 小时达线，地市写“建议研判降级或解除”、省级写“建议研判解除”；其余写“资料不足”。“反弹后再回落”只在前 72 小时内找，72 小时内没有再回落填空。"
          "报各模式最早时间和模式间最早、最晚值。"
          "时间用上午（06–11 时）、午后（12–17 时）、夜间（18 时至次日 05 时，归开始日）。"
          "注明预测待实际解除后核对，调整以指挥部正式通知为准，单列必须人工复核的事项。")
CITY_PROCESS = ("将相邻实况与预报拼接，按完整的 AQI>150 连续过程判级；交界两端连续超线时一并累计，缺测中断联系。分别取过程内严格大于 150、200、300 的最长连续小时数 H150、H200、H300。"
                "红色为 H200≥48 且 H300≥24；橙色为 H200≥36 或 H150≥48；黄色为 H200≥24 或 H150≥36。"
                "当前橙色或红色时，完整过程恰达下一级、未来 72 小时内仍有至少 36 个连续预报小时，记该段首个预报钟点为可降级时间；"
                "以预报延伸段核实过程结束，截尾、缺测不能证明完整。另查从实况结束起的七天，实况有可追溯超线时，"
                "从本次过程最后一个超线小时到下次超线之间数连续低值，不足 36 小时提示合并；缺测中断联系。"
                "仅有未来过程之间的间隔时列出间隔，不能据此合并本次预警。七天未报满或有空档时标明覆盖不足。")


def table(role, format_time=when):
    rows = []
    for n, r in DATA[role]["models"].items():
        rebound = format_time(r["rebound"]) if r["rebound"] else ("未检出" if r["rebound_window_complete"] else "窗口不完整")
        cells = [n, format_time(r["T0"]), rebound,
                 format_time(r["next_fall"]), format_time(r["release"])]
        if role == "city":
            gaps = "、".join(f"{format_time(g['start'])}（间隔 {g['gap_hours']} 小时）" for g in r["second_process"])
            cells += [format_time(r["downgrade"]), (gaps or "未检出") + ("" if r["seven_days_verified"] else "（覆盖不足）"),
                      "合并" if r["merge"] else "无合并提示"]
        rows.append("<tr>" + "".join(f"<td>{v}</td>" for v in cells) + "</tr>")
    headers = ["模式", "首次回落", "含首次回落的 36 小时内反弹", "反弹后再回落", "最早可解除"]
    if role == "city":
        headers += ["最早可降级", "七天内再次超线时间", "间隔不足 36 小时"]
    return gtable(headers, rows)


def summary(role):
    r = DATA[role]
    status = {None: "是否达到解除参考线未知", True: "已达到解除参考线", False: "仍高于解除参考线"}[r["observed_below"]]
    trend = {"上升": "正在加重", "回落": "正在回落", "持平": "持平", None: "未知"}[r["observed_trend"]]
    measure = "颗粒物 24 小时滑动 AQI" if role == "city" else "PM2.5 的 24 小时滑动均值"
    v = r["observed_last"]
    value = "缺测" if v is None else f"{v:.0f}" if role == "city" else f"{v:.2f}"
    pollution = ""
    if role == "city" and v is not None:
        labels = ("优", "良", "轻度污染", "中度污染", "重度污染", "严重污染")
        pollution = f"属{labels[sum(v > t for t in (50, 100, 150, 200, 300))]}，"
    releases = {}
    for name, m in r["models"].items():
        if m["release"]:
            releases.setdefault(period(m["release"]), []).append(name)
    unit = " μg/m³" if role == "prov" and v is not None else ""
    times = "，".join(f"{'、'.join(names)}预计最早可从{t}起持续达标 36 小时" for t, names in releases.items())
    return (f"<p>截至{period(DATA['end'])}，{measure} 为 {value}{unit}，{pollution}近 6 小时{trend}，{status}。</p>"
            f"<p>未来 72 小时预报中，{times or '各模式均未给出可确认的解除时段'}。</p>"
            f"<p>{r['advice']}{'橙色预警' if r['advice'].endswith('维持') else ''}。解除以指挥部正式通知为准。预测，待实际解除后核对。</p>")


def answer(role):
    r = DATA[role]
    extra = ""
    if role == "city":
        bounds = dict.fromkeys(period(r[k]) for k in ("earliest_downgrade", "latest_downgrade"))
        extra = f"<p>可降级时段：{'至'.join(bounds)}。</p>"
    return summary(role) + table(role, period) + extra


def release_chart(role):
    data = DATA["timeline"][role]
    times, obs = data["times"], data["observed"]
    models = {name: obs + values for name, values in data["forecast"].items()}
    limit = 150 if role == "city" else 115
    measure = "AQI" if role == "city" else "PM2.5"
    unit = "" if role == "city" else " μg/m³"

    def cell(i, v):
        section = "实况" if i < len(obs) else "预报"
        if v is None:
            return "var(--line2)", section + "数据空档", None
        return ("#c48b65" if v > limit else "#b5cabb"), f"{section} {measure} {{}}{unit}", charts.number(v, 2)

    first_model = next(iter(models))
    def marks(plot, name, values, top, bottom):
        x = plot.x(len(obs)-.5)
        parts = [f"<path d='M{x:.1f} {top} V{bottom}' stroke='var(--ink)' stroke-width='2'/>"]
        if name == first_model:
            parts += [charts.label(x-4, top-7, "实况", "end"), charts.label(x+4, top-7, "预报 →")]
        result = DATA[role]["models"][name]
        if result["T0"]:
            start = times.index(result["T0"])
            stop = min(start+36, len(times))
            cut = next((i for i in range(start, stop) if values[i] is None or values[i] > limit), stop)
            y = (top+bottom)/2
            overlay = plot.strip(start, stop, "none", top=y-5, bottom=y+5, attrs="stroke='#333' stroke-dasharray='3 2'")
            overlay += plot.strip(start, cut, "#314956", top=y-2, bottom=y+2)
            overlay += charts.label(plot.x(start), top+10, "T0", "middle")
            if cut < stop:
                overlay += charts.label(plot.x(cut), y+5, "×", "middle", "font-weight='bold'")
            parts.append("<g class='reveal pr_mark'>" + overlay + "</g>")
        return "".join(parts)

    def after(name, i):
        r = DATA[role]["models"][name]
        t = times[i]
        events = [title for key, title in (("T0", "首次回落 T0"), ("rebound", "反弹"), ("release", "完整窗口起点"))
                  if t == r.get(key)]
        return "　" + "、".join(events) if events else ""

    axis = f"深橙为高于 {limit}{unit}，浅绿为达线，灰为数据空档。竖线分隔实况与预报。"
    body = charts.pr_stripes("pr_p3_"+role, times, models, "实况末段与未来 72 小时", cell=cell, decorate=marks, after=after,
                             grade=False, axis=axis)
    name = next((n for n, r in DATA[role]["models"].items() if r["rebound"]), first_model)
    result = DATA[role]["models"][name]
    yes = result["release"] is not None
    rule = "AQI≤150" if role == "city" else "PM2.5 滑动均值<115 μg/m³（后续可等于 115）"
    fact = f"首个完整窗口从{when(result['release'])}开始。" if yes else "前 72 小时没有完整的连续 36 小时达线窗口。"
    if result["rebound"]:
        fact = f"{when(result['T0'])}首次回落，{when(result['rebound'])}反弹，中断首个窗口。" + fact
    quiz = charts.quiz("pr_p3_"+role, f"只看 {name}，前 72 个预报小时内能否确认解除时段？"
                      f"从首次{rule}起计 36 个连续预报小时，遇超线或缺测中断，随后重新找窗口。",
                      [(v, ok, "只计预报，不把实况低值小时算入窗口。") for v, ok in [("能", yes), ("不能", not yes)]], fact)
    raw = charts.pr_raw_table(["实况末段", *[hourlab(t) for t in times[:len(obs):3]]],
                              [[measure + unit, *[charts.number(v, 2) for v in obs[::3]]]])
    return body + "<p>" + axis + "揭晓后虚框为 T0 起 36 小时（截于预报边界），实线为连续达线段，× 标出中断点。</p>" + raw + quiz


def figs(role=None):
    role = "city" if role == "city" else "prov"
    note = ("本次过程已发布橙色预警并启动Ⅱ级响应。"
            f"截至数据包末时尚未解除。取 {when(DATA['issue'])} 起报和 {when(DATA['start'])} 至 {when(DATA['end'])} 实况，"
            "仅用实况末时之后的预报小时确定候选时间，衔接实况计算过程等级。预测，待实际解除后核对。"
            "未确认表示预报窗口内没有足够的连续低值证据。")
    if role == "city":
        note += METHOD + f"同一末时六项 1 小时浓度口径 AQI 为 {DATA['hour1']['observed_last']}。"
    return [fig("图表一　解除条件对照表" + ("（样板城市预案）" if role == "city" else "（省级条件）"),
                "从首次回落起连续检查 36 个钟点", "交付件", release_chart(role) + "<div class='pr_answer'>" + summary(role) + table(role) + "</div>", note, out=True, sample=True)]

CARD = dict(
    group="P",
    q="什么时候可以解除？",
    status="初稿",
    levels=["city", "prov"],
    lead="预警启动之后，每天回答同一个问题：现在够不够解除条件，最早什么时候够。",
    deliver="解除时间建议",
    data_use=["多模式空气质量预报", "空气质量实况", "气象形势预报", "重污染天气应急预案"],
    chart_use=["解除窗口与反弹时间轴", "解除条件对照表"],
    internal="依据同卡 P2。",
    says=["什么时候可以解除？", "能不能提前解除？", "要不要降级？"],
    wants=["一个最早可以解除的时间，以及它依赖什么天气条件。", "解除后会不会马上反弹。", "降级和解除分别够不够条件。"],
    deliverables=[
        ("交付件一", "解除条件对照表", "实况是否已回落、预报能否稳定 36 小时、两次过程间隔够不够。"),
        ("交付件二", "一句建议", "“建议×日×时后解除”或“暂不满足解除条件”。"),
        ("每日滚动", "预警期间每天更新", "解除时间随冷空气和降水的预报调整。"),
    ],
    data=[
        ("空气质量实况", "近 96 小时逐小时浓度", "用滑动均值核实末时值、六小时趋势和解除参考线", True, "基础版具备"),
        ("多模式逐小时预报", "未来 72 小时", "确认回落后能否保持", True, "基础版具备"),
        ("气象形势预报", "冷空气、降水的到达时间", "解除时间的天气依据", False, "需加订"),
    ],
    pack="<p>在 W4 的逐小时预报数据包之外，加一份近 96 小时实况，格式相同，文件名以 <code>obs_</code> 开头。</p>",
    rules=[
        ("解除条件", "空气质量改善到相应预警启动标准以下，且预测将持续 36 小时以上，可以降低级别或解除。"),
        ("两次过程算一次", "前后两次重污染过程间隔不到 36 小时的，按一次过程处理，从高级别启动预警。所以解除前要看后面有没有第二波。"),
        ("先看实况，再看预报", "实况没有回落到标准以下，不讨论解除。"),
        ("降级和解除分开判断", "本省级样例只判断解除，末时实况参考线为 PM2.5 滑动均值≤115 μg/m³。"),
        ("留出余量", "回落刚刚到线、且模式间分歧大时，建议多观察半天。"),
        ("以通知为准", "预警的调整和解除以应急指挥机构的正式通知为准，本卡只提供技术建议。"),
    ],
    mistakes=["看到浓度下降就建议解除，没有检查后面 36 小时。", "只看本市，忽略上游城市仍在重污染、可能回流。", "把夜间短时好转当成过程结束。"],
    prompt=("按样板省重污染天气应急预案（征求意见稿），对本市研判解除。" + OBS + WINDOW
            + "已达到参考线且超过半数参与模式首次回落后稳定 36 小时，建议研判解除。" + OUTPUT),
    expect=answer("prov"),
    checks=[
        "冷空气或降水的到达时间是否有形势图支持（卡 W3）。",
        "上游和周边城市的实况是否同步回落。",
        "36 小时之后是否还有第二波过程，间隔够不够。",
        "预案对降级和解除的程序要求。",
    ],
    say_prov=summary("prov"),
    say_city=summary("city"),
    qa=[
        ("能不能今晚就解除？", "先看实况是否已经达标；没有达标就如实说，并给出预计达标时间。", "实况"),
        ("解除后会不会又污染？", "报后续 36 小时及 7 天内是否有新过程；间隔不足 36 小时的按一次过程处理。", "多模式预报"),
        ("别的市都解除了，我们为什么不解除？", "说明本市实况和预报与其他城市的差别，用数据说话。", "实况对比"),
    ],
    skill_in="近 96 小时实况文件（obs_ 开头）；若干模式未来 72 小时逐小时预报文件；当前预警级别。",
    skill_out="末时实况、近六小时趋势及是否达到解除参考线；各模式最早可解除时间与反弹标注；最早值和最晚值；建议；需要人工复核的事项。",
)

# ---------- 地市级写法：《样板城市重污染天气应急预案（2024 年修订）》3.3.3 ----------
CARD.update(
    internal_city="依据：《样板城市重污染天气应急预案（2024 年修订）》3.3.1、3.3.3 节；启动条件见卡 P2。",
    data_note_city=METHOD,
    rules_city=[
        ("计算口径待确认", METHOD),
        ("降级、解除条件", "预测空气质量将改善到相应预警级别以下，且预测持续时间达到 36 小时以上，启动降级或解除程序。"),
        ("降级和解除分开判断", "完整预报过程达到下一级且持续改善至少 36 小时，可研判降级。解除参考线为 AQI≤150，另看未来 36 小时能否稳定。"),
        ("先看实况，再看预报", "实况仍高于解除参考线时，说明当前状态，并估计预报最早稳定达线时间。"),
        ("两次过程按一次算", "前后两次重污染过程间隔不到 36 小时，按一次过程处理。解除前要看后面有没有第二波。"),
        ("区域预警按省里", "区域预警的升级、降级与解除，按生态环境部或省应急指挥部办公室的预警提示信息执行。"),
        ("谁批准", "黄色的发布或解除由第二指挥长批准，橙色由第一指挥长，红色由总指挥长；信息由市应急指挥部办公室发布。本卡只提供技术建议。"),
        ("留出余量", "回落刚刚到线、且模式间分歧大时，建议多观察半天。"),
    ],
    prompt_city=("按样板城市预案研判当前预警。用两项颗粒物未修约的 24 小时滑动浓度按日均限值插值并向上进位，"
                 "取较高分指数，缺一项则未知。默认滑动口径待样板城市监测站确认。指定 1 小时口径时用六项 1 小时浓度对照。"
                 + OBS + WINDOW + CITY_PROCESS
                 + "无反弹和合并时，实况仍超线时报告暂不满足解除条件，并列有降级依据的模式；实况达线且超过半数模式首次回落后稳定 36 小时则建议研判降级或解除。"
                 + OUTPUT + "\n\n" + HOUR1_REFERENCE),
    expect_city=answer("city"),
    checks_city=[
        "冷空气或降水的到达时间是否有形势图支持（卡 W3）。",
        "上游和周边城市的实况是否同步回落；省里是否仍在区域预警期。",
        "36 小时之后是否还有第二波过程，间隔够不够。",
        "AQI 计算口径是否与市站一致。",
        "降级、解除的报批程序：黄色第二指挥长，橙色第一指挥长，红色总指挥长。",
    ],
    skill_in_city="近 96 小时实况、当前预警级别及各模式预报。解除条件看未来 72 小时，第二次过程另需未来 7 天。",
    skill_out_city="末时实况、近六小时趋势及是否达到解除参考线；各模式最早可降级、可解除时间与反弹标注；第二波过程提醒；最早值和最晚值；建议；需要人工复核的事项。",
)
