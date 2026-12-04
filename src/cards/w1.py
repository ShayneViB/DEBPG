"""指令卡 W1：上周报得准不准？"""
import charts
from common import daylab, lv, fig, gtable, load, lvtd
from pipeline.sample_archive import MANUAL_TIMING

WEEKS = load("sample_w1.json")


def summary(week):
    counts = week["counts"]
    dates = [daylab(r["date"]) for r in week["days"]]
    worst = week["worst"]
    text = (f"{dates[0]} 至 {dates[-1]}，级别报对 {counts.get('正确', 0)} 天，"
            f"偏高 {counts.get('偏高', 0)} 天、偏低 {counts.get('偏低', 0)} 天。"
            f"首污在 {week['primary_n']} 个有效日中报对 {week['primary_correct']} 天。")
    if worst:
        text += (f"{daylab(worst['date'])} 范围偏差最大，预报 {worst['fc_lo']}–{worst['fc_hi']}，"
                 f"实况 {worst['obs_aqi']}，实况减最近边界为 {worst['range_error']:+g}。")
    return text


SUMMARIES = "".join("<p>" + summary(w) + "</p>" for w in WEEKS)


def sample_pack():
    keys = "date fc_level fc_lo fc_hi fc_primary obs_aqi obs_level obs_primary model_med".split()
    parts = ["<p>" + MANUAL_TIMING + "两周都取提前一天的人工预报，并匹配同次起报的模式。</p>"]
    for week in WEEKS:
        days = week["days"]
        lines = ["日期\t预报级别\t预报下限\t预报上限\t预报首污\t实况 AQI\t实况级别\t实况首污\t模式中位数"]
        for r in days:
            lines.append("\t".join(str(r[k]) if r[k] is not None else "—" for k in keys))
        parts.append(f"<details><summary>{days[0]['date']} 至 {days[-1]['date']}</summary><pre>"
                     + "\n".join(lines) + "</pre></details>")
    return "".join(parts)


