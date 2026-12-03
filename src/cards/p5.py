# -*- coding: utf-8 -*-
"""指令卡 P5：是不是沙尘？沙尘过后多久能好？"""
from common import fig, gtable, load
from pipeline.compute import P5_RETURN_TOLERANCE_PCT, p5_isolated_spikes

DATA = load("sample_p5.json")
HOURS = DATA["hourly"]
UP = DATA["upstream"]
RETURN_RULE = (f"下一小时 PM10 与尖峰前一小时相差不超过前一小时的 {P5_RETURN_TOLERANCE_PCT}%（含边界）视为回到原水平。"
               "经验筛查口径，待本地统计核实。")


def stamp(t):
    return f"{t[8:10]}日{t[11:]}时"


def tr(*cells):
    return "<tr>" + "".join(f"<td>{v}</td>" for v in cells) + "</tr>"


def event():
    i = DATA["surge"]
    r = HOURS[i]
    before = HOURS[r["surge_from"]]
    low, windy = HOURS[DATA["low"]], HOURS[DATA["windy"]]
    peak = HOURS[DATA["peak"]]
    return (f"{stamp(before['time'])}至{stamp(r['time'])}，样板城市 PM10 由 {before['pm10']} 升至 {r['pm10']} μg/m³。"
            f"{stamp(low['time'])}颗粒物比值为 {low['pm25']} ÷ {low['pm10']} ≈ {low['ratio']:.2f}；"
            f"{stamp(windy['time'])}样板气象站风速 {windy['wind']} m/s、湿度 {windy['rh']}%。"
            f"{stamp(peak['time'])}样板城市 PM10 达到峰值 {peak['pm10']} μg/m³，能见度 {peak['vis']} km。")


def upstream():
    leads = DATA["leads"]
    early = "、".join(f"{n}提前 {v} 小时" for n, v in sorted(leads.items(), key=lambda item: -item[1]) if v > 0)
    late = "、".join(f"{n}晚 {-v} 小时" for n, v in leads.items() if v < 0)
    return f"以上游和样板城市首次超过 250 μg/m³ 的时刻比较，{early}，{late}。来向线索指向西侧至北侧，具体路径需结合轨迹或卫星图复核。"


def recovery():
    i = DATA["recovery"]
    if i is None:
        return "观测窗口内好转条件尚未同时满足。"
    r = HOURS[i]
    max_up = max(v[i] for n, v in UP.items() if n != "样板城市")
    return (f"{stamp(r['time'])}首次同时满足好转条件：样板城市 PM10 由上小时 {HOURS[i-1]['pm10']} 降至 {r['pm10']}，"
            f"五个上游城市最高 {max_up} μg/m³，样板气象站风速 {r['wind']} m/s。此时可提示过程趋于缓解。")


def verdict():
    screening_rows = [dict(time=r["time"].replace("-", "").replace(" ", ""),
                           pm10=r["pm10"], visibility_km=r["vis"]) for r in HOURS]
    spikes = p5_isolated_spikes(screening_rows)
    review = "待人工核实的孤立尖峰时刻为" + "、".join(spikes) + "。" if spikes else "本时段未检出符合筛查条件的孤立尖峰。"
    return review + f"四条经验依据满足 {DATA['count']} 条，判为“{DATA['judgement']}”。"


RESPONSE = "沙尘造成的污染按预案以发布健康防护提示为主，不按 PM2.5 启动重污染预警。"


def two_waves():
    by_time = {r["time"]: r for r in HOURS}
    coarse = [by_time["2053-04-11 " + t]["pm10"] for t in ("17", "18", "21", "23")]
    peak = HOURS[DATA["peak"]]
    return (f"样板城市 PM10 有两波升高。11 日 17 时升至 {coarse[0]}，18 时到 {coarse[1]}，21 时回落至 {coarse[2]}；"
            f"23 时再次升至 {coarse[3]}，{stamp(peak['time'])}达到峰值 {peak['pm10']} μg/m³。")


def lead_note():
    name = "上游城市八"
    i = DATA["first"][name]
    return (f"{name}{stamp(HOURS[i]['time'])}首次超过 250，属于前一波高值，比样板城市首次越线早 {DATA['leads'][name]} 小时。"
            "两地首次越线可能对应不同波次，不能把时差直接当作沙尘传输用时。")


