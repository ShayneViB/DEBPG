# -*- coding: utf-8 -*-
"""指令卡 W3：未来十天天气帮不帮忙？冷空气、降水哪天到？（每周会商第 3 页）"""
from common import daylab, fig, gtable, load
from math import ceil
from charts import Plot, STROKES, chart, label, number, quiz, wk_picker
from pipeline.compute import rnd

WX = load("sample_w3.json")
PERIOD = "2054 年 1 月橙色预警过程，样板气象站，EC 1 月 22 日 08 时起报，目标日 1 月 23 日至 2 月 1 日。"
WX_PACK = ("<p>取会商前同一起报的样板气象站逐日要素。变温为相邻自然日日均温之差。缺报留空；主导系统由预报员读图后填写。</p>"
           "<pre>date        wind_ms  wind_dir(°)  rh_pct  pblh_m  precip_mm  dt24_c  system\n"
           "2054-01-24  3.27     51           56.31   —       0.00       +0.48   —\n"
           "2054-01-25  1.38     11           76.78   —       0.20       -0.02   —</pre>")


CARD = dict(
    group="W",
    q="未来十天天气帮不帮忙？冷空气、降水哪天到？",
    status="初稿",
    levels=["city", "prov"],
    lead="每周会商的气象部分：按固定的 6 类要素出图，每页一句结论；再找出未来十天的关键节点（冷空气、降水、过程结束），判断能不能把污染清除掉，并结合本地地形说清楚。",
    deliver="6 类要素形势页（每页一句结论）、关键节点表、扩散条件逐日判定表",
    data_use=["气象形势预报", "污染气象诊断指数", "气象实况"],
    chart_use=["气象要素页清单", "关键节点表", "扩散条件逐日判定表", "预报与实况对照", "本地气象特征表"],
    internal="要素产品清单第 7 至 10 项（气象形势专题图）及气象条件诊断指数。依据之一：中国环境监测总站《污染形势回顾交流》（区域业务交流材料）。",
    says=["下周天气帮不帮忙？", "这几天扩散条件好不好？", "冷空气什么时候到？能不能吹干净？", "这场雨能不能把污染压下去？"],
    wants=["关键节点的日期：什么时候转差、什么时候转好。", "节点的强度够不够，清除效果是全面还是局部。", "结合本地地形的解释，不要泛泛地讲天气形势。"],
    deliverables=[
        ("交付件一", "6 类要素形势页", "500hPa+850hPa 风场、海平面气压、24 小时变温、2 米湿度+风场、24 小时降水、云量，每页十天一排，下面一句结论。"),
        ("交付件二", "关键节点表", "每个节点一行：类型、时间、强度、预计清除效果、近几次起报是否一致。"),
        ("交付件三", "扩散条件逐日判定表", "每天一行：主导系统、地面风、湿度、边界层、降水、判定。结论给 W4 用。"),
    ],
    data=[
        (
            "气象形势预报专题图",
            "必出：500hPa 高度场 + 850hPa 风场、海平面气压场、24 小时变温、2 米相对湿度 + 风场、24 小时降水、云量；可选：单站要素与垂直剖面、能见度与边界层、多模式气象对比",
            "判断主导天气系统和转折时间",
            True,
            "需加订；基础版可用公开天气图代替，时效较短",
        ),
        ("污染气象诊断指数", "边界层高度、通风、静稳、污染气象条件指数等", "把“扩散条件”量化成逐日数值", False, "需加订"),
        ("气象实况", "自动气象站日均：风、温、湿、降水", "核对起报当天预报是否靠谱", False, "基础版具备"),
    ],
    pack=WX_PACK,
    rules=[
        ("逐日判三档，另标趋势", "逐日判较好、一般或较差。相邻日转差、持续转差或转折另列标注。"),
        ("不利信号", "地面风速小于 2 m/s；相对湿度高于 70% 且降水小于 1 mm；边界层高度低于 500 m。高压后部、均压场和逆温另作形势复核。"),
        ("有利信号", "冷空气过境、24 小时负变温明显；地面风速大于 3 m/s；有明显降水；高空槽过境后转西北气流。"),
        ("阈值是经验值", "以上数值是常用的经验参考，各地应按本地历史统计调整，并在卡片上写明本地采用的数值。"),
        ("6 类要素必出", "500hPa 高度场 + 850hPa 风场、海平面气压场、24 小时变温、2 米相对湿度 + 风场、24 小时降水、云量（总云量或低云量）。样板省各市周会商都有这 6 类，顺序也按这个排。"),
        ("有条件时再加", "单站要素与垂直剖面、能见度与边界层高度、EC 与 GFS 等多模式的气象对比、中央气象台降水预报。只加对结论有帮助的页。"),
        ("一图一结论", "每页形势图下写一到三句结论，按时段写：哪天、什么系统、对扩散意味着什么。样板省多数城市只贴图不写结论，这是最常见的问题。"),
        ("降水要分强弱", "弱降水可能增湿、加重颗粒物；明显降水才有清除作用。只写“有降水”不够。"),
        ("关键节点三类", "弱冷空气（能否清除、清除到哪里）、弱降水（增湿还是清除）、结束节点（强冷空气或明显降水）。一次过程至少标出起始和结束两个节点。"),
        ("节点要看稳定性", "比较近 3 次起报对同一节点的时间和强度。前后变化超过半天，或强度时强时弱，在结论里写明“不确定性较大”。弱冷空气主导的过程，预报稳定性通常较差。"),
        ("讲本地特点，少讲泛泛形势", "形势图只讲与本地有关的部分：本地地形下哪种风向有利、多大风速才能起作用、早晚湿度和雾、山谷风、沙尘。见下方本地气象特征表。"),
    ],
    mistakes=[
        "只贴图不写结论，领导看不懂等高线。",
        "十天的图只看前三天，后面的冷空气和降水没交代。",
        "把一个城市的判断套到全省。区域一、区域二、区域三的天气系统经常不同步。",
        "只看地面不看高空，漏掉转折。",
        "只说“冷空气将影响我省”，不说清除到哪里、清除得干不干净。",
        "节点日期一天一变，却没有向领导交代预报本身不稳定。",
    ],
    prompt="你是一名环境空气质量预报员的助手。我会给你一个城市未来 10 天的逐日气象要素表，列为：date、wind_ms（地面日均风速）、wind_dir、rh_pct（日均相对湿度）、pblh_m（日均边界层高度）、precip_mm（日降水量）、dt24_c（24 小时变温）、system（预报员填写的主导天气系统）。\n\n请按以下步骤处理：\n1. 逐日统计不利信号的个数：风速小于 2 m/s；相对湿度高于 70% 且降水小于 1 mm；边界层高度低于 500 m。\n2. 逐日统计有利信号的个数：风速大于 3 m/s；降水不小于 5 mm；24 小时变温不高于 -3℃。\n3. 逐日给出判定：有利信号不少于 1 个且不利信号为 0，判“较好”；不利信号 2 个及以上，判“较差”；其余判“一般”。\n4. 相邻两天由“较好”或“一般”变为“较差”，在后一天标注“转差”；连续 2 天以上“较差”，标注“持续转差”；由“较差”变为“较好”，标注“转折”。\n5. 把判定相同的相邻日期合并成时段，每个时段写一句话：“×日至×日，（system 列的内容）主导，扩散条件（判定）。”\n\n要求：缺要素时只数可用信号，判定为暂判；全天无可用要素写“缺报”，隔日不连判。负降水视为缺测。只依据表中数据；system 列为空时写“主导系统待预报员填写”，不要自行推断天气系统；阈值是经验值，最后提醒使用者核对本地阈值；单列“需要人工复核的事项”。",
    expect="<p>按可用要素，1 月 24、29 日较好；25 日有小风、高湿少雨两项不利信号，由较好转为较差。23、26–27、30–31 日一般。28 日和 2 月 1 日缺报，不能合并进相邻时段。主导系统待预报员填写。</p>",
    checks=[
        "对照形势图，核对 AI 的转折日期是否与高空槽、冷空气的到达时间一致。",
        "AI 只会数信号，不懂天气系统。主导系统一列必须由人读图后填写。",
        "扩散阈值为经验值，待本地统计核实。核对缺测要素是否可能改变判档。",
        "弱降水日是否被误判为有利。",
        "关键节点的日期在近 3 次起报中是否稳定。",
        "本地气象特征表中标“待本地统计”的项目是否已经用本地历史资料补齐。",
    ],
    say_prov="<p>在区域一，样板气象站预报提示样板城市 25 日小风、高湿，污染容易累积，29 日风速增大。1 月 28 日和 2 月 1 日缺报。区域清除范围还要结合其他站点和高空形势复核。</p>",
    say_city="<p>预计样板城市 1 月 25 日小风、高湿，仅有弱降水，需关注颗粒物累积。29 日预计风速超过 3 m/s，扩散有望改善。1 月 28 日和 2 月 1 日缺报。请结合最新起报和形势图确认改善时间，再研判应对措施。</p>",
    qa=[
        ("冷空气能不能吹干净？", "说清楚强度和影响范围：例如“能清除区域一西部，邻市乙东部可能残留半天”。", "关键节点表"),
        ("冷空气到底哪天到？", "给日期和大致时段，并说明把握：三天内较准，三天以上可能前后差一天。", "500hPa 高度场、24 小时变温"),
        ("为什么有雨还污染？", "弱降水增湿，颗粒物吸湿增长，反而可能加重；明显降水才有清除作用。", "降水量、相对湿度"),
        ("和气象台说的不一样？", "说明我们关注的是扩散条件，侧重风、湿度和边界层，与公众天气预报的侧重不同；有分歧时以联合会商结论为准。", "会商记录"),
    ],
    skill_in="一个城市未来 10 天的逐日气象要素表（date wind_ms wind_dir rh_pct pblh_m precip_mm dt24_c system）。",
    skill_out="逐日不利与有利信号计数、判定、转折标注；分时段一句话结论；需要人工复核的事项。",
)