CARD = dict(
    group="W",
    q="上周报得准不准？",
    status="初稿",
    levels=["city", "prov"],
    lead="每周会商的第一页：上周每天报的和实际出现的放在一起，逐日判对错、写原因，最后一句话总评。偏差最大的一天再往下深挖。",
    deliver="上周回顾表、一句总评；必要时附单日偏差复盘",
    data_use=["历史预报存档", "空气质量实况", "气象预报存档", "气象实况"],
    chart_use=["一周 AQI 与气象要素条带", "上周预报与实况对照表", "归因清单"],
    internal="页序依据：样板省监测站及 9 市周会商（2054-11-13）均以“上周回顾”开篇；样板城市监测站周会商第 3 页给出逐日判定和可能原因。要素产品清单同期气象预评估、后评估产品可作佐证。",
    says=["上周报得准不准？", "哪天报错了，为什么？", "这次过程怎么没报出来？"],
    wants=["一句话的结论：报对了几天，错在哪几天，是偏高还是偏低。", "错的那几天是什么原因，天气、排放、模式，还是人工订正。", "下次遇到同样情况怎么办。"],
    deliverables=[
        ("交付件一", "上周回顾表", "逐日列人工预报、实况、级别和范围偏差。"),
        ("交付件二", "一句总评", "交代级别正确、偏高、偏低天数和首污命中天数。"),
        ("需要时", "单日偏差复盘", "偏差最大或领导追问的那一天，按五类原因逐项排查。"),
    ],
    data=[
        ("历史预报存档", "上周每天发布的人工预报：级别、AQI 范围、首污", "回顾表的“预报”一行", True, "取决于系统是否存档"),
        ("同期空气质量实况", "逐日 AQI、级别、首污", "回顾表的“实况”一行", True, "基础版具备"),
        ("气象预报存档与气象实况", "风、湿度、降水、边界层", "判断偏差是不是天气报错了", False, "预报存档需加订"),
        ("排放和管控信息", "预警管控、秸秆焚烧、烟花爆竹等", "判断排放是否异常", False, "由使用单位提供"),
    ],
    pack=sample_pack(),
    rules=[
        ("先按级别判定", "实况级别落在预报级别内为“正确”，预报“良-轻”时实况是良或轻都算对；实况高于预报为“偏低”，低于预报为“偏高”。有 AQI 范围时，再看实况是否落在范围内。"),
        ("每一天都要有结论", "判定一栏不能空；“偏高”“偏低”的日子，“可能原因”一栏必须写，哪怕只写“待查”。"),
        ("一句总评的写法", "报对几天、错几天、偏向哪边、主要原因，四个要素一句说完。范围有偏差也要说，如“等级均正确，数值范围 3 天偏重”。"),
        ("首污单独统计", "优级无首污的日子不计。W1 做业务复盘，预报需包含全部实况首污。1 月 28 日实况为 PM10 和 PM2.5，提前一天只报了 PM2.5，周复盘记错；M2 按 549 号评估，任一重合即准，同一条预报记对。"),
        ("单日复盘按五类原因", "一、气象预报偏差；二、排放异常；三、区域传输；四、模式系统性偏差；五、人工订正偏差。证据不足就写“无法判断”。"),
        ("核对订正效果", "比较模式中位数、人工范围中值与实况的绝对误差。单日比较只能判断当天的订正是否增大偏差；认定模式系统性偏差需要连续多日的证据。"),
        ("不追究个人", "复盘的目的是改进方法，材料中不出现预报员姓名。"),
    ],
    mistakes=["只写“上周预报与实况基本一致”，不说哪天错、错在哪。", "只复盘报轻的，不复盘报重的。", "把所有偏差都归为“气象条件突变”。", "复盘写了很多，却没有一条可以执行的改进。"],
    prompt="""输入逐日的目标日、预报级别、预报 AQI 上下限、预报首污、实况 AQI、实况级别、实况首污、模式中位数，以及可选的气象预报与实况配对表。
1. 级别顺序为优、良、轻、中、重、严重。实况落在预报级别范围内记正确，实况更重记偏低，更轻记偏高。
2. 范围偏差用实况减最近预报边界，区间内记 0。模式偏差和人工中值偏差也统一用实况减相应预报值，正数表示预报偏低。缺边界只判级别。
3. 优级无首污不计。其余有效日按实况首污集合是否全部包含于预报集合判定，分母单列。
4. 有偏差时核对气象。风速预报高于实况至少 1 m/s，或湿度预报低于实况至少 10 个百分点，分别记风速报大或湿度报低。预报降水 ≥1 mm、实况为 0 记降水报空。仅在提供本地毫米差阈值时，实况比预报多且差值达到阈值才记降水清除好于预期。没有配对证据写待查。
5. 输出日期、人工预报、实况、级别判定、范围偏差、首污判定、可能原因；总评级别正确、偏高、偏低及首污命中天数。
6. 从有范围或级别偏差的日期中先按范围外距离、再按级别差距选最大者；缺范围时按级别差距，同值取最早日期。按气象预报偏差、排放异常、区域传输、模式系统性偏差、人工订正偏差列证据。比较模式中位数和人工中值对实况的绝对误差，仅说明当日订正的影响。资料不足写无法判断。
7. 写一条能执行的改进建议，单列需要人工复核的事项。""",
    expect="<span class='lab'>样板城市两周回顾</span>" + SUMMARIES + "<p>1 月 30 日级别正确，数值偏轻。气象原因待查。</p>",
    checks=[
        "回顾表的预报一栏是否就是当时对外发布的版本，而不是事后修改过的。",
        "“可能原因”是否有依据：对照上周的降水、风速实况，或会商记录。",
        "补充 AI 没有的信息：当天有无秸秆焚烧、烟花爆竹、管控措施变化。",
        "同类偏差近期是否反复出现。反复出现的转入卡 M3 做模式评估。",
        "改进建议是否具体到“什么条件下、调整什么、调多少”。",
    ],
    say_city=("<p>1 月 26 日到 2 月 1 日，我们提前一天的预报有 6 天报对了级别，1 天报重了。"
              "30 日虽然报到了轻度污染，但给出的 AQI 上限是 105，实况到了 142。"
              "当时模式中位数报到 155，比人工订正更接近实况。下次过程会商，要把下调上限的依据再过一遍。</p>"),
    say_prov=("<p>1 月 26 日到 2 月 1 日，样板城市提前一天报对了 6 天的级别。"
              "30 日模式已经提示污染较重，人工预报给出的上限比实况低了 37。"
              "建议样板城市在下次会商带上当天的订正记录，看看下调上限时考虑了哪些气象条件。</p>"),
    qa=[
        ("是模式不行还是人不行？", "用模式中位数和人工预报的对比回答，避免笼统归咎。", "单日复盘"),
        ("以后还会不会错？", "说明这类天气的不确定性，以及已经采取的改进措施。", "改进建议"),
        ("别的市报对了吗？", "有数据就对比；没有就如实说。", "各市准确率，见卡 M2"),
        ("报重了有什么问题？", "报重会造成不必要的管控，报轻会漏掉预警，两种都要复盘；宁防漏报，但不能一直偏重。", "回顾表"),
    ],
    skill_in="逐日目标日、预报级别、预报 AQI 上下限、预报首污、实况 AQI、实况级别、实况首污、模式中位数。气象对比表可另附日期、要素、预报值和实况值。",
    skill_out="上周回顾表（逐日判定与可能原因）；一句总评；偏差最大一天的五类原因归因清单；一条改进建议；需要人工复核的事项。",
)