def pack():
    i = DATA["surge"]
    lines = ["time        pm25  pm10  wind_ms  rh_pct  visibility_km"]
    for r in HOURS[i-1:i+1]:
        t = r["time"].replace("-", "").replace(" ", "")
        lines.append(f"{t}  {r['pm25']}  {r['pm10']}  {r['wind']}  {r['rh']}  {r['vis']}")
    lines.extend(["", "time        city  pm10", f"{t}  上游城市五  {UP['上游城市五'][i]}"])
    return "<p>样板城市突升时段和上游同刻实况摘录。</p><pre>" + "\n".join(lines) + "</pre>"


CARD = dict(
    group="P",
    q="是不是沙尘？沙尘过后多久能好？",
    status="初稿",
    levels=["city", "prov"],
    lead="PM10 突然升高时，判断是不是沙尘造成的、从哪里来、什么时候能好，并按预案说清楚该怎么应对。只做判别和话术，不做沙尘扣减计算。",
    deliver="沙尘判别依据、持续时间判断和应对口径",
    data_use=["空气质量实况", "沙尘预报", "周边城市实况", "气象实况"],
    chart_use=["PM2.5/PM10 比值表", "上游城市先后对比表"],
    internal="依据：样板城市监测站周会商第 3 页，3 月 16 日沙尘致 PM10 AQI 288、预报偏低两级；样板省监测站、样板城市、邻市乙、上游城市五周会商（2054-11-13）均提示上游起沙或浮尘。应对口径依据《样板城市重污染天气应急预案（2024 年修订）》1.2。要素产品清单沙尘溯源产品可作佐证。",
    internal_prov="依据：样板城市监测站周会商第 3 页；样板省监测站及各市周会商（2054-11-13）的起沙提示。应对口径依据《样板省重污染天气应急预案（征求意见稿）》：预警只针对 PM2.5 污染过程。要素产品清单沙尘溯源产品可作佐证。",
    says=["是不是沙尘？", "沙尘还要持续多久？", "沙尘要不要启动预警？", "下周会不会有沙尘？"],
    wants=["是不是沙尘的明确判断，以及凭什么这么判断。", "沙尘从哪里来、还要持续多久、什么时候能好。", "按预案该做什么、不该做什么。"],
    deliverables=[
        ("交付件一", "沙尘判别依据", "PM10 突升、PM2.5/PM10 比值、上游城市先升、大风且干燥，几条依据逐条列出。"),
        ("交付件二", "持续与好转时间", "上游是否还在起沙、本地风速何时减小，给出预计好转的时段。"),
        ("交付件三", "应对口径", "按本级预案说清楚：发布健康防护提示，可视情况加强扬尘管控。"),
    ],
    data=[
        ("本市逐小时实况", "PM2.5、PM10 逐小时浓度", "判断突升和比值变化", True, "基础版具备"),
        ("上游城市逐小时实况", "西北方向：上游城市五、上游城市六，以及协作省份十一、协作省份丁、协作省份己方向城市的 PM10", "判断沙尘是否从上游传来", True, "取决于数据共享"),
        ("气象实况与预报", "风速、风向、相对湿度、能见度", "大风、干燥、能见度下降是沙尘的伴随特征", True, "基础版具备"),
        ("沙尘预报、沙尘溯源", "含沙尘的 PM10 预报，沙尘源区追踪", "预报未来几天的沙尘过程", False, "需加订"),
        ("卫星遥感", "沙尘遥感监测图", "看沙尘范围和移动", False, "公开资料"),
    ],
    pack=pack(),
    rules=[
        ("四条依据", "一、PM10 在几个小时内成倍上升；二、PM2.5/PM10 比值明显降低（秋冬季平时多在 0.5 以上，沙尘时常降到 0.3 以下）；三、西北方向的上游城市先升高；四、伴随冷空气大风、湿度下降、能见度变差。"),
        ("三条以上才下结论", "满足三条及以上判“沙尘影响”；满足两条判“可能受沙尘影响，待核实”；其余不判沙尘。比值阈值是经验值，按本地统计调整。"),
        ("浮尘、扬沙要分开说", "上游传来的写“受上游沙尘传输影响，可能出现浮尘天气”；本地大风起尘写“局地扬沙”。"),
        ("持续多久看两件事", "上游源区还在不在起沙；本地风速什么时候减小。上游 PM10 已回落、本地风速减小后，通常半天到一天内好转。"),
        ("应对口径", "样板城市预案 1.2：沙尘等不可控因素造成的重污染天气，及时发布健康防护提示，可视情况采取加强扬尘源管控等措施。不按 PM2.5 过程建议启动应急减排。"),
        ("不做扣减计算", "沙尘天的考核扣除按相关规定另行评价，本卡只做判别。判别结论和依据要留存，评价时要用。"),
    ],
    rules_prov=[
        ("四条依据", "一、PM10 在几个小时内成倍上升；二、PM2.5/PM10 比值明显降低（秋冬季平时多在 0.5 以上，沙尘时常降到 0.3 以下）；三、西北方向的上游城市先升高；四、伴随冷空气大风、湿度下降、能见度变差。"),
        ("三条以上才下结论", "满足三条及以上判“沙尘影响”；满足两条判“可能受沙尘影响，待核实”；其余不判沙尘。比值阈值是经验值，按本地统计调整。"),
        ("看全省的先后", "沙尘多从区域二进入、向区域一和区域三推进。按各市 PM10 升高的先后，写清沙尘的路径和影响时段。"),
        ("应对口径", "省级预案（征求意见稿）的预警只针对 PM2.5 污染过程，沙尘造成的污染不适用重污染预警；提醒各市发布健康防护提示。"),
        ("不做扣减计算", "沙尘天的考核扣除按相关规定另行评价，本卡只做判别。"),
    ],
    mistakes=["PM10 一高就说是沙尘，没看比值和上游。", "沙尘天按 PM2.5 过程建议启动应急减排。", "只说“受沙尘影响”，不说从哪来、什么时候好。", "周会商里上游起沙的风险没有写进“关注重点”，过程来了才解释。"],
    prompt=f"你是一名环境空气质量预报员的助手。我会给你两张表。表一是本市逐小时实况，列为：time、pm25、pm10、wind_ms、rh_pct、visibility_km。表二是上游城市逐小时 PM10，列为：time、city、pm10。我还会告诉你各上游城市相对本市的方位。\n\n请按以下步骤处理：\n1. 逐小时计算 PM2.5/PM10 比值。\n2. 对每个小时向前检查 1 至 6 小时；PM10 至少达到某一此前小时的 2 倍，记为突升，列出首次和后续突升时段。\n3. 用未修约的比值判定突升时是否低于 0.3。至少有一个满足倍增条件的起点与终点相比，终点风速上升且达到 4 m/s、湿度下降且低于 40%，记为大风干燥。能见度作为佐证。\n4. 找出上游城市 PM10 首次超过 250 的时刻，比较是否早于本市；早于本市的，写出提前几小时。\n5. 按四条依据计数：PM10 突升；比值低于 0.3；上游先升；大风且干燥。满足三条及以上判“沙尘影响”，两条判“可能受沙尘影响，待核实”，其余判“不像沙尘”。\n6. 从本市首次突升之后找首个同时符合以下条件的小时：本市 PM10 较上一小时下降、五个上游城市均低于 150、风速低于 3 m/s。资料不全或无符合时刻应注明。\n7. 若孤立一小时 PM10 达到前后相邻小时各自的 4 倍以上，能见度没有同步下降、下一小时又回到原水平，列出待核时刻。{RETURN_RULE}保留原始观测算一套，仅将该时刻 PM10 置缺再算一套。分别给出判别、满足条数、各条依据、首超时刻、上游先后及好转时刻，是否仪器异常由人工确认。写一段说明：是否沙尘、依据、来向、预计好转时间，并写明“沙尘造成的污染以发布健康防护提示为主”。\n\n要求：只依据提供的表；0.3 等阈值是经验值，提醒使用者核对本地统计；不要做沙尘扣减计算；单列“需要人工复核的事项”。",
    expect="<span class='lab'>用本页样板城市实况，AI 应得到</span><p>" + event() + "</p><p>" + upstream() + verdict() + recovery() + "请展开图表一的“查看全过程逐小时实况”，在“突升起点”列查看全部突升时段。沙尘造成的污染以发布健康防护提示为主。需复核沙尘范围、传输路径及本地比值阈值。</p>",
    checks=[
        f"先排查孤立的单小时尖峰：某小时 PM10 是前后两小时的 4 倍以上、能见度没有同步下降、下一小时又回到原水平的，可能是仪器异常。{RETURN_RULE}是否剔除须由人工确认。请核实该小时数据，并分别给出剔除前后的判别结论（首超 250 时刻、上游先后、好转时刻都可能改变）。",
        "用卫星遥感或沙尘预报核实沙尘的范围和来向。",
        "比值阈值是否符合本地统计；本地扬尘、施工也会让比值降低。",
        "沙尘与 PM2.5 污染叠加时（比值不低但 PM10 很高），分开说明。",
        "判别结论和依据是否已留存，供后续考核评价使用。",
    ],
    say_city=(f"<p>样板城市这次受了沙尘影响。11 日傍晚风大、空气干，PM10 一小时就翻了一倍多，当晚短暂回落，"
              f"到 12 日凌晨又冲到 {HOURS[DATA['peak']]['pm10']} 微克每立方米。14 日凌晨上游五市都降下来，样板城市风也小了，污染开始缓解。</p>"
              f"<p>{RESPONSE}</p>"),
    say_prov=(f"<p>这次沙尘，上游城市五比样板城市早 {DATA['leads']['上游城市五']} 小时超过 250 微克每立方米，"
              f"上游城市六晚 {abs(DATA['leads']['上游城市六'])} 小时。样板城市先后升高两次，提醒各市按各自监测时段核实影响范围。</p>"
              f"<p>{RESPONSE}</p>"),
    qa=[
        ("沙尘要不要启动预警？", "按预案以发布健康防护提示为主，可视情况加强扬尘管控，不按 PM2.5 过程启动应急减排。", "本级预案"),
        ("沙尘天算不算超标？", "考核扣除按相关规定另行评价；我们已留存判别依据。", "判别依据"),
        ("下周会不会有沙尘？", "看沙尘预报和上游源区的起沙风险；周会商的“关注重点”里写明。", "沙尘预报，卡 W4"),
    ],
    skill_in="本市逐小时实况（time pm25 pm10 wind_ms rh_pct visibility_km）；上游城市逐小时 PM10（time city pm10）；上游城市方位。",
    skill_out="逐小时比值；突升时段；四条依据的满足情况与判别结论；来向与上游提前小时数；预计好转时间；应对口径；需要人工复核的事项。",
)

