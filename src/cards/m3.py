"""指令卡 M3：哪个模式更可信？"""
from html import escape
from math import ceil

from charts import Plot, label, mo_chart, mo_select, model_line, number, quiz
from common import daylab, fig, gtable, load
from pipeline.compute import rnd

DATA = load("sample_m3.json")
LABELS = {"AQI": "AQI", "PM25": "PM2.5 日均", "O3": "臭氧日最大 8 小时平均"}
REFERENCE = "，".join(label + " 选 " + "、".join(DATA["reference"][p]) for p, label in LABELS.items())
SUMMARY = (f"样板城市 1 月 17–31 日提前一天的预报，{REFERENCE}。"
           "MODELA 的 AQI 级别 15 天命中 12 天，命中率 80%。会商时按污染物分别选参考模式。")


def sample_pack():
    keys = ["model", "date", "pollutant", "fc", "obs"]
    lines = ["模式\t目标日\t指标\t预报值\t实况值"] + ["\t".join(str(r[k]) for k in keys) for r in DATA["rows"]]
    return ("<p>以制表符分列，O3 对应日最大 8 小时平均值。</p><details><summary>查看七个模式逐日预报与实况</summary><pre>"
            + "\n".join(lines) + "</pre></details>")

CARD = dict(
    group="M",
    q="哪个模式更可信？",
    status="初稿",
    levels=["city", "prov"],
    lead="用近两周的预报和实况给各模式打分，决定今天会商时主要参考谁。",
    deliver="主参考模式推荐",
    data_use=["多模式空气质量预报", "历史预报存档", "空气质量实况", "模式评估结果"],
    chart_use=["模式评估指标对比图", "逐日预报与实况双线图", "模式评估指标表"],
    internal="要素产品清单动态择优、集合预报产品即基于此类评估。",
    says=["哪个模式更可信？", "今天该信哪个？", "这个模式为什么老是偏高？"],
    wants=["一个明确的推荐，以及推荐的理由。", "每个模式的脾气：偏高还是偏低，偏多少。", "不同污染物是否要参考不同的模式。"],
    deliverables=[
        ("交付件一", "模式评估指标表", "每个模式和污染物一行，列偏差、误差、相关系数和有效日数。"),
        ("交付件二", "主参考模式", "分别推荐 AQI、PM2.5 和臭氧的参考模式。"),
        ("给 W4 用", "订正提示", "列出 PM2.5 偏向，结合每天的误差方向复核是否适合订正。"),
    ],
    data=[
        ("各模式近 7 至 15 天的预报", "提前 24 小时的逐日预报值", "评估对象", True, "取决于系统是否存档"),
        ("同期实况", "逐日 AQI 和六项浓度", "评估基准", True, "基础版具备"),
        ("系统自带的评估结果", "模式评估报表", "可直接使用，不必自己算", False, "需加订"),
    ],
    pack=sample_pack(),
    rules=[
        ("四个指标", "NMB 看偏向，RMSE 看误差大小，r 看趋势，AQI 同级命中率看级别判断。"),
        ("有效样本", "少于 7 个有效配对日不推荐；没有污染日时，污染时段表现未经检验。"),
        ("分污染物推荐", "PM2.5、臭氧各选 RMSE 最低者；AQI 在距最高命中率不足 5 个百分点的候选中按 RMSE 选择。"),
        ("订正依据", "检查逐日偏差的一致性，再决定是否订正。"),
    ],
    mistakes=[
        "只看相关系数。趋势对但整体偏高一倍的模式，相关系数照样很高。",
        "用清洁时段的表现去推断污染过程中的表现。",
        "把不同预报时效（24、48、72 小时）的结果混在一起评估。",
    ],
    prompt="""按模式、目标日、指标、预报值（fc）、实况值（obs）评估提前 24 小时的模式日预报。样板城市样例取目标日前一日 20 时起报的首个自然日，PM25 为 PM2.5 日均，O3 为臭氧日最大 8 小时平均值，AQI 与存档实况比较。由小时预报生成日值时，臭氧取当日 8 至 24 时（含次日 0 时），有效窗不足 14 个且最大值未超过 160 μg/m³ 则记缺测，不计入臭氧配对样本，也不参与 AQI 和首污。
1. 每个模式、每项污染物按有效配对日期计 N，忽略缺测。同一组同一日期不得重复。N <7 列指标并标“样本不足”，不参与推荐。
2. NMB = 100% × Σ(fc − obs) / Σobs；RMSE 为均方误差开方；r 为皮尔逊相关系数。实况和为零时 NMB 无定义，任一序列为常数时 r 无定义。
3. AQI 按 50、100、150、200、300 为各级上界，逐日判断预报与实况同级，命中率为同级天数 / N。列出实况 AQI >100 的天数。无污染日注明污染时段表现未经检验。
4. 输出全部模式各污染物的指标；PM2.5 与 O3 取 RMSE 最低者。AQI 先找最高命中率，将与最高值相差严格小于 5 个百分点的模式列为候选，正好相差 5 不入选，再选 RMSE 最低者。用未修约值比较，RMSE 完全相同列并列。
5. 对有效日数足够的 PM25 组，NMB >20% 为系统偏高，<−20% 为系统偏低，其余为无明显系统偏差。仅在逐日方向稳定且天气类型相近时考虑订正。
6. 给出分污染物的会商参考和需要人工复核的事项。""",
    expect="<span class='lab'>样板城市样例的核对结果</span><p>" + SUMMARY + "评估期有 12 个污染日。</p>",
    checks=[
        "抽查一个模式的 NMB，手算核对。",
        "评估期内是否包含与当前相似的天气类型。",
        "被推荐的模式今天是否正常出数，有无缺测。",
        "评估用的预报时效是否与今天要用的时效一致。",
    ],
    say_prov=("<p>从样板城市 1 月下半月这 15 天看，MODELA 有 12 天报对了次日空气质量级别，臭氧也以它的误差最小。"
              "建议样板城市会商时先看 MODELA 的整体判断，遇到细颗粒物过程，再重点对照神经网络 DNN 的浓度预报。其他城市用各自的实况检验后再选。</p>"),
    say_city=("<p>看 1 月 17 到 31 日，MODELA 报次日空气质量级别，15 天里有 12 天报对，臭氧也报得最接近实况。"
              "细颗粒物这一项，神经网络 DNN 的误差更小。我们做次日会商时，整体级别和臭氧先参考 MODELA，"
              "重点研判 PM2.5 时优先看 DNN。</p>"),
    qa=[
        ("为什么不直接用最好的那个？", "单个模式会有失手的时候，多模式对比能提示不确定性；评估期表现好不代表每次都好。", "指标表"),
        ("这个模式是不是不能用了？", "系统偏差稳定的模式订正后仍然有用；忽高忽低的才需要慎用。", "NMB 的稳定性"),
        ("多久评估一次？", "建议每周滚动一次，天气类型转换时加做一次。", "工作机制"),
    ],
    skill_in="评估数据长表，每行含模式名称、目标日、指标、预报值和实况值。",
    skill_out="各模式各污染物的 N、NMB、RMSE、r 及 AQI 级别命中率；分污染物的主参考模式；模式脾气描述；需要人工复核的事项。",
)

