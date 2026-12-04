"""生成样板城市 D1、W2、P5 图表。用法：python pipeline/sample_obs.py [--data 数据包目录]"""
import argparse
import json
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path

if __package__:
    from . import sample_input
    from . import compute
else:
    import sample_input
    import compute

DEFAULT_DATA = sample_input.data_root()
OUTPUT = Path(__file__).resolve().parents[1] / "src" / "data"
LOCAL_CODE = "C001"
CALM_WIND_MS = 1.5
HUMID_RH_PCT = 75
CITIES = {LOCAL_CODE: "样板城市", "C002": "邻市甲", "C003": "邻市乙", "C004": "邻市丙",
          "C005": "邻市丁", "C013": "上游城市二", "C014": "上游城市三", "C015": "上游城市四"}
UPSTREAM = {"C016": "上游城市五", "C017": "上游城市六", "C018": "上游城市七", "C019": "上游城市八",
            "C020": "上游城市九", LOCAL_CODE: "样板城市"}
DAY_COLS = {"PM25": "pm25_24h", "PM10": "pm10_24h", "CO": "co_24h",
            "NO2": "no2_24h", "SO2": "so2_24h", "O3_8h": "o3_8h_max"}
OLD_LIMIT = {"PM25": 75, "PM10": 150}


read = sample_input.read


def hours(start, end):
    start, end = map(datetime.fromisoformat, (start, end))
    while start <= end:
        yield start.strftime("%Y-%m-%d %H")
        start += timedelta(hours=1)


def index(path, codes, times, code_field="citycode"):
    result = {code: {} for code in codes}
    for row in read(path):
        code, stamp = row[code_field], row["monitordate"][:13]
        if code in result and stamp in times:
            if stamp in result[code]:
                raise ValueError(f"{path} 中 {code} {stamp} 重复")
            result[code][stamp] = row
    return result


def value(row, field, optional=False):
    n = compute.number(row.get(field))
    if n is None or row.get(field + "_mask", "yes") != "yes" or (n == -1 and field != "tem_2m_1h"):
        if optional:
            return None
        raise ValueError(f"{row.get('monitordate')} 缺少有效的 {field}")
    return int(n) if n.is_integer() else n


def rounded_mean(numbers, digits):
    return compute.rnd(compute.mean(numbers), digits)


def met(folder, times):
    return index(folder / "weather_hour.csv", ["S001"], set(times), "stationcode")["S001"]


def d1(base, package="2054-01橙色预警", start="2054-01-22 19", end="2054-01-24 18"):
    folder = base / package
    times = list(hours(start, end))
    obs = index(folder / "obs_hour.csv", CITIES, set(times))
    weather = met(folder, times)
    hourly, groups = [], []
    for t in times:
        r, w = obs[LOCAL_CODE][t], weather[t]
        wind, rh = value(w, "windspeed_10m_1h"), value(w, "hum_2m_1h")
        hourly.append(dict(time=t, aqi=value(r, "aqi"), pm25=value(r, "pm25_1h"),
                           pm10=value(r, "pm10_1h"), no2=value(r, "no2_1h"), o3=value(r, "o3_1h"),
                           primary=r["primary_pollutant"], wind=wind, rh=rh, calm=wind < CALM_WIND_MS and rh > HUMID_RH_PCT))
    for i in range(0, len(hourly), 6):
        block = hourly[i:i + 6]
        groups.append(dict(start=block[0]["time"], end=block[-1]["time"],
                           primary="、".join(dict.fromkeys(r["primary"] for r in block)),
                           calm=sum(r["calm"] for r in block),
                           **{k: rounded_mean([r[k] for r in block], n) for k, n in
                              (("aqi", 0), ("pm25", 1), ("wind", 1), ("rh", 1))}))
    near = {name: [value(obs[code].get(t, {}), "aqi", True) for t in times] for code, name in CITIES.items()}
    first = {name: next((t for t, a in zip(times, values) if a is not None and a > 100), None)
             for name, values in near.items()}
    return dict(hourly=hourly, groups=groups, near=near, first=first)


def day(row):
    conc = {p: compute.rnd(value(row, field), 1 if p == "CO" else 0) for p, field in DAY_COLS.items()}
    new_aqi, new_primary = compute.aqi(conc)
    # 判断旧标准污染日只需要分指数 100 的分界，无须再实现一套分指数插值。
    old_polluted = any(conc[p] > limit for p, limit in OLD_LIMIT.items()) or any(
        compute.iaqi(p, conc[p]) > 100 for p in ("CO", "NO2", "SO2", "O3_8h"))
    return dict(date=row["monitordate"][:10], aqi=value(row, "aqi"),
                primary=row["primary_pollutant"].replace("-", "—"),
                pm25=int(conc["PM25"]), pm10=int(conc["PM10"]),
                co=conc["CO"], no2=int(conc["NO2"]), so2=int(conc["SO2"]), o3_8h=int(conc["O3_8h"]),
                old_polluted=old_polluted, new_aqi=new_aqi,
                new_primary="、".join(p.replace("PM25", "PM2.5") for p in new_primary) or "—")


