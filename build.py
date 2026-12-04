# -*- coding: utf-8 -*-
"""由 src/ 生成三件交付物：dist/index.html（网站）、dist/skills/city|prov/*.md（AI 技能包）、dist/llms.txt（AI 索引）。
用法：python build.py    只依赖 Python 3 标准库。

网站只有一个页面。地市级、省级两种身份的内容都在页面里，写法不同的部分用 only-city / only-prov 标记，
由读者第一次进入时选择的身份决定显示哪一种（见 src/assets/app.js）。"""
import html, inspect, os, re, shutil, sys

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(ROOT, "src"))
from common import LV, lvtd, daylab, SRC_FW
from meta import ROLES, ROLE_NAME, GROUPS, QUESTIONS_CITY, QUESTIONS_PROV, PIPELINES, DATA_DESC, BREAKPOINTS, DOCS
from cards import CARDS, LEVELS, for_role, in_role

E = html.escape
GN = dict(GROUPS)
STEPS = ["指令与意图", "必用数据", "标准图表", "AI 研判", "交付话术"]
read = lambda p: open(os.path.join(ROOT, "src", p), encoding="utf-8").read()
def write(p, text):
    p = os.path.join(ROOT, "dist", p)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8", newline="\n") as f: f.write(text)

ul = lambda xs, cls="": "<ul%s>%s</ul>" % (" class='%s'" % cls if cls else "", "".join("<li>%s</li>" % x for x in xs))
code = lambda cid: "<a class='code' href='#%s'>%s</a>" % (cid.lower(), cid)
def only(role, inner, tag="div"):
    return "<%s class='only-%s'>%s</%s>" % (tag, role, inner, tag)
def levels_cls(c):
    lv_ = c.get("levels", LEVELS)
    return "" if len(lv_) == len(LEVELS) else " only-" + lv_[0]
def variants(fn, roles=LEVELS, tag="div"):
    """按身份各生成一份；两份相同时只输出一份。"""
    outs = {r: fn(r) for r in roles}
    if len(set(outs.values())) == 1: return next(iter(outs.values()))
    return "".join(only(r, outs[r], tag) for r in roles)

# ---------- 卡片页 ----------
def sec(n, title, q, inner, cls="", next_title=None):
    """一步正文。next_title 为下一步的名称；没有下一步时，结尾放“回到指令卡清单”。"""
    if next_title is None and n < len(STEPS): next_title = STEPS[n]
    nxt = ("<button type='button' class='next' data-go='%d'>下一步：%s →</button>" % (n, next_title) if next_title
           else "<a class='next' href='#home'>回到指令卡清单</a>")
    return "<section class='step%s' data-step='%d'><div class='sh'><span class='no'>0%d</span><h2>%s</h2><span class='q'>%s</span></div><div class='sb'>%s%s</div></section>" % (
        cls, n - 1, n, title, q, inner, nxt)

DRAFT_NOTICE = ("初稿说明", "本卡内容为初稿，尚未经预报业务专家审核。标有“示意数据”的图表只演示版式；标有“真实样例数据”的图表使用独立的标准样例包；标有“真实业务数据（已脱敏）”的图表保留业务观测、预报和评估结果；地名使用代号，所有样例日期使用平移后的时间轴。")

def steps_for(cid, c, role, share=None):
    """一种身份看到的五步正文，返回 5 段 HTML。"""
    c = for_role(c, role)
    deliver = c.get("deliver_html") or "<div class='three'>%s</div>" % "".join("<div class='box'><h4>%s</h4><div class='big'>%s</div><span class='note'>%s</span></div>" % d for d in c["deliverables"])
    s1 = "<div class='two'><div class='box'><h4>领导可能这样说</h4>%s</div><div class='box'><h4>他真正要的</h4>%s</div></div><h3>您要交出的东西</h3>%s" % (ul(c["says"]), ul(c["wants"]), deliver)
    rows = "".join("<tr><td>%s%s</td><td>%s</td><td><span class='pill %s'>%s</span></td><td>%s</td></tr>" % (
        n, "<br><span class='note'>%s</span>" % sub if sub else "", use, "must" if must else "opt", "必选" if must else "佐证", have) for n, sub, use, must, have in c["data"])
    s2 = "<div class='scroll'><table class='t'><tr><th>数据</th><th>用来做什么</th><th>必选</th><th>您是否具备</th></tr>%s</table></div>%s<h3>交给 AI 的标准数据包</h3>%s" % (
        rows, "<p class='note'>%s</p>" % c["data_note"] if c.get("data_note") else "", c["pack"])
    render = c["figs"]
    params = inspect.signature(render).parameters
    if "share" in params and share:
        figs = render(role, share=share)
    else:
        figs = render(role) if params else render()
    s3 = (figs, "<h3>画法与判定规范</h3><div class='rules'>%s</div><h3>常见错误</h3>%s" % ("".join("<div class='rule'><b>%s</b>%s</div>" % r for r in c["rules"]), ul(c["mistakes"])))
    pid = "prompt-%s-%s" % (cid, role)
    s4 = "<pre id='%s'>%s</pre><div class='bar'><button class='copy' type='button' data-for='%s'>复制提示词</button><span class='note'>提示词不依赖任何特定模型，判定条件已写在里面。</span></div><h3>AI 应当给出的结果</h3><div class='say'>%s</div><h3>必须人工复核的事项</h3>%s" % (
        pid, E(c["prompt"]), pid, c["expect"], ul(c["checks"], "check tick") + "<p class='note'>逐条核对后点一下打勾，勾选状态只保存在本机浏览器。</p>")
    # 领导常见追问：相邻的 details 组成问答列表，可以同时展开几条对照着看
    qid = "qa-%s-%s" % (cid, role)
    qa = "".join("<details><summary><span class='qn'>%02d</span><span class='qq'>%s</span></summary><div class='qa-a'><p>%s</p><p class='qa-b'><span>依据</span>%s</p></div></details>" % (
        i + 1, q, a, basis) for i, (q, a, basis) in enumerate(c["qa"]))
    s5 = c.get("s5_before", "") + ("<h3>汇报范例</h3><div class='say'><span class='lab'>%s · 示例文字，非实际预报</span>%s</div><div class='bar'><button type='button' class='copysay'>复制汇报范例</button><span class='note'>复制后把数字和日期换成当班的预报</span></div>%s"
        "<h3 id='%s'>领导常见追问</h3><div class='faq' role='group' aria-labelledby='%s'>%s</div>") % (
        ROLE_NAME[role], c["say"], c.get("s5_after", ""), qid, qid, qa)
    return [s1, s2, s3, s4, s5]

