"""生成 D3、W1、M2、M3 的样板城市样例。原始包只读。

在站点根目录运行 python pipeline/sample_archive.py [--root 样板城市数据包目录] [--out src/data]。
人工时效从 correct_date 算到 datadate，模式 24 小时指前一日 20 时起报的首个自然日。
"""
import argparse
import json
from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path

if __package__:
    from . import sample_obs
    from . import sample_input
    from . import compute as c
else:
    import sample_obs
    import sample_input
    import compute as c

ROOT = sample_input.data_root()
OUTPUT = Path(__file__).resolve().parents[1] / "src" / "data"
JAN = "2054-01橙色预警"
NOV = "2054-11当前预警"
MANUAL_TIMING = ("前一晚 20 时模式起报，预报员在次日上午订正并发布；"
                 "存档中的时效编号 2 表示预报发布后第 1 天（24 小时）。")


records = sample_input.read


def observations(folder):
    return {r["monitordate"][:10]: r for r in records(folder / "obs_day.csv")
            if r["citycode"] == "C001"}


def manual_rows(folder, start, end):
    obs = observations(folder)
    seen = set()
    for r in records(folder / "manual.csv"):
        target = r["datadate"][:10]
        if r["code"] != "C001" or not start <= target <= end:
            continue
        base, issue = r["predictiontime"][:10], r["correct_date"][:10]
        lead = (date.fromisoformat(target) - date.fromisoformat(issue)).days
        interval = int(r["predictioninterval"])
        if (target, lead) in seen or lead != interval - 1:
            raise ValueError(f"{target} 人工预报时效或记录不唯一，请核对存档")
        seen.add((target, lead))
        actual = obs.get(target, {})
        value = c.number(actual.get("aqi"))
        observed_aqi = int(value) if value is not None and value >= 0 else None
        lo, hi = r["aqi_min_level"], r["aqi_max_level"]
        yield dict(issue_date=issue, target_date=target, model_issue=base,
                   interval=interval, lead_h=24 * lead, fc_lo=int(r["aqi_min"]),
                   fc_hi=int(r["aqi_max"]), fc_level=lo if lo == hi else f"{lo}-{hi}",
                   fc_primary=r["primary_pollutant"], obs_aqi=observed_aqi,
                   obs_level=c.level(observed_aqi), obs_primary=actual.get("primary_pollutant"))


@lru_cache(maxsize=64)
def daily_models(folder, issue):
    stamp = issue.replace("-", "") + "20"
    models = sample_input.read_models(folder / "forecast" / stamp)
    result = {}
    for name, model in models.items():
        if model["issue"] != stamp or model["station"] != "C001":
            raise ValueError(f"{stamp} {name} 时次或站点不符")
        result[name] = {r["d"]: r for r in c.w4_daily(model["hours"])["days"]}
    return result


def forecasts(folder, issue, target):
    day = target.replace("-", "")
    return {name: days[day] for name, days in daily_models(folder, issue).items() if day in days}


def archive_d3(folder):
    target = "2054-01-24"
    rows = list(manual_rows(folder, "2054-01-23", "2054-01-25"))
    roll = [dict(issue=r["model_issue"], target=r["target_date"], fc_lo=r["fc_lo"],
                 fc_hi=r["fc_hi"], level=r["fc_level"]) for r in rows]
    observed = {r["target_date"]: r["obs_aqi"] for r in rows}
    result = c.d3(roll, [dict(target=t, obs_aqi=v) for t, v in observed.items()])
    runs = []
    for r in sorted((r for r in rows if r["target_date"] == target), key=lambda r: r["model_issue"]):
        values = {n: d["aqi"] for n, d in forecasts(folder, r["model_issue"], target).items()}
        runs.append(dict(issue=r["model_issue"], values=values, **c.d3_model_summary(values.values())))
    return dict(target=target, model_runs=runs, **result)


def archive_w1(folder, start, end):
    latest = {}
    for r in manual_rows(folder, start, end):
        target = r["target_date"]
        if target not in latest or r["interval"] < latest[target]["interval"]:
            latest[target] = r
    rows = []
    for target, r in sorted(latest.items()):
        if r["lead_h"] != 24:
            raise ValueError(f"{target} 缺提前一天人工预报")
        models = forecasts(folder, r["model_issue"], target)
        summary = c.d3_model_summary(m["aqi"] for m in models.values())
        rows.append(dict(date=target, **r, model_med=summary["median"]))
    if len(rows) != 7:
        raise ValueError(f"{start} 至 {end} 的一周记录不全")
    result = c.w1(rows)
    times = list(sample_obs.hours(start + " 00", end + " 23"))
    hourly = sample_obs.met(folder, times)
    fields = {"wind": "windspeed_10m_1h", "rh": "hum_2m_1h", "rain": "rain_1h"}
    result["weather"] = {}
    for row in rows:
        day = row["date"]
        weather = {}
        for key, field in fields.items():
            values = [sample_obs.value(hourly.get(t, {}), field, optional=True)
                      for t in times if t.startswith(day)]
            weather[key] = c.w3_hourly_stat(values, precipitation=key == "rain")
        result["weather"][day] = weather
    return result


def archive_m2(folder, start="2054-01-01", end="2054-01-31"):
    rows = [r for r in manual_rows(folder, start, end) if r["lead_h"] in (24, 48, 72)]
    result = c.m2(rows)
    for group in result["groups"].values():
        for subset in group.values():
            del subset["judgements"]
    fields = "issue_date target_date lead_h fc_lo fc_hi fc_level fc_primary obs_aqi obs_level obs_primary".split()
    return dict(rows=[{k: r[k] for k in fields} for r in rows], **result)


def archive_m3(folder, start=date(2054, 1, 17), end=date(2054, 1, 31)):
    obs = observations(folder)
    rows = []
    for i in range((end - start).days + 1):
        day = start + timedelta(days=i)
        target = day.isoformat()
        issue = (day - timedelta(days=1)).isoformat()
        actual = obs[target]
        models = forecasts(folder, issue, target)
        if not models:
            raise ValueError(f"{target} 缺全部模式")
        for name, model in models.items():
            for pollutant, fc, field in (("AQI", model["aqi"], "aqi"),
                                         ("PM25", model["conc"]["PM25"], "pm25_24h"),
                                         ("O3", model["conc"]["O3_8h"], "o3_8h_max")):
                ob = c.number(actual[field])
                rows.append(dict(date=target, model=name, pollutant=pollutant, fc=fc,
                                 obs=ob if ob is not None and ob >= 0 else None))
    return dict(rows=rows, **c.m3(rows))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--out", type=Path, default=OUTPUT)
    args = parser.parse_args()
    jan, nov = args.root / JAN, args.root / NOV
    results = dict(d3=archive_d3(jan), w1=[archive_w1(jan, "2054-01-26", "2054-02-01"),
                                          archive_w1(nov, "2054-11-14", "2054-11-20")],
                   m2=archive_m2(jan), m3=archive_m3(jan))
    args.out.mkdir(parents=True, exist_ok=True)
    for card, result in results.items():
        path = args.out / f"sample_{card}.json"
        path.write_text(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
                        encoding="utf-8", newline="\n")
        print(path)


if __name__ == "__main__":
    main()
