# -*- coding: utf-8 -*-
"""指令卡清单。每张卡一个模块（d1.py … m3.py），模块里有：
- CARD：卡片内容，字段同时用于生成网站页面和 AI 技能文件（字段说明见 README）；
- figs()：第 3 步“标准图表”的 HTML 列表。
编号按回答的频次：D 每天、W 每周会商、P 污染过程中、M 每月；A3 为省级专用。
字段名加 _city 或 _prov 后缀（如 say_city）表示只给该级别看的写法，会覆盖同名的共用字段。
新增一张卡：写好模块，再把编号加进 ORDER。"""
import importlib

ORDER = ["D1", "D2", "D3", "W1", "W2", "W3", "W4", "P1", "P2", "P3", "P4", "P5", "M1", "M2", "M3", "A3"]
LEVELS = ("city", "prov")

CARDS = {}
for _cid in ORDER:
    _m = importlib.import_module("cards." + _cid.lower())
    CARDS[_cid] = dict(_m.CARD, figs=_m.figs)

def for_role(c, role):
    """取某一级别看到的卡片：xxx_city / xxx_prov 覆盖 xxx，并去掉另一级别的专用字段。"""
    other = [r for r in LEVELS if r != role]
    out = {}
    for k, v in c.items():
        base, _, suf = k.rpartition("_")
        if suf in other and base: continue
        if suf == role and base: out[base] = v
        elif k not in out: out[k] = v
    return out

def in_role(c, role):
    return role in c.get("levels", LEVELS)