def figure_variants(cid, steps):
    """共用图只随页面发送一次。按原顺序还原两份独立交互状态。"""
    sections = {r: "".join(figs) + rules for r, (figs, rules) in steps.items()}
    if len(set(sections.values())) == 1:
        return sections
    shared = {}
    for role, (figs, rules) in steps.items():
        rendered = []
        for i, figure in enumerate(figs):
            if figure in shared:
                rendered.append(f"<template data-figure-copy='{shared[figure]}'></template>")
            else:
                key = f"fig-{cid}-{role}-{i}"
                shared[figure] = key
                rendered.append(figure.replace("<figure>", f"<figure id='{key}'>", 1))
        sections[role] = "".join(rendered) + rules
    return sections


def card_body(cid, c):
    if c["status"] == "待写":
        plan = "".join("<div class='rule'><b>%s</b>%s</div>" % tuple(p) for p in c["plan"])
        s1 = "<div class='two'><div class='box'><h4>领导可能这样说</h4>%s</div><div class='box'><h4>要交的东西</h4><div class='big'>%s</div></div></div>" % (ul(c["says"]), c["deliver"])
        s2 = "<div class='rules'>%s</div><p class='note'>依据：%s</p>" % (plan, c["basis"])
        return ("<div class='notice'><b>本卡待写</b>下面是规划的内容和依据材料，五步正文写完后替换。</div>" +
                sec(1, "指令与意图", "领导到底要什么", s1, next_title="计划内容") + sec(2, "计划内容", "这张卡要写什么", s2, next_title=""))
    roles = [r for r in LEVELS if in_role(c, r)]
    fragments = {}

    def share(markup):
        if markup in fragments:
            return f"<template data-figure-copy='{fragments[markup]}'></template>"
        key = f"part-{cid}-{len(fragments)}"
        fragments[markup] = key
        return f"<div id='{key}'>{markup}</div>"

    per = {r: steps_for(cid, c, r, share) for r in roles}
    heads = [("指令与意图", "领导到底要什么"), ("必用数据", "先看有没有，再决定能做到哪一步"), ("标准图表", "按规范出图出表"),
             ("AI 研判", "把数据包和下面这段话一起交给任意一个大模型"), ("交付话术", "怎么向领导交差")]
    out = "<div class='notice'><b>%s</b>%s</div>" % c.get("notice", DRAFT_NOTICE)
    for i, (t, q) in enumerate(heads):
        htmls = {r: per[r][i] for r in roles}
        if i == 2:
            htmls = figure_variants(cid, htmls)
        if len(set(htmls.values())) == 1:
            out += sec(i + 1, t, q, htmls[roles[0]])
        else:
            out += "".join(sec(i + 1, t, q, htmls[r], " only-" + r) for r in roles)
    return out

def card_page(cid, c):
    lvs = c.get("levels", LEVELS)
    tags = "".join("<span class='tag'>%s</span>" % t for t in [GN[c["group"]], "、".join(ROLE_NAME[r] for r in lvs), "HJ 633—2026"])
    st = {"可试用": "on", "待写": "todo"}.get(c["status"], "")
    other = [r for r in LEVELS if r not in lvs]
    wrong = "".join(only(r, "<div class='notice'><b>本卡只面向%s</b>您当前的身份是%s。可以继续阅读，或在顶栏切换身份。</div>" % ("、".join(ROLE_NAME[x] for x in lvs), ROLE_NAME[r])) for r in other)
    lead = variants(lambda r: "<p class='lead'>%s</p>" % for_role(c, r)["lead"], roles=lvs)
    internal = variants(lambda r: for_role(c, r)["internal"], roles=lvs, tag="span")
    skill = "　技能文件：%s" % "、".join("<a href='skills/%s/%s.md'>%s版</a>" % (r, cid, ROLE_NAME[r]) for r in lvs) if c["status"] != "待写" else ""
    return ("<article class='route card' data-route='%s' data-code='%s' data-q='%s'><div class='crumb'><a href='#home'>指令卡</a>　/　%s　/　<span>%s</span></div>"
            "<div class='chead'><div class='tags'><span class='code'>%s</span>%s<span class='st %s'>%s</span></div><h1>“%s”</h1>%s</div>%s"
            "<div class='cardgrid'><aside class='rail' aria-label='本卡步骤'></aside><div class='cbody'>%s<p class='foot'>内部对照：%s%s</p></div></div></article>") % (
        cid.lower(), cid, E(c["q"]), GN[c["group"]], cid, cid, tags, st, c["status"], c["q"], lead, wrong, card_body(cid, c), internal, skill)

