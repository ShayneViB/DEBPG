"""重建样板城市 W3、P4：python pipeline/sample_weather_source.py [--data 2054-01橙色预警目录]"""
import argparse
import json
from collections import defaultdict
from datetime import date, timedelta
from itertools import groupby
from pathlib import Path

if __package__:
    from . import sample_input
    from . import compute as c
    from .sample_obs import CITIES, hours, index, read, value
else:
    import sample_input
    import compute as c
    from sample_obs import CITIES, hours, index, read, value

DATA = sample_input.data_root() / "2054-01橙色预警"
OUT = Path(__file__).resolve().parents[1] / "src/data"
CUTOFF = "2054-01-22 20:00:00"
SOURCE_ISSUE = "2054-01-22 00:00:00"
DAYS = [(date(2054, 1, 23) + timedelta(days=i)).isoformat() for i in range(10)]
TARGETS = DAYS[1:4]
SECTORS = dict(powe="电厂", indu="工业", resi="民用", agri="农业", tran="交通", othe="其他", sol="溶剂", veg="植被")
DIRS = ("北", "东北", "东", "东南", "南", "西南", "西", "西北")


def direction(degrees):
    return DIRS[int((degrees + 22.5) % 360 // 45)] if degrees is not None and 0 <= degrees <= 360 else None


def valid(row, field):
    n = c.number(row.get(field))
    if field.startswith("tem_") or n is None or n >= 0:
        return n
    return None


def make_w3(folder):
    issues = defaultdict(dict)
    fields = dict(temp_c="tem_2m_24h", rh_pct="hum_2m_24h", wind_ms="windspeed_10m_24h",
                  wind_dir="winddirect_10m_24h", precip_mm="rain_24h_total", pblh_m="pbl_24h",
                  cloud_pct="totalcloud_24h", visibility_km="visib_24h")
    for r in read(folder/"ec_weather_day_S001.csv"):
        issue, day = r["predictiontime"], r["datadate"][:10]
        if r["stationcode"] != "S001" or r["zlevel_note"] != "surface" or issue >= CUTOFF:
            continue
        if day in issues[issue]:
            raise ValueError("EC 同一起报同一目标日多行")
        issues[issue][day] = {k:valid(r, f) for k,f in fields.items()}
    recent = sorted(issues)[-3:]
    forecasts = [c.w3_weather_days(issues[i], DAYS) for i in recent]
    fc = forecasts[-1]
    nodes = c.w3_nodes(forecasts)
    times = list(hours("2054-01-22 00", DAYS[-1]+" 23"))
    raw = index(folder/"weather_hour.csv", ["S001"], set(times), "stationcode")["S001"]
    daily = {}
    for day in sorted({t[:10] for t in times}):
        series = [raw.get(t, {}) for t in times if t.startswith(day)]
        row = {}
        for k,f in dict(temp_c="tem_2m_1h", rh_pct="hum_2m_1h", wind_ms="windspeed_10m_1h",
                        pblh_m="pbl_1h", precip_mm="rain_1h").items():
            vals = [valid(r,f) for r in series]
            # 同一自然日取完整 24 小时，降水求和，其余求均值。
            row[k] = c.w3_hourly_stat(vals, precipitation=k == "precip_mm")
        daily[day] = row
    obs = c.w3_weather_days(daily, DAYS)
    return dict(issue=recent[-1], recent=recent, nodes=nodes, forecast=fc, observed=obs)


def source_files(folder, layer, cities, provinces):
    by = defaultdict(list)
    codes = set()
    for r in read(folder/f"osam_l{layer}_city_day_C001.csv"):
        if r["predictiontime"] != SOURCE_ISSUE or r["ac_citycode"] != "C001":
            continue
        day, code = r["currenttime"][:10], r["con_citycode"]
        if (day,code) in codes:
            raise ValueError("重复的源解析供体")
        codes.add((day,code))
        if code == "C001":
            name, group = "样板城市", "本地"
        elif code in cities and cities[code]["province_name"] == "样板省":
            name, group = cities[code]["city_name"], "省内其他"
        elif code in provinces:
            name, group = provinces[code], "外省"
        else:
            name, group = ("初始场" if code == "init" else f"区域 {code}"), "其他及初始场"
        by[day].append(dict(region=name, group=group,
                            sectors={name:r["pm25_"+k] for k,name in SECTORS.items()},
                            ions={p:sum(float(r[p+"_"+k]) for k in SECTORS) for p in ("aso4","ano3","anh4")}))
    donors = {code for _,code in codes}
    if any(len(rows) != len(donors) for rows in by.values()):
        raise ValueError("源解析逐日供体清单不齐")
    return by


def model_pm(folder, issue):
    folder = folder/"forecast"/issue/"NAQPMS"
    if not sample_input.private_path(folder).exists():
        return {}
    models = sample_input.read_models(folder)
    model, = [m for m in models.values() if m["station"] == "C001" and m["issue"] == issue]
    by = defaultdict(list)
    for r in c.grid(model["hours"]):
        by[c.stamp(r["time"]).date().isoformat()].append(r.get("PM25"))
    return {day:c.mean(vals, minimum=24) for day,vals in by.items()}


def make_p4(folder):
    cities = {r["city_code"]:r for r in read(folder/"city_codes.csv")}
    provinces = {r["province_id"]:r["province_name"] for r in cities.values() if r["province_name"]}
    layers = [source_files(folder,i,cities,provinces) for i in (0,1)]
    exact = model_pm(folder, "2054012200")
    other = model_pm(folder, "2054012220")
    days = []
    for day in TARGETS:
        audit = dict(exact_pm=exact.get(day), evening_pm=other.get(day))
        for i,layer in enumerate(layers):
            rows = layer.get(day)
            result = c.p4(rows) if rows else None
            audit[f"l{i}"] = dict(total=result["total"], regions=result["regions"],
                                    ions={p:sum(r["ions"][p] for r in rows) for p in rows[0]["ions"]}) if rows else None
            if i == 0:
                source = result
                detail = {r["region"]:r["group"] for r in rows} if rows else {}
        days.append(dict(date=day, source=source, region_group=detail, audit=audit))
    times = list(hours(TARGETS[0]+" 00", TARGETS[-1]+" 23"))
    air = index(folder/"obs_hour.csv", CITIES, set(times))
    weather = index(folder/"weather_hour.csv", ["S001"], set(times), "stationcode")["S001"]
    winds, rows = {}, []
    for t in times:
        wind = weather.get(t,{})
        speed = valid(wind,"windspeed_10m_1h")
        key = t.replace("-","").replace(" ","")
        winds[key] = direction(valid(wind,"winddirect_10m_1h")) if speed else None
        for code, name in CITIES.items():
            r = air[code].get(t,{})
            rows.append(dict(time=key, city=name, aqi=value(r,"aqi",True), pm25=value(r,"pm25_1h",True)))
    # 样板气象站风向按八方位；方位以样板城市区为参照。
    bearings = dict(邻市甲="西北", 邻市乙="东北", 邻市丙="北", 邻市丁="西", 上游城市二="东北", 上游城市三="东北", 上游城市四="东")
    comparison = c.p4_cities(rows,"样板城市",winds,bearings)
    comparison["aqi_by_hour"] = {t:{r["city"]:r["aqi"] for r in group} for t,group in groupby(rows, key=lambda r:r["time"])}
    # 展示同一受体、同一目标日的原始输入节选，保留极小的非零行业贡献。
    examples = [dict(date=TARGETS[1], receptor="样板城市", region=r["region"], group=r["group"],
                     sectors={k:float(v) for k,v in r["sectors"].items()})
                for r in layers[0].get(TARGETS[1], []) if r["region"] in ("样板城市", "协作省份甲")]
    return dict(issue=SOURCE_ISSUE, days=days, comparison=comparison, input_examples=examples)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=DATA)
    args = parser.parse_args()
    for name, result in (("w3",make_w3(args.data)), ("p4",make_p4(args.data))):
        (OUT/f"sample_{name}.json").write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
