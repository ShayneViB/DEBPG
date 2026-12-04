"""W3/P4 的阈值边界、缺报与起报批次回归。"""
from pipeline import sample_input
import json
import unittest
from xml.etree import ElementTree

from build import CARDS, for_role

from pipeline import compute as c
from pipeline import sample_weather_source as x


class WeatherBoundaries(unittest.TestCase):
    def test_thresholds_and_transitions(self):
        base = dict(wind_ms=2, rh_pct=70, pblh_m=500, precip_mm=1, dt24_c=0)
        variants = [{}, dict(wind_ms=1.9, rh_pct=71, precip_mm=0.99),
                    dict(wind_ms=1.9, pblh_m=499), dict(wind_ms=3, dt24_c=-3),
                    dict(wind_ms=3), dict(precip_mm=5)]
        rows = [dict(base | v, date=f"2054-01-{i:02d}") for i,v in enumerate(variants,1)]
        answer = c.w3(rows)
        self.assertEqual([(r["bad"],r["good"]) for r in answer["days"]],
                         [(0,0),(2,0),(2,0),(0,1),(0,0),(0,1)])
        self.assertEqual([r["mark"] for r in answer["days"]], ["","转差","持续转差","转折","",""])
        self.assertEqual(answer["segments"][1]["end"], "2054-01-03")

    def test_missing_day_does_not_bridge(self):
        data = {"2054-01-31":dict(temp_c=6, wind_ms=1, rh_pct=85, precip_mm=0),
                "2054-02-02":dict(temp_c=1, wind_ms=1, rh_pct=85, precip_mm=-0.02)}
        a,b,d = c.w3_weather_days(data, ["2054-01-31","2054-02-01","2054-02-02"])["days"]
        self.assertEqual((a["grade"],b["grade"],d["bad"],d["mark"]), ("较差","缺报",1,""))
        self.assertIsNone(d["dt24_c"])
        self.assertIsNone(d["precip_mm"])


class SourceBoundaries(unittest.TestCase):
    def test_denominator_and_strict_transport_rule(self):
        def row(group,value):
            return dict(group=group,region=group,sectors={"工业":value})
        rows = [row("本地",0.3),row("省内其他",0.3),row("外省",0.3),row("其他及初始场",0.1)]
        ans = c.p4(rows)
        self.assertFalse(ans["transport"])
        self.assertEqual(ans["groups"]["外省"],30)
        self.assertTrue(c.p4(rows+[row("省内其他",0.01)])["transport"])
        self.assertTrue(c.p4(rows+[row("外省",0.01)])["transport"])
        self.assertIsNone(c.p4([row("本地",0)])["groups"]["本地"])
        with self.assertRaises(ValueError):
            c.p4([row("本地",-999)])

    def test_lag_and_wind(self):
        times = [f"20540124{h:02d}" for h in range(6)]
        rows = [dict(city=city,time=t,aqi=(101 if h>=start else 100))
                for city,start in (("本市",4),("邻市",1)) for h,t in enumerate(times)]
        result = c.p4_cities(rows,"本市",dict.fromkeys(times,"东"),{"邻市":"东"})
        self.assertEqual((result["lag"]["邻市"],result["leaders"],result["overlap"]["邻市"]),(-3,["邻市"],2))
        tied = c.p4_cities(rows,"本市",{times[4]:"北", times[5]:"东"},{"邻市":"东"})
        self.assertEqual(tied["upstream"],[])
        self.assertEqual(c.p4_trajectory([dict(hour=0,lat=0,lon=0),dict(hour=-24,lat=0,lon=1)]),
                         [dict(hour=-24,direction="东",km=111)])