# ---------- 首页：像一门短课，带第一次来的人走一遍 ----------
from common import AB
from meta import HERO_SAMPLE, COMMON_ASKS, SITE_NAME, SITE_FULL, SITE_CN

def deliverable(role):
    """“三步学会”第 3 步里的样例：真实的刷色表居中，周围浮着几张说明卡，各自指向表上的一个部位。"""
    s = HERO_SAMPLE
    days = s["days"]
    marks = {1: ("lvl", 1), 9: ("prim", 2), 5: ("rng", 3)}      # 第几天：(哪一行, 标号)
    cells = ""
    for i, (d, ab, rng, prim) in enumerate(days):
        l = AB[ab.split("-")[-1]]
        badge = lambda row: "<i class='pin' aria-hidden='true'>%d</i>" % marks[i][1] if i in marks and marks[i][0] == row else ""
        cells += ("<div class='cell' style='--i:%d;--bg:%s;--fg:%s'><span class='cd'>%s</span><span class='cp'>%s%s</span>"
                  "<span class='cl'>%s%s</span><span class='cr'>%s%s</span></div>") % (
            i, l[3], l[4], d, prim.replace(",", "<br>"), badge("prim"), ab, badge("lvl"), rng, badge("rng"))
    n = len(days)
    callouts = [  # (标号, 标题, 说明, 指向第几天, 上方还是下方, 卡片左边缘离指向点的比例, 虚线长度)
        (1, "级别色块", "按 HJ 633—2026 的六级颜色；范围跨两级时，取较高一级的颜色。", 1, "top", 20, 64),
        (2, "首要污染物", "颗粒物和臭氧分开判断，按各模式多数意见写。", 9, "top", 80, 30),
        (3, "AQI 范围", "不报一个数，报一个区间，比如 185-215。", 5, "bot", 50, 24),
    ]
    cos = "".join("<div class='co co-%s' style='--x:%.4f;--k:%d;--tx:-%d%%;--ax:%d%%;--reach:%dpx'><b><i class='pin' aria-hidden='true'>%d</i>%s</b><span>%s</span></div>" % (
        pos, (i + 0.5) / n, k, ax, ax, reach, k, t, d) for k, t, d, i, pos, ax, reach in callouts)
    return ("<figure class='deliv' aria-label='照卡做出的十天结论刷色表示例'><figcaption><b>照着卡做出来，就是这样一页</b><span class='note'>%s的“未来十天空气质量预报污染等级刷色表”</span></figcaption>"
            "<div class='stage'><div class='strip'>%s</div>%s</div>"
            "<p class='focus'><b>关注重点</b>%s</p></figure>") % (s["source"], cells, cos, s["focus"])

# ---------- 首页首屏：晨野（满版风景 + 压印式标题）。风景由程序生成，不对应任何真实地区；这里不写任何地名和数值 ----------
import math
SCENES = [  # (编号, 业务, 一句话, 领导会问, 说明)
    (1, "监测", "天空地一体，看清现在", "现在哪里最高？数据靠不靠得住？",
     "地面站网、超级站与垂直观测、卫星遥感一起看，先把“现在”看清楚，再判断是天气、排放还是数据本身出了问题。"),
    (2, "预报", "气象场一变，结论就变", "未来十天空气质量怎么样？",
     "模式网格每天滚动优化输入与初始场，跟着冷空气、静稳、降水的变化，报出过程何时来、有多重、何时走。"),
    (3, "溯源", "本地累积还是区域输送", "是本地的，还是外面传来的？",
     "把排放清单、区域输送和本地累积拆开，说清这一轮污染从哪里来，管控该落在哪里。"),
    (4, "评估", "量化措施效益", "减排措施到底管不管用？",
     "对比措施落实前后的排放与浓度，量化每一项措施的效益，为下一轮管控提供依据。"),
]
OVERVIEW = "%s。监测、预报、溯源、评估四类业务共用一块底图；领导问的每一句话，对应一张写好数据、图表、AI 提示词和汇报口径的指令卡。" % SITE_CN

def _ridge(w, h, base, amp, seed, n=160):
    """一条程序生成的山脊（几组正弦叠加），返回闭合路径。"""
    pts = ["%.1f,%.1f" % (w * i / n, base - amp * (0.55 * math.sin(i / n * 6.2 + seed) + 0.3 * math.sin(i / n * 15.7 + seed * 2.1) + 0.15 * math.sin(i / n * 37 + seed * 3.3)))
           for i in range(n + 1)]
    return "M0,%d L%s L%d,%d Z" % (h, " L".join(pts), w, h)

