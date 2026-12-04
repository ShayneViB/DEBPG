# -*- coding: utf-8 -*-
"""指令卡 P4：是本地的还是传来的？影响范围多大？"""
import charts
from common import daylab, hourlab, fig, gtable, load

P4 = load("sample_p4.json")
JAN_LIMITS = ("这是 1 月 22 日预报的近地面层（l0，层位待核实）已解析部分的占比，与总浓度未闭合。"
              "缺清洁时段对比和轨迹，只作联动参考，暂不定性本地还是外来为主。")
JAN_25 = "25 日样板城市本地占 33.77%，在单个供体中居首；外省合计占 43.47%，其中协作省份甲占全部已解析贡献的 30.78%。"
LIMIT_CHECK = "层位和合计闭合待模型组确认。核对浓度与源解析起报、清洁时段和轨迹，再判断本地或外来主导。"
REPORT_RULE = ("逐日报告本地、主要单个供体和外省合计，说明分母、起报批次、层位及合计是否闭合。"
               "层位待核实、与总浓度未闭合且缺清洁时段对比和轨迹时，占比只作联动参考，暂不定性本地还是外来为主。")


def source_pack():
    sectors = ("电厂","工业","民用","农业","交通","其他","溶剂","植被")
    lines = ["目标日  受体  供体  分组  " + "  ".join(sectors)]
    for r in P4["input_examples"]:
        values = [str(r["sectors"][k]) for k in sectors]
        lines.append("  ".join([r["date"], r["receptor"], r["region"], r["group"], *values]))
    return ("<p>1 月 22 日 00 时起报，以下节选 25 日两个供体的原始输入。八列行业值均为 PM2.5 浓度贡献（μg/m³）。"
            "计算时须使用当日全部供体，包括无法归省的区域和初始场。另附行政区对照和后向轨迹，本过程缺轨迹。</p>"
            "<pre>" + "\n".join(lines) + "</pre>")


