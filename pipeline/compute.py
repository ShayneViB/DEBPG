# -*- coding: utf-8 -*-
"""把一份“标准数据包”算成网站图表用的 JSON（写到 src/data/），之后运行 build.py 出站。

同一套算法也是验收 AI 研判的标准答案：AI 按提示词算出的 AQI、滑动平均、持续小时数，应与本脚本一致。

用法（在 site 目录下）：
    python pipeline/compute.py --forecast <逐小时预报目录> [--obs <城市日均实况.xlsx|.csv>] [--obs-date 20541021] [--out src/data]

--forecast  通过 DEBPG_MAP 指定私有对照表；目录下每个模式一个文本文件，可放在以中文模式名命名的子目录里，例如 集合预报/oef_2054102112_d03_C001.txt。
            文件格式见卡 W4 第 2 步：time PM25 PM10 CO NO2 SO2 O3_1h O3_8h，缺测 -999。
--obs       城市日均实况表，字段与 t_sc_pollutant_c_day.xlsx 一致（monitordate citycode pm25_24h … aqi primary_pollutant aqi_level）。
            读 .xlsx 需要 openpyxl；没有时请另存为 .csv。
--obs-date  回顾用哪一天；省略时取表中最新一天。

标准答案和核对（不写入站点）：
    python pipeline/compute.py --card P2 --input input.json --field level --field reached
    python pipeline/compute.py --card P2 --input input.json --field level --field reached --answer answer.json
输入对象的键是同名卡函数参数；输出/待核答案均为 JSON 对象。省级 P2/P3 在输入中传 role=prov。
核对一致退出 0，有差异退出 1，并报告字段路径。完整函数清单与口径见 tests/核对说明.md。

输出：
    models_daily.json   各模式逐日浓度、AQI、首要污染物（卡 W4、P2）
    models_hourly.json  各模式未来 7 天逐小时 PM2.5、小时峰值、24 小时滑动平均最大值、高于 150 的小时数（卡 P1、P2）
    obs_cities.json     样板省各市某一天的日均实况（卡 W4 图表〇）
尚未接入：p4_source.json（源解析和轨迹为 netCDF 和 HYSPLIT 格式，需另装 netCDF4，二期再接）。只依赖标准库。"""
import argparse
import calendar
import csv
import json
import math
import os
import re
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from decimal import Decimal, ROUND_HALF_EVEN
from itertools import combinations
from statistics import median

# 卡片约定的限值（用于对提示词验算）。
IAQI = [0, 50, 100, 150, 200, 300, 400, 500]
BP = {"PM25": [0, 35, 60, 115, 150, 250, 350, 500], "PM10": [0, 50, 120, 250, 350, 420, 500, 600],
      "SO2": [0, 50, 150, 475, 800, 1600, 2100, 2620], "NO2": [0, 40, 80, 180, 280, 565, 750, 940],
      "CO": [0, 2, 4, 14, 24, 36, 48, 60], "O3_8h": [0, 100, 160, 215, 265, 800],
      "O3_1h": [0, 160, 200, 300, 400, 800, 1000, 1200]}
POLS = ["PM25", "PM10", "CO", "NO2", "SO2", "O3_8h"]
LEVELS = ["优", "良", "轻", "中", "重", "严重"]
WARNINGS = ["未达到", "黄色", "橙色", "红色"]
HOUR = timedelta(hours=1)
DAY = timedelta(days=1)


def rnd(v, nd=0):
    """按 GB/T 8170 对十进制数四舍六入五成双。"""
    return float(Decimal(str(v)).quantize(Decimal(1).scaleb(-nd), rounding=ROUND_HALF_EVEN))


def number(x):
    if x is None or str(x).strip().lower() in ("", "-", "—", "na", "null", "none"):
        return None
    x = float(x)
    return x if math.isfinite(x) and x != -999 else None


def mean(values, minimum=1):
    values = [n for v in values if (n := number(v)) is not None]
    if len(values) < minimum:
        return None
    # 先按原始十进制数据求和，避免恰在限值或修约中点的均值浮到另一侧。
    return float(sum(Decimal(str(v)) for v in values) / len(values))


def stamp(t):
    return datetime.strptime(str(t), "%Y%m%d%H")


def grid(hours):
    """将年月日时排成连续时间轴，补齐缺行，拒绝重复时次。"""
    by = {str(h["time"]): h for h in hours}
    if len(by) != len(hours):
        raise ValueError("同一序列内出现重复时次")
    if not by:
        return []
    t, end = stamp(min(by)), stamp(max(by))
    out = []
    while t <= end:
        key = t.strftime("%Y%m%d%H")
        out.append(dict(by.get(key, {}), time=key))
        t += HOUR
    return out


def rolling(hours, pollutant="PM25", window=24):
    """P1/P2 步2、P3 步1/3、W4 步2。有效性依据 GB 3095—2012 表4，2026版表4已核。
    窗口完整展开后，24 小时至少20个、8小时至少6个有效小时值。返回时标和值、两类缺测时标。
    """
    minimum = {24: 20, 8: 6}[window]
    rows = grid(hours)
    times = [h["time"] for h in rows]
    raw = [number(h.get(pollutant)) for h in rows]
    values = [None if i+1 < window else mean(raw[i+1-window:i+1], minimum) for i in range(len(raw))]
    return dict(times=times, values=values, raw_missing=[t for t,v in zip(times, raw) if v is None],
                missing=[t for t,v in zip(times, values) if v is None])


def iaqi(p, c):
    c = number(c)
    if c is None or c < 0:
        return None
    bp = BP[p]
    if c > bp[-1]:
        # HJ 633—2026 表 3 注 c：O3 8 小时平均浓度高于 800 μg/m³ 时 IAQI 按 300 计。
        return 300 if p == "O3_8h" else IAQI[-1]
    for i in range(1, len(bp)):
        if c <= bp[i]:
            c = Decimal(str(c))
            return IAQI[i-1] + math.ceil((c-bp[i-1]) * (IAQI[i]-IAQI[i-1]) / (bp[i]-bp[i-1]))


def w4_indices(conc):
    """W4 步3。输入修约后浓度，O3_1h 为日内小时峰值；保留并列首污。"""
    sub = {p: iaqi(p, conc.get(p)) for p in POLS}
    a = max((v for v in sub.values() if v is not None), default=None)
    return dict(indices=sub, aqi=a, prim=[p for p in POLS if sub[p] == a] if a and a > 50 else [])


def aqi(conc):
    result = w4_indices(conc)
    return result["aqi"], result["prim"]


def level(a):
    return LEVELS[sum(a > t for t in (50, 100, 150, 200, 300))] if a is not None else None


# ---------- 读逐小时预报 ----------
NAME_ORDER = ["集合预报 OEF", "动态择优 OEF", "循环网络 RNN", "神经网络 DNN", "S2S", "MODELA"]
FNAME = re.compile(r"^([A-Za-z0-9]+)_(\d{10})_([A-Za-z0-9]+)_(\w+)\.txt$")

def model_order(name):
    return (NAME_ORDER.index(name) if name in NAME_ORDER else len(NAME_ORDER), name)


def read_models(folder):
    models = {}
    for root, _, files in os.walk(folder):
        for fn in sorted(files):
            m = FNAME.match(fn)
            if not m or fn.startswith("obs_"): continue
            sub = os.path.basename(root) if os.path.abspath(root) != os.path.abspath(folder) else ""
            pre = m.group(1).upper()
            # 保留旧包的短名；新包子目录已经给出友好名时不重复拼接。
            name = pre if not sub or sub == sub.lower() and sub.upper() == pre else sub
            if sub and not sub.isascii() and pre not in sub.upper().split():
                name = f"{sub} {pre}"
            with open(os.path.join(root, fn), encoding="utf-8-sig") as f:
                head = f.readline().split()
                hours = []
                for line_no, line in enumerate(f, 2):
                    if not line.strip():
                        continue
                    cells = line.rstrip("\r\n").split("\t") if "\t" in line else line.split()
                    if len(cells) != len(head):
                        raise ValueError(f"{fn} 第 {line_no} 行列数不符，空列请用制表符或 -999 标记")
                    hours.append(dict(zip(head, [cells[0].strip()] + [number(x) for x in cells[1:]])))
            models[name] = dict(station=m.group(4), issue=m.group(2), hours=hours)
    return {n: models[n] for n in sorted(models, key=model_order)}

def missing(m):
    return all(number(h.get(p)) is None for h in m["hours"] for p in BP)


def split_models(models):
    """D2/P1/P2/W4 步1。保留部分缺测模式，返回参与与剔除清单。"""
    excluded = [n for n,m in models.items() if missing(m)]
    return dict(included=[n for n in models if n not in excluded], excluded=excluded)


def w4_daily(hours):
    """W4 步2–4。逐日有效性依据 GB 3095—2012 表4，2026版表4已核。
    HJ 663—2026 第6.1.2条：08–24时取17个候选窗，24时使用次日00时。
    缺少整个8小时产品列时由有效的1小时值重算。返回模型日表及原始/聚合缺测位置。
    """
    rows = grid(hours)
    ozone = d2_ozone_hours(rows)
    days = defaultdict(list)
    missing_hours = defaultdict(list)
    for i,h in enumerate(rows):
        days[h["time"][:8]].append((i,h))
        for p in BP:
            if number(h.get(p)) is None:
                missing_hours[p].append(h["time"])
    out = []
    invalid = {}
    for d, entries in days.items():
        conc = {p: mean((h.get(p) for _,h in entries), 20) for p in POLS[:-1]}
        products = []
        for i,h in entries:
            if i < 7 or int(h["time"][8:]) < 8:
                continue
            v = ozone["values"][i]
            if v is not None:
                products.append(v)
        midnight = entries[-1][0] + 1
        if 7 <= midnight < len(rows) and rows[midnight]["time"].endswith("00"):
            value = ozone["values"][midnight]
            if value is not None:
                products.append(value)
        maximum = max(products, default=None)
        conc["O3_8h"] = maximum if len(products) >= 14 or (maximum is not None and rnd(maximum) > 160) else None
        conc["O3_1h"] = max((n for _,h in entries if (n := number(h.get("O3_1h"))) is not None), default=None)
        conc = {p: rnd(v, int(p == "CO")) if v is not None else None for p,v in conc.items()}
        result = w4_indices(conc)
        a, prim = result["aqi"], result["prim"]
        invalid[d] = [p for p in POLS if result["indices"][p] is None]
        out.append(dict(d=d, aqi=a, prim=prim, conc={p:conc[p] for p in POLS}))
    return dict(days=out, missing_days=invalid, missing_hours=dict(missing_hours),
                ozone_invalid_windows=ozone["invalid_windows"])