def _meadow(w, h, layers, sky=True, sid="m"):
    """满版风景：天空渐变、晨光，几层由远及近的山野，近处横向模糊，像车窗外掠过。"""
    defs = ("<defs><linearGradient id='%s-sky' x1='0' y1='0' x2='0' y2='1'><stop offset='0' stop-color='#c9dbe4'/><stop offset='.55' stop-color='#e9e6d2'/><stop offset='1' stop-color='#f3eccd'/></linearGradient>"
            "<radialGradient id='%s-sun' cx='.72' cy='.28' r='.35'><stop offset='0' stop-color='#fff7d6' stop-opacity='.95'/><stop offset='1' stop-color='#fff7d6' stop-opacity='0'/></radialGradient>"
            "<filter id='%s-b1' x='-5%%' y='-5%%' width='110%%' height='110%%'><feGaussianBlur stdDeviation='4 .6'/></filter>"
            "<filter id='%s-b2' x='-5%%' y='-5%%' width='110%%' height='110%%'><feGaussianBlur stdDeviation='9 1.2'/></filter></defs>") % (sid, sid, sid, sid)
    bg = "<rect width='%d' height='%d' fill='url(#%s-sky)'/><rect width='%d' height='%d' fill='url(#%s-sun)'/>" % (w, h, sid, w, h, sid) if sky else "<rect width='%d' height='%d' fill='#46663a'/>" % (w, h)
    hills = "".join("<path d='%s' fill='%s'%s/>" % (_ridge(w, h, b, a, s), c, " filter='url(#%s-%s)'" % (sid, f) if f else "") for b, a, s, c, f in layers)
    return "<svg class='ph' viewBox='0 0 %d %d' preserveAspectRatio='xMidYMid slice' aria-hidden='true' focusable='false'>%s%s%s</svg>" % (w, h, defs, bg, hills)

def hero():
    land = _meadow(1280, 780, [(430, 70, 1.3, "#9fb79b", ""), (500, 90, 2.4, "#7e9c6e", ""), (580, 80, 3.1, "#5f8550", "b1"),
                               (660, 70, 4.6, "#466e3b", "b2"), (735, 50, 5.9, "#33582b", "b2")], sid="hero")
    short = {"city": "市局、市监测站", "prov": "省中心站、省预报中心"}
    roles = "".join("<button type='button' class='mrole%s' data-role='%s' aria-pressed='false'>我是%s<small>%s</small></button>" % (
        " pri" if r == "city" else "", r, ROLE_NAME[r], short[r]) for r in LEVELS)
    return ("<section class='mhero' aria-labelledby='mh-title'>%s<span class='mh-note'>示意风景：程序生成，不对应任何真实地区</span>"
            "<div class='mh-copy'><div class='mh-id'><h1 id='mh-title' class='mh-name'>%s</h1><p class='mh-cn'>%s</p><p class='mh-en'>%s</p></div>"
            "<div class='mh-side'><p>%s</p><div class='mh-roles'>%s</div><button type='button' class='mh-enter' data-scroll='cat'>直接看全部预报指令卡</button>"
            "<a class='cont' href='#home' hidden></a></div></div>"
            "<svg class='mh-curve' viewBox='0 0 1280 60' preserveAspectRatio='none' aria-hidden='true' focusable='false'><path d='M0,60 L0,30 Q640,-30 1280,30 L1280,60 Z'/></svg></section>") % (
        land, SITE_NAME, SITE_CN, SITE_FULL, OVERVIEW, roles)

def statement():
    """首屏下的一句话：领导问一句，你交一份标准材料；刷色表缩略图嵌在句子里。"""
    token = "".join("<i style='background:%s'></i>" % AB[ab.split("-")[-1]][3] for _, ab, _, _ in HERO_SAMPLE["days"][1:11])
    return ("<section class='mstmt'><h2>领导问一句，<span class='mtoken' role='img' aria-label='十天刷色表缩略图'>%s</span><br>你交一份标准材料</h2>"
            "<p>监测、预报、溯源、评估四类业务共用一块底图。领导问的每一句话，都对应一张写好数据、图表、AI 提示词和汇报口径的指令卡。</p></section>") % token

def businesses():
    cards = "".join("<div class='mbiz'><h3>%s</h3><p class='mb-tag'>%s</p><p class='mb-q'>“%s”</p><p>%s</p></div>" % (nm, tag, q, d) for _, nm, tag, q, d in SCENES)
    return "<section class='mbizs' aria-label='四类业务'>%s</section>" % cards

# 满版风景带：六个图层，各在底图上看什么、哪类业务用到
LAYERS = [
    ("地形要素", "山脉、河谷、海岸决定气流怎么走，污染物在哪里堆积、从哪条通道进出。", "四类业务共用"),
    ("气象场变化", "高低压、锋面、风场和边界层的演变，决定一轮过程何时来、多重、何时走。", "预报、溯源"),
    ("排放变化", "网格化的排放清单，以及它随时段、随管控的变化。", "溯源、评估、预报"),
    ("模型技术", "嵌套网格的数值模式，加统计与集合订正，每天滚动优化输入与初始场。", "预报、溯源、评估"),
    ("天空地三位一体监测网络", "卫星遥感，无人机与雷达垂直探测，地面常规站、区域站、传输站、超级站，走航车与监测船。", "监测，也是其余三类的数据来源"),
    ("减排措施落实", "管控清单落到区县和行业，对比落实前后的排放与浓度，量化每项措施的效益。", "评估"),
]
def layers_band():
    land = _meadow(1280, 460, [(300, 60, 0.7, "#2f5129", ""), (360, 70, 2.2, "#24421f", "b2"), (420, 50, 3.9, "#1b3418", "b2")], sky=False, sid="band")
    rows = "".join("<div class='ly-r'><dt>%s</dt><dd>%s</dd><dd class='ly-u'>%s</dd></div>" % r for r in LAYERS)
    return ("<section class='lyr' aria-labelledby='ly-title'>%s<div class='ly-in'><div class='ly-h'><h2 id='ly-title'>一块底图，<br>六个图层</h2>"
            "<p>四类业务看的是同一块辖区，只是点亮的图层不同。目标是四件事：预报更准确、成因更清楚、措施更精准、协同更高效。</p></div>"
            "<dl class='ly-t'>%s</dl></div></section>") % (land, rows)

