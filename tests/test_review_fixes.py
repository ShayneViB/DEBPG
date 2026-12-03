"""整体审查第一轮的复现数据和边界。"""
from pipeline import sample_input
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pipeline import compute as c, skill_tests as cases, sample_archive as archive, sample_models as x


def hours(start, values):
    return [dict(time=(c.stamp(start) + i*c.HOUR).strftime("%Y%m%d%H"), PM25=v,
                 PM10=30, CO=1, NO2=10, SO2=10, O3_1h=20) for i, v in enumerate(values)]


class ReviewFixes(unittest.TestCase):
    @unittest.skipUnless(sample_input.available((x.ROOT/"2054-12-02更新")), "未安装更新包")
    def test_p3_december_observed_trend(self):
        issue, obs, models = x.release_inputs(x.ROOT/"2054-12-02更新")
        self.assertEqual((issue, obs[-1]["time"]), ("2054120120", "2054120213"))
        r = c.p3(obs, models, "橙色")
        self.assertEqual(r["observed"]["values"][-1], 187)
        self.assertIs(r["observed_below"], False)
        self.assertEqual(r["observed_trend"], "上升")
        self.assertIn("反弹风险，建议维持", r["advice"])

    def test_p3_process_boundaries(self):
        obs = hours("2054010100", [30]*96)
        def forecast(values, start="2054010500"):
            return c.p3(obs, {"A": {"hours": hours(start, values)}}, "橙色",
                        method="hour1")["models"]["A"]
        with self.subTest("橙降黄"):
            self.assertEqual(forecast([120]*36+[30]*132)["downgrade"], "2054010500")
            self.assertIsNone(forecast([120]*48+[30]*120)["downgrade"])
        with self.subTest("两次未来过程"):
            self.assertFalse(forecast([120]+[30]*12+[120]+[30]*154)["merge"])
        with self.subTest("空两天"):
            self.assertFalse(forecast([30]*168, "2054010700")["seven_days_verified"])
        with self.subTest("第37小时为独立过程"):
            r = c.p3_release(list(range(37)), [150]*36+[158])
            self.assertIsNone(r["rebound"])
            self.assertEqual(r["release"], 0)
            obs[-37]["PM25"] = 120
            following = forecast([30]+[120]+[30]*166)
            self.assertIsNone(following["rebound"])
            self.assertFalse(following["merge"])

    def test_w4_ozone_day_validity(self):
        rows = hours("2054010100", [10]*25)
        for i, h in enumerate(rows):
            h["O3_8h"] = 150 if 8 <= i <= 10 else None
        def day():
            return c.w4_daily(rows)["days"][0]
        self.assertIsNone(day()["conc"]["O3_8h"])
        self.assertEqual((day()["aqi"], day()["prim"]), (30, []))
        rows[24]["O3_8h"] = 161
        self.assertEqual(day()["conc"]["O3_8h"], 161)
        for h in rows[11:21]:
            h["O3_8h"] = 120
        rows[24]["O3_8h"] = 160
        self.assertEqual(day()["conc"]["O3_8h"], 160)
        rows[20]["O3_8h"] = None
        self.assertIsNone(day()["conc"]["O3_8h"])

    def test_iaqi_decimal_integer_boundaries(self):
        for p, v, expected in [("CO", 2.2, 55), ("PM25", 119.9, 157)]:
            with self.subTest(p):
                self.assertEqual(c.iaqi(p, v), expected)
        for p, breaks in c.BP.items():
            self.assertEqual([c.iaqi(p, v) for v in breaks], c.IAQI[:len(breaks)])

    @unittest.skipUnless(sample_input.available((x.ROOT/"2054-02沙尘")), "未安装沙尘包")
    def test_p5_spike_both_answers(self):
        with tempfile.TemporaryDirectory() as tmp:
            ans, _, _ = cases.p5(Path(tmp), x.ROOT)
        self.assertEqual(ans["待核尖峰"], ["2054021919"])
        for key, n, t in [("保留尖峰", 2, "2054021920"), ("剔除尖峰", 3, "2054022505")]:
            self.assertEqual((ans[key]["满足条数"], ans[key]["好转时刻"]), (n, t))

    def test_m2_missing_observation(self):
        row = dict(datadate="2054-01-03", correct_date="2054-01-02", predictiontime="2054-01-01",
                   code="C001", predictioninterval=2, aqi_min=50, aqi_max=60, aqi_min_level="优",
                   aqi_max_level="良", primary_pollutant="PM2.5")
        with patch.object(archive, "observations", return_value={}), patch.object(archive, "records", return_value=[row]):
            result = archive.archive_m2(Path("."))
        self.assertEqual(len(result["rows"]), 1)
        for field in ("obs_aqi", "obs_level", "obs_primary"):
            self.assertIsNone(result["rows"][0][field])
        for field in ("aqi", "level", "primary"):
            self.assertEqual(result["groups"]["24"]["all"][field]["n"], 0)
        self.assertEqual(result["groups"]["24"]["all"]["cross"]["n"], 1)

    def test_m1_missing_period_tail(self):
        r = c.m1([dict(date="1101", pm25=60)], [], [dict(date="1102", pm25=60)], 70, "1101-1130")
        self.assertEqual(r["N"], 30)
        self.assertEqual(r["missing_dates"], [f"205411{d:02}" for d in range(3, 31)])
        self.assertIsNone(r["judgement"])