def format_value(value, digits):
    return "—" if value is None else f"{rnd(value, digits):.{digits}f}"


def metric_chart(pollutant):
    metrics = DATA["metrics"][pollutant]
    refs = DATA["reference"][pollutant]
    unit = "" if pollutant == "AQI" else " μg/m³"
    magnitude = max(abs(row["nmb"]) for row in metrics.values() if row["nmb"] is not None)
    limit = max(10, 10 * ceil(magnitude / 10))
    rmse_max = max(row["rmse"] for row in metrics.values() if row["rmse"] is not None)
    tracks = [("nmb", "NMB（%）", -limit, limit), ("rmse", f"RMSE{unit}", 0, max(10, 10 * ceil(rmse_max / 10))),
              ("r", "相关系数 r", -1, 1)]
    if pollutant == "AQI":
        tracks.append(("hit", "级别命中率（%）", 0, 100))
    p = Plot(len(tracks), 1, left=120, right=10)
    body, fixed = "", ""
    for j, (key, title, lo, hi) in enumerate(tracks):
        mid = p.x(j)
        span = p.step - 36
        left = mid - span / 2
        body += label(mid, 20, title, "middle")
        body += label(left, 43, lo, "middle") + label(left + span, 43, hi, "middle")
        if lo < 0:
            body += label(mid, 43, "0", "middle")
            body += f"<line x1='{mid}' x2='{mid}' y1='54' y2='262' stroke='var(--line2)'/>"
        for i, (name, row) in enumerate(metrics.items()):
            y = 68 + i * 32
            if not j:
                names = label(p.left - 8, y + 4, name, "end")
                if name in refs:
                    names += label(p.left - 8, y + 18, "主参考", "end", "class='reveal mo_ref'")
                body += names
                fixed += names
            body += f"<line x1='{left}' x2='{left+span}' y1='{y}' y2='{y}' stroke='var(--line2)'/>"
            value = row[key]
            if value is not None:
                x = left + span * (value - lo) / (hi - lo)
                body += f"<circle cx='{x:.1f}' cy='{y}' r='4' fill='var(--ink)'/>"
                if name in refs:
                    body += f"<circle class='reveal' cx='{x:.1f}' cy='{y}' r='8' fill='none' stroke='var(--accent)' stroke-width='2'/>"
            suffix = " %" if key in ("hit", "nmb") else unit if key == "rmse" else ""
            body += p.hit(j, f"{name}　{title}　{number(value, 2)}{suffix}，有效 {row['N']} 天",
                          "，主参考模式" if name in refs else "", top=y-14, bottom=y+14)
    return mo_chart(f"mo_m3_score_{pollutant}", p, LABELS[pollutant] + "模式指标", body, fixed_rows=fixed,
                    mobile_axis="每行一个模式，每列按各自刻度读点；级别命中率仅用于 AQI。")


