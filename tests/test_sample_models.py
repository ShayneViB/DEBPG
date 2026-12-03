"""逐时预报分指数、真实包重算，以及页面标准答案逐行对照。"""
from pipeline import sample_input
import json
import os
import sys
import unittest
from pathlib import Path

from pipeline import compute as c
from pipeline import sample_models as x

ROOT = x.ROOT
sys.path.insert(0, str(x.OUT.parent))
from cards import d2, p1, p2, p3, w4


class HourlyAQI(unittest.TestCase):
    def test_all_hourly_breakpoints_in_algorithm_and_prompts(self):
        limits = {"SO2": (0,150,500,650,800), "NO2": (0,100,200,700,1200,2340,3090,3840),
                  "CO": (0,5,10,35,60,90,120,150), "O3_1h": (0,160,200,300,400,800,1000,1200),
                  "PM25": (0,35,60,115,150,250,350,500), "PM10": (0,50,120,250,350,420,500,600)}
        row = dict.fromkeys(limits, 0)
        row["time"] = "2054120100"
        for pollutant, breakpoints in limits.items():
            for value, iaqi in zip(breakpoints, (0,50,100,150,200,300,400,500)):
                with self.subTest(pollutant=pollutant, value=value):
                    r = c.p2_hour1([dict(row, **{pollutant: value})])
                    self.assertEqual(r["indices"][pollutant], [iaqi])
            for card in (p2, p3):
                self.assertIn("/".join(map(str, breakpoints)), card.CARD["prompt_city"])
                self.assertIn("高于 800 时 IAQI 按 200 计", card.CARD["prompt_city"])

    def test_six_pollutants_rounding_and_missing(self):
        row = dict(time="2054120100", PM25=60.5, PM10=120, O3_1h=200, SO2=500, NO2=200, CO=10.04)
        result = c.p2_hourly([row], method="hour1")
        self.assertEqual(result["values"], [100])
        self.assertTrue(all(v == [100] for v in result["indices"].values()))
        for key, value, expected in [("SO2", 810, 200), ("CO", 60, 200), ("NO2", 2340, 300),
                                     ("O3_1h", 800, 300), ("PM10", 350, 200), ("PM25", 150, 200)]:
            with self.subTest(key=key):
                self.assertEqual(c.p2_hourly([dict(row, **{key: value})], "hour1")["values"], [expected])
        self.assertEqual(c.p2_hourly([dict(row, SO2=None)], "hour1")["values"], [None])
        self.assertEqual(c.p2_hourly([dict(row, SO2=None, PM25=115)], "hour1")["values"], [150])
        self.assertEqual(c.p2_hourly([row])["values"], [None])
        with self.assertRaises(ValueError):
            c.p2_hourly([row], "other")