def ratio_table():
    def local_row(i):
        r = HOURS[i]
        surge = r["surge_from"] is not None
        when = stamp(HOURS[r["surge_from"]]["time"]) if surge else "—"
        return tr(stamp(r["time"]), r["pm25"], r["pm10"], f"{r['ratio']:.2f}" if r["ratio"] is not None else "—",
                  r["wind"], r["rh"], r["vis"], when, "低于 0.3" if r["low"] else "—")

    head = ["时刻", "PM2.5", "PM10", "比值", "风速（m/s）", "湿度（%）", "能见度（km）", "突升起点", "比值判据"]
    i = DATA["surge"]
    key = {HOURS[i]["surge_from"], i, DATA["peak"]}
    if DATA["recovery"] is not None:
        key.add(DATA["recovery"])
    return (gtable(head, [local_row(j) for j in sorted(key)]) + "<details><summary>查看全过程逐小时实况</summary>"
            + gtable(head, [local_row(j) for j in range(len(HOURS))]) + "</details>")


def up_table():
    rows = []
    for n, values in sorted(UP.items(), key=lambda item: (DATA["first"][item[0]] is None, DATA["first"][item[0]])):
        i = DATA["first"][n]
        lead = DATA["leads"].get(n)
        delta = "—" if lead is None else f"提前 {lead} 小时" if lead > 0 else f"晚 {-lead} 小时" if lead < 0 else "同刻"
        rows.append(tr(n, stamp(HOURS[i]["time"]) if i is not None else "未超过", delta, max(values)))
    detail = [tr(stamp(r["time"]), *(v[i] for v in UP.values())) for i, r in enumerate(HOURS)]
    return (gtable(["城市", "PM10 首次超过 250 的时刻", "相对样板城市", "窗口峰值 PM10"], rows)
            + "<details><summary>核对六市逐小时 PM10</summary>" + gtable(["时刻", *UP], detail) + "</details>")


def figs():
    note = "2053 年 4 月 10 日 12 时至 14 日 23 时，样板城市 4 月 12 日沙尘过程。"
    return [fig("图表一　PM2.5/PM10 比值及气象实况", "查看突升、峰值和好转条件", "交付件", ratio_table(),
                note + f"12 日日均 PM10 为 {DATA['daily_pm10']} μg/m³，分指数 {DATA['daily_iaqi']}。表中浓度为小时值（μg/m³），气象取样板气象站。" + two_waves(), out=True, sample=True),
            fig("图表二　上游城市先后对比", "五个方向城市与样板城市首次越线的时差", "交付件", up_table(),
                note + lead_note(), out=True, sample=True)]