CARD = dict(
    group="P",
    q="是本地的还是传来的？影响范围多大？",
    status="初稿",
    levels=["city", "prov"],
    lead="说清楚这轮过程涉及哪些城市、污染从哪里来、会不会和协作省份乙、协作省份甲等周边省份连成一片，以及这对预警联动意味着什么。",
    deliver="影响范围与传输研判：涉及城市、来源构成、传输方向、联动建议",
    data_use=["多模式空气质量预报", "源解析", "气团轨迹", "空气质量实况", "周边城市实况"],
    chart_use=["周边城市逐时实况对比", "区域来源构成", "各供体逐日占比堆叠图及明细", "行业构成", "后向轨迹摘要"],
    internal="要素产品清单源解析（OSAM）、气团轨迹与聚类、拉格朗日扩散（LPDM）产品。依据之一：中国环境监测总站《污染形势回顾交流》（区域业务交流材料）。",
    says=["这轮影响范围多大？", "会不会跨省？", "要不要和协作省份乙、协作省份甲联动？"],
    wants=["涉及的城市名单，以及是否连片。", "本地生成和外来传输各占多少。", "要不要扩大预警和管控的范围。"],
    deliverables=[
        ("交付件一", "区域来源构成表", "本地、省内其他城市、外省三部分各占多少，外省列到具体省份。"),
        ("交付件二", "传输方向说明", "后向轨迹或主导风向指示的来向，以及过程中是否转向。"),
        ("交付件三", "联动建议", "是否需要与周边省份、城市同步研判预警。"),
    ],
    data=[
        ("源解析产品", "受体城市 PM2.5 按来源地区和行业的贡献", "量化本地和外来贡献", True, "需加订"),
        ("气团轨迹与聚类", "后向轨迹、聚类结果、潜在源区分析", "判断传输方向", False, "需加订"),
        ("周边省份城市预报和实况", "协作省份乙南部、协作省份甲西部、协作省份丁东部等城市", "判断是否连片、跨省", True, "取决于数据共享"),
        ("多模式空气质量预报", "本省各城市", "确定本省涉及范围", True, "基础版具备"),
    ],
    pack=source_pack(),
    rules=[
        ("来源分组", "按当日已解析合计归一化。本地、省内其他城市、外省逐项列示；另列无法归省的区域和初始场。"),
        ("和清洁时段比", "单次源解析的比例意义有限，要和清洁时段、上一次过程比较：外省或省内其他城市的占比明显上升，才说明传输加重。"),
        ("轨迹看三个时刻", "后向 12、24、48 小时的位置，报方向和距离。经过的城市就是重点关注的上风向。"),
        (
            "区域一地形的作用",
            "区域一是东西走向的河谷。总站交流材料指出：偏东风时，区域四的污染向区域一汇聚；转为偏西风后，区域一污染向协作省份甲东部和协作省份乙南部输送；上游城市四在地理上与河谷平原更接近。",
        ),
        ("跨山传输看边界层", "总站交流材料指出：秋冬季典型污染过程的边界层高度一般在 800 至 900 米以下，600 米左右的海拔差，在持续风场作用下污染气团可以翻越。"),
        ("落到管理建议", "传输明显时，建议扩大区域预警和应对的范围，并与上风向城市同步研判。"),
    ],
    mistakes=["把一次清洁时段的源解析比例当成过程期间的比例。", "只说“受区域传输影响”，不说从哪里来、占多少。", "跨省研判只看本省城市的预报。"],
    prompt="你是一名环境空气质量预报员的助手。我会给你两张表。表一是某城市的 PM2.5 源解析结果，每行给出受体、供体地区、地区分组与八个行业贡献。按目标日分别计算。表二是该城市的后向轨迹，列为：hour（0、-1、-2…）、lat、lon、height_m。我还会告诉你：本城市名称、本省城市名单。\n\n请按以下步骤处理：\n1. 汇总各供体的八行业 PM2.5，再计算各地区和各行业占当日已解析合计的百分比。与总浓度口径未核实时只报告占比。\n2. 分别列本地、省内其他城市、外省（列到省）以及其他及初始场。无法归省的代码单列，缺报日留空。\n3. 列出占比前 5 的来源地区。\n4. 如无轨迹，标明缺失并跳过方向核对。有轨迹时取其中 hour 为 -12、-24、-48 的位置，计算相对起点的方向（以 16 方位表示）和距离（公里）。\n5. 判断传输方向是否与主要来源地区的方位一致。\n6. 写一段说明：本地与外来各占多少；主要来源在哪个方向；如果外省占比超过三成，或省内其他城市占比超过本地，提示与上风向地区同步研判，主因须结合其他证据复核。\n\n要求：只依据两张表；三成这个阈值是示例，提醒使用者与本地清洁时段的结果比较后再下结论；不要推断具体排放源；单列“需要人工复核的事项”。" + "\n" + REPORT_RULE,
    expect="<p>24 日以省内其他城市贡献为主（52.35%），前五位为邻市乙、样板城市、邻市甲、协作省份丙、邻市庚。25 日样板城市本地 33.77%，外省合计 43.47%（协作省份甲 30.78%），供体前五位为样板城市、协作省份甲、邻市甲、协作省份乙、协作省份丙。两日占比均以各自的 l0 已解析合计为分母；26 日缺报。两日均触发联动研判提示。</p><p>" + JAN_LIMITS + "</p>",
    checks=[
        LIMIT_CHECK,
        "与清洁时段、上一次过程的源解析结果比较，确认传输是否真的加重。",
        "周边省份城市的实况是否同步升高。",
        "向模型组核实 l0/l1 定义、区域代码、浓度与源解析起报以及二次组分归属。",
        "联动建议是否符合现有的区域协作机制。",
    ],
    say_prov=("<p>24 日省内其他城市占已解析贡献的 52.35%，其中邻市乙占全部已解析贡献的 21.70%。" + JAN_25
              + "</p><p>" + JAN_LIMITS + "</p><p>建议组织邻市乙、邻市甲与样板城市同步研判，并与协作省份甲交换预报。26 日缺该批源解析。</p>"),
    say_city=("<p>24 日省内其他城市占已解析贡献的 52.35%。" + JAN_25 + "</p><p>" + JAN_LIMITS
              + "</p><p>建议向省应急指挥部办公室报告，请省里协调本市与两座相邻城市会商，并联系协作省份甲核实输送条件。26 日缺该批源解析。</p>"),
    qa=[
        ("是外地来的还是我们自己的？", "说明各来源在已解析合计中的占比，并和清洁时段比较。", "区域来源构成表"),
        ("要不要找协作省份乙、协作省份甲联动？", "看外省占比是否明显上升、周边城市是否同步污染；两条都满足时建议联动。", "源解析、周边实况"),
        ("为什么同一套数据，各市说法不同？", "各市地形和上风向不同，来源构成本来就不一样。", "各市来源构成"),
    ],
    skill_in="单日源解析表（供体地区、地区分组、八行业贡献）；后向轨迹表（hour lat lon height_m）；本城市名称与本省城市名单。",
    skill_out="已解析贡献的分地区、分行业占比与前 5 来源地区；12、24、48 小时轨迹方向与距离；方向一致性判断；一段说明与联动提示；需要人工复核的事项。" + "\n\n样板城市 1 月样例的汇报写法：" + JAN_25 + JAN_LIMITS,
)

