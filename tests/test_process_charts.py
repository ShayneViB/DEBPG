"""过程卡的图、标准答案和缺测边界。"""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree as ET

from pipeline import compute as c

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from chart_readings import reading_rows
import charts
from cards import p2, p3, p4, p5
from test_charts import correct, svg_body


class ProcessCharts(unittest.TestCase):
    def test_heat_cells_match_d1_convention(self):
        times = ["2054010100", "2054010101"]
        html = charts.pr_stripes("pr_probe", times, {"某城": [150, None]}, "实况", axis="AQI")
        root = svg_body(html)
        hits, = reading_rows(html)
        self.assertEqual([tip for tip, _ in hits], ["1/1 00 时　某城　AQI 150（轻度污染）", "1/1 01 时　某城　缺测"])
        self.assertEqual(root.find(".//g[@mask]/rect").get("fill"), charts.lv(150)[3])
        self.assertIn("fixed-rows", html)

    def test_p2_spans_and_quiz(self):
        self.assertEqual(p2.longest_segment([151, 150, 200, 151, None, 155, 156], 150), (2, 4))
        self.assertIsNone(p2.longest_segment([150, None], 150))
        for method in ("city", "hour1"):
            for name, record in p2.RESULT[method]["timeline"].items():
                counts = c.p2_city_counts(record["values"])
                for threshold in (150, 200, 300):
                    span = p2.longest_segment(record["values"], threshold)
                    duration = span[1]-span[0] if span else 0
                    self.assertEqual(duration, counts[f"H{threshold}"])
                    self.assertEqual(duration, p2.RESULT[method]["models"][name][f"H{threshold}"])
        length = c.longest(p2.RESULT["city"]["timeline"]["MODELA"]["values"], 150)
        answer = ["两级均未达到", "只达到黄色门槛", "黄色和橙色门槛均达到"][int(length >= 36)+int(length >= 48)]
        self.assertEqual(correct(p2.threshold_quiz()), answer)

    def test_p3_each_window_and_exercise(self):
        for role in ("city", "prov"):
            timeline = p3.DATA["timeline"][role]
            times = timeline["times"][len(timeline["observed"]):]
            first_rebound = None
            for name, values in timeline["forecast"].items():
                r = c.p3_release(times, values, 150 if role == "city" else 115, strict=role == "prov")
                for field in ("T0", "rebound", "release"):
                    self.assertEqual(r[field], p3.DATA[role]["models"][name][field])
                if first_rebound is None and r["rebound"]:
                    first_rebound = r
            markup = p3.release_chart(role)
            quiz = markup[markup.index("<div class='quiz'"):]
            self.assertEqual(correct(quiz), "能" if first_rebound["release"] else "不能")
            self.assertIn("×", markup)
            self.assertIn("反弹", next(after for row in reading_rows(markup) for _, after in row if "反弹" in after))

    def test_p3_gap_is_never_counted(self):
        data = p3.DATA["timeline"]["city"]
        times = data["times"]
        name = next(iter(data["forecast"]))
        vs = [100]*8 + [None] + [200]*63
        r = c.p3_release(times[-72:], vs)
        with patch.dict(p3.DATA, timeline={"city": dict(times=times, observed=data["observed"], forecast={name: vs})},
                        city={"models": {name: r}}):
            html = p3.release_chart("city")
            self.assertIn("预报数据空档", html)
            self.assertIn("×", html)
            self.assertIsNone(r["release"])

    def test_p4_only_individual_donors_and_no_imputed_day(self):
        day = p4.P4["days"][0]
        local, = [n for n, g in day["region_group"].items() if g == "本地"]
        regions = day["source"]["regions"]
        expected = "是" if regions[local] == max(regions.values()) else "否"
        html = p4.donor_chart()
        quiz = html[html.index("<div class='quiz'"):html.index("<div class='scroll'")]
        self.assertEqual(correct(quiz), expected)
        self.assertIn("源解析缺报", html)

    def test_p5_both_scenarios_and_quiz(self):
        html = p5.dust_exercise()
        quiz = html[html.index("<div class='quiz'"):html.index("<div class='pr_answer'")]
        self.assertEqual(correct(quiz), f"{p5.DATA['count']} 条")
        self.assertIn("本时段未检出", html)
        local = [dict(time=f"205401010{i}", pm10=v, pm25=15, visibility_km=10) for i, v in enumerate([60, 300, 75])]
        spikes, raw, clean = p5.spike_comparison(local, [])
        self.assertEqual(spikes, {local[1]["time"]})
        self.assertEqual(raw["count"], 2)
        self.assertEqual(clean["count"], 0)
        self.assertIsNone(clean["rows"][1]["pm10"])
        self.assertEqual(raw["local_first"], local[1]["time"])
        self.assertIsNone(clean["local_first"])