def range_direction(error):
    return "范围命中" if error == 0 else "预报偏低" if error > 0 else "预报偏高"


def week_chart(week):
    days = week["days"]
    weather = week["weather"]
    fields = [(key, title, unit) for key, title, unit in (
        ("wind", "平均风速", "m/s"), ("rh", "平均湿度", "%"), ("rain", "累计降水", "mm"))
              if any(row[key] is not None for row in weather.values())]
    plot = charts.Plot(len(days), 1, height=140+34*len(fields), left=122, right=16, top=33, bottom=6)
    reveal = "class='reveal bias-row'"
    s = charts.label(plot.left-8, 55, "预报 AQI 范围", "end")
    s += charts.label(plot.left-8, 89, "实况 AQI", "end")
    s += charts.label(plot.left-8, 120, "范围偏差", "end", reveal)
    for j, (_, title, unit) in enumerate(fields):
        s += charts.label(plot.left-8, 152+34*j, f"{title}（{unit}）", "end")
    fixed_rows = s
    for i, d in enumerate(days):
        date = d["date"]
        s += charts.label(plot.x(i), 19, daylab(date), "middle")
        tip = [f"{daylab(date)}　预报 {d['fc_lo']}–{d['fc_hi']}，实况 {d['obs_aqi']}"]
        for a,b,key in ((i,i+.5,"fc_lo"), (i+.5,i+1,"fc_hi"), (i,i+1,"obs_aqi")):
            y = 67 if key == "obs_aqi" else 33
            grade = lv(d[key])
            s += plot.strip(a, b, grade[3], top=y, bottom=y+29)
            s += charts.label(plot.x((a+b-1)/2), y+20, d[key], "middle", f"style='fill:{grade[4]}'")
        error = d["range_error"]
        direction = range_direction(error)
        mark = f"↑ 偏高 {abs(error):g}" if error < 0 else f"↓ 偏低 {error:g}" if error > 0 else "命中"
        s += charts.label(plot.x(i), 120, mark, "middle", reveal)
        bias = f"{direction}（实况−最近边界 {error:+g}）" if error else "命中"
        after = "　" + bias
        for j, (key, title, unit) in enumerate(fields):
            v = weather[date][key]
            text = charts.number(v)
            y = 130+34*j
            high = max(r[key] for r in weather.values() if r[key] is not None)
            opacity = .06 + .26*v/high if high and v is not None else .06
            s += plot.strip(i, i+1, "var(--ink3)", top=y, bottom=y+30, attrs=f"opacity='{opacity:.2f}'")
            s += charts.label(plot.x(i), y+20, text, "middle")
            tip.append(f"{title} {text}" + (" " + unit if v is not None else ""))
        worst = week["worst"]
        if worst and date == worst["date"]:
            attrs = "class='reveal' data-focus='true' stroke='var(--ink)' stroke-width='2'"
            s += plot.strip(i, i+1, "none", top=30, bottom=126, attrs=attrs)
            after += "　范围偏差最大"
        s += plot.hit(i, "　".join(tip), after, top=24)
    return charts.chart("w1", plot, "一周预报、实况与气象对照", s, fixed_rows=fixed_rows, grade_legend=True, reveal_group="w1")


