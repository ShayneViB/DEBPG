"""指令卡 M2：我们的预报准确率怎么样？"""
from charts import Plot, STROKES, label, mo_chart, mo_select, quiz
from common import daylab, fig, gtable, load
from pipeline.compute import m2_row, rnd
from pipeline.sample_archive import MANUAL_TIMING

DATA = load("sample_m2.json")
GROUPS = DATA["groups"]


def pct(metric):
    return "—" if metric["pct"] is None else f"{rnd(metric['pct'], 1):g} %"


def sample_pack():
    keys = "issue_date target_date lead_h fc_lo fc_hi fc_level fc_primary obs_aqi obs_level obs_primary".split()
    lines = ["发布日期  目标日  时效（小时）  预报下限  预报上限  预报级别  预报首污  实况 AQI  实况级别  实况首污"]
    lines += ["  ".join(str(r[k]) for k in keys) for r in DATA["rows"]]
    return ("<p>" + MANUAL_TIMING + "按目标日归月。</p><details><summary>查看 1 月三个时效的配对数据</summary><pre>"
            + "\n".join(lines) + "</pre></details>")


DAY1 = GROUPS["24"]["all"]
MISSES = GROUPS["72"]["all"]["range_misses"]
OUTSIDE = sum(group["all"]["published_exceeds"] for group in GROUPS.values())
SUMMARY = (f"样板城市 2054 年 1 月，24、48、72 小时的级别准确率依次为 "
           + "、".join(pct(GROUPS[h]["all"]["level"]) for h in ("24", "48", "72"))
           + f"。24 小时 AQI 范围准确率 {pct(DAY1['aqi'])}，首污准确率 {pct(DAY1['primary'])}"
           + f"（{DAY1['primary']['n']} 个有效日）。72 小时范围准确率 {pct(GROUPS['72']['all']['aqi'])}，"
           + f"未命中的优良日有 {MISSES['优良日']['偏高']} 天预报偏高，污染日有 {MISSES['污染日']['偏低']} 天预报偏低。"
           + "重点复核污染加重、减轻的转折时间和幅度。")

