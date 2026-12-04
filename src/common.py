# -*- coding: utf-8 -*-
"""各卡共用的部件：AQI 级别与颜色、图表外框、表格、样例数据读取。"""
import json, os

DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")

def load(name):
    """读取 src/data/ 下由 pipeline/compute.py 生成的图表数据。"""
    with open(os.path.join(DATA_DIR, name), encoding="utf-8") as f:
        return json.load(f)

# HJ 633—2026 附录 A：(AQI 上限, 级别, 简写, 底色, 字色)
LV = [(50, "优", "优", "rgb(0,228,0)", "#0c2a0c"), (100, "良", "良", "rgb(255,255,0)", "#2b2a00"),
      (150, "轻度污染", "轻", "rgb(255,126,0)", "#2a1400"), (200, "中度污染", "中", "rgb(255,0,0)", "#fff"),
      (300, "重度污染", "重", "rgb(153,0,76)", "#fff"), (500, "严重污染", "严重", "rgb(126,0,35)", "#fff")]
AB = {l[2]: l for l in LV}

def lv(a):
    for l in LV:
        if a <= l[0]: return l
    return LV[-1]

def lvtd(text, ab, cls="lv"):
    """按级别简写上色的单元格；跨级写法（如“良-轻”）取较高一级的颜色。"""
    l = AB[ab.split("-")[-1]]
    return "<td class='%s' style='background:%s;color:%s'>%s</td>" % (cls, l[3], l[4], text)

DEMO = '<span class="who demo">示意数据</span>'
# 由本地业务包中的脱敏样例数据（实况、模式预报、人工预报存档）算出；note 里写明时段，如“2054 年 1 月橙色预警过程”
SAMPLE = '<span class="who sample">真实业务数据（已脱敏）</span>'
ILLU = "本表为版式示意，数值不是实际预报或实况。"
ILLU_DAYS = ["11/13", "11/14", "11/15", "11/16", "11/17", "11/18", "11/19"]
SRC_FW = "中国环境监测总站《污染形势回顾交流》（区域业务交流材料）"

def fig(title, use, who, body, note="", out=False, demo=False, sample=False):
    w = "<span class='who%s'>%s</span>" % (" out" if out else "", who) if who else ""
    tool = "<div class='figtool'><button type='button' class='copyfig'>复制图表内容</button><span class='note'>表格可直接粘到 Word、PPT，颜色保留</span></div>" if out else ""
    return "<figure><div class='fh'><b>%s</b><span class='use'>%s</span>%s%s</div><div class='fb'>%s%s%s</div></figure>" % (
        title, use, DEMO if demo else (SAMPLE if sample else ""), w, body, "<div class='note'>%s</div>" % note if note else "", tool)

def gtable(head, rows):
    return "<div class='scroll'><table class='g'><tr>%s</tr>%s</table></div>" % ("".join("<th>%s</th>" % h for h in head), "".join(rows))

def daylab(stamp):
    compact = stamp.replace("-", "")
    return f"{int(compact[4:6])}/{int(compact[6:8])}"


def hourlab(stamp):
    compact = stamp.replace("-", "").replace(" ", "").replace("T", "")
    return f"{daylab(compact)} {compact[8:10]} 时"
