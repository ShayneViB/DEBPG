"""样板城市会商案例的口径及页面回归检查，使用仓库内的生成数据。"""
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from cards import d1, p5, w2


class ObservationCards(unittest.TestCase):
    def test_d1_briefing_and_hourly_details(self):
        self.assertIn("昨天夜间到今天白天", d1.CARD["expect"])
        briefing = d1.CARD["say_city"]
        self.assertEqual(briefing.count("。"), 3)
        self.assertNotRegex(briefing, r"\d+\s*时")
        summary, details = d1.near_table().split("<details>")
        self.assertEqual(summary.count("<tr>") - 1, 8)
        self.assertEqual(details.count("<tr>") - 1, 48)

    def test_w2_forecast_uses_only_prior_years(self):
        self.assertEqual(set(w2.HISTORY), {"2051", "2052", "2053"})
        for field in ("pack", "expect", "say_city", "say_prov"):
            with self.subTest(field=field):
                self.assertNotIn(w2.RETRO["year"], w2.CARD[field])
        self.assertLessEqual(len(re.sub("<[^>]+>", "", w2.CARD["say_city"])), 100)
        for figure in w2.figs():
            before, after = figure.split("<details>")
            self.assertNotIn(w2.RETRO["year"], before)
            self.assertIn("2054 年事后回算示范", after)
        for year, (old, new) in zip(("2051", "2052", "2053"), [(4, 7), (1, 2), (1, 2)]):
            hist = w2.HISTORY[year]
            self.assertEqual(w2.changes(hist["days"])[:2], (old, new))
            self.assertEqual(hist["additional"], new - old)
        self.assertIn("旧标准 2 天 → 新标准 4 天", w2.figs()[1])

    def test_dust_peaks_and_response(self):
        peak = p5.HOURS[p5.DATA["peak"]]
        self.assertEqual((peak["time"], peak["pm10"]), ("2053-04-12 01", 2049))
        self.assertIn("23 时再次升至 867", p5.two_waves())
        self.assertEqual(p5.HOURS[p5.DATA["first"]["上游城市八"]]["time"], "2053-04-10 23")
        self.assertEqual(p5.DATA["leads"]["上游城市八"], 18)
        self.assertIn("展开图表一", p5.CARD["expect"])
        for field in ("say_city", "say_prov"):
            self.assertIn(p5.RESPONSE, p5.CARD[field])