def daily_chart(pollutant, name):
    rows = sorted((r for r in DATA["rows"] if r["pollutant"] == pollutant and r["model"] == name),
                  key=lambda r: r["date"])
    unit = "" if pollutant == "AQI" else " μg/m³"
    peak = max(r[key] for r in rows for key in ("fc", "obs") if r[key] is not None)
    step = max(10, ceil(peak / 50) * 10)
    p = Plot(len(rows), step * 5)
    body = p.grid(range(0, step * 5 + 1, step)) + label(p.left, 19, f"{name} · {LABELS[pollutant]}{unit}")
    for j, key in enumerate(("fc", "obs")):
        body += model_line(p, j, [r[key] for r in rows])
    dates, readings = [], []
    for i, r in enumerate(rows):
        stamp = daylab(r["date"])
        body += label(p.x(i), p.height - 15, stamp, "middle")
        dates.append(stamp)
        readings.append([number(r["fc"]), number(r["obs"])])
    body += p.strip(0, len(rows), "transparent", attrs=f"class='stripe-hit' data-row='0' data-count='{len(rows)}'")
    payload = dict(times=dates, formats=[f"{name} 预报 {{}}{unit}，实况 {{}}{unit}"],
                   details=[], rows=[["", readings, [0]*len(rows), []]])
    return mo_chart(f"mo_m3_daily_{pollutant}", p, name + "逐日预报与实况", body, readings=payload,
                    names=["预报", "实况"], model_keys=True, mobile_axis=f"纵轴为 {LABELS[pollutant]}{unit}。")


def reference_exercise():
    refs = DATA["reference"]["AQI"]
    answer = "、".join(refs)
    options = sorted([answer] + [name for name in DATA["metrics"]["AQI"] if name not in refs][:3])
    best = max(row["hit"] for row in DATA["metrics"]["AQI"].values() if not row["insufficient"])
    return quiz("mo_m3", "按 AQI 规则，先取有效日数至少 7 天、与最高级别命中率相差不足 5 个百分点的模式，"
                "再取其中 RMSE 最低者。主参考模式是哪一个？",
                [(v, v == answer, "先比较级别命中率，再比较候选模式的 RMSE。") for v in options],
                f"本期最高级别命中率为 {number(best)} %。候选中 {answer} 的 RMSE 最低，"
                f"为 {number(DATA['metrics']['AQI'][refs[0]]['rmse'], 2)}。")


def figs():
    panels = []
    for p, label in LABELS.items():
        headers = ["模式", "有效日数", "NMB（%）", "RMSE", "相关系数 r"]
        if p == "AQI":
            headers.extend(["级别命中率（%）", "实况污染日"])
        elif p == "PM25":
            headers.append("偏向")
        rows = []
        for name, r in DATA["metrics"][p].items():
            cells = [name, r["N"], format_value(r["nmb"], 1), format_value(r["rmse"], 2), format_value(r["r"], 2)]
            if p == "AQI":
                cells.extend([format_value(r["hit"], 1), r["polluted"]])
            elif p == "PM25":
                cells.append(r["bias"] or "—")
            reference = "主参考" if name in DATA["reference"][p] else "—"
            rows.append("<tr>" + "".join(f"<td>{v}</td>" for v in cells)
                        + f"<td class='mo_reference'>{reference}</td></tr>")
        models = list(DATA["metrics"][p])
        daily = mo_select("逐日对照模式", "model", [(name, name) for name in models])
        daily += "".join(f"<div data-mo-model='{escape(name)}'{' hidden' if i else ''}>{daily_chart(p, name)}</div>"
                         for i, name in enumerate(models))
        ref = "、".join(DATA["reference"][p])
        panels.append(f"<div data-mo-pollutant='{p}'{' hidden' if p != 'AQI' else ''}>"
                      + metric_chart(p) + f"<p class='reveal'>主参考模式为 {ref}。</p>"
                      + gtable(headers + ["<span class='mo_reference_title'>推荐结果</span>"], rows)
                      + f"<div class='mo_models'>{daily}</div></div>")
    return [fig("模式评估与逐日对照", "提前一天", "会商参考",
                "<div data-mo-preview='本期比较 1/17–1/31 提前一天的预报，按 AQI、PM2.5 和臭氧分别选取参考模式。完成练习可查看推荐结果。'></div>"
                + mo_select("评估指标", "pollutant", LABELS.items()) + "".join(panels) + reference_exercise(),
                "样板城市 2054 年 1/17–1/31，目标日前一日 20 时起报。每列由左向右数值增加，"
                "揭晓后带圈的点为主参考模式。AQI 实况沿用日表发布值，浓度及其 RMSE 单位为 μg/m³。",
                out=True, sample=True)]