def freq(role):
    """紫色块里的四种提问频次，各有几张卡，点了跳到目录里的那一组。"""
    out = ""
    for g, name in GROUPS:
        ids = [k for k in CARDS if in_role(CARDS[k], role) and CARDS[k]["group"] == g]
        if not ids: continue
        out += "<button type='button' class='sw-f' data-scroll='g-%s'><b>%s</b><span class='sw-fn'>%s</span><span class='sw-fc'>%d 张</span><span class='sw-fq'>“%s”</span></button>" % (
            g, g, name, len(ids), for_role(CARDS[ids[0]], role)["q"])
    return "<nav class='sw-freq' aria-label='按提问频次看卡片'>%s</nav>" % out

STEP_NAMES = ["指令与意图", "必用数据", "标准图表", "AI 研判", "交付话术"]
STEP_TELL = [("先弄清领导要什么", "领导的原话有很多种说法，背后要的东西是一样的。卡上列出常见说法和真正的意图。"),
             ("再看手里有没有数据", "每样数据标着必选还是佐证、基础版有没有。只有必选的几样，也能把卡做完。"),
             ("按规范出图", "每张卡规定出哪几张图表、怎么画、阈值是多少，颜色严格按 HJ 633—2026。"),
             ("把数据和提示词交给 AI", "提示词已经写好，判定条件在里面，复制给任意一个大模型。AI 给的是初稿，卡上列着必须人工复核的事项。"),
             ("用一段话向领导交差", "每张卡都有汇报范例和领导常见追问的答法。")]

def _excerpt(c, step):
    """从一张卡里取出某一步最有代表性的一小段，放进演示区。"""
    if step == 0:
        return "<p class='dlab'>领导可能这样说</p><ul class='says'>%s</ul><p class='dlab'>他真正要的</p><p>%s</p>" % (
            "".join("<li>“%s”</li>" % x for x in c["says"][:3]), c["wants"][0])
    if step == 1:
        return "<ul class='dl'>%s</ul>" % "".join("<li><span class='pill %s'>%s</span><span>%s</span></li>" % (
            "must" if m else "opt", "必选" if m else "佐证", n) for n, _, _, m, _ in c["data"][:4])
    if step == 2:
        chips = "".join("<span class='chip' style='background:%s;color:%s'>%s</span>" % (l[3], l[4], l[2]) for l in LV)
        return "<p class='dlab'>要出的图表</p><ol class='charts'>%s</ol><p class='dlab'>配色</p><div class='chips'>%s</div>" % (
            "".join("<li>%s</li>" % x for x in c["chart_use"][:4]), chips)
    if step == 3:
        return "<pre class='mini'>%s\n……</pre>" % E("\n".join(c["prompt"].split("\n")[:4]))
    m = re.search(r"<p>(.*?)</p>", c["say"], flags=re.S)
    return "<div class='say'><p>%s</p></div>" % (m.group(1) if m else c["say"])

def walkthrough(role):
    """第一步：左边是可以换卡看的演示区，右边是五步。"""
    cids = ["W4", "P2", "D2"] if role == "city" else ["W4", "P2", "P1"]
    cards = {k: for_role(CARDS[k], role) for k in cids}
    pick = "".join("<button type='button' class='cpick' data-c='%s' aria-pressed='%s'><span class='code'>%s</span>%s</button>" % (
        k, "true" if j == 0 else "false", k, CARDS[k]["q"]) for j, k in enumerate(cids))
    tabs, panels = "", ""
    for i, name in enumerate(STEP_NAMES):
        tid = "wt-%s-%d" % (role, i)
        tabs += ("<button type='button' role='tab' id='%s' class='wtab2' aria-selected='%s' tabindex='%s'%s>"
                 "<span class='wn'>%d</span><span class='wt'><b>%s</b><span>%s</span></span></button>") % (
            tid, "true" if i == 0 else "false", "0" if i == 0 else "-1", " focusgroupstart" if i == 0 else "", i + 1, name, STEP_TELL[i][0])
        shows = "".join("<div class='ex' data-c='%s'%s>%s</div>" % (k, "" if j == 0 else " hidden", _excerpt(cards[k], i)) for j, k in enumerate(cids))
        go = "".join("<a class='wgo' data-c='%s' href='#%s/%d'%s>打开 %s 卡，看第 %d 步的完整内容</a>" % (
            k, k.lower(), i + 1, "" if j == 0 else " hidden", k, i + 1) for j, k in enumerate(cids))
        panels += ("<div role='tabpanel' class='wp' aria-labelledby='%s' %s><div class='wpi'><p class='wtell'>%s</p>"
                   "<div class='screen'>%s</div>%s</div></div>") % (
            tid, "tabindex='0'" if i == 0 else "hidden='until-found'", STEP_TELL[i][1], shows, go)
    return ("<div class='walk2'><div class='wdemo'><div class='cpicks' role='group' aria-label='换一张卡看看'><span class='note'>换一张卡看看</span>%s</div>"
            "<div class='wpanels'>%s</div></div>"
            "<div class='wsteps' role='tablist' aria-orientation='vertical' aria-label='一张卡的五步' focusgroup='tablist nomemory'>%s</div></div>") % (pick, panels, tabs)

