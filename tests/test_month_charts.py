"""月卡公开样例对照计算，核对图中数据、练习选项和答案。"""
import sys
import unittest
from datetime import date, timedelta
from html.parser import HTMLParser
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from cards import m1, m2, m3
from chart_readings import reading_rows
from charts import number
from common import daylab
from pipeline import compute


class Markup(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.hits = []
        self.options = {}
        self.option = None
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if "data-tip" in attrs:
            self.hits.append((attrs["data-tip"], attrs["data-after"]))
        if tag == "button" and attrs.get("class") == "opt":
            self.option = attrs["data-ok"]
            self.title = ""

    def handle_data(self, data):
        if self.option is not None:
            self.title += data

    def handle_endtag(self, tag):
        if tag == "button" and self.option is not None:
            self.options[self.title[1:]] = self.option == "1"
            self.option = None


class MonthCharts(unittest.TestCase):
    def test_year_curve_and_budget(self):
        obs = m1.DATA["observed"]
        raw = [r["pm25"] for r in obs]
        r = m1.R
        target = compute.m1_target(raw, [], [r["F"]] * r["n2"], m1.TARGET)
        hits = Markup(m1.annual_curve(False)).hits
        self.assertEqual(len(hits), r["N"])
        self.assertEqual(len(raw), r["n1"])
        start = date.fromisoformat(obs[0]["date"])
        for i, (row, (tip, _)) in enumerate(zip(obs, hits), 1):
            self.assertEqual(row["date"], (start + timedelta(days=i-1)).isoformat())
            self.assertIn(f"累计均值 {sum(raw[:i]) / i:.2f} μg/m³", tip)
        for name, scenario in target["scenarios"].items():
            self.assertIn(f"{name} {scenario['mean']:.2f}", hits[-1][0])
        self.assertEqual(Markup(m1.annual_curve(True)).hits, hits[len(obs)-1:])
        opts = Markup(m1.budget_exercise()).options
        self.assertEqual(len(opts), 4)
        self.assertEqual([v for v in opts if opts[v]], [f"{target['cap']:g} μg/m³"])

    def test_accuracy_groups_and_misses(self):
        facts = compute.m2(m2.DATA["rows"])["groups"]
        bars = Markup(m2.accuracy_chart()).hits
        self.assertEqual(len(bars), 9)
        for i, (h, group) in enumerate(facts.items()):
            for j, key in enumerate(("level", "aqi", "primary")):
                for subset in ("all", "polluted"):
                    metric = group[subset][key]
                    self.assertIn(f"{m2.pct(metric)}（有效 {metric['n']} 天）", bars[3*i+j][0])
            rows = sorted((r for r in m2.DATA["rows"] if str(r["lead_h"]) == h), key=lambda r: r["target_date"])
            strip = Markup(m2.miss_strip(int(h))).hits
            self.assertEqual(len(strip), len(rows))
            for row, (tip, after) in zip(rows, strip):
                error = compute.m2_row(row)["range_error"]
                self.assertTrue(tip.startswith(daylab(row["target_date"])))
                self.assertNotIn("偏高", tip)
                self.assertNotIn("偏低", tip)
                self.assertEqual(after, "，预报偏高" if error < 0 else "，预报偏低" if error > 0 else "")
        counts = facts["72"]["all"]["range_misses"]["优良日"]
        self.assertEqual([k for k, ok in Markup(m2.miss_exercise()).options.items() if ok], [max(counts, key=counts.get)])

    def test_model_scores_series_and_choice(self):
        computed = compute.m3(m3.DATA["rows"])
        for p, models in computed["metrics"].items():
            hits = Markup(m3.metric_chart(p)).hits
            keys = ["nmb", "rmse", "r"] + (["hit"] if p == "AQI" else [])
            self.assertEqual(len(hits), len(keys)*len(models))
            for i, (name, metrics) in enumerate(models.items()):
                for j, key in enumerate(keys):
                    tip, after = hits[len(models)*j+i]
                    self.assertTrue(tip.startswith(name))
                    self.assertIn(number(metrics[key], 2), tip)
                    self.assertNotIn("主参考", tip)
                    self.assertEqual(bool(after), name in computed["reference"][p])
                series, = reading_rows(m3.daily_chart(p, name))
                rows = sorted((r for r in m3.DATA["rows"] if r["model"] == name and r["pollutant"] == p),
                              key=lambda row: row["date"])
                self.assertEqual(len(series), len(rows))
                for row, (tip, _) in zip(rows, series):
                    self.assertIn(f"{name}预报 {number(row['fc'])}", tip)
                    self.assertIn(f"实况 {number(row['obs'])}", tip)
        opts = Markup(m3.reference_exercise()).options
        self.assertEqual([name for name, ok in opts.items() if ok], computed["reference"]["AQI"])