# ---------- 第 3 步：标准图表 ----------
ELEMENTS = [  # (要素, 必出或可选, 看什么, 不利信号, 有利信号, 一句结论原文, 出处)
    ("500hPa 高度场 + 850hPa 风场", "必出", "槽脊位置和移动；850hPa 风向", "脊前或平直西风、850hPa 偏南风", "高空槽过境、槽后西北气流",
     "14日，弱脊控制，850hPa偏南风主导，利于增湿，扩散条件较差。", "省站"),
    ("海平面气压场", "必出", "高低压位置、等压线疏密", "高压后部、均压场，等压线稀疏", "冷高压南下，等压线密集",
     "14-15日和23日，气压场较弱，扩散条件较差。其余时段多冷空气活动，扩散条件较好。", "省站"),
    ("24 小时变温", "必出", "冷暖平流、冷空气到达时间", "持续正变温", "明显负变温", "未来十天，16日，18日有明显降温过程，22日有弱降温过程。", "样板城市"),
    ("2 米相对湿度 + 风场", "必出", "高湿区范围、辐合线、地面风向", "本地湿度高于 70 % 且降水小于 1 mm；另看风场辐合", "湿度下降，风向一致且风速大",
     "湿度较大的时段为：13-17日凌晨，湿度较小时段，18-22日。", "样板城市"),
    ("24 小时降水", "必出", "降水时段和量级", "弱降水（增湿）", "明显降水（湿清除）", "15-17日，全省大部地区出现降水过程，其中16日湿清除条件较好。", "省站"),
    ("云量（总云量或低云量）", "必出", "云系与降水、辐射降温", "晴空少云、夜间辐射降温形成逆温", "云系过境、冷空气后云量减少",
     "15-16日，受降水云系影响，低云量增多；17日，冷空气影响，低云整体减少。", "省站"),
    ("单站要素与垂直剖面", "可选", "逆温层、边界层、风的垂直结构", "近地层逆温、低层静风", "低层风速增大、逆温破坏",
     "PM2.5 的污染风险在 14--15 日有所升高；边界层高度在 18 日较高。", "邻市甲"),
    ("多模式气象对比", "可选", "EC、GFS 等对关键过程是否一致", "模式分歧大", "模式一致", "EC和GFS模式预报结果基本一致。GFS对15-16日降水过程预报更早，降水强度稍大。", "省站"),
]
def a2_maps():
    return gtable(["要素页", "", "看什么", "不利信号", "有利信号", "一句结论（原文）"], [
        "<tr><td class='l' style='white-space:normal'>%s</td><td class='l'><span class='%s'>%s</span></td>%s<td class='l' style='white-space:normal'>%s<br><span class='note'>%s</span></td></tr>" % (
            r[0], "" if r[1] == "必出" else "note", r[1], "".join("<td class='l' style='white-space:normal'>%s</td>" % c for c in r[2:5]), r[5], r[6]) for r in ELEMENTS])
