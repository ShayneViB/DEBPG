"""生成五张卡的样板城市样例。在站点根目录运行
python pipeline/sample_models.py [--root 样板城市数据包目录] [--out src/data]
随后运行 python build.py。只输出页面使用的数据，不复制源文件。
"""
import argparse
from datetime import datetime
from pathlib import Path

if __package__:
    from . import sample_input
    from . import compute as c
else:
    import sample_input
    import compute as c

ROOT = sample_input.data_root()
OUT = Path(__file__).resolve().parents[1] / "src" / "data"
JAN = "2054-01橙色预警"
NOV = "2054-11当前预警"
UPDATE = "2054-12-02更新"
ISSUE = "2054012220"
REGIONS = {
    "区域一": {"C001": "样板城市", "C004": "邻市丙", "C005": "邻市丁", "C002": "邻市甲",
           "C003": "邻市乙", "C006": "邻市戊"},
    "区域二": {"C017": "上游城市六", "C016": "上游城市五"},
    "省外周边": {"C013": "上游城市二", "C014": "上游城市三", "C015": "上游城市四"},
}


def csv_rows(package, file):
    return list(sample_input.read(package / file))


def hour_key(dt):
    return datetime.fromisoformat(dt).strftime("%Y%m%d%H")


def valid(row, key):
    value = c.number(row[key])
    if row.get(key+"_mask", "yes") == "yes" and value is not None and value >= 0:
        return value
    return None


def observations(package, n, end=None):
    rows = [r for r in csv_rows(package, "obs_hour.csv") if r["citycode"] == "C001"]
    end = end or max(hour_key(r["monitordate"]) for r in rows)
    start = (c.stamp(end) - (n-1)*c.HOUR).strftime("%Y%m%d%H")
    fields = dict(PM25="pm25_1h", PM10="pm10_1h", O3_1h="o3_1h", SO2="so2_1h", NO2="no2_1h", CO="co_1h")
    hours = {hour_key(r["monitordate"]): {p: valid(r, key) for p, key in fields.items()}
             for r in rows if start <= hour_key(r["monitordate"]) <= end}
    return [dict(hours.get(t, {}), time=t) for t in
            ((c.stamp(start)+i*c.HOUR).strftime("%Y%m%d%H") for i in range(n))]


def warning(package, date):
    row, = (r for r in csv_rows(package, "warn.csv")
            if r["code"] == "C001" and r["public_time"].startswith(date))
    if (row["warn_level"], row["response_level"]) != ("3", "2"):
        raise ValueError("样例预警记录已变更，请核对预警与响应级别")
    return {k: row[k] for k in ("public_time", "response_time", "relieve_time")}


def models_at(package, issue):
    models = sample_input.read_models(package / "forecast" / issue)
    if not models or any((m["station"], m["issue"]) != ("C001", issue) for m in models.values()):
        raise ValueError(f"缺少样板城市统一起报文件：{issue}")
    return models


def region_obs(package, date):
    cities = []
    rows = {r["citycode"]: r for r in csv_rows(package, "obs_day.csv") if r["monitordate"].startswith(date)}
    for region, names in REGIONS.items():
        for code, name in names.items():
            if code in rows:
                r = rows[code]
                cities.append(dict(region=region, city=name, aqi=valid(r, "aqi"), primary=r["primary_pollutant"],
                                   pm25=valid(r, "pm25_24h"), pm10=valid(r, "pm10_24h"),
                                   no2=valid(r, "no2_24h"), o3=valid(r, "o3_8h_max")))
    return cities


def p2_result(models, role, method="roll24"):
    result = c.p2(models, role, method=method)
    if role == "city":
        result["timeline"] = {name: {k: row["hourly"][k] for k in ("times", "values")}
                              for name, row in result["models"].items()}
    else:   # 省级按 PM2.5 24 小时滑动均值判级
        result["timeline"] = {name: {"times": row["rolling"]["times"],
                                     "values": [None if v is None else c.rnd(v, 1) for v in row["rolling"]["values"]]}
                              for name, row in result["models"].items()}
    for row in result["models"].values():
        for k in ("rolling", "hourly", "missing"):
            row.pop(k, None)
    return result