def daily(m):
    """W4 步2–4 的原 JSON 结构；缺值以 -999 显示。有效性依据 GB 3095—2012 表4及2026版表4。"""
    days = w4_daily(m["hours"])["days"]
    for r in days:
        r["conc"] = {p:(-999.0 if v is None else v) for p,v in r["conc"].items()}
        if r["aqi"] is None:
            r["aqi"] = -999
    return days


def peak(times, values):
    valid = [i for i,v in enumerate(values) if v is not None]
    if not valid:
        return dict(value=None, time=None, index=None)
    i = max(valid, key=values.__getitem__)
    return dict(value=values[i], time=times[i], index=i)


def d1_trend(aqi):
    """最近六个连续钟点的首尾净变化；输入按钟点排列，缺值保留位置。"""
    if len(aqi) < 6:
        return None, None
    first, last = number(aqi[-6]), number(aqi[-1])
    if first is None or last is None:
        return None, None
    delta = last - first
    return delta, "上升" if delta > 0 else "回落" if delta < 0 else "持平"


def hourly_pm25(m, n=168):
    """P1 步2–3 的原 JSON 结构。有效性依据 GB 3095—2012 表4及2026版表4。"""
    rows = grid(m["hours"])[:n]
    sm = rolling(rows)
    raw = [number(h.get("PM25")) for h in rows]
    pk = peak(sm["times"], raw)
    sp = peak(sm["times"], sm["values"])
    show = lambda v: rnd(v, 1) if v is not None else -999
    return dict(h=[show(v) for v in raw], max=show(pk["value"]), imax=pk["index"],
                smax=show(sp["value"]), n150=sum(v is not None and v > 150 for v in raw))


def longest(values, threshold):
    run = best = 0
    for v in values:
        run = run + 1 if v is not None and v > threshold else 0
        best = max(best, run)
    return best


def p2_hour1(hours):
    """HJ 633—2026 第4.2.3至4.2.6条及表3，六项1小时浓度先修约，再算分指数。"""
    gas_bp = {"SO2": [0, 150, 500, 650, 800], "NO2": [0, 100, 200, 700, 1200, 2340, 3090, 3840],
              "CO": [0, 5, 10, 35, 60, 90, 120, 150]}
    rows = grid(hours)
    times = [h["time"] for h in rows]
    indices = {p: [] for p in ("PM25", "PM10", "O3_1h", *gas_bp)}
    values = []
    for row in rows:
        valid = []
        for p, series in indices.items():
            raw = number(row.get(p))
            value = None
            if raw is not None and raw >= 0:
                c = rnd(raw, int(p == "CO"))
                if p in gas_bp:
                    bp = gas_bp[p]
                    value = IAQI[len(bp)-1]
                    for i in range(1, len(bp)):
                        if c <= bp[i]:
                            delta = Decimal(str(c)) - bp[i-1]
                            value = IAQI[i-1] + math.ceil(delta * (IAQI[i]-IAQI[i-1]) / (bp[i]-bp[i-1]))
                            break
                else:
                    value = iaqi(p, c)
                valid.append(value)
            series.append(value)
        highest = max(valid, default=None)
        # 第5.3.1条：缺项时，现有最高分指数超过100仍可报告。
        values.append(highest if len(valid) == len(indices) or (highest or 0) > 100 else None)
    return dict(times=times, indices=indices, values=values,
                missing=[t for t, v in zip(times, values) if v is None])


def p2_hourly(hours, method="roll24"):
    """P2 地市步2、P3 地市步1。按两项未修约滑动均值插值，缺一项则最大值未知。"""
    if method == "hour1":
        return p2_hour1(hours)
    if method != "roll24":
        raise ValueError("method 应为 roll24 或 hour1")
    fine = rolling(hours)
    coarse = rolling(hours, "PM10")
    a = [iaqi("PM25", x) for x in fine["values"]]
    b = [iaqi("PM10", x) for x in coarse["values"]]
    values = [max(x,y) if x is not None and y is not None else None for x,y in zip(a,b)]
    return dict(times=fine["times"], pm25=fine, pm10=coarse, pm25_iaqi=a, pm10_iaqi=b, values=values,
                missing=[t for t,v in zip(fine["times"],values) if v is None])


def city_level(h150, h200, h300):
    if h200 >= 48 and h300 >= 24:
        return "红色"
    if h200 >= 36 or h150 >= 48:
        return "橙色"
    if h200 >= 24 or h150 >= 36:
        return "黄色"
    return "未达到"


def p2_city_counts(values):
    """P2 地市步3–6。输入连续钟点 AQI 列表，缺测以 None/-999 占位。"""
    values = [number(v) for v in values]
    a,b,c = (longest(values,k) for k in (150,200,300))
    maximum = max((v for v in values if v is not None), default=None)
    return dict(max=maximum, H150=a, H200=b, H300=c, level=city_level(a,b,c) if maximum is not None else None,
                upper_limit=b>=72, missing=[i for i,v in enumerate(values) if v is None])


def p2_prov_counts(hours, last_hours=None):
    """P2 省级步2–6。连续滑动均值判级，N_short 单独统计小时原值。"""
    hours = grid(hours)
    sm = rolling(hours)
    start = 0 if last_hours is None else max(0, len(hours) - last_hours)
    values = sm["values"][start:]
    a,b,c = (longest(values,k) for k in (115,150,250))
    n = sum((number(h.get("PM25")) or 0)>150 for h in hours[start:])
    lv = "未达到"
    if b >= 72 and c >= 24:
        lv = "红色"
    elif b >= 48 or (a >= 72 and n):
        lv = "橙色"
    elif b >= 1 or (a >= 48 and n):
        lv = "黄色"
    elif all(v is None for v in values):
        lv = None
    return dict(H_mid=a, H_heavy=b, H_severe=c, N_short=n, level=lv, rolling=sm,
                rolling_max=peak(sm["times"][start:], values)["value"])


def p2(models, role="city", horizon=168, method="roll24"):
    """P2 两级步1–8。models 同 read_models；默认未来7天，可显式指定小时数。"""
    if role not in ("city","prov"):
        raise ValueError("role 应为 city 或 prov")
    selected = split_models(models)
    results = {}
    dust_models = []
    for name in selected["included"]:
        hours = grid(models[name]["hours"])[:horizon]
        if role == "city":
            results[name] = p2_city(hours, method)
        else:
            results[name] = p2_prov_counts(hours)
        prim = [p for d in w4_daily(hours)["days"] for p in d["prim"]]
        if sum(p in ("PM10","O3_8h") for p in prim) > len(prim)/2:
            dust_models.append(name)
    lv = max((r["level"] for r in results.values() if r["level"]), key=WARNINGS.index, default=None)
    reached = [n for n,r in results.items() if r["level"] == lv and lv in WARNINGS[1:]]
    other = [n for n,r in results.items() if r["level"] and n not in reached]
    advice = f"有{len(reached)}个模式达到{lv}条件（{'、'.join(reached)}），建议研判启动{lv}预警" if reached else (
        "暂不满足启动条件" if lv else "资料不足")
    upper = any(r.get('upper_limit') for r in results.values())
    return dict(models=results, excluded=selected["excluded"], level=lv, reached=reached, not_reached=other,
                reached_n=len(reached),not_reached_n=len(other),
                unknown=[n for n,r in results.items() if not r["level"]], advice=advice,
                upper_limit=upper, upper_note='按预案应按预报结果上限确定预警级别' if upper else None,
                lead_hours=48 if role=='city' else None,
                primary_review=len(dust_models)>len(results)/2, primary_review_models=dust_models)


def p1_process(times, values):
    """P1 步4–5。输入连续小时滑动浓度。结束时刻之后须有完整24小时证据，缺测中断过程。"""
    values = [number(v) for v in values]
    levels = [level(iaqi("PM25", v)) for v in values]
    start = next((i for i,v in enumerate(values) if v is not None and v>60), None)
    end = None
    status = "未识别出污染过程" if any(v is not None for v in values) else "缺测"
    if start is not None:
        status = "预报时段内未确认结束"
        for i in range(start+1,len(values)):
            if values[i] is None:
                status = "缺测中断"
                break
            window = values[i:i+25]
            if len(window)==25 and all(v is not None and v<=60 for v in window):
                end, status = i, "已结束"
                break
    return dict(start=times[start] if start is not None else None, end=times[end] if end is not None else None,
                duration=end-start if end is not None else None, levels=levels, status=status)


def p1(models, horizon=168):
    """P1 步1–7。小时峰值、滑动峰值、起止、持续小时与各对模式大于12小时的时间差。"""
    results = {}
    excluded = []
    for name,m in models.items():
        rows = grid(m["hours"])[:horizon]
        raw = [number(h.get("PM25")) for h in rows]
        if all(v is None for v in raw):
            excluded.append(name)
            continue
        sm = rolling(rows)
        results[name] = dict(**p1_process(sm["times"],sm["values"]), hourly_peak=peak(sm["times"],raw),
                             rolling_peak=peak(sm["times"],sm["values"]), rolling=sm)
    differences = []
    for a,b in combinations(results,2):
        for key in ("start","hourly_peak","rolling_peak"):
            x,y = (results[n][key] if key=="start" else results[n][key]["time"] for n in (a,b))
            if x and y and abs(stamp(x)-stamp(y))>12*HOUR:
                differences.append(dict(models=[a,b], field=key, hours=abs(stamp(x)-stamp(y))/HOUR))
    peaks = [r["rolling_peak"]["value"] for r in results.values() if r["rolling_peak"]["value"] is not None]
    return dict(models=results, excluded=excluded, differences=differences,
                median_peak=median(peaks) if peaks else None, upper_peak=max(peaks, default=None))


