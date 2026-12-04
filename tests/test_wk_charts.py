"""同期条带、逐日起报图与三道练习的计算口径。"""
import re
import sys
import unittest
from pathlib import Path

from pipeline import compute

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from cards import d3, w2, w3
from charts import wk_picker


def correct_option(markup):
    answers = re.findall(r"data-ok='1'[^>]*><b>[A-Z]</b>([^<]+)", markup)
    if len(answers) != 1:
        raise AssertionError(answers)
    return answers[0]


class WeeklyFigures(unittest.TestCase):
    def test_picker_only_opens_first_panel(self):
        html = wk_picker("选口径", [("a","甲","甲图"),("b","乙","乙图")])
        self.assertIn("data-wk-panel='a'>甲图", html)
        self.assertIn("data-wk-panel='b' hidden>乙图", html)
        self.assertEqual(html.count("aria-pressed='true'"), 1)

    def test_w2_grades_counts_and_question_follow_concentrations(self):
        days = w2.HISTORY[w2.QUIZ_YEAR]["days"]
        old = sum(r["old_polluted"] for r in days)
        new = 0
        for r in days:
            aqi, _ = compute.aqi({p:r[p.lower()] for p in compute.POLS if p.lower() in r})
            self.assertEqual(aqi, r["new_aqi"])
            new += aqi > 100
        self.assertEqual(correct_option(w2.standard_quiz()), f"{new-old} 天")
        for is_new in (False, True):
            self.assertEqual(w2.standard_view(is_new).count("class='hit'"), sum(len(s["days"]) for s in w2.HISTORY.values()))
        self.assertEqual(w2.standard_view(True).count("stroke-width='3'"),
                         sum(compute.level(r["aqi"]) != compute.level(r["new_aqi"])
                             for s in w2.HISTORY.values() for r in s["days"]))

    def test_w2_partial_days_leave_weather_blank(self):
        days = w2.RETRO["met"]["days"]
        self.assertEqual(len(days),len(w2.RETRO["days"]))
        self.assertEqual(sum(d["hours"] for d in days), w2.RETRO["met"]["hours"])
        for r in days:
            if r["hours"] < 24:
                self.assertTrue(all(r[f] is None for f in ("temp", "wind", "rh", "rain")))
        self.assertEqual(sum(r["rain"] >= .1 for r in days if r["rain"] is not None), w2.RETRO["met"]["rain_days"])

    def test_w3_answer_and_shapes_follow_available_forecast(self):
        forecast = w3.WX["forecast"]["days"]
        graded = compute.w3(forecast)["days"]
        self.assertEqual(correct_option(w3.weather_quiz(forecast)),
                         "、".join(w3.daylab(r["date"]) for r in graded if r["bad"] >= 2))
        html = w3.weather_chart(forecast)
        self.assertNotIn("data-wk-panel='pblh_m'", html)
        self.assertIn("data-wk-panel='pblh_m'", w3.weather_chart([dict(forecast[0],pblh_m=400)]))
        self.assertIn("降水 · EC 预报 缺报", html)
        self.assertIn("降水 · EC 预报 0 mm", html)
        self.assertIn("class='reveal'", html)
        paired = w3.weather_chart(forecast, list(reversed(w3.WX["observed"]["days"])))
        self.assertIn("1/24 · 风速 · EC 预报 3.27 m/s · 站点实况 1.62 m/s", paired)

    def test_d3_excludes_noncovering_issues_and_reveals_observation(self):
        rows = [row for d in d3.DATA["targets"].values() for row in d["issues"]]
        target = d3.DATA["target"]
        result = compute.d3(rows)["targets"][target]
        self.assertEqual(correct_option(d3.stability_quiz(target,d3.FOCUS)), result["stability"])
        html = d3.range_plot(target,d3.FOCUS,list(d3.DATA["matrix"]),250)
        self.assertIn("1/23 起报 → 1/24 · 未覆盖目标日",html)
        self.assertEqual(html.count("class='hit'"),len(d3.DATA["matrix"]))
        self.assertIn("data-after=' · 实况 AQI 188'",html)
        self.assertIn("<g class='reveal'><line", html)
