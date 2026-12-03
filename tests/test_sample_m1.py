"""样板城市年度目标、历史替代边界与实际盲测题回归。"""
from pipeline import sample_input
import json
import unittest

from pipeline import compute as c, sample_m1


def row(date, pm25):
    return dict(date=date, pm25=pm25)


class ReferenceTests(unittest.TestCase):
    def test_reference_only_after_end_of_forecast(self):
        # 6 日漏行、7 日显式缺测都在预报窗口内。只替代 8、9 日，9 日缺一个年份。
        history = [row(f"{y}120{d}", v) for y, v in [(2050, 999), (2051, 10), (2052, 20), (2053, 40)]
                   for d in range(4, 10) if (y, d) != (2052, 9)]
        previous = [row(f"2053120{d}", 30) for d in range(4, 10)]
        r = c.m1([row("20541204", 32)], previous, [row("20541205", 90), row("20541207", None)],
                 39, "20541204-20541209", history=history)
        self.assertEqual(r["reference"], {"20541208": 70/3, "20541209": None})
        self.assertEqual(r["missing_dates"], ["20541206", "20541207", "20541209"])
        self.assertIsNone(r["judgement"])
        self.assertIsNone(r["scenarios"]["中性"]["meets"])

    def test_reference_cannot_supply_missing_observation_or_predict_episodes(self):
        previous = [row("20531201", 40), row("20531202", 40), row("20531203", 40)]
        history = [row(f"{y}120{d}", 95) for y in range(2051, 2054) for d in (2, 3)]
        r = c.m1([row("20541201", 30)], previous, [], 39, "20541201-20541203",
                 history=history, as_of="20541202")
        self.assertEqual(r["reference"], {"20541203": 95})
        self.assertEqual(r["missing_dates"], ["20541202"])
        self.assertIsNone(r["processes"]["count"])
        self.assertIsNone(r["judgement"])

    def test_forecast_precedes_reference_and_target_equality_counts(self):
        previous = [row("20531201", 39), row("20531202", 39)]
        r = c.m1([row("20541201", 38)], previous, [row("20541202", 40)], 39,
                 "20541201-20541202", history=[row("20531202", 110)])
        self.assertEqual(r["reference"], {})
        self.assertEqual(r["scenarios"]["中性"]["mean"], 39)
        self.assertTrue(r["scenarios"]["中性"]["meets"])
        self.assertFalse(r["scenarios"]["偏差"]["meets"])
        self.assertEqual(r["judgement"], "需重点盯住剩余的过程")

    def test_leap_day_has_no_three_year_reference(self):
        previous = [row("20550228", 30)]
        r = c.m1([row("20560228", 38)], previous, [], 39, "20560228-20560229",
                 history=[row("20520229", 40)])
        self.assertEqual(r["missing_dates"], ["20560229"])
        self.assertIsNone(r["judgement"])


class SampleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads((sample_m1.models.OUT/"sample_m1.json").read_text("utf-8"))

    def test_remaining_budget_and_scenarios(self):
        d, r = self.data, self.data["result"]
        self.assertEqual((d["target"], r["n1"], r["n2"], r["sum"], r["cap"]), (39, 335, 30, 12517, 57))
        self.assertAlmostEqual(r["observed_mean"], 12517/335)
        self.assertAlmostEqual(r["previous_elapsed_mean"], 13311/335)
        self.assertAlmostEqual(r["observed_change_pct"], 100*(12517-13311)/13311)
        self.assertAlmostEqual(r["baseline"], 15637/365)
        self.assertEqual(len(r["reference"]), 15)
        self.assertEqual(r["reference"]["20541217"], (32+84+94)/3)
        self.assertAlmostEqual(sum(r["reference"].values()), 1216)
        self.assertAlmostEqual(r["F"], (1236+1216)/30)
        for name, multiplier in [("偏好", .85), ("中性", 1), ("偏差", 1.15)]:
            s = r["scenarios"][name]
            self.assertAlmostEqual(s["mean"], (12517+2452*multiplier)/365)
            self.assertAlmostEqual(s["change_pct"], 100*((12517+2452*multiplier)/15637-1))
            self.assertFalse(s["meets"])
        self.assertEqual(r["judgement"], "完成难度大")
        self.assertEqual(r["missing_dates"] + r["missing_previous"], [])

    def test_forecast_days_and_events(self):
        f, p = self.data["forecast"], self.data["result"]["processes"]
        self.assertEqual([r["date"] for r in f], [f"205412{d:02}" for d in range(2, 17)])
        self.assertEqual([r["models"] for r in f], [7]*10+[3]*5)
        self.assertEqual([r["pm25"] for r in f], [127,111,103,122,83,35,60,55,54,98,77,95,80,60,76])
        self.assertEqual(p["count"], 2)
        self.assertEqual([(e["start"], e["end"], e["continues"]) for e in p["near"]],
                         [("20541202", "20541206", False), ("20541211", "20541211", True)])
        self.assertEqual(p["extended"], {})

    @unittest.skipUnless(sample_input.available(sample_m1.models.ROOT), "本机未配置样板城市原始包")
    def test_rebuild_from_source(self):
        self.assertEqual(sample_m1.generate(sample_m1.models.ROOT), self.data)
