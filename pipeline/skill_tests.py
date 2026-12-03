"""生成样板城市多模型盲测题。站点根目录运行 python pipeline/skill_tests.py [--root 样板城市] [--out 技能测试]。

输入使用与页面不同时段的样板城市资料；外部题库内的 README.md 和 answer.* 供评分人使用。
"""
import argparse
import csv
import json
import re
import shutil
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory

if __package__:
    from . import sample_input
    from . import compute as c, sample_archive as archive, sample_models as models, sample_obs as obs
else:
    import sample_input
    import compute as c
    import sample_archive as archive
    import sample_models as models
    import sample_obs as obs


REPO = Path(__file__).resolve().parents[1]
CARDS = "D1 D2 D3 W1 W2 W4 P1 P2 P3 P5 M1 M2 M3".split()
ISSUE = "2054112620"
RELEASE_ISSUE = "2054020320"
WEEK = ("2054-11-21", "2054-11-27")
PERIOD = {
    "D1": "11-24 21 时至 11-26 20 时",
    "D2": "11-26 20 时起报，11-27 上午至 11-30 05 时",
    "D3": "目标日 11-21 至 11-27，逐次起报；同期模式比较目标日 11-24",
    "W1": "11-21 至 11-27",
    "W2": "2051、2052、2053 年各 12-01 至 12-10",
    "W4": "11-26 20 时起报，11-27 至 12-06，回顾 11-25",
    "P1": "11-26 20 时起报，11-27 至 12-03，实况截至起报",
    "P2": "11-26 20 时起报，11-27 至 12-03",
    "P3": "02-03 20 时起报，实况 01-30 21 时至 02-03 20 时，02-04 起预报 72 小时（市级另查七天）",
    "P5": "02-19 00 时至 02-25 23 时",
    "M1": "2053 年 1–11 月实况，估算全年；39 为练习用目标",
    "M2": "11-01 至 11-30，24、48、72 小时",
    "M3": "11-16 至 11-30，目标日前一日 20 时起报",
}
PAGE = {
    "D1": "01-22 至 01-24", "D2": "01-22 起报", "D3": "01-23 至 01-25",
    "W1": "01-26 至 02-01 和 11-14 至 11-20", "W2": "历年 11-14 至 11-23",
    "W4": "01-22 起报", "P1": "01-22 起报", "P2": "01-22 起报", "P3": "12-01 起报",
    "P5": "2053-04-10 至 04-14", "M1": "2054 年度，截至 12-01", "M2": "1 月", "M3": "01-17 至 01-31",
}
GAPS = {
    "D1": "按六小时首尾净变化描述趋势；本地明显偏高的比较对象和阈值待确认。",
    "D2": "时段风险另与起报时已发布的人工日预报核对。",
    "D3": "没有会商记录，调整原因待预报员核实。",
    "W1": "没有配对气象预报与实况，原因须保留待查。",
    "W2": "历史同期没有气象表，旧新污染天数按实测浓度分别重算。",
    "W4": "无省站同期结论或本地沙尘差值阈值，仅报告资料支持的结果。",
    "P1": "过程起止限定在七天预报窗口内。",
    "P2": "市级滑动口径待样板城市监测站确认，一小时口径仅作对照。",
    "P3": "2 月 6 日 20 时的实际解除仅供事后核对，不参与预测评分。市级滑动口径待确认；省级按征求意见稿对单市核算。",
    "P5": "上游来向只作线索，经验阈值和传输路径待人工核实。",
    "M1": "练习用目标 39；缺少 2053 年同期起报，12 月整月仅作历史参考，未来过程次数待定。",
    "M2": "按目标日归月，以各指标实际有效分母评估。",
    "M3": "11 月 15 日目标日缺 11 月 14 日起报文件，整段顺延一天以保留 15 个可配对目标日。",
}
RULES = ("AQI 整数、计数、布尔值、级别及时间完全一致；按技能规定先修约，再将其余小数按四舍六入五成双保留两位。"
         "百分率用 0 至 100 数值。缺值用 null，布尔值用 true/false。日期时刻沿用输入，"
         "无序名单按名称排序，逐时、逐日表按时间排序；对象字段顺序不限。")