class RealWarningCards(unittest.TestCase):
    @unittest.skipUnless(sample_input.available((ROOT/x.JAN/"forecast"/x.ISSUE)), "本机无样板城市一月数据包")
    def test_p2_real_forecast_and_answers(self):
        models = x.models_at(ROOT/x.JAN, x.ISSUE)
        saved = json.loads((x.OUT/"sample_models_january.json").read_text(encoding="utf-8"))["p2"]
        for key, role, method in [("city", "city", "roll24"), ("hour1", "city", "hour1"), ("prov", "prov", "roll24")]:
            result = c.p2(models, role, method=method)
            self.assertEqual(saved[key]["advice"], result["advice"])
            for name, actual in result["models"].items():
                row = saved[key]["models"][name]
                self.assertEqual(row, {k: actual[k] for k in row})
                if key != "hour1":
                    answer = p2.CARD["expect_city" if role == "city" else "expect"]
                    fields = ("max", "H150", "H200", "H300") if role == "city" else ("H_mid", "H_heavy", "H_severe", "N_short")
                    expected = "".join(f"<td>{actual[k]:g}</td>" for k in fields)
                    if role == "prov":
                        expected = f"<td>{actual['rolling_max']:.1f}</td>" + expected
                    self.assertIn(f"<td>{name}</td>{expected}<td>{actual['level']}</td>", answer)
            self.assertEqual(len(result["models"]), 7)
        self.assertEqual(set(saved["city"]["reached"]), {"MODELA", "神经网络 DNN"})
        self.assertEqual(saved["hour1"]["models"]["MODELA"]["level"], "黄色")
        self.assertEqual(saved["hour1"]["reached"], ["神经网络 DNN"])
        self.assertEqual(saved["prov"]["reached"], ["MODELA"])

    @unittest.skipUnless(sample_input.available((ROOT/x.UPDATE/"forecast")), "本机无样板城市十二月更新包")
    def test_p3_latest_forecast_observations_and_answers(self):
        issue, obs, models = x.release_inputs(ROOT/x.UPDATE)
        self.assertEqual((issue, obs[0]["time"], obs[-1]["time"]),
                         ("2054120120", "2054112814", "2054120213"))
        self.assertEqual(len(obs), 96)
        saved = json.loads((x.OUT/"sample_models_november.json").read_text(encoding="utf-8"))
        for key, role, method in [("city", "city", "roll24"), ("hour1", "city", "hour1"), ("prov", "prov", "roll24")]:
            result = c.p3(obs, models, "橙色", role, method=method)
            observed = result.pop("observed")
            self.assertEqual(saved[key], dict(result, observed_last=observed["values"][-1]))
            self.assertFalse(result["observed_below"])
            self.assertEqual(result["advice"], "存在反弹风险，建议维持")
            confirmed = {n: r["release"] for n, r in result["models"].items() if r["release"]}
            self.assertEqual(confirmed, {"CAMx": "2054120310", "CMAQ": "2054120311"} if method == "hour1" else
                             {"CAMx": "2054120400", "CMAQ": "2054120319", "WRF-Chem": "2054120322"})
            if key != "hour1":
                answer = p3.CARD["expect_city" if role == "city" else "expect"]
                self.assertIn(result["advice"], answer)
                for name, r in result["models"].items():
                    rebound = p3.period(r["rebound"]) if r["rebound"] else ("未检出" if r["rebound_window_complete"] else "窗口不完整")
                    cells = [name, p3.period(r["T0"]), rebound,
                             p3.period(r["next_fall"]), p3.period(r["release"])]
                    self.assertIn("".join(f"<td>{v}</td>" for v in cells), answer)
                    self.assertTrue(not r["release"] or r["release"] > obs[-1]["time"])


class Reporting(unittest.TestCase):
    def test_release_history_coverage(self):
        # 115 < 120 < 150，全程仅中度且无短时重度。以末时滑动值比较参考线，窗口未展开时才未知。
        start = c.stamp("2054112718")
        obs = [dict(time=(start+i*c.HOUR).strftime("%Y%m%d%H"), PM25=120, PM10=100) for i in range(96)]
        self.assertIsNone(c.p3(obs[-23:], {}, "橙色", "prov")["observed_below"])
        self.assertFalse(c.p3(obs, {}, "橙色", "prov")["observed_below"])
        self.assertFalse(c.p3(obs, {}, "橙色", "city")["observed_below"])

    def test_report_uses_periods_and_keeps_review_notes_separate(self):
        self.assertEqual(p1.period("2054010105"), "12月31日夜间")
        for card in (p1, p3):
            for key in ("expect", "expect_city", "say_prov", "say_city"):
                if key in card.CARD:
                    self.assertNotRegex(card.CARD[key], r"\d(?:日|/\d+)\s*\d+\s*时")
        for key in ("say_city", "expect_city"):
            self.assertIn("187，", p3.CARD[key])
            self.assertNotIn("187.00", p3.CARD[key])
        for key in ("expect", "expect_city", "say_city", "say_prov"):
            self.assertIn("待实际解除后核对", p3.CARD[key])
        for card in (w4, d2):
            for key in ("say_city", "say_prov"):
                self.assertNotRegex(card.CARD.get(key, ""), "待预报员|待核实|需核对")
        self.assertIn("污染过程已经开始", p1.CARD["say_city"])
