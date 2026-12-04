"""核对可见图、热区和练习。只用标准库；装有只读业务包时还核对原始小时值。"""
from pathlib import Path
import sys
import unittest
from xml.etree import ElementTree as ET

from pipeline import compute, sample_archive, sample_input, sample_models, sample_obs

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import charts
from common import LV
from cards import d1, d2, p1, w1, w4


def svg_body(html):
    start = html.index("<svg viewBox")
    return ET.fromstring(html[start:html.index("</svg>", start)+6])


def correct(html):
    # HTML 的 hidden 是布尔属性。
    root = ET.fromstring(html.replace(" hidden>", " hidden='hidden'>"))
    options = root.findall(".//button[@data-ok='1']")
    assert len(options) == 1
    return options[0].find("b").tail


class PlotComponents(unittest.TestCase):
    def test_display_rounds_decimal_ties(self):
        self.assertEqual(charts.number(1.15), "1.2")
        self.assertEqual(charts.number(1.25), "1.2")
        self.assertEqual(charts.number(None), "缺测")

    def test_centres_limits_and_clipped_grade(self):
        plot = charts.Plot(4, 350, width=480, height=240, left=40, right=40, top=20, bottom=20)
        self.assertEqual([plot.x(i) for i in range(4)], [90, 190, 290, 390])
        self.assertEqual((plot.y(350), plot.y(0)), (20, 220))
        bands = ET.fromstring("<g>" + plot.grades() + "</g>").findall("rect")
        self.assertEqual([r.get("fill") for r in bands], [level[3] for level in LV])
        self.assertAlmostEqual(sum(float(r.get("height")) for r in bands), 200, places=0)
        self.assertEqual(float(bands[-1].get("y")), plot.y(350))
        self.assertEqual(ET.fromstring(plot.bar(1, 100)).get("fill"), LV[1][3])
        self.assertEqual(ET.fromstring(plot.bar(1, 101)).get("fill"), LV[2][3])

    def test_missing_breaks_lines_and_bands_and_tip_round_trips(self):
        plot = charts.Plot(5, 10)
        line = plot.line([1, 2, None, 3, 4], "series")
        self.assertEqual(line.count("<polyline"), 2)
        self.assertEqual(plot.band([(1, 2), (1, 3), (None, None), (2, 4)]).count("<polygon"), 2)
        rect = ET.fromstring(plot.hit(3, "甲 & 乙 < 10", " 答案 '甲'"))
        self.assertEqual((rect.get("data-tip"), rect.get("data-after")), ("甲 & 乙 < 10", " 答案 '甲'"))
        self.assertNotIn("<title", w4.spread_chart())


