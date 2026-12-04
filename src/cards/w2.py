# -*- coding: utf-8 -*-
"""指令卡 W2：和往年同期比怎么样？按新标准会多几天污染？（每周会商第 2 页）"""
from common import daylab, fig, gtable, load, lv, lvtd

DATA = load("sample_w2.json")
HISTORY = DATA["history"]
RETRO = DATA["retrospective"]
PERIOD = "样板城市各年 11 月 14 至 23 日。"


def changes(days):
    return (sum(r["old_polluted"] for r in days), sum(r["new_aqi"] > 100 for r in days),
            [r for r in days if not r["old_polluted"] and r["new_aqi"] > 100])


def pack():
    lines = ["year  date   aqi  primary  pm25  pm10  so2  no2  co  o3_8h"]
    for year, data in HISTORY.items():
        r = data["days"][0]
        lines.append(f"{year}  {r['date'][5:]}  {r['aqi']}  {r['primary']}  {r['pm25']}  {r['pm10']}  {r['so2']}  {r['no2']}  {r['co']}  {r['o3_8h']}")
    return "<p>11 月 13 日周会商只取近三年对应的十天，以下摘录各年首日。AQI 和首污为当年数据库记录，CO 单位 mg/m³，其余浓度单位 μg/m³。O3 取日最大 8 小时平均。</p><pre>" + "\n".join(lines) + "</pre>"


