"""样板城市存档回归与评估边界。实际数据包未安装时跳过对应回归。"""
from pipeline import sample_input
import csv
import sys
import unittest

from pipeline import compute as c
from pipeline import sample_archive as archive
sys.path.insert(0, str(archive.OUTPUT.parent))
from cards import d3, m2, w1


class AssessmentBoundaries(unittest.TestCase):
    def test_d3_example_supports_the_published_answer(self):
        # 从读者可复制的样例重新计算，避免摘录漏掉中间起报或模式。
        body = d3.CARD["pack"].split("<pre>")[1].split("</pre>")[0]
        manual, observed, models = [list(csv.reader(t.splitlines(), delimiter="\t"))[1:]
                                    for t in body.split("\n\n")]
        target, obs_aqi = observed[0]
        rows = [dict(issue=i, target=t, fc_lo=int(lo), fc_hi=int(hi), level=level)
                for i,t,lo,hi,level in manual]
        result = c.d3(rows, [dict(target=target, obs_aqi=int(obs_aqi))])["targets"][target]
        self.assertEqual([r["issue"] for r in result["issues"][-3:]],
                         ["2054-01-20", "2054-01-21", "2054-01-22"])
        self.assertEqual((result["stability"], result["hit"]), ("稳定", False))
        self.assertEqual(len(models), 49)
        latest = [int(value) for issue, day, name, value in models if issue == "2054-01-22" and day == target]
        self.assertEqual(c.d3_model_summary(latest), dict(median=122, upper=212))
        for value in ("稳定", "125–155", "188", "122", "212"):
            self.assertIn(value, d3.CARD["expect"])

    def test_archive_timing_and_weekly_error_direction(self):
        for view in (d3.figs()[0], w1.CARD["pack"], m2.CARD["pack"]):
            self.assertIn(archive.MANUAL_TIMING, view)
        week = w1.WEEKS[0]
        worst = week["worst"]
        evidence = week["diagnosis"]["人工订正偏差"]["evidence"]
        self.assertEqual(worst["range_error"], 142 - 105)
        self.assertEqual(evidence, {"model_bias": 142 - 155, "forecast_midpoint_bias": 142 - 90})
        row = next(d for d in week["days"] if d["date"] == "2054-01-28")
        self.assertFalse(c.w1_row(row)["primary_hit"])
        self.assertTrue(c.m2_row(row)["primary_hit"])

    def test_m2_official_range_and_primary(self):
        for lo, hi, expected in [(0, 8, (0, 14)), (40, 60, (40, 60)),
                                 (50, 51, (41, 61)), (85, 106, (77, 115))]:
            with self.subTest(lo=lo, hi=hi):
                row = dict(fc_lo=lo, fc_hi=hi, fc_primary="PM2.5",
                           obs_primary="PM10,PM2.5", obs_aqi=expected[1])
                result = c.m2_row(row)
                self.assertEqual((result["assessment_lo"], result["assessment_hi"]), expected)
                self.assertTrue(result["range_hit"])
                self.assertEqual(result["primary_hit"], True if expected[1] > 50 else None)

    def test_w1_prioritizes_range_miss_even_when_level_hits(self):
        rows = [dict(date="2054-01-29", fc_level="轻", fc_lo=120, fc_hi=150, obs_aqi=157, obs_level="中"),
                dict(date="2054-01-30", fc_level="良-轻", fc_lo=75, fc_hi=105, obs_aqi=142, obs_level="轻")]
        result = c.w1(rows)
        self.assertEqual(result["worst"]["date"], "2054-01-30")
        self.assertEqual(result["worst"]["reasons"], ["待查"])


JAN = archive.ROOT / archive.JAN


@unittest.skipUnless(sample_input.available(JAN), "未安装样板城市 2054 年 1 月数据包")
class SampleArchiveRegression(unittest.TestCase):
    def test_monthly_manual_accuracy(self):
        groups = archive.archive_m2(JAN)["groups"]
        self.assertEqual(groups["72"]["all"]["range_misses"],
                         {"优良日": {"偏高": 9, "偏低": 0}, "污染日": {"偏高": 0, "偏低": 7}})
        self.assertEqual(sum(group["all"]["published_exceeds"] for group in groups.values()), 9)
        for h, hits in (("24", (30, 20, 29)), ("48", (27, 18, 29)), ("72", (27, 15, 28))):
            group = groups[h]["all"]
            self.assertEqual(group["N"], 31)
            self.assertEqual(groups[h]["polluted"]["N"], 17)
            for key, count, n in zip(("level", "aqi", "primary"), hits, (31, 31, 29)):
                self.assertEqual(group[key]["n"], n)
                self.assertAlmostEqual(group[key]["pct"], count * 100 / n)

    def test_fifteen_days_model_metrics(self):
        result = archive.archive_m3(JAN)
        self.assertEqual(result["reference"], {"PM25": ["神经网络 DNN"], "O3": ["MODELA"], "AQI": ["MODELA"]})
        for models in result["metrics"].values():
            self.assertEqual(len(models), 7)
            self.assertTrue(all(m["N"] == 15 for m in models.values()))
        aqi = result["metrics"]["AQI"]["MODELA"]
        self.assertEqual((aqi["polluted"], aqi["hit"]), (12, 80))
        self.assertAlmostEqual(aqi["rmse"], 25.818597948, places=7)
        # 独立汇总原始小时预报的 15 个日均及实况：预报之和 1428，实况之和 1413。
        self.assertAlmostEqual(result["metrics"]["PM25"]["神经网络 DNN"]["nmb"], 100 * (1428 - 1413) / 1413)