def p3_release(times, values, threshold=150, strict=False, preceding_low=0):
    """P3 地市步3、省级步3–4。T0 为第1小时；连续36个低值钟点才确认稳定。"""
    values = [number(v) for v in values]
    below = lambda v: v is not None and (v < threshold if strict else v <= threshold)
    first = next((i for i,v in enumerate(values) if below(v)), None)
    rebound = later = release = None
    if first is not None:
        # 实况末尾已经连续改善的小时也属于同一低值间隔；解除仍需完整预报窗口。
        connected = preceding_low > 0 and all(v is not None and v <= threshold for v in values[:first])
        observed_tail = preceding_low + first if connected else 0
        rebound = next((i for i in range(first+1,min(first+36-observed_tail,len(values)))
                        if values[i] is not None and values[i]>threshold), None)
        if rebound is not None:
            later = next((i for i in range(rebound+1,len(values)) if below(values[i])), None)
        for i in range(first,len(values)-35):
            if below(values[i]) and all(v is not None and v <= threshold for v in values[i+1:i+36]):
                release = i
                break
    at = lambda i: times[i] if i is not None else None
    rebound_window_complete = first is not None and len(values[first:first+36]) == 36 and None not in values[first:first+36]
    return dict(T0=at(first), rebound=at(rebound), next_fall=at(later), release=at(release),
                rebound_window_complete=rebound_window_complete,
                missing=[t for t,v in zip(times,values) if v is None])


def p3_city_levels(values):
    """P3 地市步2、4。按每一小时结束的连续超标时长判定；缺测按上下界判断是否足够。"""
    def sequence(unknown):
        runs = [0,0,0]
        levels = []
        for v in values:
            x = unknown if v is None else v
            runs = [n+1 if x>t else 0 for n,t in zip(runs,(150,200,300))]
            levels.append(city_level(*runs))
        return levels
    low, high = sequence(0), sequence(500)
    return dict(levels=[a if a==b else None for a,b in zip(low,high)], lower=low, upper=high)


def p3_downgrade(times, values, lower, history=()):
    """实况与预报按连续超线段一起判级，改善的36小时仍须由预报覆盖。"""
    pivot = len(history)
    values = [*history, *values]
    start = None
    for i, value in enumerate(values):
        if value is not None and value > 150:
            if start is None:
                start = i
        elif start is not None:
            candidate = max(start, pivot)
            if (value is not None and start > 0 and values[start-1] is not None
                    and candidate + 36 <= min(pivot + 72, i)
                    and p2_city_counts(values[start:i])["level"] == lower):
                return times[candidate - pivot]
            start = None
    return None


def p3(obs, models, current, role="city", observed_limit=None, method="roll24"):
    """末时实况与解除参考线比较。预报的72小时和七天均从实况末时的下一钟点起算。"""
    if role not in ("city","prov") or current not in WARNINGS[1:]:
        raise ValueError("需指定 city/prov 与当前预警颜色")
    obs = grid(obs)
    city = role=="city"
    threshold = 150 if city else 115
    rank = WARNINGS.index(current)
    observed = p2_hourly(obs, method) if city else rolling(obs)
    last = observed["values"][-1] if obs else None
    recent = observed["values"][-6:]
    delta, trend = d1_trend(recent) if None not in recent else (None, None)
    reference = observed_limit if not city and observed_limit is not None else threshold
    status = last <= reference if last is not None else None
    preceding_low = 0
    for value in observed["values"]:
        if value is None or value > threshold:
            preceding_low = 0
        elif city or value < threshold or preceding_low:
            # 省级等于115仅能延续已开始的低值段，不能作为首次回落。
            preceding_low += 1
    results = {}
    for name,m in models.items():
        rows = [h for h in m["hours"] if not obs or h["time"] > obs[-1]["time"]]
        forecast_times = {h["time"] for h in rows if any(number(h.get(p)) is not None for p in BP)}
        if not forecast_times:
            continue
        combined = grid(obs + rows)
        pivot = len(obs)
        series = p2_hourly(combined, method) if city else rolling(combined)
        ts = series["times"][pivot:pivot+168]
        vs = [v if t in forecast_times else None for t, v in zip(ts, series["values"][pivot:])]
        r = p3_release(ts[:72],vs[:72],threshold,strict=not city, preceding_low=preceding_low)
        if city:
            r["downgrade"] = p3_downgrade(ts, vs, WARNINGS[rank-1], observed["values"]) if rank > 1 else None
            gaps = []
            # 间隔从本次过程最后一个超过 150 的小时算起（可能在实况里）；实况窗口内全部低于 150 时不计合并。
            last_high = None
            for j,v in enumerate(series['values'][:pivot]):
                if v is None:
                    last_high = None
                elif v>150:
                    last_high = j-pivot
            # 只有紧接本次过程的那一段间隔决定是否“按一次过程处理”；之后各次未来过程之间的间隔只列出，不触发合并。
            current_open = last_high is not None
            after_current = None
            for i,v in enumerate(vs):
                if v is None:
                    last_high = None
                    current_open = False
                elif v>150:
                    if last_high is not None and i>last_high+1:
                        gaps.append(dict(start=ts[i], gap_hours=i-last_high-1))
                        if current_open and after_current is None:
                            after_current = gaps[-1]["gap_hours"]
                        current_open = False
                    last_high=i
            r.update(second_process=gaps, merge=after_current is not None and after_current<36,
                     seven_days_verified=len(vs)==168 and None not in vs)
        results[name]=r
    releases = [r["release"] for r in results.values() if r["release"]]
    downgrades = [r["downgrade"] for r in results.values() if r.get("downgrade")]
    stable = sum(bool(r["release"] and r["release"] == r["T0"]) for r in results.values())
    if any(r["rebound"] or r.get("merge") for r in results.values()):
        advice = "存在反弹风险，建议维持"
    elif status is False:
        advice = "暂不满足解除条件，有模式预计达到降级条件" if downgrades else "暂不满足条件"
    elif status and stable > len(results)/2:
        advice = "建议研判降级或解除" if city else "建议研判解除"
    else:
        advice = "资料不足"
    return dict(observed=observed, observed_last=last, observed_trend=trend, observed_delta=delta, observed_below=status, models=results,
                excluded=[name for name in models if name not in results],earliest=min(releases,default=None),
                latest=max(releases,default=None), earliest_downgrade=min(downgrades,default=None),
                latest_downgrade=max(downgrades,default=None), advice=advice)


def _level_range(s):
    if not s or str(s).strip() in ("—","-"):
        return None
    parts = re.split(r"\s*(?:-|—|~|～|至)\s*",str(s).replace("污染","").replace("度","").strip())
    return LEVELS.index(parts[0]), LEVELS.index(parts[-1])


def _pollutants(s):
    if not s:
        return set()
    parts = s if isinstance(s,(list,tuple)) else re.split("[,，/、]",str(s))
    return {p.strip().upper().replace("PM2.5","PM25") for p in parts if p.strip() not in ("","—","-")}


def d2_period(rows, start, stop):
    """D2 步2–3。一个模式、左闭右开的时段，按有效小时平均并给各项样本数。"""
    hs = [h for h in rows if start<=h["time"]<stop]
    result = {}
    for p in ("PM25","PM10","O3_8h","O3_1h"):
        xs = [v for h in hs if (v:=number(h.get(p))) is not None]
        result[p] = dict(mean=mean(xs), n=len(xs))
    return result


def d2(models, daily_levels=None, first_day=None):
    """D2 步1–8。first_day为YYYYMMDD，默认起报次日；daily_levels为日期到级别范围的映射。"""
    selected = split_models(models)
    if not first_day:
        issue = {str(m["issue"]) for m in models.values()}
        if len(issue)!=1:
            raise ValueError("需指定统一起报或 first_day")
        first_day = (stamp(issue.pop())+DAY).strftime("%Y%m%d")
    prepared = {}
    for name in selected['included']:
        hs = grid(models[name]['hours'])
        ozone = d2_ozone_hours(hs)['values']
        prepared[name] = [dict(h,O3_8h=v) for h,v in zip(hs,ozone)]
    start = datetime.strptime(first_day,"%Y%m%d")
    rows = []
    mismatches = []
    for day in range(3):
        d = start+day*DAY
        date = d.strftime("%Y%m%d")
        for label,a,b in (("上午",6,12),("下午",12,18),("夜间",18,30)):
            lo,hi = ((d+h*HOUR).strftime("%Y%m%d%H") for h in (a,b))
            per_model = {n:d2_period(prepared[n],lo,hi) for n in selected["included"]}
            stats = {}
            for p in ("PM25","PM10","O3_8h"):
                vals = [r[p]["mean"] for r in per_model.values() if r[p]["n"]]
                if vals:
                    med = median(vals)
                    idx = iaqi(p,med)
                    if idx is not None:
                        stats[p] = dict(min=min(vals),median=med,max=max(vals),level=level(idx))
            chosen = max(stats,key=lambda p: LEVELS.index(stats[p]["level"]),default=None)
            rows.append(dict(date=date, period=label, models=per_model, stats=stats, primary=chosen,
                             **(stats[chosen] if chosen else dict(min=None,median=None,max=None,level=None))))
        observed = [LEVELS.index(r["level"]) for r in rows[-3:] if r["level"]]
        if daily_levels and date in daily_levels and len(observed)==3:
            if (min(observed),max(observed))!=_level_range(daily_levels[date]):
                mismatches.append(date)
    peak_value = max((r["median"] for r in rows if r["median"] is not None),default=None)
    return dict(rows=rows, excluded=selected["excluded"], mismatches=mismatches,
                worst=[(r["date"],r["period"]) for r in rows if peak_value is not None and r["median"]==peak_value])