def a2_local():
    d = [("地形", "区域一位于河谷，风向与谷地方向共同影响扩散", "通用地理特征"),
         ("偏东风", "区域四的污染向区域一汇聚", "总站交流材料"),
         ("偏西风", "区域一污染向协作省份甲东部、协作省份乙南部输送", "总站交流材料"),
         ("边界层", "秋冬季典型污染过程边界层高度一般在 800 至 900 米以下", "总站交流材料"),
         ("多大风速起作用", "待本地统计：过程结束时的地面风速和风向", "待补"),
         ("早晚湿度与雾", "待本地统计：秋冬季夜间相对湿度、雾日频率", "待补"),
         ("山谷风", "待本地统计：山麓地带山谷风的日变化", "待补"),
         ("沙尘", "待本地统计：春季沙尘路径与频次", "待补")]
    return gtable(["要素", "本地特点", "来源"], ["<tr><td class='l'>%s</td><td class='l' style='white-space:normal'>%s</td><td class='l'>%s</td></tr>" % (a, b if c != "待补" else "<span class='note'>%s</span>" % b, c) for a, b, c in d])


def table(headers, rows):
    return gtable(headers, ["<tr>" + "".join(f"<td>{cell}</td>" for cell in row) + "</tr>" for row in rows])


def fmt(r, field):
    v = r.get(field)
    if v is None:
        return "—"
    if field == "wind_dir":
        return f"{rnd(v):.0f}"
    return f"{rnd(v, 2):.2f}"


