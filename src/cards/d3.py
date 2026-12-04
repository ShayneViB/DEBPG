"""指令卡 D3：预报怎么又变了？"""
from common import daylab, lv, lvtd, fig, gtable, load
from charts import Plot, chart, label, quiz, wk_button, wk_panel
from pipeline.sample_archive import MANUAL_TIMING

DATA = load("sample_d3.json")
FOCUS = DATA["targets"][DATA["target"]]
LATEST = FOCUS["issues"][-1]
RUN = DATA["model_runs"][-1]
SUMMARY = (f"样板城市 1 月 24 日的人工预报最近三次级别{FOCUS['stability']}，均为轻至中度污染。"
           f"最新范围 {LATEST['fc_lo']}–{LATEST['fc_hi']}，实况 AQI {FOCUS['obs_aqi']:g}，超过预报上限。"
           f"最新起报的模式中位数为 {RUN['median']:g}，最高 {RUN['upper']:g}，最重达到重度污染。")


def sample_pack():
    lines = ["起报日\t目标日\t预报下限\t预报上限\t预报级别"]
    for r in FOCUS["issues"]:
        lines.append(f"{r['issue']}\t{r['target']}\t{r['fc_lo']}\t{r['fc_hi']}\t{r['level']}")
    lines.extend(["", "目标日\t实况 AQI", f"{DATA['target']}\t{FOCUS['obs_aqi']:g}", "",
                  "模式起报日\t目标日\t模式\t预报 AQI"])
    for run in DATA["model_runs"]:
        for model, value in run["values"].items():
            lines.append(f"{run['issue']}\t{DATA['target']}\t{model}\t{value if value is not None else '—'}")
    return ("<p>" + MANUAL_TIMING + "下表列出对 1 月 24 日的历次预报，均按模式起报日对齐。</p>"
            "<p class='wk_before'>在滚动矩阵中先判断稳定性，揭晓后可查看含实况的完整数据包。</p>"
            "<details class='wk_solution'><summary>查看历次人工预报、实况与同期模式预报</summary><pre>" + "\n".join(lines) + "</pre></details>")


