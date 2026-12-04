"""生成样板城市年度目标倒推表：python pipeline/sample_m1.py [--root 样板城市数据包目录] [--out src/data]。"""
import argparse
import json
from collections import defaultdict
from pathlib import Path
from statistics import median

if __package__:
    from . import compute as c, sample_models as models, sample_obs as obs
else:
    import compute as c
    import sample_models as models
    import sample_obs as obs


def daily_forecast(runs):
    by_day = defaultdict(list)
    for model in runs.values():
        for day in c.w4_daily(model["hours"])["days"]:
            values = by_day[day["d"]]
            pm25 = day["conc"]["PM25"]
            if pm25 is not None:
                values.append(pm25)
    return [dict(date=d, pm25=median(values) if values else None, models=len(values),
                 upper=max(values, default=None)) for d, values in sorted(by_day.items())]


def generate(root):
    update = root/models.UPDATE
    rows = [dict(date=r["monitordate"][:10], pm25=models.valid(r, "pm25_24h"))
            for r in obs.read(root/"日均实况_2050至今.csv") if r["citycode"] == obs.LOCAL_CODE]
    current = [r for r in rows if "2054-01-01" <= r["date"] <= "2054-11-30"]
    supplement, = (r for r in obs.read(update/"obs_day.csv")
                   if r["citycode"] == obs.LOCAL_CODE and r["monitordate"].startswith("2054-12-01"))
    current.append(dict(date="2054-12-01", pm25=models.valid(supplement, "pm25_24h")))
    past = [r for r in rows if "2051" <= r["date"][:4] <= "2053"]
    previous = [r for r in past if r["date"].startswith("2053")]
    forecast = daily_forecast(models.models_at(update, "2054120120"))
    if not forecast or (forecast[0]["date"], forecast[-1]["date"]) != ("20541202", "20541216"):
        raise ValueError("请核对本次起报的 15 天覆盖范围")
    target = 39
    result = c.m1(current, previous, forecast, target, "20540101-20541231", history=past, as_of="20541201")
    if result["missing_dates"] or result["missing_previous"]:
        raise ValueError(f"年度输入不完整：{result['missing_dates']} / {result['missing_previous']}")
    history_remaining = [r["pm25"] for r in past if r["date"][5:] > "12-01"]
    return dict(target=target, issue="2054120120", result=result, forecast=forecast,
                observed=sorted(current, key=lambda row: row["date"]),
                typical_remaining=c.mean(history_remaining, 90),
                pack_examples=[current[0], current[-1], previous[0], previous[-1]])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=models.ROOT)
    parser.add_argument("--out", type=Path, default=models.OUT)
    args = parser.parse_args()
    data = generate(args.root)
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out/"sample_m1.json").write_bytes((json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False)+"\n").encode())


if __name__ == "__main__":
    main()