def w2(base, daily):
    def period(year):
        return [day(daily[f"{year}-11-{d:02}"]) for d in range(14, 24)]

    historical = {str(y): period(y) for y in (2051, 2052, 2053)}
    summary = compute.w2([dict(r, year=y) for y, days in historical.items() for r in days])
    history = {}
    for year, days in historical.items():
        stats = summary["years"][year]
        primary = {p.replace("PM25", "PM2.5"): n for p, n in sorted(stats["primary"].items())}
        history[year] = dict(days=days, counts=stats["counts"], primary=primary,
                             additional=stats["additional"][0])
    times = list(hours("2054-11-14 00", "2054-11-23 23"))
    weather = met(base / "2054-11当前预警", times)
    rain = Counter()
    for t in weather:
        rain[t[:10]] += value(weather[t], "rain_1h")
    coverage = Counter(t[:10] for t in weather)
    retrospective_met = dict(
        hours=len(weather), complete=sum(n == 24 for n in coverage.values()),
        wind=rounded_mean([value(r, "windspeed_10m_1h") for r in weather.values()], 1),
        rh=rounded_mean([value(r, "hum_2m_1h") for r in weather.values()], 1),
        temp=rounded_mean([value(r, "tem_2m_1h") for r in weather.values()], 1),
        rain_days=sum(v >= 0.1 for d, v in rain.items() if coverage[d] == 24),
    )
    daily_weather = []
    for stamp in sorted({t[:10] for t in times}):
        rows = [weather.get(t, {}) for t in times if t.startswith(stamp)]
        daily_row = dict(date=stamp, hours=coverage[stamp])
        for key, field in (("wind", "windspeed_10m_1h"), ("rh", "hum_2m_1h"),
                           ("temp", "tem_2m_1h"), ("rain", "rain_1h")):
            vals = [value(r, field, optional=True) for r in rows]
            stat = compute.w3_hourly_stat(vals, precipitation=key == "rain")
            daily_row[key] = compute.rnd(stat, 2) if stat is not None else None
        daily_weather.append(daily_row)
    retrospective_met["days"] = daily_weather
    return dict(history=history, worst_years=summary["worst_years"],
                retrospective=dict(year="2054", days=period(2054), met=retrospective_met))


def p5_inputs(folder, start, end):
    times = list(hours(start, end))
    obs = index(folder / "obs_hour.csv", UPSTREAM, set(times))
    weather = met(folder, times)
    pm = {name: [value(obs[code][t], "pm10_1h") for t in times] for code, name in UPSTREAM.items()}
    keys = [t.replace("-", "").replace(" ", "") for t in times]
    local = [dict(time=key, pm25=value(obs[LOCAL_CODE][t], "pm25_1h"), pm10=pm["样板城市"][i],
                  wind_ms=value(weather[t], "windspeed_10m_1h"), rh_pct=value(weather[t], "hum_2m_1h"),
                  visibility_km=value(weather[t], "visib_1h"))
             for i, (key, t) in enumerate(zip(keys, times))]
    upstream = [dict(time=t, city=n, pm10=v) for n, values in pm.items() if n != "样板城市"
                for t, v in zip(keys, values)]
    return local, upstream


def p5(base, daily):
    start, end = "2053-04-10 12", "2053-04-14 23"
    local, upstream = p5_inputs(base / "2053-04沙尘", start, end)
    times = list(hours(start, end))
    keys = [r["time"] for r in local]
    positions = {key: i for i, key in enumerate(keys)}
    pm = {name: [r["pm10"] for r in upstream if r["city"] == name]
          for code, name in UPSTREAM.items() if code != LOCAL_CODE}
    pm["样板城市"] = [r["pm10"] for r in local]
    result = compute.p5(local, upstream)
    hourly = []
    for t, source, row in zip(times, local, result["rows"]):
        ratio = row["ratio"]
        hourly.append(dict(time=t, pm25=source["pm25"], pm10=source["pm10"], wind=source["wind_ms"], rh=source["rh_pct"],
                           vis=source["visibility_km"], ratio=compute.rnd(ratio, 2) if ratio is not None else None,
                           low=ratio is not None and ratio < 0.3,
                           surge_from=positions[row["starts"][-1]] if row["starts"] else None))
    first = {name: positions.get(r["time"]) for name, r in result["upstream"].items()}
    first["样板城市"] = positions.get(result["local_first"])
    leads = {name: int(r["lead_hours"]) for name, r in result["upstream"].items() if r["lead_hours"] is not None}
    if first["样板城市"] is not None:
        leads["样板城市"] = 0
    surge_rows = [(i, r) for i, r in enumerate(result["rows"]) if r["starts"]]
    coarse = value(daily["2053-04-12"], "pm10_24h")
    return dict(hourly=hourly, upstream=pm, first=first, leads=leads,
                peak=compute.peak(keys, pm["样板城市"])["index"], count=result["count"], judgement=result["judgement"],
                surge=next((i for i, _ in surge_rows), None),
                low=next((i for i, _ in surge_rows if hourly[i]["low"]), None),
                windy=next((i for i, r in surge_rows if r["windy_dry"]), None),
                recovery=positions.get(result["improvement"]), daily_pm10=coarse, daily_iaqi=compute.iaqi("PM10", coarse))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=DEFAULT_DATA)
    base = parser.parse_args().data
    daily = {r["monitordate"][:10]: r for r in read(base / "日均实况_2050至今.csv") if r["citycode"] == LOCAL_CODE}
    for name, data in (("d1", d1(base)), ("w2", w2(base, daily)), ("p5", p5(base, daily))):
        payload = json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
        (OUTPUT / f"sample_{name}.json").write_bytes(payload.encode("utf-8"))


if __name__ == "__main__":
    main()