METRICS = (("wind_ms", "风速", "m/s", 1), ("rh_pct", "湿度", "%", 20),
           ("precip_mm", "降水", "mm", 1), ("pblh_m", "边界层高度", "m", 200))
GRADE_COLORS = {"较好": "#b8d4c3", "一般": "#e6dfc6", "较差": "#d6aa91", "缺报": "#deddd7"}


def weather_chart(forecast, observed=None):
    compare = observed is not None
    actual = {r["date"]: r for r in observed or []}
    choices = []
    for field, name, unit, step in METRICS:
        fc = [r.get(field) for r in forecast]
        obs = [actual.get(r["date"], {}).get(field) for r in forecast]
        valid = [v for v in fc+obs if v is not None]
        if not valid:
            continue
        stride = max(1, ceil(max(valid)/(4*step))) * step
        ymax = 100 if field == "rh_pct" else 4*stride
        if field == "rh_pct":
            stride = 25
        p = Plot(len(fc), ymax, bottom=44 if compare else 72)
        title = name + ("预报与实况" if compare else "逐日预报")
        names = ["EC 预报", "站点实况"] if compare else ["EC 预报"]
        body = [label(p.left, 22, f"{title}（{unit}）"), p.grid(range(0, 4*stride+1, stride))]
        if field == "precip_mm" and not compare:
            for i, v in enumerate(fc):
                if v is not None:
                    body.append(p.strip(i+.25, i+.75, STROKES[0], top=p.y(v), bottom=p.y(0),
                                        attrs="class='s-0'"))
                    if v == 0:
                        body.append(label(p.x(i),p.y(0)-4,"0","middle","class='s-0'"))
        else:
            body.append(p.line(fc, "s-0", stroke=STROKES[0], width=2.4))
        if compare:
            body.append(p.line(obs, "s-1", stroke=STROKES[1], width=2.4, dash="6 3"))
        for i, r in enumerate(forecast):
            stamp = daylab(r["date"])
            body.append(label(p.x(i), p.y(0)+22, stamp, "middle"))
            tip = f"{stamp} · {name} · EC 预报 " + (f"{number(fc[i],2)} {unit}" if fc[i] is not None else "缺报")
            if compare:
                tip += " · 站点实况 " + (f"{number(obs[i],2)} {unit}" if obs[i] is not None else "缺测")
            else:
                grade = r["grade"]
                body.append("<g class='reveal'>" + p.strip(i,i+1,GRADE_COLORS[grade],top=264,bottom=290,
                            attrs="stroke='var(--surface)'") + label(p.x(i),282,grade,"middle") + "</g>")
            body.append(p.hit(i,tip, "" if compare else " · 扩散暂判 " + r["grade"], bottom=p.y(0) if compare else 290))
        axis = f"纵轴为{name}（{unit}），范围 0–{p.ymax}。缺测处留空。"
        key = ("wk_w3_pair_" if compare else "wk_w3_fc_") + field
        choices.append((field, name, chart(key,p,title,"".join(body),names,
                                           mobile_axis=axis, model_keys=True, dashes=["","6 3"])))
    return wk_picker("选择气象要素", choices)


def weather_quiz(days):
    def dates(rows):
        return "、".join(daylab(r["date"]) for r in rows) or "无"

    bad = [r for r in days if r["grade"] == "较差"]
    answer = dates(bad)
    alternatives = dict.fromkeys([dates(r for r in days if r["bad"] == 1), answer,
                                      dates(r for r in days if r["grade"] == "缺报")])
    return quiz("wk_w3", "预报期内，哪几天扩散条件不利（暂判较差）？以下信号至少满足两项："
                "风速 < 2 m/s、湿度 > 70 % 且降水 < 1 mm、边界层高度 < 500 m。缺测项不计。",
                [(choice, choice == answer, "按同一天的有效预报要素数信号。") for choice in alternatives],
                "扩散较差的日期为" + answer + "。" + " ".join(
                    f"{daylab(r['date'])} 有 {r['bad']} 项不利信号。" for r in bad))