def d3_model_summary(values):
    """D3/W1 同批次同目标日的可用模式 AQI，供比较人工订正前后的判断。"""
    valid = [v for value in values if (v := number(value)) is not None]
    return dict(median=median(valid) if valid else None, upper=max(valid, default=None))


def d3_change(previous, current):
    """D3 步2。AQI 中值差和区间两端级别的位移；相反方向标为区间变化。"""
    a,b = (_level_range(r["level"]) for r in (previous,current))
    delta = (float(current["fc_lo"])+float(current["fc_hi"])-float(previous["fc_lo"])-float(previous["fc_hi"]))/2
    shifts = [y-x for x,y in zip(a,b)]
    direction = "区间变化" if min(shifts)<0<max(shifts) else (
        "调高" if delta>0 else "调低" if delta<0 else "调高" if max(shifts)>0 else "调低" if min(shifts)<0 else "持平")
    return dict(midpoint_delta=delta, level_delta=shifts, significant=any(shifts) or abs(delta)>=30, direction=direction)


def d3(rows, observations=()):
    """D3 步1–5。按目标日及起报时间配对；调整方向用中值距实况的绝对误差是否缩小。"""
    by = defaultdict(list)
    obs = {r["target"]:number(r["obs_aqi"]) for r in observations}
    for r in rows:
        by[r["target"]].append(r)
    targets = {}
    for t,items in by.items():
        items = sorted(items,key=lambda r:r["issue"])
        changes = [dict(issue=b["issue"], **d3_change(a,b), reason=d3_reason(b.get("reason")))
                   for a,b in zip(items,items[1:])]
        count = sum(any(r["level_delta"]) for r in changes[-2:])
        stability = ("稳定","基本稳定","不稳定")[count] if len(items)>=3 else "样本不足"
        v = obs.get(t)
        last = items[-1]
        hit = direction_correct = None
        if v is not None:
            hit = float(last["fc_lo"])<=v<=float(last["fc_hi"])
            if len(items)>=2:
                errors = [abs((float(r["fc_lo"])+float(r["fc_hi"]))/2-v) for r in items[-2:]]
                direction_correct = errors[1]<errors[0] if errors[1]!=errors[0] else None
        targets[t] = dict(issues=items, obs_aqi=v, changes=changes, stability=stability, hit=hit,
                          direction_correct=direction_correct)
    matrix = {str(issue):{str(r['target']):dict(lo=r['fc_lo'],hi=r['fc_hi'],level=r['level'])
                         for r in rows if r['issue']==issue} for issue in sorted({r['issue'] for r in rows})}
    return dict(targets=targets,matrix=matrix,observations=obs)

def w1_row(r):
    """W1 步1–3。范围偏差=实况减最近边界，命中为零；多实况首污须全部包含。"""
    fc = _level_range(r.get("fc_level"))
    ob = _level_range(r.get("obs_level"))
    judge = None
    if fc and ob:
        judge = "偏低" if ob[0]>fc[1] else "偏高" if ob[1]<fc[0] else "正确"
    lo,hi,v = (number(r.get(k)) for k in ("fc_lo","fc_hi","obs_aqi"))
    error = None if None in (lo,hi,v) else v-min(max(lo,v),hi)
    op = _pollutants(r.get("obs_primary"))
    fp = _pollutants(r.get("fc_primary"))
    return dict(judgement=judge, range_error=error, range_hit=error==0 if error is not None else None,
                primary_hit=op<=fp if op else None, cross_level=fc[0]!=fc[1] if fc else None)


def w1_weather(rows, precip_excess=None):
    """W1 步4。降水明显偏多无卡定量阈值，传入本地毫米阈值才使用该条。"""
    reasons = []
    for r in rows:
        f,o = number(r["fc"]),number(r["obs"])
        if None in (f,o):
            continue
        if r["item"]=="wind_ms" and f-o>=1:
            reasons.append("风速报大")
        if r["item"]=="rh_pct" and o-f>=10:
            reasons.append("湿度报低")
        if r["item"]=="precip_mm":
            if f>=1 and o==0:
                reasons.append("降水报空")
            if precip_excess is not None and o>f and o-f>=precip_excess:
                reasons.append("降水清除好于预期")
    return dict(reasons=reasons)


def w1(rows, weather=(), precip_excess=None):
    """W1 步1–7。逐日核对与周汇总；有模式中位数时列出订正前后误差用于归因。"""
    days = []
    for r in rows:
        review = w1_row(r)
        reasons = w1_weather([w for w in weather if w["date"]==r["date"]],precip_excess)["reasons"]
        off = review["judgement"] in ("偏高","偏低") or bool(review["range_error"])
        med = number(r.get("model_med"))
        obs = number(r.get("obs_aqi"))
        bias = obs-med if None not in (med,obs) else None
        days.append(dict(**r, **review, reasons=(reasons or ["待查"]) if off else [], model_bias=bias))
    candidates = [d for d in days if d["judgement"] in ("偏高","偏低") or d["range_error"]]
    def distance(d):
        fc, ob = _level_range(d.get("fc_level")), _level_range(d.get("obs_level"))
        gap = max(0, fc[0]-ob[0], ob[0]-fc[1]) if fc and ob else 0
        return (abs(d["range_error"]) if d["range_error"] is not None else -1, gap)
    worst = max(sorted(candidates, key=lambda d: d["date"]),key=distance,default=None)
    return dict(days=days, counts=dict(Counter(d["judgement"] for d in days if d["judgement"])),
                primary_correct=sum(d["primary_hit"] is True for d in days),
                primary_n=sum(d["primary_hit"] is not None for d in days), worst=worst,
                diagnosis=w1_diagnosis(worst) if worst else {})


def w2_reclassification(r):
    """W2 步4。先用实测浓度，缺项时只对旧良级单一颗粒物首污反推开闭区间 (lo, hi]。"""
    a = number(r["aqi"])
    if a is None or not 50<a<=100:
        return dict(change="否" if a is not None else None)
    old = {"PM25":(35,75),"PM10":(50,150)}
    conc = {p:number(r.get(p.lower())) for p in old}
    if any(v is not None and v>BP[p][2] for p,v in conc.items()):
        return dict(change="是")
    ps = _pollutants(r.get("primary"))
    if len(ps)==1 and (p:=next(iter(ps))) in old and conc[p] is None:
        base,top = old[p]
        lo,hi = (base+(v-50)*(top-base)/50 for v in (a-1,a))
        line = BP[p][2]
        return dict(change="是" if lo>=line else "可能" if hi>line else "否", interval=[lo,hi])
    if all(v is not None for v in conc.values()):
        return dict(change='否',eligible=True)
    return dict(change=None,eligible=False)


def w2(rows, weather=()):
    """W2 步1–5。最差年默认按污染日数、最重AQI排序，并列全列。"""
    years = {}
    for year in sorted({str(r["year"]) for r in rows}):
        days = [r for r in rows if str(r["year"])==year and number(r["aqi"]) is not None]
        counts = Counter()
        prim = Counter()
        changes = {}
        for r in days:
            lv = level(number(r["aqi"]))
            counts["重及以上" if lv in ("重","严重") else lv]+=1
            prim.update(_pollutants(r.get("primary")))
            changes[r["date"]] = w2_reclassification(r)
        vals = [v["change"] for v in changes.values()]
        high = max((number(r["aqi"]) for r in days),default=None)
        met = [w for w in weather if str(w["year"])==year]
        rain = [v for w in met if (v:=number(w.get("precip_mm"))) is not None]
        years[year] = dict(counts={k:counts[k] for k in ("优","良","轻","中","重及以上")}, primary=dict(prim),
                           polluted=len(days)-counts["优"]-counts["良"], peak=high,
                           worst_days=[r for r in days if level(number(r["aqi"]))==level(high)], changes=changes,
                           additional=[vals.count("是"),vals.count("是")+vals.count("可能")],
                           wind=mean(w.get("wind_ms") for w in met), rh=mean(w.get("rh_pct") for w in met),
                           wet_days=sum(v>=0.1 for v in rain) if rain else None)
    scores = {y:(v["polluted"],v["peak"]) for y,v in years.items() if v["peak"] is not None}
    worst=[y for y,s in scores.items() if s==max(scores.values())]
    return dict(years=years, worst_years=worst,weather_comparison=w2_weather_comparison(years,worst))


def w4_ensemble(days):
    """W4 步5–6。输入同一日各模式日记录；偶数中位修约，仅两项并列各半时输出两项。"""
    valid = [r for r in days if number(r["aqi"]) is not None]
    if not valid:
        return dict(min=None,median=None,max=None,split=None,lo=None,hi=None,level=None,prim=[],votes={})
    vals = [r["aqi"] for r in valid]
    med = int(rnd(median(vals)))
    counts = Counter(p for r in valid for p in r["prim"])
    top = sorted(p for p in counts if counts[p]==max(counts.values()))
    chosen = top if len(top)<=1 or (len(top)==2 and counts[top[0]]*2==len(valid)) else []
    lo,hi = max(0,med-10),med+10
    lv = level(lo) if level(lo)==level(hi) else level(lo)+"-"+level(hi)
    return dict(min=min(vals),median=med,max=max(vals),split=max(vals)-min(vals)>50,lo=lo,hi=hi,
                level=lv, prim=chosen, votes=dict(counts), review_tie=len(top)>1 and not chosen)


def w4_segments(rows):
    """W4 步7、10–11。合并相邻同级别同首污日期，分歧日附上限级别。"""
    out = []
    for r in rows:
        if not r["level"]:
            continue
        if (out and stamp(out[-1]["end"]+"00")+DAY==stamp(r["date"]+"00")
                and (r["level"],r["prim"])==(out[-1]["level"],out[-1]["prim"])):
            s=out[-1]
            s.update(end=r["date"], lo=min(s["lo"],r["lo"]),hi=max(s["hi"],r["hi"]))
        else:
            s=dict(start=r["date"],end=r["date"],level=r["level"],prim=r["prim"],lo=r["lo"],hi=r["hi"],
                   upper=None, meteorology="光化学条件" if "O3_8h" in r["prim"] else "扩散条件")
            out.append(s)
        if r["split"]:
            s["upper"]=max(s["upper"] or 0,r["max"])
    return dict(segments=out)


