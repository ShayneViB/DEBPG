"""第二轮审查的跨界过程、尖峰复核及闰年同期回归。"""
from pipeline import sample_input
import calendar
import tempfile
import unittest
from itertools import takewhile
from pathlib import Path
from unittest.mock import patch

from pipeline import compute as c, skill_tests as cases, skill_grade as grade, sample_models as x


def hours(start, values):
    return [dict(time=(c.stamp(start)+i*c.HOUR).strftime("%Y%m%d%H"), PM25=v,
                 PM10=30, CO=1, NO2=10, SO2=10, O3_1h=20) for i, v in enumerate(values)]


class ReviewRoundTwo(unittest.TestCase):
    @unittest.skipUnless(sample_input.available((x.ROOT/x.UPDATE)), "未安装十二月样板城市数据包")
    def test_downgrade_sample_64_hours(self):
        _, obs, models = x.release_inputs(x.ROOT/x.UPDATE)
        name = "动态择优 OEF"
        fc = [r for r in models[name]["hours"] if r["time"] > obs[-1]["time"]]
        vs = c.p2_hourly(obs+fc)["values"]
        high = lambda v: v is not None and v > 150
        before = list(takewhile(high, reversed(vs[:len(obs)])))
        after = list(takewhile(high, vs[len(obs):]))
        self.assertEqual((len(before), len(after)), (21, 43))
        self.assertEqual(c.p2_city_counts(before[::-1]+after)["level"], "橙色")
        self.assertIsNone(c.p3(obs, {name: models[name]}, "橙色")["models"][name]["downgrade"])

    def test_downgrade_counts_only_connected_observations(self):
        fc = hours("2054010500", [120]*36+[30]*40)
        for prefix, expected in [([30]*84+[120]*12, None), ([30]*83+[120]*12+[30], fc[0]["time"])]:
            obs = hours("2054010100", prefix)
            with self.subTest(expected=expected):
                r = c.p3(obs, {"A": {"hours": fc}}, "橙色", method="hour1")
                self.assertEqual(r["models"]["A"]["downgrade"], expected)

    def test_province_first_strict_fall_rebounds(self):
        obs = hours("2054010100", [115]*96)
        fc = hours("2054010500", [91,163,90]+[90]*36)
        self.assertEqual(c.rolling(obs+fc)["values"][95:99], [115,114,116,114.95833333333333])
        r = c.p3(obs, {"A": {"hours": fc}}, "橙色", role="prov")["models"]["A"]
        self.assertEqual((r["T0"], r["rebound"], r["next_fall"]),
                         tuple(h["time"] for h in fc[:3]))
        # 已有36个小时确实低于参考线时，超线仍属于第二次过程。
        low_obs = hours("2054010100", [114]*96)
        rebound_after_stable = hours("2054010500", [114, 162, 90]+[90]*36)
        stable = c.p3(low_obs, {"A": {"hours": rebound_after_stable}}, "橙色", role="prov")
        self.assertIsNone(stable["models"]["A"]["rebound"])

    def test_p5_post_spike_baseline(self):
        for values, expected in [([10,400,90], []), ([51,816,55], ["2054010101"])]:
            rows = [dict(h, pm10=h["PM25"], pm25=10, wind_ms=2, rh_pct=30, visibility_km=30)
                    for h in hours("2054010100", values)]
            with self.subTest(values=values), tempfile.TemporaryDirectory() as tmp:
                with patch.object(cases.obs, "p5_inputs", return_value=(rows, [])):
                    answer, _, _ = cases.p5(Path(tmp), Path("."))
                self.assertEqual(answer["待核尖峰"], expected)

    def test_p5_return_tolerance_boundaries(self):
        self.assertEqual(c.P5_RETURN_TOLERANCE_PCT, 25)
        tolerance = c.P5_RETURN_TOLERANCE_PCT
        for change, vis, expected in [
                (-tolerance, 30, True), (tolerance, 30, True),
                (tolerance + 0.01, 30, False), (-tolerance - 0.01, 30, False),
                (0, 29, False), (0, None, False)]:
            with self.subTest(change=change, vis=vis):
                rows = [dict(time=h["time"], pm10=h["PM25"], visibility_km=30)
                        for h in hours("2054010123", [100, 500, 100 + change])]
                rows[1]["visibility_km"] = vis
                self.assertEqual(c.p5_isolated_spikes(rows), ["2054010200"] if expected else [])
                self.assertEqual(c.p5_isolated_spikes(rows[1:]), [])

    @unittest.skipUnless(sample_input.available((x.ROOT/"2054-02沙尘")), "未安装沙尘包")
    def test_p5_grade_each_cleaned_field(self):
        with tempfile.TemporaryDirectory() as tmp:
            answer, _, _ = cases.p5(Path(tmp), x.ROOT)
        expected = {"满足条数", "判别", "好转时刻", "本市首超250", "四条依据",
                    "各市提前小时", "突升时刻", "逐小时比值"}
        clean = answer["剔除尖峰"]
        self.assertEqual(set(clean), expected)
        self.assertEqual(set(answer["保留尖峰"]), expected)
        for key in expected:
            with self.subTest(key=key):
                actual = dict(answer, 剔除尖峰={k:v for k,v in clean.items() if k != key})
                errors = [path for path, _, _, ok in grade.compare(answer, actual) if not ok]
                self.assertTrue(errors)
                self.assertTrue(all(path.startswith(f'$["剔除尖峰"]["{key}"]') for path in errors))

    def test_m1_real_february_in_each_year(self):
        for year in (2056, 2057):
            def feb(y):
                return [dict(date=f"{y}02{d:02}", pm25=d) for d in range(1, calendar.monthrange(y, 2)[1]+1)]
            current, last = feb(year), feb(year-1)
            period = (current[0]["date"], current[-1]["date"])
            with self.subTest(year=year):
                r = c.m1(current[:-1], last, current[-1:], 70, period)
                self.assertEqual(r["N"], len(current))
                self.assertEqual(r["missing_previous"], [])
                self.assertEqual(r["baseline"], (len(last)+1)/2)
                self.assertEqual(r["judgement"], "大概率完成")
                closed = c.m1([dict(row, date=row["date"][4:]) for row in current],
                              last, [], 70, period)
                self.assertIsNone(c.m1(current[:1], last, [], 70)["judgement"])
                self.assertEqual(closed["missing_dates"], [])
                self.assertEqual(closed["judgement"], "已完成")
                self.assertEqual(closed["scenarios"]["中性"]["mean"], (len(current)+1)/2)
                r = c.m1(current[:-1], last[:-1], current[-1:], 70, period)
                self.assertEqual(r["missing_previous"], [last[-1]["date"]])
                self.assertIsNone(r["judgement"])