CLOCK = "时段写 M月D日上午/午后/夜间，06–11 时为上午，12–17 时为午后，00–05 时归前一日夜间"
LEVEL_SHORT = {"优", "良", "轻", "中", "重", "严重"}
LEVEL_FULL = {"轻度", "中度", "重度", "轻度污染", "中度污染", "重度污染", "严重污染"}
FORMATS = ((r"\d{10}", "YYYYMMDDHH"), (r"\d{8}", "YYYYMMDD"), (r"\d{4}-\d\d-\d\d", "YYYY-MM-DD"),
           (r"\d{1,2}月\d{1,2}日(上午|午后|夜间)", "M月D日上午/午后/夜间"))


def skeleton(x):
    """由标准答案生成结构示例：保留字段名、键和格式，值一律换成占位，不泄露答案。
    同名字段在全卷用同一个占位（含“或 null”），避免从哪些模式为空推出答案。"""
    kinds = {}

    def collect(v, key):
        if isinstance(v, dict):
            for k, w in v.items():
                collect(w, k)
        elif isinstance(v, list):
            for w in v:
                collect(w, key)
        else:
            kinds.setdefault(key, set()).add(placeholder(v))

    def build(v, key):
        if isinstance(v, dict):
            return {k: build(w, k) for k, w in v.items()}
        if isinstance(v, list):
            return [build(v[0], key), "…"] if v else []
        seen = kinds.get(key, {placeholder(v)})
        formats = sorted(s for s in seen if s != "null")
        text = " 或 ".join(f.strip("<>") for f in formats) or "按技能要求填写，没有时为 null"
        if "null" in seen and formats:
            text += " 或 null"
        return f"<{text}>"

    collect(x, None)
    return build(x, None)


def placeholder(x):
    if isinstance(x, bool):
        return "<true 或 false>"
    if isinstance(x, int):
        return "<整数>"
    if isinstance(x, float):
        return "<数值>"
    if x is None:
        return "null"
    s = str(x)
    for pat, ph in FORMATS:
        if re.fullmatch(pat, s):
            return ph
    if s in {"未达到", "黄色", "橙色", "红色"}:
        return "<预警级别：未达到/黄色/橙色/红色>"
    if s in LEVEL_SHORT:
        return "<级别简称：优/良/轻/中/重/严重>"
    if s in LEVEL_FULL:
        return "<级别全称，如 轻度、中度>"
    if "-" in s and all(t in LEVEL_SHORT for t in s.split("-")):
        return "<级别简称，跨级用短横线，如 良-轻>"
    return "<文字，按技能输出要求>"


def put(path, content):
    path.write_bytes(content.encode("utf-8"))


def table(path, fields, rows, headers=None, delimiter="\t"):
    """默认 TSV，含逗号的并列首污、带空格的模式名始终保留为一列。"""
    keys = fields.split()
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, delimiter=delimiter, lineterminator="\n")
        writer.writerow(headers or keys)
        for row in rows:
            writer.writerow([row[k] for k in keys])


def select(row, keys):
    return {k: row[k] for k in keys.split()}


def compact(t):
    return t.replace("-", "").replace(" ", "") if t else None


def period(t):
    if not t:
        return None
    dt = c.stamp(t)
    if dt.hour < 6:
        dt -= c.DAY
    label = "上午" if 6 <= dt.hour < 12 else "午后" if 12 <= dt.hour < 18 else "夜间"
    return f"{dt.month}月{dt.day}日{label}"