def week(role):
    """第二步：一周里什么时候用哪张卡。"""
    cols = ["周一", "周二", "周三", "周四", "周五", "周六", "周日", "月底"]
    def chips(ids): return "".join(code(i) for i in ids)
    lanes = [("每天上午", "每日简报", "daily", 1, 8, ["D1", "D2", "D3"], "day"),
             ("每周五", "每周会商", "weekly", 5, 6, ["W1", "W2", "W3", "W4"], "wk"),
             ("污染过程来了", "随时回答", None, 2, 5, ["P1", "P2", "P3", "P4", "P5"], "pol"),
             ("月底", "算账和复盘", None, 8, 9, ["M1", "M2", "M3"], "mon")]
    if role == "prov":
        lanes = [l for l in lanes if l[2] != "daily"]
    head = "<div class='wk-h'></div>" + "".join("<div class='wk-h'>%s</div>" % c for c in cols)
    rows = ""
    for when, what, link, a, b, ids, cls in lanes:
        title = "<a href='#%s'>%s</a>" % (link, what) if link else what
        rows += "<div class='wk-l'><b>%s</b><span>%s</span></div><div class='wk-band %s' style='grid-column:%d/%d'>%s</div>" % (when, title, cls, a + 1, b + 1, chips(ids))
    return "<div class='wkgrid'>%s%s</div>" % (head, rows)

def practice():
    steps = [("打开 W4，读第 1 步", "看领导可能怎么问、真正要什么。", "#w4/1"),
             ("照第 2 步准备数据包", "每个模式一个逐小时预报文件，格式照样例。", "#w4/2"),
             ("复制第 4 步的提示词，连同数据包交给 AI", "拿到十天结论初稿。", "#w4/4"),
             ("对照复核清单改一遍，按第 5 步写结论", "补上扩散条件，加一行关注重点。", "#w4/5")]
    return "<ol class='todo'>%s</ol>" % "".join("<li><a href='%s'><b>%s</b><span>%s</span></a></li>" % (h, t, d) for t, d, h in steps)

def catalog(role):
    ids = [k for k in CARDS if in_role(CARDS[k], role)]
    out = ""
    for g, name in GROUPS:
        gid = [k for k in ids if CARDS[k]["group"] == g]
        if not gid: continue
        rows = ""
        for k in gid:
            c = CARDS[k]
            st = {"可试用": "on", "待写": "todo"}.get(c["status"], "")
            rows += ("<a class='cardlink crs' href='#%s' data-code='%s' data-text='%s'><span class='code'>%s</span><span class='cq'>“%s”</span>"
                     "<span class='cdel'>%s</span><span class='st %s'>%s</span><span class='cprog'><i></i></span><span class='cpt'>未读</span></a>") % (
                k.lower(), k, E(k + c["q"] + c["deliver"] + "".join(c["data_use"]) + "".join(c["chart_use"])), k, c["q"], c["deliver"], st, c["status"])
        out += "<section class='grp' data-anchor='g-%s'><div class='gh'>" % g + "<h3>%s</h3><span class='note'>%s</span></div><div class='crslist'>%s</div></section>" % (
            name, {"D": "每天上午的简报", "W": "每周五的会商材料", "P": "污染过程中随时回答", "M": "月底算账和复盘", "S": "只给省级看"}[g], rows)
    return out

def home_for(role):
    asks = "".join("<button type='button' class='askchip' data-q='%s'>%s</button>" % (k, q) for q, k in COMMON_ASKS[role])
    learn = ("<section class='learn' data-anchor='learn'><h2>三步学会用指令卡</h2><ol class='path'>"
             "<li><div class='pn'>1</div><div class='pb'><h3>一张卡，就是一次完整的活</h3><p class='note'>每张卡都按同样的五步写。点一下每一步，看样板卡 W4 里写了什么。</p>%s</div></li>"
             "<li><div class='pn'>2</div><div class='pb'><h3>什么时候用哪张卡</h3><p class='note'>卡片按领导什么时候问来编号：D 每天、W 每周会商、P 污染过程中、M 每月。下面是一周里的样子。</p>%s</div></li>"
             "<li><div class='pn'>3</div><div class='pb'><h3>照着样板卡做一遍</h3><p class='note'>用 W4 自带的样例数据练一次，做完就知道其他卡怎么用了。</p>%s%s</div></li>"
             "</ol></section>") % (walkthrough(role), week(role), deliverable(role), practice())
    find = ("<section class='find' data-anchor='find'><h2>领导问了什么？</h2><p class='note'>输入领导的原话或关键词，或者点下面的常见说法。</p>"
            "<label class='bigsearch'><span class='visually-hidden'>搜索指令卡</span><input class='qsearch' type='search' placeholder='比如：要不要启动预警'></label>"
            "<div class='asks'>%s</div></section>") % asks
    cat = "<section class='cat' data-anchor='cat'><div class='cathead'><h2>全部指令卡</h2><span class='note catprog'></span></div>%s</section>" % catalog(role)
    n = sum(1 for c in CARDS.values() if in_role(c, role))
    head = ("<section class='fc-head' data-anchor='cards'><h2>一期开放：预报指令卡</h2>"
            "<p class='fc-lead'>每张卡从领导的一句原话出发，写明必用数据、标准图表、交给 AI 的提示词和汇报口径。%s版 %d 张，按领导什么时候问来编号；W4 可试用，其余为初稿或待写。</p>"
            "<nav class='fc-jump' aria-label='本页内容'><button type='button' data-scroll='learn'><b>第一次用</b>三步学会用指令卡</button>"
            "<button type='button' data-scroll='find'><b>领导刚问了一句</b>按原话找卡</button>"
            "<button type='button' data-scroll='cat'><b>知道要哪张</b>全部指令卡</button></nav>%s</section>") % (ROLE_NAME[role], n, freq(role))
    return head + learn + find + cat