CARD = dict(
    group="M",
    q="我们的预报准确率怎么样？",
    status="初稿",
    levels=["city", "prov"],
    lead="按统一口径算出一个阶段的预报准确率，报给领导或上级，并说明高在哪、低在哪。",
    deliver="阶段准确率统计",
    data_use=["历史预报存档", "空气质量实况"],
    chart_use=["三项准确率分组条形图", "范围未命中逐日条带", "准确率统计表"],
    internal="评估依据为总站预报字〔2020〕549 号附件 1 第五节（附件印刷第 2 页，PDF 第 4 页）。",
    says=["我们的预报准确率怎么样？", "这个月报得准不准？", "在全省排第几？"],
    wants=["三个数：级别、AQI 范围、首要污染物的准确率。", "和上个月、去年同期比是升是降。", "低的那一项低在哪里。"],
    deliverables=[
        ("交付件一", "准确率统计表", "24、48、72 小时三个时效，各三项指标。"),
        ("交付件二", "一段说明", "总体水平、同比环比、主要失分点。"),
        ("口径声明", "注明评估依据", "写明采用的技术规定和统计时段。"),
    ],
    data=[
        ("人工预报存档", "每天发布的未来 1 至 3 天预报：AQI 范围、级别、首污", "评估对象", True, "取决于系统是否存档"),
        ("同期实况", "逐日 AQI、级别、首污", "评估基准", True, "基础版具备"),
    ],
    pack=sample_pack(),
    rules=[
        ("AQI 评估范围", "由原报上下限的算术平均值求中值。中值 ≤50 时上下浮动 10，下限最低为 0；中值 >50 时上下浮动 20%。两个端点均向上取整。"),
        ("范围与级别", "实况 AQI 落入浮动闭区间即范围准确；实况级别落入该区间对应的级别范围即级别准确。"),
        ("首要污染物", "实况 AQI 大于 50 且有有效首污时，任一重合即准。1 月 28 日提前一天报 PM2.5，实况为 PM10 和 PM2.5，本卡记准。W1 周复盘需报全实况首污，同一条记错。"),
        ("逐时效报分母", "全月和污染日均分开统计三个时效；偏高率和偏低率按级别评估，另列原报跨级占比。"),
    ],
    mistakes=["遗漏 48 或 72 小时。", "把原报上下限直接用于范围命中判定。", "混用级别有效日数和首污有效日数。"],
    prompt="""按总站预报字〔2020〕549 号附件 1 第五节评估城市人工预报。输入发布日期、目标日、时效（小时）、原报 AQI 上下限、预报级别、预报首污、实况 AQI、实况级别、实况首污。
1. 按目标日选月份。发布后第 1、2、3 天对应 24、48、72 小时，分别统计。样板城市包中的存档时效编号依次为 2、3、4。
2. 取原报上下限算术平均值，不预先取整。中值 ≤50 时上下浮动 10，下限最低为 0；中值 >50 时两端分别取中值的 80%、120%。两个边界分别向上进位取整。
3. 实况 AQI 落在浮动后的闭区间为范围准确。AQI 以 50、100、150、200、300 为优、良、轻、中、重的含端点上界，超过 300 为严重。以两端 AQI 对应的级别为界，实况级别在其中为级别准确；实况高于级别上限为预报偏低，低于下限为预报偏高。
4. 实况 AQI >50 且有有效实况首污时，任一预报首污与任一实况首污相同即准确。优级日不计。多项按分隔符拆开。
5. 输出各时效样本数及级别、范围、首污准确率，列每项有效分母，同时报告级别偏高率、偏低率和原报级别范围跨级占比。另算三个时效合计的原报跨级占比。
6. 单列实况 AQI >100 的污染日，重复分时效统计；少于 5 个样本标“样本不足”。缺某日实况仍保留预报行，实况字段记缺测。级别、AQI 范围及首污准确率从各自有效分母排除该日，仅依赖原报的跨级统计仍可计入。
7. 对 72 小时范围未命中日分优良日和污染日统计。实况减最近浮动边界，正值表示预报偏低，负值表示偏高。按第六节（二）统计原报上下限超出浮动区间的记录，列为人工复核事项。
8. 写不超过 120 字的说明和管理含义。仅对有同口径资料的时段或城市作比较。""",
    expect=("<span class='lab'>样板城市样例的核对结果</span><p>" + SUMMARY + "</p><p>每个时效全月 31 天，"
            "污染日 17 天。三个时效原报跨级占比合计 " + pct(DATA["cross"]) +
            f"。三个时效共有 {OUTSIDE} 条原报范围超出浮动区间，须核对原始记录。例：1 月 5 日的 24 小时预报为 50–80，中值 65 对应 52–78。</p>"),
    checks=[
        "抽查一个跨月目标日的时效，以及一个中值靠近 50 的样本。",
        "核对首污统计的有效日数和并列首污的分隔方式。",
        "按附件 1 第六节（二）逐条复查原报上下限是否超出浮动区间，核对原始记录。",
        "核对实况版本。按文件第六节，沙尘等突发污染源影响暂不作特殊处理。",
        "同比、环比和各市比较是否采用同一口径。"
    ],
    say_prov=("<p>样板城市 1 月提前一天报对了 30 天的级别。提前三天看，AQI 范围有 16 天没报中。"
              "其中 9 个优良日报重了，7 个污染日报轻了。建议样板城市把这两组日期放在一起复盘，重点看污染何时转重、何时缓解，以及变化幅度。</p>"),
    say_city=("<p>1 月我们提前一天报对了 30 天的级别，提前三天判断污染强度还有差距。"
              "范围没报中的 16 天里，9 个优良日都报重了，7 个污染日都报轻了。"
              "下月会商要重点复核转折时间和幅度，把什么时候开始加重、什么时候能退下来讲清楚。</p>"),
    qa=[
        ("为什么比别的市低？", "核对统计时段、有效日数和污染日表现后再作比较。", "分母与污染日"),
        ("怎么提高？", "按时效定位失分项，再用 W1 核查偏差日的会商依据。", "卡 W1"),
        ("原报范围宽就更容易命中吗？", "给定中值时评估浮动区间固定；另列原报跨级占比，便于审查发布范围。", "评估中值"),
    ],
    skill_in="预报评估长表，每行含发布日期、目标日、时效（小时）、预报上下限、预报级别、预报首污、实况 AQI、实况级别及实况首污。",
    skill_out="分时效的 N、三项准确率、偏高率、偏低率；污染时段单列；跨级预报占比；一段说明；需要人工复核的事项。",
)

def accuracy_chart():
    measures = [("level", "级别"), ("aqi", "AQI 范围"), ("primary", "首污")]
    p = Plot(len(GROUPS) * len(measures), 100, bottom=56)
    body = p.grid(range(0, 101, 20)) + label(p.left, 20, "准确率（%）")
    i = 0
    for h, group in GROUPS.items():
        for key, name in measures:
            tip = [f"{h} 小时 · {name}准确率"]
            for j, (subset, title) in enumerate([("all", "全部样本"), ("polluted", "污染日")]):
                metric = group[subset][key]
                tip.append(f"{title} {pct(metric)}（有效 {metric['n']} 天）")
                if metric["pct"] is not None:
                    body += p.strip(i + .15 + j * .35, i + .45 + j * .35, STROKES[j],
                                    top=p.y(metric["pct"]), attrs=f"class='s-{j}'")
            body += label(p.x(i), p.y(0) + 20, name, "middle") + p.hit(i, "　".join(tip))
            i += 1
        body += label(p.x(i - 2), p.height - 10, f"{h} 小时", "middle")
    return mo_chart("mo_m2_accuracy", p, "三个时效的三项准确率", body, names=["全部样本", "污染日"],
                    model_keys=True, mobile_axis="纵轴为准确率（0–100 %），各指标按各自有效样本计。")