CARD = dict(
    group="D",
    q="预报怎么又变了？",
    status="初稿",
    levels=["city"],
    lead="每日简报的第 3 页：把同一天在最近几次起报里的预报排在一起，说清楚这次调高还是调低、为什么，以及这次的预报稳不稳。",
    deliver="滚动起报对比表与一句变化说明",
    data_use=["历史预报存档", "空气质量实况", "多模式空气质量预报"],
    chart_use=["起报日 × 目标日滚动对比表", "各次模式起报对照表"],
    internal="版式依据：协作省份庚空气质量形势预测分析第 3 页“协作省份庚预报效果回顾”；写法依据：样板城市空气质量预报会商第 19 页“今日模式一致性更好，对整体有所调高”。",
    says=["昨天说的和今天怎么不一样？", "预报怎么又变了？", "这次的预报稳不稳？"],
    wants=["变了多少，哪几天变了。", "为什么变：天气预报调整、模式变化，还是实况和预想的不一样。", "现在这个结论有多大把握，还会不会变。"],
    deliverables=[
        ("交付件一", "滚动起报对比表", "行是起报日（近 4 至 10 次），列是目标日，格内是 AQI 范围和级别；最后一行放实况。"),
        ("交付件二", "一句变化说明", "写明哪次起报调整了目标日的范围，以及变化了多少。"),
        ("交付件三", "稳定性判断", "连续几次起报一致的日子把握大；来回变的日子在结论里写明不确定。"),
    ],
    data=[
        ("人工预报存档", "近 4 至 10 次起报，每次未来 7 至 10 天的 AQI 范围和级别", "滚动对比表", True, "取决于系统是否存档"),
        ("同期实况", "已过日期的日均 AQI", "对比表的实况一行", True, "基础版具备"),
        ("各次起报的模式结果", "各模式的逐日 AQI", "判断变化是不是模式带来的", False, "取决于系统是否存档"),
    ],
    pack=sample_pack(),
    rules=[
        ("看同一列", "对比表要竖着看：同一个目标日，几次起报怎么变的。横着看是一次起报对未来几天的判断。"),
        ("什么算“变了”", "同一目标日相邻两次起报，级别范围任一端变化至少一级，或范围中值变化绝对值 ≥30，算明显变化；缺会商说明时将原因留待核实。"),
        ("原因三类", "一、气象预报调整（冷空气、降水的时间和强度变了）；二、模式结果变化（模式一致性、个别模式异常）；三、实况与预想不同（今天实况明显高于或低于起报）。"),
        ("稳定的才敢说死", "连续 3 次起报级别一致的日子，结论可以说得肯定；来回变的日子，结论写“不确定性较大”，并给出上限情景。"),
        ("以最新一次为准", "对外口径以最新一次起报为准，不要同时报两个版本。"),
    ],
    mistakes=["只说“模式变了”，不说怎么变、为什么信新的。", "每天小幅来回改，没有一次说清楚。", "改了预报却不向领导交代，领导从别处知道。"],
    prompt="""按模式起报日和目标日整理人工预报的 AQI 下限、上限和级别，附目标日实况及可选的各模式逐日 AQI 和会商记录。
1. 生成起报日 × 目标日矩阵，列末附实况。空格表示该批未覆盖目标日。
2. 对每列按时间比较相邻起报。范围中值变化的绝对值 ≥30，或级别范围任一端变化至少一级，均标为明显变化。中值变化用本次减上次，正数表示调高。上下端反向移动要写清区间变化。
3. 最近三次比较级别两端，均相同为稳定，变化一次为基本稳定，变化两次为不稳定。少于三次写样本不足。
4. 最新范围含两端，实况落入即命中。用最近两次中值距实况的绝对误差比较调整方向，缩小为正确、扩大为偏离、相等写误差未变。
5. 按起报列出同一目标日各模式 AQI。比较有效模式的中位数和最高值，写明最重可能达到的级别。AQI 以 50、100、150、200、300 为优、良、轻、中、重的含端点上界，超过 300 为严重。仅有模式结果时不推断人工订正原因。
6. 如有会商说明，区分气象预报调整、模式结果变化或实况与预想不同。缺少依据写“原因待预报员填写”。给出一句变化说明、对预警研判的影响及需要人工复核的事项。""",
    expect=("<span class='lab'>用样板城市存档复核</span><p>" + SUMMARY +
            "1 月 20 日起报将上端由轻度调为中度，中值调高 10，属于明显变化。末两次中值相同，误差未变。原因待预报员填写。</p>"),
    checks=[
        "变化原因是否与当天的会商记录一致。",
        "调高或调低之后，P2 预警研判是否需要同步更新。",
        "对外是否只报了最新一次起报的口径。",
    ],
    say_city=("<p>对 1 月 24 日，20 日晚那批预报把上限从轻度调到了中度，之后两次都维持这个判断。"
              "最后报 125–155，当天实况到了 188，级别估到了，污染强度还是估轻了。</p>"
              "<p>当时模式分歧很大，中间水平在 122，最重的报到了 212。遇到这种分歧，会商时要把可能达到重度的情形单独提出来。</p>"),
    qa=[
        ("到底以哪次为准？", "以最新一次起报为准，并说明比上次调高还是调低。", "滚动对比表"),
        ("为什么老是变？", "说明变化集中在哪几天、是天气预报调整还是模式变化；弱冷空气主导的过程本来就不稳定。", "变化原因"),
        ("这次还会变吗？", "按稳定性回答：连续一致的日子把握大，来回变的日子给出上限情景。", "稳定性判断"),
    ],
    skill_in="人工滚动起报表、逐日实况；可选同批模式日 AQI 和会商说明。",
    skill_out="起报日 × 目标日对比表；明显变化的目标日与调整方向；各目标日稳定性；已有实况的命中情况；一句变化说明；需要人工复核的事项。",
)