def home():
    return "<article class='route' data-route='home'>%s%s%s<div id='nores' class='notice' hidden><b>没有找到对应的卡</b>换一个说法试试，或者按数据、按图表查找。</div></article>" % (hero() + statement() + businesses(), layers_band(), "".join(only(r, home_for(r)) for r in LEVELS))

# ---------- 材料流水线 ----------
def pipeline(route, name, lead, basis, pages):
    rows = ""
    for i, (page, cid, what) in enumerate(pages, 1):
        c = CARDS[cid]
        rows += "<li><span class='pn mono'>%d</span><div><b>%s</b><span class='note'>%s</span></div><span class='pc'>%s<span class='st %s'>%s</span></span></li>" % (
            i, page, what, code(cid), {"可试用": "on", "待写": "todo"}.get(c["status"], ""), c["status"])
    prov = "" if route == "weekly" else only("prov", "<div class='notice'><b>省级版暂无每日简报</b>省级的每日材料在省级版补齐。</div>")
    return "<article class='route' data-route='%s'><div class='chead'><h1>%s</h1><p class='lead'>%s</p></div>%s<section class='plain'><ol class='pipe'>%s</ol><p class='note'>页序依据：%s。每一页点卡号进入对应的指令卡，照卡做出这一页。</p></section></article>" % (
        route, name, lead, prov, rows, basis)

# ---------- 索引页、标准页 ----------
def index_page(route, title, lead, key, desc=None):
    def table(role):
        m = {}
        for cid, c in CARDS.items():
            if in_role(c, role):
                for x in c[key]: m.setdefault(x, []).append(cid)
        rows = "".join("<tr><td>%s%s</td><td>%s</td></tr>" % (k, "<br><span class='note'>%s</span>" % desc.get(k, "") if desc else "", " ".join(code(i) for i in v)) for k, v in sorted(m.items(), key=lambda kv: -len(kv[1])))
        return "<div class='scroll'><table class='t'><tr><th>%s</th><th>用到它的卡</th></tr>%s</table></div>" % ("数据" if desc else "图表", rows)
    return "<article class='route' data-route='%s'><div class='chead'><h1>%s</h1><p class='lead'>%s</p></div><section class='plain'>%s</section></article>" % (route, title, lead, variants(table))

def standards():
    lvrows = "".join("<tr><td class='l'>%s</td><td>%d–%d</td>%s<td>%s</td></tr>" % (l[1], (LV[i - 1][0] + 1) if i else 0, l[0], lvtd(l[2], l[2]), l[3][4:-1]) for i, l in enumerate(LV))
    bprows = "".join("<tr><td class='l'>%s</td>%s</tr>" % (n, "".join("<td>%s</td>" % x for x in (v.split("/") + ["—"] * 8)[:8])) for n, v in BREAKPOINTS)
    drows = "".join("<tr><td>%s</td><td>%s</td><td>%s</td></tr>" % d for d in DOCS)
    return "<article class='route' data-route='standards'><div class='chead'><h1>标准与规范</h1><p class='lead'>全站图表和判定所依据的文件，以及最常用的两张表。</p></div><section class='plain'><h3>AQI 级别与颜色（HJ 633—2026）</h3><div class='scroll'><table class='g'><tr><th>级别</th><th>AQI</th><th>简写与色块</th><th>RGB</th></tr>%s</table></div><h3>分指数对应的浓度限值（HJ 633—2026 表 3）</h3><div class='scroll'><table class='g'><tr><th>污染物</th><th>0</th><th>50</th><th>100</th><th>150</th><th>200</th><th>300</th><th>400</th><th>500</th></tr>%s</table></div><p class='note'>单位除 CO 外均为 μg/m³。浓度先按“四舍六入五成双”修约，分指数和 AQI 向上进位取整；AQI 大于 50 时才有首要污染物。O3 的 8 小时浓度高于 800 时不再计算分指数。</p><h3>依据文件</h3><div class='scroll'><table class='t'><tr><th>文件</th><th>文号</th><th>在本站的用途</th></tr>%s</table></div><div class='notice'><b>预警依据</b>地市级按《样板城市重污染天气应急预案（2024 年修订）》；省级条件摘自样板省重污染天气应急预案（征求意见稿），不是正式文本。使用预警类卡片前，请以本单位持有的现行预案核对启动和解除条件。</div></section></article>" % (lvrows, bprows, drows)

def chooser():
    btns = "".join("<button type='button' class='role' data-role='%s'><b>我是%s</b><span>%s</span></button>" % r for r in ROLES)
    return "<div id='chooser' class='chooser' hidden><div class='cbox' role='dialog' aria-modal='true' aria-labelledby='ctitle'><h2 id='ctitle'>您是哪一级的业务人员？</h2><p class='note'>选择后只显示本级的写法和卡片，之后可在顶栏切换。驻场人员按所服务的客户选。</p><div class='roles'>%s</div></div></div>" % btns