class CardFigures(unittest.TestCase):
    def test_hits_match_samples(self):
        local = svg_body(d1.local_chart()).findall(".//rect[@class='hit']")
        self.assertEqual(len(local), len(d1.HOURS))
        for rect, row in zip(local, d1.HOURS):
            self.assertIn(f"AQI {row['aqi']}　风速 {row['wind']} m/s　湿度 {row['rh']}%", rect.get("data-tip"))
        city = svg_body(d1.city_chart()).findall(".//rect[@class='hit']")
        self.assertEqual(len(city), len(d1.HOURS)*len(d1.NEAR))
        d2_hits = svg_body(d2.forecast_chart()).findall(".//rect[@class='hit']")
        self.assertEqual(len(d2_hits), 72)
        for i, hit in enumerate(d2_hits):
            for name, series in d2.RESULT["hourly"]["models"].items():
                self.assertIn(f"{name} {charts.number(series[i])}", hit.get("data-tip"))
        for week in w1.WEEKS:
            hits = svg_body(w1.week_chart(week)).findall(".//rect[@class='hit']")
            self.assertEqual(len(hits), len(week["days"]))
            for hit, day in zip(hits, week["days"]):
                self.assertIn(f"实况 {day['obs_aqi']}", hit.get("data-tip"))
        hits = svg_body(p1.process_chart()).findall(".//rect[@class='hit']")
        self.assertIn(charts.number(p1.RESULT["observed"][0]["value"]), hits[0].get("data-tip"))
        self.assertIn("缺测", next(h.get("data-tip") for h in hits if h.get("data-tip").startswith("1/23 00时")))

    def test_four_answers(self):
        calm = sum(r["wind"] < 1.5 and r["rh"] > 75 for r in d1.HOURS)
        self.assertEqual(correct(d1.calm_quiz()), f"{calm} 小时")
        periods = d2.ROWS
        peak = max(r["median"] for r in periods)
        self.assertEqual(correct(d2.period_quiz()), "、".join(
            f"{d2.daylab(r['date'])}{r['period']}" for r in periods if r["median"] == peak))
        week = w1.WEEKS[0]
        # 从原始字段运行评估，绕开已保存的周汇总。
        rows = [{k: v for k, v in d.items() if k not in compute.w1_row(d)
                 and k not in ("reasons", "model_bias")} for d in week["days"]]
        worst = compute.w1(rows)["worst"]
        direction = "预报偏低" if worst["range_error"] > 0 else "预报偏高"
        self.assertEqual(correct(w1.bias_quiz(week)), f"{worst['date'][5:]}，{direction}")
        row = next(r for r in p1.MODELS.values() if r["start"])
        means = row["moving_mean"]
        process = compute.p1_process(list(means), list(means.values()))
        self.assertEqual(correct(p1.start_quiz()), p1.when(process["start"]))

    @unittest.skipUnless(sample_input.available(sample_models.ROOT / sample_models.JAN), "本机无业务样例包")
    def test_source_hours_and_computed_answers(self):
        package = sample_models.ROOT / sample_models.JAN
        models = sample_models.models_at(package, sample_models.ISSUE)
        expected = compute.d2(models)
        self.assertEqual(d2.RESULT["worst"], [list(pair) for pair in expected["worst"]])
        for name, values in d2.RESULT["hourly"]["models"].items():
            source = {h["time"]: compute.number(h["PM25"]) for h in models[name]["hours"]}
            self.assertEqual(values, [source.get(t) for t in d2.RESULT["hourly"]["times"]])
        for name, result in compute.p1(models)["models"].items():
            mean = result["rolling"]
            self.assertEqual(dict(zip(mean["times"], mean["values"])), p1.MODELS[name]["moving_mean"])
        obs = compute.rolling(sample_models.observations(package, 48, sample_models.ISSUE))
        self.assertEqual(p1.RESULT["observed"], [dict(time=t, value=v)
                         for t,v in zip(obs["times"][23:], obs["values"][23:])])
        raw = sample_obs.d1(sample_models.ROOT)
        self.assertEqual(correct(d1.calm_quiz()), f"{sum(g['calm'] for g in raw['groups'])} 小时")

    @unittest.skipUnless(sample_input.available(sample_models.ROOT / sample_models.JAN), "本机无业务样例包")
    def test_week_weather_uses_complete_days(self):
        for week, package in zip(w1.WEEKS, [sample_archive.JAN, sample_archive.NOV]):
            days = week["days"]
            times = list(sample_obs.hours(days[0]["date"] + " 00", days[-1]["date"] + " 23"))
            rows = sample_obs.met(sample_archive.ROOT / package, times)
            for day, stats in week["weather"].items():
                for key, field in [("wind", "windspeed_10m_1h"), ("rh", "hum_2m_1h"), ("rain", "rain_1h")]:
                    xs = [sample_obs.value(rows.get(t, {}), field, optional=True) for t in times if t.startswith(day)]
                    if None in xs:
                        self.assertIsNone(stats[key])
                    else:
                        self.assertAlmostEqual(stats[key], sum(xs) if key == "rain" else sum(xs)/24)