def range_plot(target, data, issues, ymax):
    p = Plot(len(issues), ymax)
    body = [p.grid(range(0, ymax+1, 50)), label(p.left,22,daylab(target)+" 的预报 AQI 范围")]
    obs = data.get("obs_aqi")
    if obs is not None:
        body.append(f"<g class='reveal'><line x1='{p.left}' x2='{p.width-p.right}' y1='{p.y(obs):.1f}' "
                    f"y2='{p.y(obs):.1f}' stroke='var(--ink)' stroke-dasharray='6 4' stroke-width='2'/>"
                    + label(p.width-p.right,p.y(obs)-6,f"实况 AQI {obs:g}","end") + "</g>")
    by_issue = {r["issue"]:r for r in data["issues"]}
    for i, issue in enumerate(issues):
        stamp = daylab(issue)
        body.append(label(p.x(i),p.y(0)+22,stamp,"middle"))
        r = by_issue.get(issue)
        if r:
            lo, hi = r["fc_lo"], r["fc_hi"]
            body.append(p.strip(i+.32,i+.68,lv(hi)[3],top=p.y(hi),bottom=p.y(lo),
                                attrs="stroke='var(--ink)' stroke-width='1'"))
            body.append(label(p.x(i),p.y(hi)-5,hi,"middle"))
            body.append(label(p.x(i),p.y(lo)+16,lo,"middle"))
            value = f"AQI {lo}–{hi} · {r['level']}"
        else:
            body.append(label(p.x(i),p.y(0)-10,"—","middle"))
            value = "未覆盖目标日"
        body.append(p.hit(i,f"{stamp} 起报 → {daylab(target)} · {value}",
                          f" · 实况 AQI {obs:g}" if obs is not None else " · 实况缺测"))
    return chart("wk_d3", p, daylab(target)+" 历次起报的 AQI 范围", "".join(body),grade_legend=True,
                 mobile_axis=f"纵轴 AQI 0–{ymax}；竖条两端为下限、上限，揭晓后虚线为实况。")


def stability_quiz(target, data):
    recent = data["issues"][-3:]
    labels = "、".join(daylab(r["issue"])+" 起报 "+r["level"] for r in recent)
    answer = data["stability"]
    return quiz("wk_d3", f"{daylab(target)} 最近三次有效起报是否稳定？比较相邻起报的级别两端，"
                "均未变为稳定，变一次为基本稳定，变两次为不稳定。少于三次为样本不足。",
                [(s,s==answer,"按相邻起报的级别变化次数判断。") for s in ("基本稳定","稳定","不稳定","样本不足")],
                f"{labels}。按规则判为{answer}。")


def figs():
    targets = sorted(DATA["targets"])
    rows = []
    for issue, forecasts in DATA["matrix"].items():
        cells = []
        for target in targets:
            r = forecasts.get(target)
            cell = lvtd(f"{r['level']}<small>{r['lo']}–{r['hi']}</small>", r["level"],
                        "wk_active" if target == DATA["target"] else "lv") if r else "<td>—</td>"
            cells.append(cell.replace("<td",f"<td data-wk-pick='{target}'",1))
        rows.append("<tr><td>" + daylab(issue) + "</td>" + "".join(cells) + "</tr>")
    rows.append("<tr class='wk_solution'><td>实况</td>" + "".join(
        lvtd(f"{v:g} · {lv(v)[1]}", lv(v)[2]) if v is not None else "<td>缺测</td>"
        for v in (DATA["observations"].get(t) for t in targets)) + "</tr>")
    values = [r["fc_hi"] for d in DATA["targets"].values() for r in d["issues"]]
    values += [v for v in DATA["observations"].values() if v is not None]
    ymax = max(50, int((max(values)+49)//50)*50)
    choices = [wk_button(t,daylab(t),t == DATA["target"]) for t in targets]
    plots = "".join(wk_panel(t,range_plot(t,DATA["targets"][t],list(DATA["matrix"]),ymax),
                             t == DATA["target"]) for t in targets)
    picker = ("<div class='wk_picker'>" + gtable(["起报日 / 目标日"]+choices,rows) + plots + "</div>")
    runs = DATA["model_runs"]
    names = list(dict.fromkeys(n for run in runs for n in run["values"]))
    model_rows = []
    for run in runs:
        cells = [daylab(run["issue"])] + [run["values"].get(n) for n in names] + [run["median"], run["upper"]]
        model_rows.append("<tr>" + "".join(f"<td>{v if v is not None else '—'}</td>" for v in cells) + "</tr>")
    return [
        fig("图表一　人工滚动起报与实况", "沿同一列看调整", "每日简报",
            picker + stability_quiz(DATA["target"], FOCUS),
            "2054 年 1 月 23–25 日样板城市。1 月 24 日 18 时启动橙色预警响应。" + MANUAL_TIMING +
            "点选列标题或格子，查看该目标日的历次预报。竖条表示范围，颜色取上限对应的级别。答题后虚线标出实况。"
            "1 月 23 日晚起报、24 日上午发布的这批人工预报，首个目标日是 25 日。该行 23、24 日均在预报期外，以“—”表示。", out=True, sample=True),
        fig("图表二　各次模式起报对 1 月 24 日的判断", "逐日 AQI", "会商参考",
            gtable(["起报日"] + names + ["中位数", "最高值"], model_rows),
            "2054 年 1 月 16–22 日 20 时起报。统计同一目标日的有效模式。", sample=True),
    ]