CARD = dict(
    group="W",
    q="和往年同期比怎么样？按新标准会多几天污染？",
    status="初稿",
    levels=["city", "prov"],
    lead="每周会商的第二页：把未来十天对应的往年同期拿出来，看那几年是好是差、天气是什么样；再说清楚按 2026 版新标准算，同样的空气会多出几个污染天。",
    deliver="近三年同期刷色表、同期气象对比、新旧标准差异",
    data_use=["历史同期实况", "气象实况"],
    chart_use=["近三年同期逐日刷色表", "新旧标准对照", "同期气象对比表"],
    internal="页序依据：样板省监测站及 9 市周会商（2054-11-13）中 9 家有历史同期页，样板城市、邻市丙、邻市乙和省站同时比较了同期气象；样板城市在该页注明“按照过渡期新规，轻度污染约增加 1-3 天”。",
    says=["和去年同期比怎么样？", "往年这几天是不是也污染？", "按新标准会多几天污染？", "今年的形势是不是比往年差？"],
    wants=["往年这十天大概什么水平，有没有出过污染过程。", "目前预报与往年相比，有哪些风险要留意。", "新标准对考核天数的影响，心里有个数。"],
    deliverables=[
        ("交付件一", "近三年同期刷色表", "每年一行，逐日 AQI 和首要污染物，按级别上色；每年统计优、良、污染天数。"),
        ("交付件二", "同期气象对比", "各年同期的风、湿、降水、温度，一句话说明那年为什么好或差。"),
        ("交付件三", "新旧标准差异", "同期的良级天里，按 2026 版标准会变成轻度污染的有几天。"),
    ],
    data=[
        ("历史同期实况", "近三年与未来十天同一日期段的逐日 AQI、首污；最好有 PM2.5、PM10 日均浓度", "刷色表、天数统计、新标准重算", True, "基础版具备历史数据"),
        ("同期气象实况", "同期逐日风速、相对湿度、降水、气温", "解释那年为什么好或差", False, "基础版具备气象实况"),
    ],
    pack=pack(),
    rules=[
        ("同口径", "同一时段（与未来十天逐日对应）、同一套站点、同样的沙尘处理方式。逐年核对审核状态。"),
        ("先统计，再说结论", "每年写“优 x 天、良 x 天、轻度及以上 x 天”，再说哪年最差、最差的是哪几天、首要污染物是什么。"),
        ("同期气象要配上", "只比空气质量，领导会问“为什么那年好”。比较有实况的平均风速、相对湿度、降水日数；缺测时说明覆盖范围。"),
        ("污染天分界", "旧标准 PM2.5、PM10 日均限值分别为 75、150 μg/m³，新标准分别为 60、120 μg/m³。等于限值仍未超过分界。"),
        ("重算的方法", "在同一批日均浓度上分别计算两套标准的污染天数，再比较差值。检查两种颗粒物，并保留其他污染物已超标的日子。"),
    ],
    mistakes=["同期日期没对齐，拿整月均值和十天比。", "只说“同比偏差”，不说是天气还是排放。", "把新标准造成的天数增加说成空气质量变差。", "把目标时段结束后才有的实况写进会商结论。"],
    prompt="会商在预报时段开始前举行。我会给你近三年同期逐日的 year、date、aqi、primary、pm25、pm10、so2、no2、co、o3_8h（O3 日最大 8 小时平均）。请按下列步骤处理。\n1. 以数据库当年记录的 AQI 统计每年优、良、轻度、中度、重度及以上天数。逐年统计首污出现次数，并列时各记一次。指出往年污染天数最多的一年及该年中度及以上的日期、首污。\n2. 比较同一年的两套标准。AQI 的优、良、轻、中、重各级上界为 50、100、150、200、300。污染天数并列时，以记录的最高 AQI 再排序，仍并列则全列。旧标准 PM2.5、PM10 日均分别超过 75、150，新标准分别超过 60、120 μg/m³，即达到颗粒物污染；其他污染物按相同分界判定。按 HJ 633—2026 逐项计算分指数、向上取整并取最大值作为新标准 AQI。列出旧标准未污染而新标准污染的日期与浓度，每年增加几天，列明旧标准与新标准各有多少个污染日。仅有旧标准 AQI 与首污时，仅对单一颗粒物首污的良级天，由旧标准 AQI−1 和 AQI 的插值边界反推浓度区间；整段超过新限值计为确定，跨越限值计为可能，另报估算范围。\n两版限值按分指数 0/50/100/150/200/300/400/500 顺序列出。日均浓度单位为 μg/m³，CO 为 mg/m³；O3 用日最大 8 小时平均浓度。\n   HJ 633—2012 表 1：PM2.5 为 0/35/75/115/150/250/350/500，PM10 为 0/50/150/250/350/420/500/600。\n   HJ 633—2026 表 3：PM2.5 为 0/35/60/115/150/250/350/500，PM10 为 0/50/120/250/350/420/500/600。\n   两版相同的四项：SO2 为 0/50/150/475/800/1600/2100/2620，NO2 为 0/40/80/180/280/565/750/940，CO 为 0/2/4/14/24/36/48/60，O3_8h 为 0/100/160/215/265/800（仅列至分指数 300）。浓度四舍六入五成双，CO 保留一位，其余取整数，线性插值后分指数向上取整；新标准 O3_8h 超过 800 按 300 计。旧标准此时需一小时臭氧计算分指数，缺该项须注明；已超过污染分界仍计污染日。AQI 为有效分指数最大值。\n3. 用同一标准比较这三个历史年份。比较气象时注明覆盖率，只按完整日统计降水日数（日降水不小于 0.1 mm）；缺少年份写明无法解释同期差异。\n4. 写一段不超过 100 字的会商结论。只依据近三年同期实况，不把目标年事后实况写入汇报，不推断排放变化，单列需要人工复核的事项。",
    checks=[
        "三个历史年份的口径是否一致：站点、审核状态、沙尘处理。",
        "有原始浓度时，用浓度重算，替换按 AQI 反推的估算结果。",
        "同期气象的解释是否站得住：看同期的形势图或会商记录。",
        "核实并列首污是否各记一次，以及三年是否统一标准后再比较。",
    ],
    qa=[
        ("今年是不是比往年差？", "先用今年的预报研判风险，往年同期作为参照。等预报时段结束后，再统一标准比较实况。", "同期刷色表、同期气象"),
        ("新标准为什么会多出污染天？", "良和轻度的分界收严了：PM2.5 日均从 75 降到 60。同样的空气，按新标准会有一部分良级天变成轻度污染。", "新旧标准对照"),
        ("PM10 的限值也收严了吗？", "也收严了。PM10 日均的污染分界从 150 降到 120 μg/m³，重算时要同时看 PM10 和 PM2.5。", "新旧标准对照"),
        ("多出来的天能不能不算？", "考核按现行标准执行。汇报时把“标准调整带来的变化”和“空气质量本身的变化”分开说。", "标准与规范页"),
    ],
    skill_in="近三年同期逐日实况（year date aqi primary pm25 pm10 so2 no2 co o3_8h）；各年可用的同期气象。",
    skill_out="当年记录的级别和首污次数；按相同标准比较近三年同期；按实测浓度重算的新增污染日；同期气象覆盖和人工复核事项。",
)


def count_text(year, data):
    c = data["counts"]
    prim = "、".join(f"{p} {n} 次" for p, n in data["primary"].items())
    return (f"{year} 年优 {c['优']}、良 {c['良']}、轻 {c['轻']}、中 {c['中']}、重及以上 {c['重及以上']} 天。"
            f"首要污染物出现次数为 {prim}。")