# ---------- 第 3 步：标准图表 ----------

def b4_traj():
    dirs = ["北", "北东北", "东北", "东东北", "东", "东东南", "东南", "南东南", "南", "南西南", "西南", "西西南", "西", "西西北", "西北", "北西北"]
    rows = ["<tr><td class='l'>后向 %d 小时</td><td>%s</td><td>%d km</td></tr>" % (h, dirs[int((b + 11.25) % 360 // 22.5)], km) for h, km, b in load("p4_source.json")["traj"]["h"]]
    return gtable(["时刻", "相对起点方向", "距离"], rows)

# ---------- 地市级写法：周边对比为主，源解析和轨迹作佐证 ----------
CARD.update(
    lead_city="说清楚这轮污染是本地累积的还是外面传来的、从哪个方向来、周边是不是连成一片，以及要不要提请区域联动。很多地市没有订源解析，以周边城市对比和风向为主要依据。",
    deliver_city="周边城市对比、传输方向判断、联动建议",
    says_city=["是我们自己排的还是外面来的？", "周边城市是不是也一样？", "要不要联系上风向邻市联动？"],
    wants_city=["现有证据能否区分本地累积和外来传输；证据不足时交代待核实事项。", "从哪个方向来，上风向是哪几个城市。", "要不要提请省里协调联防联控。"],
    deliverables_city=[
        ("交付件一", "周边城市逐时对比", "本市与相邻、上风向城市同时段的 AQI，看是否同步、谁先升。"),
        ("交付件二", "传输方向判断", "地面风向和上风向城市的变化，有轨迹或源解析时作佐证。"),
        ("交付件三", "联动建议", "传输明显时，按预案请示省应急指挥部办公室协调区域联防联控。"),
    ],
    data_city=[
        ("周边城市逐小时实况", "相邻和上风向城市：邻市甲、邻市乙、邻市丙、邻市丁，及上游城市二、上游城市三、上游城市四", "判断是否同步升高、谁先升", True, "取决于数据共享"),
        ("地面风向风速", "逐小时实况与预报", "确定上风向", True, "基础版具备气象实况"),
        ("源解析产品", "本市 PM2.5 按来源地区的贡献", "量化本地和外来各占多少", False, "需加订"),
        ("气团轨迹", "后向 12、24、48 小时轨迹", "佐证传输方向", False, "需加订"),
    ],
    pack_city="<p>提交本市和周边城市逐小时实况、本市逐小时风向风速及周边城市方位，源解析表按目标日附在后面。</p><pre>time        city  aqi  pm25\n2054012400  样板城市  179  135\n2054012400  邻市乙  145  109</pre>",
    rules_city=[
        ("先看周边是否同步", "周边多数城市同时段也在升高，是区域性过程；只有本市明显高于周边，优先排查本地排放。"),
        ("再看谁先升", "上风向城市先升、本市滞后几个小时跟着升，是传输的典型特征。报“滞后约几小时”。"),
        ("风向要对得上", "先升的城市要在本市的上风向。偏东风时看邻市乙、上游城市二方向；偏西风时看邻市丁、邻市甲方向。"),
        ("区域一地形的作用", "区域一是东西走向的河谷。总站交流材料指出：偏东风时，区域四的污染向区域一汇聚；转为偏西风后，区域一污染向协作省份甲东部和协作省份乙南部输送。"),
        ("源解析是佐证", "有源解析时报本地、省内其他、外省占比，无法归省部分单列，并和清洁时段比；缺源解析时只报实况和风向能支持的判断；证据不足时保留主因待核实。"),
        ("落到联动建议", "样板城市预案 4.3.4：预测受市外污染明显影响时，市应急指挥部办公室应请示省重污染天气应急指挥部办公室协调相关市（区）开展区域联防联控。发布预警后同时抄送区域一地区其他市（区）。"),
    ],
    mistakes_city=["本市一高就说“区域传输”，没看周边城市。", "只看周边同步，不看风向和先后，把同一天气条件下的各自累积说成传输。", "没有源解析，却编出“外来占三成”这样的比例。"],
    prompt_city="你是一名环境空气质量预报员的助手。我会给你一张本市和周边城市的逐小时长表，列为：time、city、aqi、pm25；一张本市逐小时风向风速表，列为：time、wind_dir、wind_ms。我还会告诉你本市名称，以及每个周边城市相对本市的方位。可能还有源解析表和后向轨迹表。\n\n请按以下步骤处理：\n1. 找出本市 AQI 首次超过 100 的时刻，以及每个周边城市首次超过 100 的时刻，算出各城市比本市早或晚几个小时。首小时已越线或前一小时缺测，起涨先后待核实。\n2. 统计同一时段（本市超过 100 的时段）周边城市中也超过 100 的有几个。\n3. 按八方位统计这段时间本市风向频数，剔除静风和缺测，并列不指定唯一主导风向，列出位于本市上风向的城市。\n4. 判断：上风向城市先升（早 3 小时以上）、本市随后升高，且风向一致，判“以外来传输为主”；周边普遍同步升高但没有明显先后，判“区域性累积”；本市明显高于周边且周边未升高，判“以本地累积为主，需排查本地排放”。\n5. 有源解析表时，逐日按八行业已解析合计计算本地、省内其他城市、外省占比，其他区域和初始场单列；外省超过三成或省内其他高于本地，提示联动研判。有轨迹表时，给出后向 12、24、48 小时的方向和距离，检查是否与上风向城市一致。缺源解析时写“无源解析，比例不作估计”；缺轨迹时注明方向未经轨迹核实。\n6. 写一段说明：判断结论、上风向城市和滞后时间、主导风向；判为“以外来传输为主”时，提示“建议按预案请示省应急指挥部办公室协调区域联防联控”。\n\n要求：只依据提供的表；窗口开始时各市已超线时，只报同期污染，不能据此判定起涨先后或传输主因。没有源解析时不要估计比例；不要推断具体排放源；单列“需要人工复核的事项”。" + "\n" + REPORT_RULE,
    expect_city="<p>24 日 00 时样板城市及所选 7 个周边城市均已超过 100。样板城市在 72 小时内持续超线，7 市均有与样板城市同时超线的小时。样板气象站东北风出现最多（22 小时），东北上风向城市为邻市乙、上游城市二、上游城市三。本次缺轨迹，窗口内无法判定谁先升高。源解析提示 24 日关注邻市乙、邻市甲，25 日样板城市为最大单个供体（33.77%），外省合计 43.47%，其中协作省份甲占已解析合计的 30.78%。建议按预案请示省级协调同步研判。</p><p>" + JAN_LIMITS + "</p>",
    checks_city=[
        LIMIT_CHECK,
        "周边城市数据的口径是否一致（都是原始数据或都是审核数据）。",
        "风向是否稳定；风向来回变时，先后关系不能说明传输。",
        "有源解析时，与清洁时段、上一次过程比较，确认传输是否真的加重。",
        "联动建议是否符合预案和现有的区域协作机制。",
    ],
    qa_city=[
        ("是本地排放为主吗？", "分别报告本地单个供体和市外各来源的已解析占比，说明层位、闭合和轨迹核实情况。", "地区来源构成、轨迹"),
        ("要不要向省里请求区域会商？", "可向省应急指挥部办公室报告周边城市同步超线情况和源解析结果，请求协调邻市乙、邻市甲会商；涉及协作省份甲时由省级对接。", "周边实况、源解析"),
        ("能确定从哪里传来吗？", "将主导风向、上风向城市的起涨先后与轨迹交叉核实。缺轨迹或起涨时间时，说明可疑方向及待补证据。", "风向、逐时对比和轨迹"),
    ],
    skill_in_city="本市和周边城市逐小时长表（time city aqi pm25）；本市逐小时风向风速（time wind_dir wind_ms）；周边城市方位；可选：源解析表、后向轨迹表。",
    skill_out_city="各城市起涨时间与滞后小时；同步升高的城市数；上风向城市；传输判断；有数据时的来源占比与轨迹方向；联动建议；需要人工复核的事项。" + "\n\n样板城市 1 月样例的汇报写法：" + JAN_25 + JAN_LIMITS,
    internal_city="依据：《样板城市重污染天气应急预案（2024 年修订）》4.3.4、3.3.1；中国环境监测总站《污染形势回顾交流》关于区域一地形的论述。要素产品清单源解析（OSAM）、气团轨迹产品可作佐证。",
)

PERIOD = "2054 年 1 月橙色预警过程，OSAM 样板城市受体，1 月 22 日 00 时起报，目标日 24–26 日。"
SOURCE_NOTE = ("表内百分比的分母为各日 l0 全部供体八行业 PM2.5 合计。"
               "源解析合计与总浓度不一致，待模型组确认。24 日已解析合计 48.3 μg/m³，同日 NAQPMS 预报 73.9 μg/m³，相差 25.5 μg/m³；25 日分别为 94.2、102.5 μg/m³，相差 8.3 μg/m³（差值按未修约原数计算）。浓度库仅有 22 日 20 时批次，源解析为 00 时批次，差额成因未明。"
               "26 日缺该起报源解析。本次缺清洁时段对比和轨迹，占比只作联动参考。")


def table(headers, rows):
    return gtable(headers, ["<tr>" + "".join(f"<td>{cell}</td>" for cell in row) + "</tr>" for row in rows])


def shares(field, keys):
    days = P4["days"]
    rows = []
    for name in keys:
        cells = [name]
        for d in days:
            source = d["source"]
            pct = source[field].get(name) if source else None
            cells.append(f"{pct:.2f} %" if pct is not None else "缺报")
        rows.append(cells)
    return table(["类别"] + [daylab(d["date"]) for d in days], rows)


def region_details():
    sections = []
    for day in P4["days"]:
        sections.append(f"<h4>{daylab(day['date'])}</h4>")
        if not day["source"]:
            sections.append("<p>该起报缺少本日源解析。</p>")
            continue
        shown, zero = [], []
        for name, pct in sorted(day["source"]["regions"].items(), key=lambda item: -item[1]):
            row = [name, day["region_group"][name], f"{pct:.2f} %"]
            (shown if pct else zero).append(row)
        headers = ["供体（按占比降序）", "分组", "当日已解析占比"]
        sections.append(table(headers, shown))
        if zero:
            sections.append(f"<details><summary>显示为 0.00 % 的供体（{len(zero)} 个）</summary>"
                            + table(headers, zero) + "</details>")
    return "".join(sections)


def donor_chart():
    days = P4["days"]
    names = sorted({name for day in days if day["source"] for name, pct in day["source"]["regions"].items() if pct})
    plot = charts.Plot(len(days), 100, left=75, right=30)
    body = [plot.grid([0, 25, 50, 75, 100]), charts.label(plot.left, 21, "占已解析合计（%）")]
    colors = ("#385e50", "#b36542", "#668197", "#987390", "#73854e", "#966d4d", "#647773",
              "#ae7775", "#776e95", "#9b894e", "#4b7e80", "#937b70", "#839773", "#8e6176",
              "#436785", "#b59278", "#5d6359", "#8e9378", "#a36654", "#7d8c99")
    for i, day in enumerate(days):
        body.append(charts.label(plot.x(i), plot.y(0)+23, daylab(day["date"]), "middle"))
        if not day["source"]:
            body += [charts.label(plot.x(i), plot.y(50), "缺报", "middle"), plot.hit(i, daylab(day["date"])+"　源解析缺报")]
            continue
        regions = day["source"]["regions"]
        base = 0
        tips = []
        for j, name in enumerate(names):
            pct = regions.get(name, 0)
            if not pct:
                continue
            body.append(plot.strip(i+.16, i+.84, colors[j % len(colors)], top=plot.y(base+pct), bottom=plot.y(base),
                                   attrs=f"class='s-{j}' stroke='#fbf9f1' stroke-width='.5'"))
            if pct >= 10:
                body.append(charts.label(plot.x(i), plot.y(base+pct/2)+4, f"{name} {pct:g} %", "middle",
                                         f"class='s-{j}' style='fill:white'"))
            tips.append(f"{name} {pct:g} %")
            base += pct
        body.append(plot.hit(i, daylab(day["date"]) + "　" + "，".join(tips)))
    key = "<div class='legend pr_key' role='group' aria-label='显示或隐藏供体'>" + "".join(
        f"<button type='button' class='lg' aria-pressed='true' data-s='s-{j}'>"
        f"<i style='background:{colors[j % len(colors)]}'></i>{name}</button>" for j, name in enumerate(names)) + "</div>"
    graphic = charts.chart("pr_p4_source", plot, "各供体逐日贡献占比", "".join(body),
                           mobile_axis="纵轴为当日已解析合计的占比（0 至 100 %），缺报留空。")
    day = next(d for d in days if d["source"])
    ranks = day["source"]["regions"]
    local, = (n for n, g in day["region_group"].items() if g == "本地")
    highest = max(ranks.values())
    top = "、".join(n for n in ranks if ranks[n] == highest)
    yes = ranks[local] == highest
    quiz = charts.quiz("pr_p4", f"{daylab(day['date'])} 在已解析的单个供体中，样板城市本地占比是否居首（含并列）？"
                       "按各供体占当日已解析合计的百分比比较。",
                       [(s, ok, "比较单个供体，省内其他或外省合计不可当作单个供体。") for s, ok in [("是", yes), ("否", not yes)]],
                       f"本地 {ranks[local]:.2f} %，最高为{top} {highest:.2f} %。")
    graphic = graphic.replace("<div class='cscroll'", key + "<div class='cscroll'", 1)
    data = [[name, *[f"{d['source']['regions'].get(name, 0):.2f} %" if d["source"] else "缺报" for d in days]]
            for name in names]
    return graphic + quiz + charts.pr_raw_table(["供体", *[daylab(d["date"]) for d in days]], data)


def figs(role=None):
    comp = P4["comparison"]
    hourly = comp["aqi_by_hour"]
    times = [t for t in sorted(hourly) if t.endswith(("00","12"))]
    rows = [[city, *[hourly[t][city] for t in times], comp["overlap"].get(city, comp["home_hours"])]
            for city in comp["first"]]
    city_names = list(comp["first"])
    full_table = table(["日期与小时", *city_names],
                       [[hourlab(t), *[values[city] for city in city_names]]
                        for t,values in sorted(hourly.items())])
    observation = fig("周边城市逐时实况对比", "区域污染是否同时出现", "实况复盘",
                      charts.pr_stripes("pr_p4_cities", sorted(hourly),
                                        {n: [hourly[t].get(n) for t in sorted(hourly)] for n in city_names},
                                        "多城市逐小时 AQI 国标色带", axis="每行一个城市，每格为一小时 AQI。")
                      + table(["城市", *[hourlab(t) for t in times], "与样板城市同时超过 100（小时）"],rows)
                      + "<details><summary>查看逐小时 AQI</summary>" + full_table + "</details>",
                      "2054 年 1 月 24–26 日逐小时 AQI；表中抽列每日 00、12 时，末列使用完整 72 小时。"
                      "24 日 00 时各市均已越线，无法从本窗口推算起涨先后。同期样板气象站有效非静风 69 小时，其中东北风 22 小时、出现最多；此表为事后核对。",sample=True)
    group_names = ["本地","省内其他","外省","其他及初始场"]
    figures = [fig("样板城市 PM2.5 来源构成", "本地、省内其他及省外贡献", "交付件",
                   shares("groups",group_names),PERIOD+SOURCE_NOTE,out=True,sample=True),
               fig("各供体地区贡献占比", "样板省各市及省外各省分列", "交付件",
                   donor_chart() + "<div class='pr_answer'>" + region_details() + "</div>",
                   PERIOD+"占比仅限已解析部分，已解析合计与总浓度未闭合，待模型组确认。"+"区域 R01、R02 未查到归属，按两个独立区域计入。"
                   "24、25 日 l1 的 R02 分别占 99.75%、98.69%，l0 中本地和周边贡献较多。暂用 l0 展示，层定义待模型组确认。",out=True,sample=True),
               fig("行业贡献占比", "对全部供体按行业汇总", "交付件",
                   shares("sectors",["民用","工业","交通","农业","电厂","其他","溶剂","植被"]),
                   PERIOD+"24、25 日均以民用占比最高。分母为当日已解析合计。",sample=True)]
    trajectory = fig("后向轨迹摘要（示意）","后向时刻、方位及距离","自用",b4_traj(),
                     "数据库中未找到本过程轨迹；表中方位与距离仅作格式示意，不用于本次传输判断。",demo=True)
    return ([observation] + figures if role == "city" else figures + [observation]) + [trajectory]