class SampleRegression(unittest.TestCase):
    def test_checked_in_weather(self):
        data = json.loads((x.OUT/"sample_w3.json").read_text(encoding="utf8"))
        fc = data["forecast"]["days"]
        obs = data["observed"]["days"]
        self.assertEqual((data["issue"],len(fc)),("2054-01-22 08:00:00",10))
        self.assertEqual([r["date"] for r in fc if r["grade"]=="缺报"],["2054-01-28","2054-02-01"])
        self.assertEqual(sum(f["grade"]==o["grade"] for f,o in zip(fc,obs)),4)
        self.assertEqual((fc[6]["wind_ms"],obs[6]["wind_ms"],fc[6]["precip_mm"],obs[6]["precip_mm"]),
                         (6.47,3.45,2.78,2.2))
        self.assertTrue(all(r.get("pblh_m") is None for r in fc+obs))

    def test_checked_in_source(self):
        data = json.loads((x.OUT/"sample_p4.json").read_text(encoding="utf8"))
        a,b,d = data["days"]
        self.assertEqual(a["source"]["groups"],{"本地":19.17,"省内其他":52.35,"外省":22.77,"其他及初始场":5.71})
        self.assertEqual(b["source"]["regions"]["协作省份甲"],30.78)
        self.assertEqual(a["source"]["sectors"]["民用"],37.47)
        self.assertIsNone(d["source"])
        self.assertIsNone(a["audit"]["exact_pm"])
        self.assertAlmostEqual(a["source"]["total"],48.33679555)
        self.assertEqual(a["audit"]["evening_pm"],73.875)
        self.assertEqual(b["audit"]["evening_pm"],102.5)
        self.assertEqual(b["audit"]["l1"]["regions"]["区域 R02"],98.69)
        obs = data["comparison"]
        self.assertEqual(len(obs["aqi_by_hour"]),72)
        self.assertEqual(set(obs["lag"].values()),{None})
        self.assertEqual((len(obs["overlap"]),obs["overlap"]["上游城市三"],obs["wind_counts"]["东北"]),(7,55,22))

    def test_rain_history_and_reporting_rule(self):
        data = json.loads((x.OUT/"sample_w3.json").read_text(encoding="utf8"))
        node, = [n for n in data["nodes"] if n["date"] == "2054-01-30" and n["event"] == "弱降水"]
        self.assertEqual(node["rain_history"], [6.60, 5.95, 1.15])
        card = CARDS["W3"]
        self.assertIn("降水小于 1 mm", dict(card["rules"])["不利信号"])
        self.assertIn("6.60 / 5.95 / 1.15 mm", "".join(card["figs"]()))
        for role in ("city", "prov"):
            self.assertIn("1 月 28 日和 2 月 1 日缺报", card["say_"+role])

    def test_source_pack_and_ranked_details(self):
        from cards.p4 import region_details

        data = json.loads((x.OUT/"sample_p4.json").read_text(encoding="utf8"))
        pack = CARDS["P4"]["pack"]
        for r in data["input_examples"]:
            self.assertEqual(len(r["sectors"]), 8)
            self.assertIn("  ".join(str(v) for v in r["sectors"].values()), pack)
            daily = data["days"][1]["source"]
            self.assertEqual(c.rnd(100*sum(r["sectors"].values())/daily["total"],2),
                             daily["regions"][r["region"]])
        root = ElementTree.fromstring("<section>"+region_details()+"</section>")
        tables = root.findall("./div/table")
        self.assertEqual(len(tables), 2)
        for table in tables:
            nums = [float(row[-1].text.rstrip("%")) for row in table.findall("tr")[1:]]
            self.assertEqual(nums, sorted(nums,reverse=True))
            self.assertGreater(min(nums),0)
        self.assertEqual(len(root.findall("details")), 2)
        for row in root.findall(".//details//tr")[1:]:
            if row.findall("td"):
                self.assertEqual(row[-1].text, "0.00 %")

    def test_reporting_limits_reach_both_roles_and_skills(self):
        for role in ("city","prov"):
            card = for_role(CARDS["P4"],role)
            speech = card["say"]
            skill = (x.OUT.parents[1]/"dist"/"skills"/role/"P4.md").read_text(encoding="utf8")
            for words in ("33.77%", "43.47%", "30.78%", "未闭合", "层位待核实",
                          "缺清洁时段对比和轨迹", "暂不定性本地还是外来为主"):
                self.assertIn(words, speech)
                self.assertIn(words, skill)
            self.assertIn("层位和合计闭合待模型组确认", skill)

    @unittest.skipUnless(sample_input.available(x.DATA),"本机无样板城市原始包")
    def test_regenerate_from_readonly_package(self):
        for name, fn in (("w3",x.make_w3),("p4",x.make_p4)):
            self.assertEqual(fn(x.DATA),json.loads((x.OUT/f"sample_{name}.json").read_text(encoding="utf8")))