def figs():
    fc, obs = WX["forecast"]["days"], WX["observed"]["days"]
    by_date = {r["date"]:r for r in fc}
    keys = ("temp_c", "wind_dir", "wind_ms", "rh_pct", "pblh_m", "precip_mm", "dt24_c", "cloud_pct")
    daily = [[daylab(r["date"]), *(fmt(r,k) for k in keys), r["system"] if r["grade"] != "缺报" else "—",
              f'{r["bad"]} / {r["good"]}' if r["grade"] != "缺报" else "—",
              " ".join(filter(None,(r["grade"],r["mark"])))] for r in fc]
    nodes = []
    for n in WX["nodes"]:
        r = by_date[n["date"]]
        if "rain_history" in n:
            history = " / ".join("缺测" if v is None else f"{v:.2f}" for v in n["rain_history"]) + " mm"
        else:
            history = " / ".join({True:"有",False:"无",None:"缺报"}[v] for v in n["history"])
        nodes.append([daylab(r["date"]), n["event"], fmt(r,"wind_ms"), fmt(r,"precip_mm"),
                      r["grade"], history])
    comparisons = []
    observations = {r["date"]: r for r in obs}
    for f in fc:
        o = observations.get(f["date"], {})
        comparisons.append([daylab(f["date"]),
                            *(fmt(f,k)+" / "+fmt(o,k) for k in ("wind_ms","rh_pct","precip_mm","dt24_c")),
                            f["grade"]+" / "+o.get("grade","缺报")])
    weather = weather_chart(fc)
    daily_table = table(["日期","气温（℃）","风向（°）","风速（m/s）","湿度（%）","边界层（m）","降水（mm）",
                         "变温（℃）","总云量（%）","主导系统"], [row[:-2] for row in daily])
    verdict_table = table(["日期", "不利 / 有利", "暂判"], [[r[0], *r[-2:]] for r in daily])
    return [
        fig("图表一　气象形势图阅图示例", "六类要素及会商原文示例", "交付件", a2_maps(),
            "形势图需从气象业务系统截取。表内原文来自 2054 年 11 月会商，仅演示读图写法。", demo=True),
        fig("图表二　EC 逐日预报与扩散条件", "切换要素，核对不利信号", "交付件",
            weather + daily_table + weather_quiz(fc) + "<div class='wk_solution'>"+verdict_table+"</div>",
            PERIOD+"取 22 日晚 8 点前最近的一次预报。边界层高度均缺测，26 日负降水无效。缺日或缺前一日时不计算变温；扩散阈值为经验值，待本地统计核实。",out=True,sample=True),
        fig("图表三　关键节点表", "风、雨与静稳转折", "交付件",
            "<p class='wk_before'>完成扩散条件练习后查看节点及其在近三次起报中的变化。</p><div class='wk_solution'>"
            + table(["日期","节点信号","日均风速（m/s）","雨量（mm）","扩散暂判","近三次起报（雨量或同类信号）"],nodes)
            + "</div>", PERIOD+"依次对比 21 日 08 时、20 时和 22 日 08 时的同一目标日。对 30 日的预报，三次起报逐次调低风速和雨量，降水由明显减为弱，预计清除作用有限。日资料无法定位半日转折或确认冷空气过境。",out=True,sample=True),
        fig("图表四　当时的预报与实况对照", "同一要素按目标日配对", "复盘",
            weather_chart(fc,obs) + table(["日期","风速（m/s）","湿度（%）","降水（mm）","变温（℃）"],
                                         [row[:-1] for row in comparisons])
            + "<div class='wk_solution'>"+table(["日期","扩散暂判（预报 / 实况）"],
                                                 [[r[0],r[-1]] for r in comparisons])+"</div>",
            PERIOD+"实线为预报，虚线为站点实况。实况按自然日统计 24 个整点，降水求和，风、湿、温求均值。"
            "<span class='wk_solution'>29 日风增强和弱降水报对，但风速偏大；24 日风增强空报。25 日静稳报对，弱降水空报；26、30、31 日漏报静稳。可比的 8 天中 4 天扩散档相同。这 8 天 EC 平均高估风速 0.61 m/s、低估湿度 10.28 个百分点。</span>实况未见日均降温达 3 ℃，冷空气过境仍需形势图核实。",out=True,sample=True),
        fig("图表五　本地气象特征表（区域一）", "汇报气象时突出本地特点", "自用", a2_local(),
            "标“待补”的项目需用本地历史资料统计后填写。")]