def bias_quiz(week):
    worst = week["worst"]
    day = daylab(worst["date"])
    error = worst["range_error"]
    direction = range_direction(error)
    other = next(d for d in week["days"] if d["date"] != worst["date"] and d["range_error"])
    correct = f"{day}，{direction}"
    choices = [f"{day}，{range_direction(-error)}", f"{daylab(other['date'])}，{range_direction(other['range_error'])}", correct]
    fact = f"{day} 实况 AQI {worst['obs_aqi']}，预报范围 {worst['fc_lo']}–{worst['fc_hi']}，实况减最近边界为 {error:+g}。"
    return charts.quiz("w1", "这一周哪天的 AQI 范围偏差绝对值最大？预报方向如何？",
                       [(t, t == correct, "按范围偏差绝对值比较各天，再判断预报方向。") for t in choices], fact)


def figs():
    figures = []
    for index, week in enumerate(WEEKS):
        days = week["days"]
        period = f"{days[0]['date'][:4]} 年 {daylab(days[0]['date'])} 至 {daylab(days[-1]['date'])}"
        content = week_chart(week) + (bias_quiz(week) if index == 0 else "")
        figures.append(fig("一周刷色条带　" + period, "逐日对照预报和实况", "周会商", content,
                           period + " 样板城市。预报格左右分别为下限、上限，按各自 AQI 刷色。"
                           "完成首周练习后，两周的范围偏差同时揭晓；箭头表示预报偏高或偏低。气象为站点实况，底色越深表示本行数值越大；"
                           "风速、湿度取日均，降水取日累计。小时记录不全的日值标为缺测。", sample=True))
        rows = []
        for d in days:
            hit = {True: "正确", False: "错误", None: "不计"}[d["primary_hit"]]
            deviation = f"{d['range_error']:+g}" if d["range_error"] else "命中"
            rows.append(f"<tr><td>{daylab(d['date'])}</td>" +
                        lvtd(f"{d['fc_level']}<small>{d['fc_lo']}–{d['fc_hi']}</small>", d["fc_level"]) +
                        lvtd(f"{d['obs_level']}<small>{d['obs_aqi']}</small>", d["obs_level"]) +
                        f"<td>{d['judgement']}</td><td>{deviation}</td>"
                        f"<td>{d['fc_primary']}</td><td>{d['obs_primary']}</td><td>{hit}</td>"
                        f"<td>{'、'.join(d['reasons']) or '—'}</td></tr>")
        figures.append(fig("逐日回顾　" + period, "提前一天人工预报", "周会商",
                           gtable(["目标日", "预报", "实况", "级别判定", "范围偏差（实况−最近预报边界）", "预报首污", "实况首污",
                                   "首污判定", "可能原因"], rows) + "<p>" + summary(week) + "</p>",
                           period + " 样板城市。范围偏差为实况减最近边界，负值表示预报偏高。", out=True, sample=True))
        worst = week["worst"]
        if not worst:
            continue
        diagnosis = []
        for reason, item in week["diagnosis"].items():
            evidence = item["evidence"]
            if isinstance(evidence, dict):
                evidence = (f"实况 {worst['obs_aqi']} 减模式中位数 {worst['model_med']:g} 为 {evidence['model_bias']:+g}，"
                            f"实况减人工范围中值为 {evidence['forecast_midpoint_bias']:+g}")
            elif isinstance(evidence, list):
                evidence = "、".join(evidence)
            diagnosis.append(f"<tr><td>{reason}</td><td>{item['judgement']}</td><td>{evidence}</td></tr>")
        figures.append(fig("偏差复盘　" + daylab(worst["date"]), "五类原因逐项核查", "复盘",
                           gtable(["原因类别", "判定", "证据（偏差＝实况−预报值）"], diagnosis),
                           f"{period} 范围偏差最大日。包中只有气象实况，缺少气象预报对照。"
                           + ("11 月 16 日对应 14 日晚起报，模式存档从 15 日晚开始。气象、排放及传输证据也不足，五项原因均待补证。" if worst["date"] == "2054-11-16" else ""),
                           sample=True))
    return figures