def miss_strip(h):
    rows = sorted((r for r in DATA["rows"] if r["lead_h"] == h), key=lambda r: r["target_date"])
    p = Plot(len(rows), 1, left=86)
    body = label(p.left, 22, f"{h} 小时 AQI 范围预报")
    tracks = [("偏高", 78), ("范围外", 145), ("偏低", 212)]
    fixed = ""
    for title, y in tracks:
        attrs = "class='mo_before'" if title == "范围外" else "class='reveal'"
        body += label(p.left - 8, y + 4, title, "end", attrs)
        fixed += label(p.left - 8, y + 4, title, "end", attrs)
        body += f"<line {attrs} x1='{p.left}' x2='{p.width - p.right}' y1='{y}' y2='{y}' stroke='var(--line2)'/>"
    for i, row in enumerate(rows):
        stamp, a = daylab(row["target_date"]), m2_row(row)
        error = a["range_error"]
        tip = f"{stamp}　实况 AQI {row['obs_aqi']}，评估范围 {a['assessment_lo']}–{a['assessment_hi']}"
        after = ""
        if error is None:
            tip += "，资料不全"
        elif error:
            direction, y = tracks[0] if error < 0 else tracks[-1]
            body += p.strip(i + .13, i + .87, STROKES[0], top=135, bottom=155, attrs="class='mo_before'")
            body += p.strip(i + .13, i + .87, STROKES[0 if error < 0 else 1],
                            top=y - 10, bottom=y + 10, attrs="class='reveal'")
            after = f"，预报{direction}"
        else:
            tip += "，命中"
        if i % 3 == 0:
            body += label(p.x(i), p.height - 18, stamp, "middle")
        body += p.hit(i, tip, after)
    return mo_chart(f"mo_m2_miss{h}", p, f"{h} 小时范围未命中日期", body, fixed_rows=fixed,
                    mobile_axis="答题前标出范围外日期，揭晓后上排为预报偏高、下排为预报偏低。")


def miss_exercise():
    counts = MISSES["优良日"]
    high, low = counts["偏高"], counts["偏低"]
    direction = "偏高" if high > low else "偏低" if low > high else "一样多"
    fact = f"优良日范围未命中共 {high + low} 天，其中预报偏高 {high} 天、偏低 {low} 天。"
    return quiz("mo_m2", "只看 72 小时预报、实况 AQI ≤ 100 且落在评估范围外的日期。实况低于下限算预报偏高，"
                "高于上限算预报偏低。哪种情况更多？",
                [(v, v == direction, "按实况与最近评估边界比较。") for v in ("偏低", "一样多", "偏高")], fact)


def figs():
    rows = []
    for subset, label in (("all", "全月"), ("polluted", "污染日")):
        for h, group in GROUPS.items():
            r = group[subset]
            cells = [label, h, str(r["N"])]
            for key in ("level", "aqi", "primary", "high", "low", "cross"):
                metric = r[key]
                cells.append(f"{pct(metric)}（{metric['n']}）")
            rows.append("<tr>" + "".join(f"<td>{v}</td>" for v in cells) + "</tr>")
    return [fig("准确率统计表", "三个时效及污染日表现", "交付件",
                accuracy_chart() + gtable(["目标日", "时效（小时）", "样本数", "级别准确率", "AQI 范围准确率",
                        "首污准确率", "级别偏高率", "级别偏低率", "原报跨级占比"], rows),
                "2054 年 1 月 1–31 日样板城市。括号内为该项有效分母。AQI 实况取城市日表，"
                "污染日为 AQI >100。按总站预报字〔2020〕549 号附件 1 第五节判定。", out=True, sample=True),
            fig("范围未命中的日期", "按评估范围核对偏差方向", "会商参考",
                f"<div data-mo-preview='1 月提前一天的级别准确率为 {pct(DAY1['level'])}，"
                f"AQI 范围准确率为 {pct(DAY1['aqi'])}。完成练习可查看未命中日的复盘结论。'></div>"
                + mo_select("预报时效", "lead", [(h, h + " 小时") for h in ("72", "48", "24")])
                + "".join(f"<div data-mo-lead='{h}'{' hidden' if h != 72 else ''}>{miss_strip(h)}</div>"
                          for h in (72, 48, 24)) + miss_exercise(),
                "2054 年 1/1–1/31，按目标日排列。点按日期查看实况及评估范围，空白日期结合读数核对。", sample=True)]