def precision(value):
    if isinstance(value, dict):
        return {k: precision(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [precision(v) for v in value]
    return c.rnd(value, 2) if isinstance(value, float) else value


def d1(folder, root):
    source = obs.d1(root, models.NOV, "2054-11-24 21", "2054-11-26 20")
    hours = [dict(r, time=compact(r["time"]), wind_ms=r["wind"], rh_pct=r["rh"]) for r in source["hourly"]]
    table(folder/"样板城市.tsv", "time aqi pm25 pm10 no2 o3 primary wind_ms rh_pct", hours)
    neighbors = {n: v for n, v in source["near"].items() if n != "样板城市"}
    table(folder/"周边.tsv", "time city aqi", (dict(time=r["time"], city=n, aqi=v)
          for n, series in neighbors.items() for r, v in zip(hours, series)))
    end = hours[-1]
    peak = c.peak([r["time"] for r in hours], [r["aqi"] for r in hours])
    i = peak["index"]
    region_rise = sorted(n for n, values in neighbors.items() if i >= 6
                         and None not in (values[i], values[i-6]) and values[i] > values[i-6])
    first = {n: "窗口开始前已超过" if t == source["hourly"][0]["time"] else compact(t)
             for n, t in source["first"].items()}
    delta, trend = c.d1_trend([v["aqi"] for v in hours])
    city_gap = {n: peak["value"] - values[i] if values[i] is not None else None
                for n, values in neighbors.items()}
    ans = dict(近六小时趋势=trend, 近六小时净变化=delta, 当前AQI=end["aqi"], 当前级别=c.level(end["aqi"]), 首污=end["primary"],
               首超100=first["样板城市"], 峰值=peak["value"], 峰时=peak["time"],
               静稳高湿时刻=[r["time"] for r in hours if r["calm"]],
               各市首超100=first, 峰前六小时上升邻市=region_rise, 峰时与邻市差值=city_gap,
               六小时汇总=[[r[k] for k in ("aqi", "pm25", "wind", "rh")] for r in source["groups"]])
    schema = "近六小时趋势（上升、持平或回落）、近六小时净变化、当前AQI、当前级别（简称）、首污、首超100（按技能标明左端已超线）、峰值、峰时、静稳高湿时刻（数组）、各市首超100（城市名到时刻，含样板城市）、峰前六小时上升邻市（城市名数组）、峰时与邻市差值（各邻市名称到本市减该市 AQI 的差）、六小时汇总（逐段数组，每段依次为平均 AQI、PM2.5、风速、湿度）"
    return ans, schema, f"最新 AQI {end['aqi']}，峰值 {peak['value']}，核对 8 段均值"


def w2(folder, daily):
    rows = [obs.day(r) | {"year": d[:4]} for d, r in sorted(daily.items())
            if d[:4] in ("2051", "2052", "2053") and "12-01" <= d[5:] <= "12-10"]
    table(folder/"历史同期.tsv", "year date aqi primary pm25 pm10 so2 no2 co o3_8h",
          [dict(v, date=v["date"][5:]) for v in rows])
    stats = c.w2(rows)
    years = {}
    for y, r in stats["years"].items():
        ys = [v for v in rows if v["year"] == y]
        years[y] = dict(级别天数=r["counts"], 首污次数=r["primary"], 旧污染日数=sum(v["old_polluted"] for v in ys),
                        新污染日数=sum(v["new_aqi"] > 100 for v in ys),
                        新增日期=[v["date"] for v in ys if not v["old_polluted"] and v["new_aqi"] > 100],
                        新AQI={v["date"]: v["new_aqi"] for v in ys})
    return (dict(逐年=years, 最差年=stats["worst_years"]),
            "逐年（年份到对象，含级别天数〔优、良、轻、中、重及以上，含零〕、首污次数〔仅出现项，PM2.5 写 PM25〕、旧污染日数、新污染日数、新增日期数组〔YYYY-MM-DD〕、新AQI〔YYYY-MM-DD 到整数〕）、最差年（年份字符串数组）",
            "三年旧新污染日数 " + "、".join(f"{v['旧污染日数']}/{v['新污染日数']}" for v in years.values()))


def p5(folder, root):
    local, near = obs.p5_inputs(root/"2054-02沙尘", "2054-02-19 00", "2054-02-25 23")
    directions = {"上游城市五": "北", "上游城市六": "北", "上游城市九": "东北偏北", "上游城市八": "西北偏西", "上游城市七": "西北"}
    table(folder/"样板城市.tsv", "time pm25 pm10 wind_ms rh_pct visibility_km", local)
    table(folder/"上游.tsv", "time city pm10", near)
    table(folder/"相对样板城市方位.tsv", "city direction", [dict(city=n, direction=d) for n, d in directions.items()])
    spikes = c.p5_isolated_spikes(local)

    def score(rows):
        r = c.p5(rows, near, directions)
        return dict(满足条数=r["count"], 判别=r["judgement"], 好转时刻=r["improvement"], 本市首超250=r["local_first"],
                    四条依据=[r["evidence"][k] for k in ("surge", "low_ratio", "upstream_first", "windy_dry")],
                    各市提前小时={n: v["lead_hours"] for n, v in r["upstream"].items()},
                    突升时刻=[v["time"] for v in r["rows"] if v["starts"]], 逐小时比值=[v["ratio"] for v in r["rows"]])
    raw = score(local)
    cleaned = score([dict(r, pm10=None) if r["time"] in spikes else r for r in local])
    return (dict(待核尖峰=spikes, 保留尖峰=raw, 剔除尖峰=cleaned),
            "待核尖峰（时标数组）、保留尖峰和剔除尖峰（两套对象均含满足条数、判别、好转时刻、本市首超250、"
            "四条依据〔依步骤5次序的布尔数组〕、各市提前小时〔晚到为负〕、突升时刻数组、逐小时比值数组）",
            f"保留时 {raw['满足条数']} 条、好转 {raw['好转时刻']}，置缺后 {cleaned['满足条数']} 条、好转 {cleaned['好转时刻']}，尖峰待人工核实")


def d3(folder, package):
    raw = list(archive.manual_rows(package, *WEEK))
    rows = [dict(issue=r["model_issue"], target=r["target_date"], fc_lo=r["fc_lo"],
                 fc_hi=r["fc_hi"], level=r["fc_level"]) for r in raw]
    actual = {r["target_date"]: r["obs_aqi"] for r in raw}
    observed = [dict(target=t, obs_aqi=v) for t, v in sorted(actual.items())]
    table(folder/"人工滚动预报.tsv", "issue target fc_lo fc_hi level", rows, "起报日 目标日 预报下限 预报上限 预报级别".split())
    table(folder/"实况.tsv", "target obs_aqi", observed, ["目标日", "实况 AQI"])
    r = c.d3(rows, observed)
    model_rows, by_issue = [], {}
    for run in r["targets"]["2054-11-24"]["issues"]:
        issue, target = run["issue"], run["target"]
        vals = {n: d["aqi"] for n, d in archive.forecasts(package, issue, target).items()}
        model_rows.extend(dict(issue=issue, target=target, model=n, aqi=v) for n, v in vals.items())
        by_issue[issue] = c.d3_model_summary(vals.values())
    table(folder/"同期模式.tsv", "issue target model aqi", model_rows, ["模式起报日", "目标日", "模式", "预报 AQI"])
    dates = {t: dict(稳定性=v["stability"], 命中=v["hit"], 调整方向正确=v["direction_correct"],
                     明显调整={x["issue"]: x["direction"] for x in v["changes"] if x["significant"]})
             for t, v in r["targets"].items()}
    return (dict(目标日=dates, 同期模式=by_issue, 滚动矩阵=r["matrix"]),
            "目标日（日期到对象，含稳定性、命中、调整方向正确〔误差相等用 null〕、明显调整〔仅明显变化，起报日到调高/调低/区间变化〕）、同期模式（附表目标日各起报日到含 median、upper 的对象）、滚动矩阵（起报日→本批有预报的目标日→含 lo、hi、level 的对象）",
            "七天稳定性 " + "、".join(v["稳定性"] for v in dates.values()))


def w1(folder, package):
    start, end = WEEK
    r = archive.archive_w1(package, start, end)
    table(folder/f"{start}.tsv", "date fc_level fc_lo fc_hi fc_primary obs_aqi obs_level obs_primary model_med",
          r["days"], ["日期", "预报级别", "预报下限", "预报上限", "预报首污", "实况 AQI", "实况级别", "实况首污", "模式中位数"])
    review = dict(级别天数={k: r["counts"].get(k, 0) for k in ("正确", "偏高", "偏低")},
                        首污正确=r["primary_correct"], 首污分母=r["primary_n"], 最差日期=r["worst"]["date"],
                        范围偏差={d["date"]: d["range_error"] for d in r["days"]})
    return (dict(各周={start: review}), "各周（周首日期到对象，含级别天数〔正确、偏高、偏低，含零〕、首污正确、首污分母、最差日期、范围偏差〔日期到带符号偏差〕）",
            "周内最大偏差日 " + review["最差日期"])


def m1(folder, daily):
    def extract(dates):
        return [dict(date=d, pm25=models.valid(daily[d], "pm25_24h")) for d in sorted(dates)]
    observed = extract(d for d in daily if "2053-01-01" <= d <= "2053-11-30")
    previous = extract(d for d in daily if d.startswith("2052-"))
    history = extract(d for d in daily if "2050" <= d[:4] <= "2052" and d[5:7] == "12")
    for name, rows in [("已过实况", observed), ("去年全年", previous), ("近三年同期", history)]:
        table(folder/f"{name}.tsv", "date pm25", rows)
    instructions = ("样板城市 2053 年度 PM2.5，考核期 1 月 1 日至 12 月 31 日，截至 11 月 30 日，"
                    "39 μg/m³ 为练习用目标。本题未提供剩余时段预报。")
    put(folder/"情景说明.txt", instructions)
    result = c.m1(observed, previous, [], 39, "20530101-20531231", history=history, as_of="20531130")
    answer = dict(已过天数=result["n1"], 已过均值=result["observed_mean"], 已过同比=result["observed_change_pct"],
                  剩余天数=result["n2"], 剩余日均上限=result["cap"], 历史替代天数=len(result["reference"]),
                  剩余参考均值=result["F"], 三种情景=result["scenarios"], 综合判断=result["judgement"],
                  剩余过程次数=result["processes"]["count"])
    schema = (instructions + "填写已过天数、已过均值、已过同比（%）、剩余天数、剩余日均上限、历史替代天数、"
              "剩余参考均值、三种情景（偏好、中性、偏差各含 remaining_mean 剩余均值、mean 全年均值、"
              "change_pct 全年同比百分比、meets 是否完成）、综合判断、剩余过程次数（缺乏预报时为 null）")
    return answer, schema, f"已过 {result['n1']} 天，日均上限 {result['cap']:g}，{result['judgement']}"


def m2(folder, package):
    data = archive.archive_m2(package, "2054-11-01", "2054-11-30")
    table(folder/"预报评估.tsv", "issue_date target_date lead_h fc_lo fc_hi fc_level fc_primary obs_aqi obs_level obs_primary",
          data["rows"], ["发布日期", "目标日", "时效（小时）", "预报下限", "预报上限", "预报级别", "预报首污", "实况 AQI", "实况级别", "实况首污"])
    groups = {h: {k: select(v, "N level aqi primary high low cross") for k, v in subsets.items()}
              for h, subsets in data["groups"].items()}
    return (dict(各时效=groups, 合计跨级=data["cross"], 未命中方向=data["groups"]["72"]["all"]["range_misses"]),
            "各时效（小时数字作键，分 all 全部和 polluted 污染日，每组含 N 样本数及 level 级别准确、aqi 范围准确、primary 首污准确、high 偏高、low 偏低、cross 原报跨级，每一指标均含 n 有效分母和 pct 百分率）、合计跨级（n、pct）、未命中方向（72 小时的优良日、污染日各含偏高、偏低次数）",
            "各时效样本 " + "/".join(str(s["all"]["N"]) for s in groups.values()) + "，核对有效分母及偏差方向")


def m3(folder, package):
    data = archive.archive_m3(package, date(2054, 11, 16), date(2054, 11, 30))
    table(folder/"模式评估.tsv", "model date pollutant fc obs", data["rows"], ["模式", "目标日", "指标", "预报值", "实况值"])
    return (dict(指标=data["metrics"], 推荐=data["reference"]),
            "指标（指标名→模式名→对象，含 N、insufficient 样本不足、nmb、rmse、r、hit AQI级别命中百分率、polluted 实况AQI污染天数、bias PM25系统偏差，不适用项用 null）、推荐（指标名到模式名数组）",
            "主参考 " + "、".join(f"{p} {'/'.join(ns)}" for p, ns in data["reference"].items()))
def forecast_inputs(folder, package, issue, stop):
    for name, model in models.models_at(package, issue).items():
        fields = list(model["hours"][0])
        rows = [r for r in model["hours"] if r["time"] <= stop]
        prefix = name.split()[-1].replace("-", "")
        dest = folder / name / f"{prefix}_{issue}_d03_{model['station']}.txt"
        dest.parent.mkdir(exist_ok=True)
        table(dest, " ".join(fields), rows)
    result = c.read_models(folder)
    if not result or any(m["station"] != "C001" or m["issue"] != issue for m in result.values()):
        raise ValueError(f"缺少统一起报的样板城市数据 {source}")
    return result


def d2(folder, package, runs):
    manual = {r["datadate"][:10].replace("-", ""): r["aqi_min_level"]+"-"+r["aqi_max_level"]
              for r in models.csv_rows(package, "manual.csv")
              if r["code"] == "C001" and r["correct_date"].startswith("2054-11-26")
              and "2054-11-27" <= r["datadate"][:10] <= "2054-11-29"
              and models.hour_key(r["operation_time"]) <= ISSUE}
    table(folder/"人工日预报.tsv", "date level", [dict(date=d, level=v) for d, v in sorted(manual.items())])
    r = c.d2(runs, manual)
    rows = [dict(select(v, "date period min median max level primary"),
                 有效小时={n: {p: data[p]["n"] for p in ("PM25", "PM10", "O3_8h")}
                        for n, data in v["models"].items()}) for v in r["rows"]]
    return (dict(分时段=rows, 最差时段=r["worst"], 不一致日期=r["mismatches"]),
            "分时段（时间顺序的对象数组，含 date〔YYYYMMDD〕、period、min、median、max、level〔级别简称〕、primary〔输入列名〕、有效小时〔模式名→PM25、PM10、O3_8h 各自的有效小时数〕）、最差时段（每项为日期和时段的二元数组）、不一致日期数组",
            "最差 " + "、".join(" ".join(v) for v in r["worst"]))


def w4(folder, package, runs, role):
    date = "2054-11-25"
    cities = models.region_obs(package, date)
    if role == "city":
        cities = [r for r in cities if r["city"] == "样板城市"]
    codes = {n: k for region in models.REGIONS.values() for k, n in region.items()}
    table(folder/"obs_day.csv", "date citycode region city aqi primary pm25 pm10 no2 o3",
          [dict(v, date=date, citycode=codes[v["city"]]) for v in cities], delimiter=",")
    prev = c.w4(models.models_at(package, "2054112520"))
    previous = {v["date"]: v["median"] for v in prev["days"]}
    table(folder/"上次起报.tsv", "date median", prev["days"])
    r = c.w4(runs, cities, previous)
    ans = dict(逐日={v["date"]: select(v, "min median max lo hi prim level") for v in r["days"]},
               模式矩阵={n: {v["d"]: [v["aqi"], sorted(v["prim"])] for v in m["days"]} for n, m in r["matrix"].items()},
               分歧日期=r["divergence"], 平均调整=r["overall_change"],
               合并时段=[select(v, "start end lo hi level prim upper") for v in r["segments"]],
               区域={n: select(v, "min max highest levels primary") for n, v in r["regions"].items()})
    for v in ans["区域"].values():
        v["highest"].sort()
    return (ans, "逐日（YYYYMMDD→含 min、median、max、lo、hi、prim〔按列名排序的首污数组〕、level〔级别简称〕的对象）、模式矩阵（模式名→日期→[AQI,首污数组]）、分歧日期数组、平均调整（重合日期中位数本次减上次的均值）、合并时段（顺序数组，含 start、end、lo、hi、level、prim、upper〔有分歧日时的最高 AQI，否则 null〕）、区域（区域名→min、max、highest〔最高城市名数组〕、levels〔级别简称到城市数〕、primary〔首污到出现次数，PM2.5 写 PM25〕，计数只列出现项）",
            f"{len(r['days'])} 天，{len(r['divergence'])} 天分歧超过 50，回顾 {len(cities)} 个城市")


def p1(folder, package, runs):
    rows = models.observations(package, 48, ISSUE)
    table(folder/"obs_pm25.tsv", "time PM25", rows)
    last = c.rolling(rows)["values"][-1]
    r = c.p1(runs)
    result = {}
    for n, v in r["models"].items():
        h, sm = v["hourly_peak"], v["rolling_peak"]
        result[n] = dict(开始=period(v["start"]), 结束=period(v["end"]), 持续小时=v["duration"],
                         小时峰值=h["value"], 小时峰时=period(h["time"]), 滑动峰值=sm["value"],
                         滑动峰时=period(sm["time"]), 峰值级别=c.level(c.iaqi("PM25", sm["value"])))
    return (dict(实况已开始=last > 60, 各模式=result, 峰值中位数=r["median_peak"], 峰值上限=r["upper_peak"]),
            "实况已开始（布尔）、各模式（按模式名分组，字段为开始、结束、持续小时、小时峰值、小时峰时、滑动峰值、滑动峰时、峰值级别〔简称〕）、峰值中位数与峰值上限（均针对滑动峰值），" + CLOCK,
            f"实况末时 PM2.5 滑动均值 {c.rnd(last,2)}，模式滑动峰值上限 {c.rnd(r['upper_peak'],2)}")


def p2(runs, role):
    def scenario(method):
        r = c.p2(runs, role, method=method)
        keys = "max H150 H200 H300 level upper_limit" if role == "city" else "rolling_max H_mid H_heavy H_severe N_short level"
        return dict(各模式={n: select(v, keys) for n, v in r["models"].items()},
                    最高级别=r["level"], 达到最高级别=sorted(r["reached"]), 未达到该级别数=r["not_reached_n"])

    base = scenario("roll24")
    ans = {"滑动口径": base}
    if role == "city":
        ans["一小时对照"] = scenario("hour1")
        spec = "滑动口径、一小时对照；各模式含 max〔最大AQI〕、H150、H200、H300、level、upper_limit〔72小时上限提醒〕"
    else:
        spec = "滑动口径；各模式含 rolling_max〔最大滑动浓度〕、H_mid、H_heavy、H_severe、N_short、level"
    return (ans, spec + "，每个口径下设各模式（模式名为键）、最高级别、达到最高级别（触发最高预警的模式名数组）、未达到该级别数（无模式触发预警时，填全部可判定模式数）",
            f"滑动口径 {base['最高级别']}，{len(base['达到最高级别'])} 个模式触发该级别")


def p3(folder, package, role):
    end = RELEASE_ISSUE
    rows = models.observations(package, 96, end)
    ozone = {models.hour_key(v["monitordate"]): models.valid(v, "o3_8h")
             for v in models.csv_rows(package, "obs_hour.csv") if v["citycode"] == "C001"}
    fields = "time PM25 PM10 CO NO2 SO2 O3_1h O3_8h".split()
    for v in rows:
        v["O3_8h"] = ozone.get(v["time"])
    put(folder/"obs_C001.txt", " ".join(fields)+"\n"+"".join(
        " ".join(str(v[k] if v.get(k) is not None else -999) for k in fields)+"\n" for v in rows))
    warning = models.warning(package, "2054-01-22")
    put(folder/"当前预警.txt", f"样板城市当前为橙色预警，发布时间 {warning['public_time']}。\n")
    length = 168 if role == "city" else 72
    stop = (c.stamp("2054020400") + (length-1)*c.HOUR).strftime("%Y%m%d%H")
    runs = forecast_inputs(folder, package, RELEASE_ISSUE, stop)
    r = c.p3(rows, runs, "橙色", role)
    result = {}
    for n, v in r["models"].items():
        row = {k: period(v[k]) for k in ("T0", "rebound", "next_fall", "release")}
        if role == "city":
            row.update(downgrade=period(v["downgrade"]), merge=v["merge"], seven_days_verified=v["seven_days_verified"])
        result[n] = row
    fields = "T0、rebound（反弹）、next_fall（再回落）、release（解除）"
    if role == "city":
        fields += "、downgrade（降级）、merge（合并布尔值）、seven_days_verified（七天覆盖完整布尔值）"
    bounds = list(dict.fromkeys(period(r[k]) or "未确认" for k in ("earliest", "latest")))
    last = r["observed_last"]
    if role == "prov" and last is not None:
        last = c.rnd(last, 2)
    return (dict(末时实况=last, 近六小时趋势=r["observed_trend"], 实况达到解除参考线=r["observed_below"], 各模式=result, 最早解除=period(r["earliest"]),
                 最晚解除=period(r["latest"]), 建议=r["advice"]),
            f"末时实况（地市 AQI 取整数，省级滑动浓度保留两位小数，缺测 null）、近六小时趋势（上升、持平、回落或 null）、实况达到解除参考线（布尔或 null）、各模式（模式名为键，含 {fields}）、最早解除、最晚解除、建议（步骤中的建议短语），"+CLOCK,
            f"可确认的解除时段 {'至'.join(bounds)}，{r['advice']}")


def question(card, role, folder, root, daily):
    package = root/models.NOV
    if card == "D1":
        return d1(folder, root)
    if card == "D3":
        return d3(folder, package)
    if card == "W1":
        return w1(folder, package)
    if card == "W2":
        return w2(folder, daily)
    if card == "M1":
        return m1(folder, daily)
    if card == "M2":
        return m2(folder, package)
    if card == "M3":
        return m3(folder, package)
    if card == "P5":
        return p5(folder, root)
    if card == "P3":
        return p3(folder, root/models.JAN, role)
    stop = {"D2": "2054113005", "W4": "2054120700", "P1": "2054120323", "P2": "2054120323"}[card]
    runs = forecast_inputs(folder, package, ISSUE, stop)
    if card == "P2":
        return p2(runs, role)
    if card == "W4":
        return w4(folder, package, runs, role)
    return {"D2": d2, "P1": p1}[card](folder, package, runs)


def generate(root, base):
    daily = {r["monitordate"][:10]: r for r in obs.read(root/"日均实况_2050至今.csv") if r["citycode"] == obs.LOCAL_CODE}
    lines = ["# 样板城市技能测试", "", "只将每道题的 prompt.md 和 input/ 发给两种不同的大模型，分别保存原始作答。"
             "两者必须各自通过全部机械字段，业务文字及必须人工复核项另行复核。", "",
             "评分用 python pipeline/skill_grade.py <answer.json> <作答.md>，输出逐字段对错。"
             "下表含标准答案，只供评测人使用。除另列年份外，日期均为 2054 年。", "", "D1、D2、W4、P1、P2 取 11 月 26 日 20 时的实况或起报，早于 11 月 28 日橙色预警发布。"
             "P3 取 2 月 3 日 20 时，预警仍有效，未来 72 小时覆盖实际解除时间；实况与预报之间缺的 21 至 23 时按缺测处理。", "",
             "| 卡号 | 级别 | 题目时段 | 与页面样例是否不同时段 | 标准答案核对要点 | 技能或资料限制 |", "|---|---|---|---|---|---|"]
    for card in CARDS:
        skills = REPO/"dist"/"skills"
        city = (skills/"city"/f"{card}.md").read_text("utf-8")
        variants = {"city": city}
        prov = skills/"prov"/f"{card}.md"
        if prov.exists():
            content = prov.read_text("utf-8")
            if content.split("## 何时使用", 1)[1] != city.split("## 何时使用", 1)[1]:
                variants["prov"] = content
        summaries = []
        for role, skill in variants.items():
            case = base/role/card
            inputs = case/"input"
            inputs.mkdir(parents=True)
            ans, schema, highlight = question(card, role, inputs, root, daily)
            put(case/"prompt.md", skill.rstrip("\n") + "\n\n输入文件见 input\\ 目录。\n\n"
                + f"请按技能完成作答，并在末尾输出一个 JSON 代码块，按以下字段名和结构填写：{schema}；{RULES}\n\n"
                + "字段名必须逐字照抄下面示例里的键（说明里的“数组”“对象”等是类型描述，不是字段名）；"
                + "尖括号是占位，按其中说明填写；以“…”结尾的列表表示还有同结构的元素。\n\n"
                + "```json\n" + json.dumps(skeleton(precision(ans)), ensure_ascii=False, sort_keys=True, indent=2)
                + "\n```\n")
            put(case/"answer.json", json.dumps(precision(ans), ensure_ascii=False, sort_keys=True,
                                               indent=2, allow_nan=False)+"\n")
            put(case/"answer.md", f"# {card} 比对说明\n\n{PERIOD[card]}。{highlight}。\n\n机械字段：{schema}。\n\n{RULES}\n\n{GAPS[card]}\n")
            label = "市级" if role == "city" else "省级"
            summaries.append(f"{label} {highlight}")
        levels = "、".join(variants)
        lines.append(f"| {card} | {levels} | {PERIOD[card]} | 是（页面 {PAGE[card]}） | {'；'.join(summaries)} | {GAPS[card]} |")
    put(base/"README.md", "\n".join(lines)+"\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=models.ROOT)
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args()
    out, root = (args.out or args.root.parent/"技能测试（脱敏）").resolve(), args.root.resolve()
    if any(out.is_relative_to(p) or p.is_relative_to(out) for p in (root, REPO)):
        parser.error("输出目录须独立于数据源与仓库")
    out.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory(dir=out) as temp:
        stage = Path(temp)
        generate(root, stage)
        for inputs in stage.glob("*/*/input"):
            dest = out/inputs.relative_to(stage)
            unexpected = [p for p in dest.rglob("*") if p.is_file() and not (inputs/p.relative_to(dest)).is_file()]
            if unexpected:
                raise ValueError(f"输入目录含非本题文件，请核对 {unexpected[0]}")
        for p in sorted(stage.rglob("*")):
            if p.is_file():
                dest = out/p.relative_to(stage)
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(p, dest)
    print(f"题库已生成：{out/'README.md'}")


if __name__ == "__main__":
    main()