def expected():
    worst = "、".join(DATA["worst_years"])
    severe = "、".join(f"{r['date']}（AQI {r['aqi']}，{r['primary']}）" for y in DATA["worst_years"]
                      for r in HISTORY[y]["days"] if r["aqi"] > 150)
    lines = [f"<p>{count_text(y, data)}</p>" for y, data in HISTORY.items()]
    additions = "；".join(f"{y} 年增加 {data['additional']} 天" for y, data in HISTORY.items())
    return ("<span class='lab'>预测前会商，AI 应得到</span>" + "".join(lines)
            + f"<p>近三年以 {worst} 年同期污染最重，中度及以上出现在 {severe}。</p>"
            + f"<p>用同一批实测浓度重算，{additions}。新增日期及浓度见图表二。</p>"
            + f"<p>会商结论：{briefing()}</p>"
            + "<p>需人工核实各年的审核状态及沙尘处理口径。</p>")


def briefing():
    new = "、".join(str(changes(data["days"])[1]) for data in HISTORY.values())
    extra = "、".join(str(data["additional"]) for data in HISTORY.values())
    worst = "、".join(DATA["worst_years"])
    return (f"样板城市往年同期以 {worst} 年污染最重。统一按新标准，2051 至 2053 年分别有 {new} 个污染日，"
            f"比旧标准分别多 {extra} 天。三年都缺同期气象，天气造成的差异还判断不了。")


CARD["expect"] = expected()
CARD["say_city"] = "<p>" + briefing() + "</p>"
CARD["say_prov"] = "<p>" + briefing() + "省级会商中，其他城市也须按各自同期实况核算。</p>"


def history_table(periods, standard):
    rows = []
    for year, data in periods.items():
        days = data["days"]
        cells = "".join(lvtd(f"{r['aqi']}<small>{r['primary']}</small>", lv(r["aqi"])[2], "c") for r in days)
        old, new, _ = changes(days)
        good = sum(r["aqi"] <= 50 for r in days)
        fair = sum(50 < r["aqi"] <= 100 for r in days)
        rows.append(f"<tr><td>{year}（{standard}）</td>{cells}<td>优 {good} · 良 {fair}</td><td>{old}</td><td>{new}</td></tr>")
    dates = [daylab(r["date"]) for r in next(iter(periods.values()))["days"]]
    return gtable(["年份（逐日 AQI 口径）", *dates, "当年标准优、良天数", "旧标准污染天数", "新标准污染天数"], rows)


def retro_details(content):
    return "<details><summary>2054 年事后回算示范</summary>" + content + "</details>"


def hist_table():
    return (history_table(HISTORY, "旧标准")
            + retro_details(history_table({RETRO["year"]: RETRO}, "新标准")))


def std_table(periods):
    summary, details = [], []
    for year, data in periods.items():
        old, new, extra = changes(data["days"])
        summary.append(f"<tr><td>{year}</td><td>{old}</td><td>{new}</td></tr>")
        for r in extra:
            details.append(f"<tr><td>{year}</td><td>{daylab(r['date'])}</td><td>{r['pm25']}</td><td>{r['pm10']}</td>"
                           + lvtd(r["new_aqi"], lv(r["new_aqi"])[2]) + "</tr>")
    return (gtable(["年份", "旧标准污染天数", "新标准污染天数"], summary)
            + gtable(["年份", "新增污染日", "PM2.5 日均", "PM10 日均", "新标准 AQI"], details))


def met_table():
    m = RETRO["met"]
    return ("<p>2051、2052、2053 年同期均缺样板城市气象记录，无法比较三年的扩散条件。</p>"
            + retro_details(gtable(["年份", "平均风速（m/s）", "平均湿度（%）", "平均气温（℃）", "降水日数", "实况覆盖"],
              [f"<tr><td>{RETRO['year']}</td><td>{m['wind']}</td><td>{m['rh']}</td><td>{m['temp']}</td>"
               f"<td>{m['rain_days']} / {m['complete']} 个完整日</td><td>{m['hours']} / 240 小时</td></tr>"])))


def figs():
    old, new, _ = changes(RETRO["days"])
    after = retro_details(f"<p>旧标准 {old} 天 → 新标准 {new} 天。</p>" + std_table({RETRO["year"]: RETRO}))
    return [fig("图表一　近三年同期逐日刷色表", "查看往年每天的 AQI 和首要污染物", "交付件", hist_table(),
                PERIOD + "不同标准的污染天数不能直接比较，请按同一列比较各年。预测前只取 2051 至 2053 年，折叠部分为目标时段结束后的实况。", out=True, sample=True),
            fig("图表二　新旧标准重算", "哪些日期由达标变为污染", "交付件", std_table(HISTORY) + after,
                PERIOD + "浓度单位 μg/m³。旧标准 PM2.5、PM10 污染分界为 75、150，新标准为 60、120，均为严格超过。", sample=True),
            fig("图表三　同期气象对比", "核对各年实况覆盖", "交付件", met_table(),
                PERIOD + "仅事后回算有样板气象站记录，风、湿、温按有效小时平均，降水只统计满 24 小时的日子。", sample=True)]