def january(package):
    models = models_at(package, ISSUE)
    obs = observations(package, 48, ISSUE)
    cities = region_obs(package, "2054-01-21")
    previous = c.w4(models_at(package, "2054012120"))
    w4 = c.w4(models, cities, previous={r["date"]: r["median"] for r in previous["days"]})
    w4["matrix"] = {n: dict(days=r["days"], station=models[n]["station"]) for n, r in w4["matrix"].items()}
    w4.update(cities=cities, obs_date="20540121")
    # 起报前 7 天实况（会商时已知）与预报期实况（事后揭晓，仅用于“先判断再揭晓”练习）
    daily = {r["monitordate"][:10].replace("-", ""): dict(aqi=valid(r, "aqi"), prim=r["primary_pollutant"])
             for r in csv_rows(package, "obs_day.csv") if r["citycode"] == "C001"}
    w4["obs_before"] = [dict(date=d, **daily[d]) for d in sorted(daily) if "20540115" <= d <= "20540122"]
    w4["obs_after"] = [dict(date=r["date"], **daily[r["date"]]) for r in w4["days"] if r["date"] in daily]
    manual = {r["datadate"][:10].replace("-", ""): r["aqi_min_level"]+"-"+r["aqi_max_level"]
              for r in csv_rows(package, "manual.csv")
              if r["code"] == "C001" and r["correct_date"].startswith("2054-01-22")
              and hour_key(r["operation_time"]) <= ISSUE}
    d2 = c.d2(models, manual)
    d2["daily_levels"] = {r["date"]: manual.get(r["date"]) for r in d2["rows"]}
    # 与分时段表对齐：首日上午开始，到第四天清晨结束，夜间归开始日。
    start = c.stamp(d2["rows"][0]["date"] + "06")
    times = [(start + i*c.HOUR).strftime("%Y%m%d%H") for i in range(72)]
    series = {}
    for name in d2["rows"][0]["models"]:
        values = {r["time"]: c.number(r.get("PM25")) for r in models[name]["hours"]}
        series[name] = [values.get(t) for t in times]
    d2["hourly"] = dict(times=times, models=series)
    p1 = c.p1(models)
    observed = c.rolling(obs)
    p1["observed"] = [dict(time=t, value=v) for t, v in zip(observed["times"][23:], observed["values"][23:])]
    for name, row in p1["models"].items():
        row["hours"] = c.hourly_pm25(models[name])["h"]
        row["peak_level"] = c.level(c.iaqi("PM25", row["rolling_peak"]["value"]))
        rolling = row.pop("rolling")
        row["moving_mean"] = dict(zip(rolling["times"], rolling["values"]))
        row.pop("levels")
    return dict(issue=ISSUE, warning=warning(package, "2054-01-22"), d2=d2, p1=p1, w4=w4,
                obs_last=obs[-1], obs_pm25_24h=c.rolling(obs)["values"][-1],
                sample=models["MODELA"]["hours"][:2],
                p2={k: p2_result(models, role, method) for k, role, method in
                    [("city", "city", "roll24"), ("hour1", "city", "hour1"), ("prov", "prov", "roll24")]})


def release_inputs(package):
    folder = sample_input.private_path(package / "forecast")
    rules = sample_input.mapping(package)
    issue = max(rules.stamp(p.name) for p in folder.iterdir() if p.is_dir() and p.name.isdigit())
    models = models_at(package, issue)
    obs = observations(package, 96)
    return issue, obs, models


def november(package):
    issue, obs, models = release_inputs(package)
    result = dict(issue=issue, start=obs[0]["time"], end=obs[-1]["time"], warning=warning(package, "2054-11-28"))
    for key, role, method in [("city", "city", "roll24"), ("hour1", "city", "hour1"), ("prov", "prov", "roll24")]:
        r = c.p3(obs, models, "橙色", role, method=method)
        observed = r.pop("observed")
        if method == "roll24":
            timeline = result.setdefault("timeline", {})
            times = [(c.stamp(obs[-1]["time"]) + i*c.HOUR).strftime("%Y%m%d%H") for i in range(1, 73)]
            series = {}
            for name in r["models"]:
                rows = [h for h in models[name]["hours"] if h["time"] > obs[-1]["time"]]
                reported = {h["time"] for h in rows if any(c.number(h.get(p)) is not None for p in c.BP)}
                joined = c.grid(obs + rows)
                hourly = c.p2_hourly(joined) if role == "city" else c.rolling(joined)
                values = dict(zip(hourly["times"], hourly["values"]))
                series[name] = [values.get(t) if t in reported else None for t in times]
            timeline[key] = dict(times=observed["times"][-12:] + times, observed=observed["values"][-12:],
                                 forecast=series)
        result[key] = r
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args()
    jan, nov = january(args.root / JAN), november(args.root / UPDATE)
    args.out.mkdir(parents=True, exist_ok=True)
    for name, payload in [("january", jan), ("november", nov)]:
        c.dump(payload, args.out / f"sample_models_{name}.json")


if __name__ == "__main__":
    main()