def w4(models, obs=(), previous=None, provincial=None, pm10_increase=None, ratio_decrease=None):
    """W4 步1–12。previous 为日期→上次中位AQI，provincial 为日期→级别，obs 含region/city/aqi/primary。"""
    selected = split_models(models)
    matrix = {n:w4_daily(models[n]["hours"]) for n in selected["included"]}
    by = defaultdict(list)
    for series in matrix.values():
        series['days'] = series['days'][:10]
        for r in series["days"]:
            by[r["d"]].append(r)
    days = [dict(date=d,**w4_ensemble(by[d])) for d in sorted(by)[:10]]
    previous = previous or {}
    provincial = provincial or {}
    mismatches = []
    for r in days:
        d = r["date"]
        v = number(previous.get(d))
        r["change"] = r["median"]-v if None not in (r["median"],v) else None
        if r["level"] and d in provincial:
            a,b = _level_range(r["level"])
            c,e = _level_range(provincial[d])
            if a>e or c>b:
                mismatches.append(d)
    regions = {}
    for region in sorted({r["region"] for r in obs}):
        group = [r for r in obs if r["region"]==region and number(r["aqi"]) is not None]
        if group:
            vals=[number(r["aqi"]) for r in group]
            regions[region]=dict(min=min(vals),max=max(vals),highest=[r["city"] for r in group if number(r["aqi"])==max(vals)],
                                 levels=dict(Counter(level(v) for v in vals)),
                                 primary=dict(Counter(p for r in group for p in _pollutants(r.get("primary")))))
    return dict(matrix=matrix,excluded=selected["excluded"],days=days,**w4_segments(days),regions=regions,
                divergence=[r["date"] for r in days if r["split"]], province_mismatches=mismatches,
                dust=w4_dust(days,matrix,pm10_increase,ratio_decrease), overall_change=mean(r['change'] for r in days))

P5_RETURN_TOLERANCE_PCT = 25


def p5_isolated_spikes(hours):
    """筛查连续三小时的孤立 PM10 尖峰，返回需人工核实的时刻。"""
    rows = grid(hours)
    spikes = []
    for before, peak, after in zip(rows, rows[1:], rows[2:]):
        pm = [number(r.get("pm10")) for r in (before, peak, after)]
        vis_before, vis_peak = (number(r.get("visibility_km")) for r in (before, peak))
        if None in pm or vis_before is None or vis_peak is None or not 0 <= vis_before <= vis_peak:
            continue
        start, high, end = (Decimal(str(v)) for v in pm)
        if (min(start, end) > 0 and high >= 4 * max(start, end)
                and 100 * abs(end - start) <= P5_RETURN_TOLERANCE_PCT * start):
            spikes.append(peak["time"])
    return spikes


def p5_ratios(hours):
    """P5 步1–3。以每个终点向前找6小时内突升的起点，风速至少4且升高、湿度低于40且下降。"""
    out = []
    for h in grid(hours):
        v = {p:number(h.get(p)) for p in ("pm25","pm10","wind_ms","rh_pct")}
        ratio = v["pm25"]/v["pm10"] if v["pm25"] is not None and v["pm10"] and v["pm10"]>0 else None
        starts = [r for r in out[-6:] if r["pm10"] is not None and r["pm10"]>0 and
                  v["pm10"] is not None and v["pm10"]>=2*r["pm10"]]
        windy = any(v["wind_ms"] is not None and r["wind_ms"] is not None and v["wind_ms"]>=4
                    and v["wind_ms"]>r["wind_ms"] and v["rh_pct"] is not None and r["rh_pct"] is not None
                    and v["rh_pct"]<40 and v["rh_pct"]<r["rh_pct"] for r in starts)
        out.append(dict(time=h["time"], **v, ratio=ratio, starts=[r["time"] for r in starts], windy_dry=windy))
    return dict(rows=out)


def p5(hours, upstream, directions=None):
    """P5 步1–7。upstream 为 time/city/pm10，上游各城市须同一时刻值都低于150才判回落。"""
    rows = p5_ratios(hours)["rows"]
    by = defaultdict(dict)
    for u in upstream:
        by[u["city"]][u["time"]]=number(u.get("pm10"))
    first = next((r["time"] for r in rows if (r["pm10"] or 0)>250),None)
    leads = {}
    for city,series in by.items():
        t = min((t for t,v in series.items() if v is not None and v>250),default=None)
        leads[city] = dict(time=t, lead_hours=(stamp(first)-stamp(t))/HOUR if first and t else None,
                           direction=(directions or {}).get(city))
    surge = [r for r in rows if r["starts"]]
    flags = dict(surge=bool(surge), low_ratio=any(r["ratio"] is not None and r["ratio"]<0.3 for r in surge),
                 upstream_first=any((r["lead_hours"] or 0)>0 for r in leads.values()),
                 windy_dry=any(r["windy_dry"] for r in surge))
    improvement = None
    for prev,r in zip(rows,rows[1:]):
        if (surge and r["time"]>surge[0]["time"] and None not in (r["pm10"],prev["pm10"],r["wind_ms"])
                and r["pm10"]<prev["pm10"] and r["wind_ms"]<3 and by and
                all((x:=s.get(r["time"])) is not None and x<150 for s in by.values())):
            improvement=r["time"]
            break
    score=sum(flags.values())
    return dict(rows=rows,local_first=first,upstream=leads,evidence=flags,count=score,improvement=improvement,
                judgement="沙尘影响" if score>=3 else "可能受沙尘影响，待核实" if score==2 else "不像沙尘")


def m2_row(row):
    """总站预报字〔2020〕549 号附件 1 第五节，按预报中值浮动后判定。"""
    lo, hi, obs = (number(row.get(k)) for k in ("fc_lo", "fc_hi", "obs_aqi"))
    lower = upper = judgement = range_hit = error = None
    if lo is not None and hi is not None:
        if lo < 0 or lo > hi:
            raise ValueError("预报 AQI 范围无效")
        mid = (Decimal(str(lo)) + Decimal(str(hi))) / 2
        spread = Decimal(10) if mid <= 50 else mid / 5
        lower, upper = max(0, math.ceil(mid - spread)), math.ceil(mid + spread)
        if obs is not None:
            error = obs - min(max(obs, lower), upper)
            range_hit = error == 0
            actual = LEVELS.index(level(obs))
            judgement = ("偏低" if actual > LEVELS.index(level(upper)) else
                         "偏高" if actual < LEVELS.index(level(lower)) else "正确")
    actual_primary = _pollutants(row.get("obs_primary"))
    primary_hit = None
    if obs is not None and obs > 50 and actual_primary:
        primary_hit = bool(actual_primary & _pollutants(row.get("fc_primary")))
    published = _level_range(row.get("fc_level"))
    return dict(assessment_lo=lower, assessment_hi=upper, judgement=judgement,
                published_exceeds=(lo < lower or hi > upper) if lower is not None else None,
                range_hit=range_hit, range_error=error, primary_hit=primary_hit,
                cross_level=published[0]!=published[1] if published else None)


def m2_group(rows):
    """M2 步1–6。百分率以0–100表示，各指标附有效分母；优级天跳过首污。"""
    checked = [m2_row(r) for r in rows]
    def rate(key, success):
        valid=[r[key] for r in checked if r[key] is not None]
        return dict(n=len(valid),pct=100*sum(v==success for v in valid)/len(valid) if valid else None)
    range_misses = {label: {"偏高": 0, "偏低": 0} for label in ("优良日", "污染日")}
    for row, assessment in zip(rows, checked):
        error = assessment["range_error"]
        if error is not None and error != 0:
            label = "污染日" if number(row["obs_aqi"]) > 100 else "优良日"
            range_misses[label]["偏低" if error > 0 else "偏高"] += 1
    return dict(N=len(rows), range_misses=range_misses,
                published_exceeds=sum(r["published_exceeds"] is True for r in checked),
                level=rate("judgement","正确"),aqi=rate("range_hit",True),primary=rate("primary_hit",True),
                high=rate("judgement","偏高"),low=rate("judgement","偏低"),cross=rate("cross_level",True),judgements=checked)


def m2(rows):
    """M2 步1、4–7。按附件1第五节分24/48/72小时统计，污染时段为AQI>100。"""
    by = {h:[] for h in (24,48,72)}
    for r in rows:
        by[int(r["lead_h"])].append(r)
    groups = {}
    for h,items in by.items():
        polluted = m2_group([r for r in items if (number(r.get("obs_aqi")) or 0)>100])
        polluted["insufficient"]=polluted["N"]<5
        groups[str(h)] = dict(all=m2_group(items),polluted=polluted)
    return dict(groups=groups,cross=m2_group(rows)["cross"])


def m3_metrics(rows, pollutant):
    """M3 步1–5、7。成对有效日期计数；分母为零或常量序列时相应指标为null。"""
    pairs = {}
    for r in rows:
        a,b=number(r["fc"]),number(r["obs"])
        if None not in (a,b):
            if r["date"] in pairs:
                raise ValueError("模式、污染物、日期重复")
            pairs[r["date"]]=(a,b)
    n=len(pairs)
    if not n:
        return dict(N=0,insufficient=True,nmb=None,rmse=None,r=None,hit=None,polluted=None,bias=None)
    f,o = zip(*pairs.values())
    errors=[a-b for a,b in pairs.values()]
    nmb=100*math.fsum(errors)/math.fsum(o) if math.fsum(o) else None
    fbar,obar=mean(f),mean(o)
    div=math.sqrt(math.fsum((a-fbar)**2 for a in f)*math.fsum((b-obar)**2 for b in o))
    corr=math.fsum((a-fbar)*(b-obar) for a,b in pairs.values())/div if div else None
    bias=None
    if pollutant=="PM25" and n>=7 and nmb is not None:
        bias="系统偏高" if nmb>20 else "系统偏低" if nmb< -20 else "无明显系统偏差"
    return dict(N=n,insufficient=n<7,nmb=nmb,rmse=math.sqrt(mean(e*e for e in errors)),r=corr,
                hit=100*sum(level(a)==level(b) for a,b in pairs.values())/n if pollutant=="AQI" else None,
                polluted=sum(v>100 for v in o) if pollutant=="AQI" else None,bias=bias)