# ---------- 三件交付物 ----------
PAGE = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>%(site)s · %(cn)s</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Anton&family=Noto+Sans+SC:wght@400;500;700;900&family=JetBrains+Mono:wght@400;500&display=swap" rel="stylesheet" media="print" onload="this.media='all'">
<style>
%(css)s</style>
</head>
<body data-role="city" data-route="home">
<div class="ann">%(ann)s</div>
<header class="top"><div><a class="brand" href="#home" title="%(full)s"><i>%(site)s</i>%(cn)s</a>
<nav class="nav" aria-label="主导航"><a href="#home">指令卡</a><a href="#daily" class="only-city">每日简报</a><a href="#weekly">每周会商</a><a href="#by-data">按数据</a><a href="#by-chart">按图表</a><a href="#standards">标准与规范</a></nav>
<button type="button" class="who-am-i" id="whoami">当前：<b>地市级</b> · 切换</button>
<label class="search"><span class="note">搜索</span><input id="q" type="search" placeholder="输入领导原话，如“预警”" aria-label="搜索指令卡"></label></div></header>
<main class="wrap">%(body)s</main>
<footer class="site"><div><b class="ft-name">%(site)s</b><p>%(cn)s。图表配色依据 HJ 633—2026 附录 A；预警依据各地重污染天气应急预案。AI 技能文件见 skills 目录，站点索引见 llms.txt。</p></div></footer>
%(chooser)s
<script>
%(js)s</script>
</body>
</html>
"""

SKILL = """# 技能 %(cid)s：%(q)s

> %(site)s（%(full)s）· %(role)s版 · %(group)s · 状态：%(status)s

## 何时使用

领导问“%(q)s”或类似的话时使用。最终交付：%(deliver)s。

## 输入

%(skill_in)s

## 步骤（可直接作为提示词）

```
%(prompt)s
```

## 输出

%(skill_out)s

## 必须人工复核

%(checks)s

## 说明

- 本技能不依赖特定大模型，只使用自然语言和固定的输入输出格式。
- 图表与级别判定依据 HJ 633—2026。
- AI 的输出是初稿，必须经预报员复核后才能对外使用。
"""

LLMS = """# %(site)s（%(full)s，%(cn)s）

> 面向地市级和省级环境空气质量预报业务人员及驻场人员。每张卡对应一条领导指令，写明必用数据、标准图表、AI 研判提示词和交付话术。卡片按回答的频次编号：D 每天、W 每周会商、P 污染过程中、M 每月。一期先完成地市版。图表标准为 HJ 633—2026。

## 地市版指令卡

%(city)s

## 省级版指令卡（建设中）

%(prov)s

## 材料流水线

%(pipes)s

## 索引

- [按数据查](index.html#by-data)
- [按图表查](index.html#by-chart)
- [标准与规范](index.html#standards)

## 使用须知

- 网站首次打开时选择身份（地市级或省级）；也可在地址中加前缀直接指定，如 index.html#city/w4、index.html#prov/w4。
- 技能文件按级别分目录：skills/city/、skills/prov/。状态为“待写”的卡还没有技能文件。
- W4 为可试用样板，其余为初稿或待写，尚未经预报业务专家审核。
- 预警类卡片（P2、P3）：地市级依据《样板城市重污染天气应急预案（2024 年修订）》，省级依据样板省重污染天气应急预案（征求意见稿），使用前须以本单位正式预案核对。
- 技能文件的输出是初稿，须经预报员复核。
"""

def build():
    body = (home() + "".join(card_page(k, c) for k, c in CARDS.items()) + "".join(pipeline(*p) for p in PIPELINES) +
            index_page("by-data", "按数据查", "手里有哪些数据，就能做哪些卡。", "data_use", DATA_DESC) +
            index_page("by-chart", "按图表查", "需要出某种图表时，看哪张卡有画法规范。", "chart_use") + standards())
    city = [k for k in CARDS if in_role(CARDS[k], "city")]
    ann = "地市版 %d 张卡 · 按每天、每周、过程中、每月编号 · 图表标准 HJ 633—2026 · W4 可试用，其余为初稿或待写" % len(city)
    page = PAGE % dict(site=SITE_NAME, full=SITE_FULL, cn=SITE_CN, css=read("assets/style.css"), js=read("assets/app.js"), ann=ann, body=body, chooser=chooser())
    write("index.html", page)
    shutil.rmtree(os.path.join(ROOT, "dist", "skills"), ignore_errors=True)
    n = 0
    for role in LEVELS:
        for cid, c in CARDS.items():
            if not in_role(c, role) or c["status"] == "待写": continue
            c = for_role(c, role)
            write("skills/%s/%s.md" % (role, cid), SKILL % dict(c, site=SITE_NAME, full=SITE_FULL, cid=cid, role=ROLE_NAME[role], group=GN[c["group"]],
                  checks="\n".join("- " + re.sub(r"<.*?>", "", x) for x in c["checks"])))
            n += 1
    def lst(role):
        return "\n".join("- [%s %s](index.html#%s/%s)：%s。%s" % (k, c["q"], role, k.lower(), c["deliver"],
                         "待写" if c["status"] == "待写" else "技能文件：[skills/%s/%s.md](skills/%s/%s.md)" % (role, k, role, k))
                         for k, c in CARDS.items() if in_role(c, role))
    pipes = "\n".join("- [%s](index.html#%s)：%s" % (nm, r, " → ".join("%s（%s）" % (p, cid) for p, cid, _ in pages)) for r, nm, _, _, pages in PIPELINES)
    write("llms.txt", LLMS % dict(site=SITE_NAME, full=SITE_FULL, cn=SITE_CN, city=lst("city"), prov=lst("prov"), pipes=pipes))
    print("built: index.html %d 字符，%d 份技能文件" % (len(page), n))

if __name__ == "__main__":
    build()