def m3(rows):
    """M3 步5–7。AQI命中率距最高不足5个百分点的候选按RMSE选，完全并列全列。"""
    grouped=defaultdict(lambda:defaultdict(list))
    for r in rows:
        grouped[r["pollutant"]][r["model"]].append(r)
    metrics={}
    reference={}
    for p,models in grouped.items():
        metrics[p]={n:m3_metrics(rs,p) for n,rs in models.items()}
        candidates={n:r for n,r in metrics[p].items() if not r["insufficient"]}
        if p=="AQI" and candidates:
            best=max(r["hit"] for r in candidates.values())
            candidates={n:r for n,r in candidates.items() if best-r["hit"]<5}
        lowest=min((r["rmse"] for r in candidates.values()),default=None)
        reference[p]=sorted(n for n,r in candidates.items() if r["rmse"]==lowest)
    return dict(metrics=metrics,reference=reference,
                no_polluted=[n for n,r in metrics.get("AQI",{}).items() if r["polluted"]==0])


def _day(d):
    return datetime.strptime(str(d).replace("-",""),"%Y%m%d")


def m1_processes(forecast):
    """M1 步6。forecast 行为 date(YYYYMMDD)/pm25；只跨1个有实测/预报的清洁日合并。"""
    days=sorted((_day(r["date"]),number(r["pm25"])) for r in forecast)
    if len({d for d,v in days})!=len(days):
        raise ValueError("逐日预报日期重复")
    if not days:
        return dict(near=[],extended={},count=0,missing=[])
    known=dict(days)
    episodes=[]
    for d,v in days:
        if v is None or v<=60:
            continue
        if episodes and (d-episodes[-1][1]==DAY or
                         (d-episodes[-1][1]==2*DAY and known.get(d-DAY) is not None)):
            episodes[-1][1]=d
        else:
            episodes.append([d,d])
    cutoff=days[0][0]+9*DAY
    near=[]
    extended=Counter()
    for a,b in episodes:
        if a<=cutoff:
            near.append(dict(start=a.strftime("%Y%m%d"),end=min(b,cutoff).strftime("%Y%m%d"),continues=b>cutoff))
        else:
            label=("上旬","中旬","下旬")[min((a.day-1)//10,2)]
            extended[a.strftime("%Y%m")+label]+=1
    missing_days=[]
    d=days[0][0]
    while d<=days[-1][0]:
        if known.get(d) is None:
            missing_days.append(d.strftime("%Y%m%d"))
        d+=DAY
    return dict(near=near,extended=dict(extended),count=len(episodes),missing=missing_days)


def m1_target(observed, last_year, forecast, target_pm25, *, closed_period=False):
    """M1 步1–5。三个列表为每日浓度，日期须完整；缺测保留日数，无法闭合的总量不估填。"""
    observed,last_year,forecast=([number(v) for v in vs] for vs in (observed,last_year,forecast))
    n1,n2=len(observed),len(forecast)
    n=n1+n2
    total=math.fsum(observed) if None not in observed else None
    cap=rnd((float(target_pm25)*n-total)/n2) if total is not None and n2 else None
    f=mean(forecast) if None not in forecast else None
    baseline=mean(last_year) if None not in last_year else None
    scenarios=m1_scenarios(total,n1,n2,f,baseline)
    for scenario in scenarios.values():
        scenario["meets"] = scenario["mean"] <= float(target_pm25) if scenario["mean"] is not None else None
    judgement=None
    if closed_period and n2 == 0 and n1 and total is not None:
        judgement = "已完成" if total/n1 <= float(target_pm25) else "未完成"
    elif n2 and scenarios["偏差"]["mean"] is not None:
        judgement=("大概率完成" if scenarios["偏差"]["mean"]<=float(target_pm25) else "完成难度大"
                   if scenarios["中性"]["mean"]>float(target_pm25) else "需重点盯住剩余的过程")
    return dict(n1=n1,n2=n2,N=n,sum=total,observed_mean=total/n1 if n1 and total is not None else None,
                cap=cap,F=f,baseline=baseline,scenarios=scenarios,judgement=judgement)


def m1(observed_current=None, observed_previous=None, forecast=None, target_pm25=None, period=None, *, history=None, as_of=None, **archived):
    """history 为逐日历史实况。仅在最后一个预报日期之后，用前三年同月日补全。"""
    if archived:
        names = sorted(archived)
        if (len(names) != 2 or any(not re.fullmatch(r"observed_\d{4}", key) for key in names)
                or int(names[1][-4:]) != int(names[0][-4:]) + 1
                or observed_current is not None or observed_previous is not None):
            raise TypeError("年度实况需要本年、上年各一份")
        observed_previous, observed_current = (archived[key] for key in names)
    if any(value is None for value in (observed_current, observed_previous, forecast, target_pm25)):
        raise TypeError("缺少本年实况、上年实况、预报或目标")
    if (history is not None or as_of is not None) and period is None:
        raise ValueError("使用截至日或近三年同期参考值须给定完整考核时段")
    def with_year(rows, year):
        result=[]
        for r in rows:
            date=str(r['date']).replace('-','').replace('/','')
            if len(date)<=4:
                date=str(year)+date.zfill(4)
            result.append(dict(r,date=date))
        return result
    def series(rows):
        if not rows:
            return []
        by={_day(r["date"]):r["pm25"] for r in rows}
        if len(by)!=len(rows):
            raise ValueError("日期重复")
        return [by.get(min(by)+i*DAY) for i in range((max(by)-min(by)).days+1)]
    if period is not None:
        parts = re.fullmatch(r"(\d{4}-\d{2}-\d{2}|\d{8}|\d{4})\s*(?:-|至|~|–)\s*(\d{4}-\d{2}-\d{2}|\d{8}|\d{4})", period) if isinstance(period, str) else None
        bounds = parts.groups() if parts else period
        if not isinstance(bounds, (tuple, list)) or len(bounds) != 2:
            raise ValueError("时段格式应为 1101-1130 或一对起止日期")
        start, end = [_day(r["date"]) for r in with_year([dict(date=v) for v in bounds], 2054)]
        if end < start:
            raise ValueError("时段结束日期早于开始日期")
        dates = [(start+i*DAY).strftime("%Y%m%d") for i in range((end-start).days+1)]
        def by_date(rows):
            values = {r["date"]: number(r["pm25"]) for r in rows}
            if len(values) != len(rows):
                raise ValueError("日期重复")
            return values
        obs = by_date(with_year(observed_current, start.year))
        fc = by_date(with_year(forecast, start.year))
        prev = by_date(with_year(observed_previous, start.year-1))
        cutoff = max((d for d in obs if d in dates), default="")
        if as_of is not None:
            cutoff = _day(as_of).strftime("%Y%m%d")
            if any(d in obs and d > cutoff for d in dates):
                raise ValueError("实况日期晚于截至日")
        if any(d <= cutoff and d in fc for d in dates):
            raise ValueError("已过时段和剩余时段重叠")
        observed_days = [d for d in dates if d <= cutoff]
        future_days = [d for d in dates if d > cutoff]
        forecast_end = max((d for d in future_days if d in fc), default=cutoff)
        forecast_days = [d for d in future_days if d <= forecast_end]
        reference = {}
        if history is not None:
            past = by_date(with_year(history, start.year-1))
            for d in future_days:
                if d > forecast_end:
                    year = int(d[:4])
                    reference[d] = mean((past.get(f"{y}{d[4:]}") for y in range(year-3, year)), 3)
        remaining = fc | reference
        # 按自然日展开去年同期；整月比较取两年各自的月末。
        prev_start_last = calendar.monthrange(start.year-1, start.month)[1]
        prev_start = start.replace(year=start.year-1, day=min(start.day, prev_start_last))
        def previous_end_date(d):
            last = calendar.monthrange(d.year-1, d.month)[1]
            day = last if d.day == calendar.monthrange(d.year, d.month)[1] else min(d.day, last)
            return d.replace(year=d.year-1, day=day)
        prev_end = previous_end_date(end)
        previous_days = [(prev_start+i*DAY).strftime("%Y%m%d") for i in range((prev_end-prev_start).days+1)]
        missing_dates = [d for d in dates if (obs if d <= cutoff else remaining).get(d) is None]
        missing_previous = [d for d in previous_days if prev.get(d) is None]
        result = m1_target([obs.get(d) for d in observed_days], [prev.get(d) for d in previous_days],
                           [remaining.get(d) for d in future_days], target_pm25, closed_period=not future_days)
        if missing_dates or missing_previous:
            result["judgement"] = None
            for scenario in result["scenarios"].values():
                scenario["meets"] = None
        # 完整年度用于情景同比；截至实况末日的去年同期单独计算（含去年实际的闰日）。
        elapsed_end = previous_end_date(_day(observed_days[-1])).strftime("%Y%m%d") if observed_days else ""
        previous_elapsed = [d for d in previous_days if d <= elapsed_end]
        prev_mean = mean((prev.get(d) for d in previous_elapsed), len(previous_elapsed)) if previous_elapsed else None
        change = (100*(result["observed_mean"]-prev_mean)/prev_mean
                  if result["observed_mean"] is not None and prev_mean else None)
        process_days = forecast_days if history is not None else future_days
        processes = m1_processes([dict(date=d, pm25=fc.get(d)) for d in process_days])
        if future_days and history is not None and not any(fc.get(d) is not None for d in forecast_days):
            processes["count"] = None
        return dict(period=period, **result, missing_dates=missing_dates, missing_previous=missing_previous,
                    previous_elapsed_mean=prev_mean, observed_change_pct=change, reference=reference,
                    processes=processes)
    observed_current=with_year(observed_current,2054)
    observed_previous=with_year(observed_previous,2053)
    forecast=with_year(forecast,2054)
    if observed_current and forecast:
        end=max(_day(r['date']) for r in observed_current)
        start=min(_day(r['date']) for r in forecast)
        if start != end+DAY:
            raise ValueError('已过时段和剩余时段应逐日衔接；缺测日期请显式传入 null')
    return dict(period=period, **m1_target(series(observed_current),series(observed_previous),series(forecast),target_pm25),
                processes=m1_processes(forecast))


def w3(rows):
    """W3 步1–5。逐日数已知信号、判档、标相邻自然日转折，并合并连续同档时段。"""
    days, segments = [], []
    prev_date = prev_grade = None
    for row in sorted(rows, key=lambda r: r["date"]):
        date = datetime.fromisoformat(row["date"])
        if prev_date == date:
            raise ValueError("逐日要素中日期重复")
        wind, rh, pbl, rain, dt = (number(row.get(k)) for k in
                                    ("wind_ms", "rh_pct", "pblh_m", "precip_mm", "dt24_c"))
        rain = rain if rain is not None and rain >= 0 else None
        bad = sum((wind is not None and wind < 2,
                   rh is not None and rh > 70 and rain is not None and rain < 1,
                   pbl is not None and pbl < 500))
        good = sum((wind is not None and wind > 3, rain is not None and rain >= 5,
                    dt is not None and dt <= -3))
        grade = "较差" if bad >= 2 else "较好" if good and not bad else "一般"
        if all(v is None for v in (wind, rh, pbl, rain, dt)):
            grade = "缺报"
        adjacent = prev_date is not None and date - prev_date == DAY
        mark = ""
        if adjacent and grade == "较差" and prev_grade != "缺报":
            mark = "持续转差" if prev_grade == grade else "转差"
        elif adjacent and prev_grade == "较差" and grade == "较好":
            mark = "转折"
        system = row.get("system") or "主导系统待预报员填写"
        days.append(dict(row, precip_mm=rain, system=system, bad=bad, good=good, grade=grade, mark=mark))
        if adjacent and prev_grade == grade:
            segments[-1]["end"] = row["date"]
            if system not in segments[-1]["systems"]:
                segments[-1]["systems"].append(system)
        else:
            segments.append(dict(start=row["date"], end=row["date"], grade=grade, systems=[system]))
        prev_date, prev_grade = date, grade
    return dict(days=days, segments=segments)


def w3_weather_days(by_date, dates):
    """W3 步2–5。只取同一批次相邻自然日日均温的差，展开完整目标日。"""
    rows = []
    for day in dates:
        row = dict(by_date.get(day, {}), date=day)
        yesterday = (datetime.fromisoformat(day).date()-DAY).isoformat()
        temps = [by_date.get(d, {}).get("temp_c") for d in (yesterday, day)]
        row["dt24_c"] = float(Decimal(str(temps[1])) - Decimal(str(temps[0]))) if None not in temps else None
        rows.append(row)
    return w3(rows)


def w3_events(r):
    """W3 步1–4。按提示词风、雨、降温阈值和日判档提取节点。"""
    signals = []
    for label, field, rule in [("风速超过 3 m/s", "wind_ms", lambda x: x > 3),
                               ("明显降温", "dt24_c", lambda x: x <= -3),
                               ("明显降水", "precip_mm", lambda x: x >= 5),
                               ("弱降水", "precip_mm", lambda x: 0 < x < 5)]:
        if r.get(field) is not None and rule(r[field]):
            signals.append(label)
    if r["grade"] == "较差":
        signals.append("扩散较差")
    return signals


def w3_nodes(forecasts):
    """W3 节点复核。用最近几次起报的同一目标日检查同类信号。"""
    nodes = []
    for i, r in enumerate(forecasts[-1]["days"]):
        for event in w3_events(r):
            history = []
            for forecast in forecasts:
                other = forecast["days"][i]
                history.append(None if other["grade"] == "缺报" else event in w3_events(other))
            node = dict(date=r["date"], event=event, history=history)
            if event in ("弱降水", "明显降水"):
                node["rain_history"] = [f["days"][i].get("precip_mm") for f in forecasts]
            nodes.append(node)
    return nodes


def w3_hourly_stat(values, precipitation=False):
    """W3 实况对照。按目标自然日 24 个整点，降水累计，其余要素取均值。"""
    values = [number(v) for v in values]
    if len(values) != 24 or None in values:
        return None
    return float(sum(Decimal(str(v)) for v in values)) if precipitation else mean(values)


def p4(rows, trajectory=(), city_rows=(), home=None, winds=None, bearings=None):
    """P4 省级步1–3、6／地市步5。单日单受体；按同一合计求地区、类别及行业占比。"""
    groups, regions, sectors = defaultdict(Decimal), defaultdict(Decimal), defaultdict(Decimal)
    for r in rows:
        for sector, value in r["sectors"].items():
            v = number(value)
            if v is None or v < 0:
                raise ValueError("源解析行业贡献缺失或无效")
            v = Decimal(str(value))
            groups[r["group"]] += v
            regions[r["region"]] += v
            sectors[sector] += v
    total = sum(sectors.values())
    def shares(values):
        return {k: rnd(100*v/total, 2) if total else None
                for k,v in sorted(values.items(), key=lambda item: -item[1])}
    names = ("本地", "省内其他", "外省", "其他及初始场")
    if set(groups) - set(names):
        raise ValueError("来源分组无法识别")
    transport = total > 0 and (groups["外省"] * 10 > 3 * total or groups["省内其他"] > groups["本地"])
    result = dict(total=float(total), groups=shares({k:groups[k] for k in names}), regions=shares(regions),
                  sectors=shares(sectors), transport=transport)
    if trajectory:
        result["trajectory"] = p4_trajectory(trajectory)
    if city_rows:
        result["cities"] = p4_cities(city_rows, home, winds or {}, bearings or {})
    return result


def p4_trajectory(rows):
    """P4 省级步4–5、地市步5。以起点为参照，给出大圆距离、初始方位供核对。"""
    points = {r["hour"]:r for r in rows}
    start = points[0]
    lat1, lon1 = map(math.radians,(start["lat"],start["lon"]))
    directions = "北 北东北 东北 东东北 东 东东南 东南 南东南 南 南西南 西南 西西南 西 西西北 西北 北西北".split()
    result = []
    for hour in (-12,-24,-48):
        if hour not in points:
            continue
        point = points[hour]
        lat2, lon2 = map(math.radians,(point["lat"],point["lon"]))
        dl = lon2-lon1
        a = math.sin((lat2-lat1)/2)**2 + math.cos(lat1)*math.cos(lat2)*math.sin(dl/2)**2
        distance = 2*6371*math.asin(math.sqrt(min(1,a)))
        bearing = math.degrees(math.atan2(math.sin(dl)*math.cos(lat2),
                               math.cos(lat1)*math.sin(lat2)-math.sin(lat1)*math.cos(lat2)*math.cos(dl)))
        result.append(dict(hour=hour, km=int(rnd(distance)),
                           direction=directions[int((bearing+11.25)%360//22.5)] if distance else None))
    return result


def p4_cities(rows, home, winds, bearings):
    """P4 地市步1–4、6。AQI>100 同小时重合、首次越线与相对时差、同期主导风向。"""
    series = defaultdict(dict)
    for r in rows:
        if r["time"] in series[r["city"]]:
            raise ValueError("城市实况时次重复")
        series[r["city"]][r["time"]] = number(r["aqi"])
    if not series.get(home):
        raise ValueError("缺少本市实况")
    first_hour = min(t for by in series.values() for t in by)
    above = {city:{t for t,a in by.items() if a is not None and a > 100}
             for city,by in series.items()}
    first = {city:min(times, default=None) for city,times in above.items()}
    def onset(city):
        t = first[city]
        if t is None or t == first_hour:
            return None
        prev = series[city].get((stamp(t)-HOUR).strftime("%Y%m%d%H"))
        return stamp(t) if prev is not None and prev <= 100 else None
    lag = {city:int((onset(city)-onset(home))/HOUR) if onset(home) and onset(city) else None
           for city in series}
    counts = Counter(winds[t] for t in sorted(above[home]) if winds.get(t))
    dominant = [d for d,n in sorted(counts.items()) if n == max(counts.values())]
    upstream = [c for c,d in bearings.items() if len(dominant) == 1 and d == dominant[0]]
    overlap = {c:len(ts & above[home]) for c,ts in above.items() if c != home}
    leaders = [c for c in upstream if lag.get(c) is not None and lag[c] <= -3]
    return dict(first=first, lag=lag, overlap=overlap, dominant=dominant, wind_counts=dict(counts),
                upstream=upstream, leaders=leaders, first_hour=first_hour, home_hours=len(above[home]))


CARD_FUNCTIONS = {"W3": w3, "P4": p4, "D2": d2, "D3": d3, "W1": w1, "W2": w2, "W4": w4, "P1": p1, "P2": p2,
                  "P3": p3, "P5": p5, "M1": m1, "M2": m2, "M3": m3}


def compare_answer(expected, answer):
    """逐字段核对两份 JSON。列表按顺序、字典按键；数值容差1e-9，缺键、多键和类型错误单独列出。"""
    differences = []
    def compare(a, b, path):
        if isinstance(a,dict) and isinstance(b,dict):
            for k in sorted(a.keys() | b.keys()):
                if k not in a or k not in b:
                    differences.append(dict(path=path+[k], error="多余字段" if k not in a else "缺少字段"))
                else:
                    compare(a[k],b[k],path+[k])
        elif isinstance(a,(list,tuple)) and isinstance(b,(list,tuple)):
            if len(a)!=len(b):
                differences.append(dict(path=path,error="长度不同", expected=len(a),actual=len(b)))
            for i,(x,y) in enumerate(zip(a,b)):
                compare(x,y,path+[i])
        elif type(a) in (float,int) and type(b) in (float,int):
            if not math.isclose(a,b,rel_tol=0,abs_tol=1e-9):
                differences.append(dict(path=path,expected=a,actual=b))
        elif a!=b or type(a)!=type(b):
            differences.append(dict(path=path,expected=a,actual=b))
    # JSON 将所有对象键序列化为字符串，例如数字目标日或预报时效。
    compare(json.loads(json.dumps(expected,allow_nan=False)), answer, [])
    return dict(match=not differences,differences=differences)

def w1_diagnosis(day):
    """W1 步7。比较模式与人工中值的误差，五类原因逐项返回判定及证据。"""
    missing = {"气象预报偏差": "缺少支持归因的同期气象预报与实况对照",
               "排放异常": "缺少当日排放活动及管控执行记录",
               "区域传输": "缺少支持归因的上风向浓度与风场对照",
               "模式系统性偏差": "判别系统偏差需要连续多日的同模式评估",
               "人工订正偏差": "缺少可配对的模式中位数、人工范围或实况"}
    result = {k:dict(judgement="无法判断", evidence=v) for k,v in missing.items()}
    if day["reasons"] and day["reasons"]!=["待查"]:
        result["气象预报偏差"]=dict(judgement="是",evidence=day["reasons"])
    lo,hi,obs=(number(day.get(k)) for k in ("fc_lo","fc_hi","obs_aqi"))
    if None not in (lo,hi,obs,day["model_bias"]):
        error=obs-(lo+hi)/2
        result["人工订正偏差"]=dict(judgement="是" if abs(error)>abs(day["model_bias"]) else "否",
                                   evidence=dict(model_bias=day["model_bias"],forecast_midpoint_bias=error))
    return result


def w4_dust(rows, matrix, pm10_increase=None, ratio_decrease=None):
    """W4 步7、11。与相邻两天比较各模式中位浓度及比值；给定两个本地差值阈值才触发人工核实。"""
    by=defaultdict(list)
    for series in matrix.values():
        for d in series["days"]:
            fine,coarse=(number(d["conc"].get(p)) for p in ("PM25","PM10"))
            if fine is not None and coarse is not None and coarse>0:
                by[d["d"]].append((coarse,fine/coarse))
    result={}
    for left,r,right in zip(rows,rows[1:],rows[2:]):
        dates=[x["date"] for x in (left,r,right)]
        if not all(by.get(d) for d in dates) or any(stamp(b+"00")-stamp(a+"00")!=DAY for a,b in zip(dates,dates[1:])):
            continue
        coarse=[median(x for x,_ in by[d]) for d in dates]
        ratio=[median(y for _,y in by[d]) for d in dates]
        rise=coarse[1]-max(coarse[0],coarse[2])
        drop=min(ratio[0],ratio[2])-ratio[1]
        if rise>0 and drop>0:
            result[r["date"]]=dict(pm10_rise=rise,ratio_drop=drop,
                                  flag=rise>=pm10_increase and drop>=ratio_decrease
                                  if None not in (pm10_increase,ratio_decrease) else None)
    return result


def d3_reason(note):
    """D3 步5。分类可辨识的会商证据，保留原话；无明确依据时留给预报员。"""
    text=note or ""
    keys={"气象预报调整":("气象","天气预报","降水","冷空气","风速","湿度","扩散条件"),
          "模式结果变化":("模式","集合预报"),"实况与预想不同":("实况","监测")}
    return dict(note=text or "原因待预报员填写",categories=[k for k,terms in keys.items() if any(s in text for s in terms)])


def w2_weather_comparison(years, worst_years):
    """W2 步3。最差年份分别与其他年份对照，缺值保留未知。"""
    result={}
    for year in worst_years:
        result[year]={}
        for other,y in years.items():
            if other==year:
                continue
            values={}
            for field in ("wind","rh","wet_days"):
                a,b=years[year][field],y[field]
                values[field]=a-b if None not in (a,b) else None
            result[year][other]=values
    return result

def p2_city(hours, method="roll24"):
    """P2 地市步2–6。输出单模式逐小时颗粒物分指数、AQI和预警判定。"""
    hourly = p2_hourly(hours, method)
    return dict(**p2_city_counts(hourly["values"]),hourly=hourly)


def m1_scenarios(total, n1, n2, forecast_mean, baseline):
    """M1 步3、5。0.85/1/1.15作用于剩余预测均值，然后按剩余天数加权。"""
    out={}
    for name,factor in (("偏好",0.85),("中性",1),("偏差",1.15)):
        future=forecast_mean*factor if forecast_mean is not None else None
        average=(total+future*n2)/(n1+n2) if total is not None and future is not None and n1+n2 else None
        if n2 == 0 and n1 and total is not None:
            average = total/n1
        change=100*(average-baseline)/baseline if average is not None and baseline else None
        out[name]=dict(remaining_mean=future,mean=average,change_pct=change)
    return out


def d2_ozone_hours(hours):
    """D2 步3、5 与 W4 步2。校验已有8小时产品；没有产品列时由1小时浓度重算。"""
    rows = grid(hours)
    raw_present = any("O3_1h" in h for h in hours)
    product_present = any("O3_8h" in h for h in hours)
    window = rolling(rows,"O3_1h",8)
    values = []
    for h,v in zip(rows,window["values"]):
        product = number(h.get("O3_8h")) if product_present else v
        values.append(None if raw_present and v is None else product)
    return dict(times=window["times"], values=values,
                invalid_windows=window["missing"] if raw_present else [])

# ---------- 读城市日均实况 ----------
SAMPLE_CITIES = [("C001", "样板城市"), ("C004", "邻市丙"), ("C005", "邻市丁"), ("C002", "邻市甲"), ("C006", "邻市戊"), ("C003", "邻市乙"),
             ("C010", "邻市壬"), ("C017", "上游城市六"), ("C007", "邻市己"), ("C016", "上游城市五"), ("C008", "邻市庚"), ("C009", "邻市辛")]

def read_table(path):
    if path.lower().endswith(".csv"):
        with open(path, encoding="utf-8-sig") as f: return list(csv.DictReader(f))
    import openpyxl
    ws = openpyxl.load_workbook(path, read_only=True).worksheets[0]
    rows = list(ws.iter_rows(values_only=True))
    return [dict(zip(rows[0], r)) for r in rows[1:]]

def city_day(path, date=None, rules=None):
    rows = read_table(path)
    norm = lambda v: v.strftime("%Y%m%d") if isinstance(v, datetime) else re.sub(r"\D", "", str(v))[:8]
    for r in rows:
        stamp = norm(r["monitordate"])
        r["_d"] = rules.stamp(stamp) if rules else stamp
        if rules:
            r["citycode"] = rules.terms.get(str(r["citycode"]), r["citycode"])
    date = date or max(r["_d"] for r in rows)
    by = {str(r["citycode"]): r for r in rows if r["_d"] == date}
    out = []
    for code, name in SAMPLE_CITIES:
        r = by.get(code)
        if r is None: raise SystemExit("实况表中缺少 %s %s 在 %s 的记录" % (code, name, date))
        out.append(dict(c=code, n=name, pm25=int(r["pm25_24h"]), pm10=int(r["pm10_24h"]), no2=int(r["no2_24h"]), o3=int(r["o3_8h_max"]),
                        aqi=int(r["aqi"]), p=r["primary_pollutant"], lv=r["aqi_level"], t=str(r.get("citytype", ""))))
    return dict(date=date, cities=out)

def dump(obj, path):
    with open(path, "w", encoding="utf-8", newline="\n") as f: json.dump(obj, f, ensure_ascii=False)
    print("写出", path)

def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    group = ap.add_mutually_exclusive_group(required=True)
    group.add_argument("--forecast")
    group.add_argument("--card", choices=sorted(CARD_FUNCTIONS), type=str.upper, help="生成该卡标准答案或与 --answer 对照")
    ap.add_argument("--input", help="卡片输入 JSON，字段与对应卡函数的参数同名")
    ap.add_argument("--answer", help="待核对的模型输出 JSON，可用 --field 仅核对指定结果")
    ap.add_argument("--field", action="append", default=[], help="只核对一个顶层字段，可重复使用")
    ap.add_argument("--obs")
    ap.add_argument("--obs-date")
    ap.add_argument("--out", default=os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src", "data"))
    a = ap.parse_args()
    if a.card:
        if not a.input:
            ap.error("--card 需要 --input")
        with open(a.input, encoding="utf-8-sig") as f:
            expected = CARD_FUNCTIONS[a.card](**json.load(f))
        expected = json.loads(json.dumps(expected, allow_nan=False))
        if a.field:
            expected = {k:expected[k] for k in a.field}
        if a.answer:
            with open(a.answer, encoding="utf-8-sig") as f:
                report = compare_answer(expected,json.load(f))
            print(json.dumps(report, ensure_ascii=False))
            raise SystemExit(0 if report["match"] else 1)
        print(json.dumps(expected, ensure_ascii=False, allow_nan=False))
        return
    os.makedirs(a.out, exist_ok=True)
    if __package__:
        from . import sample_input
    else:
        import sample_input
    from pathlib import Path
    rules = sample_input.mapping(Path(a.forecast))
    models = sample_input.public_models(read_models(a.forecast), rules)
    if not models: raise SystemExit("在 %s 下没有找到预报文件" % a.forecast)
    issues = {m["issue"] for m in models.values()}
    if len(issues) > 1: print("注意：各模式起报时间不一致 %s，不宜放进同一张矩阵比较" % sorted(issues))
    dump({n: dict(station=m["station"], days=daily(m)[:10]) for n, m in models.items()}, os.path.join(a.out, "models_daily.json"))
    summaries = {n:hourly_pm25(m) for n,m in models.items()}
    dump({n:r for n,r in summaries.items() if r["imax"] is not None}, os.path.join(a.out, "models_hourly.json"))
    if a.obs: dump(city_day(a.obs, rules.stamp(a.obs_date) if a.obs_date else None, rules), os.path.join(a.out, "obs_cities.json"))

if __name__ == "__main__":
    main()
