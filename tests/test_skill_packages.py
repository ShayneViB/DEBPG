"""技能题包的盲测合同、评分边界以及页面与题目时段回归。"""
from pipeline import sample_input
import csv
import json
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from pipeline import compute as c
from pipeline import skill_grade as grade
from pipeline import skill_tests as cases


# 手工按新一周七个实况与预报边界核对，用来检验评分器的偏差方向。
WEEK_RESPONSE = """七天级别预报均正确。
```json
{"各周":{"2054-11-21":{"级别天数":{"正确":7,"偏高":0,"偏低":0},"首污正确":7,"首污分母":7,
 "最差日期":"2054-11-26","范围偏差":{"2054-11-21":-25,"2054-11-22":-3,"2054-11-23":0,"2054-11-24":0,"2054-11-25":-10,"2054-11-26":-27,"2054-11-27":-14}}}}
```"""


class GradeTests(unittest.TestCase):
    def test_distributed_skills_include_calculation_rules(self):
        skills = cases.REPO/"dist"/"skills"
        def skill(role, card):
            return (skills/role/f"{card}.md").read_text("utf-8")

        for p in ("PM10", "O3_8h"):
            self.assertIn("/".join(map(str, c.BP[p])), skill("city", "D2"))
        for role in ("city", "prov"):
            text = skill(role, "W2")
            for p in c.POLS:
                self.assertIn("/".join(map(str, c.BP[p])), text)
            for old in ("0/35/75/115/150/250/350/500", "0/50/150/250/350/420/500/600"):
                self.assertIn(old, text)
        self.assertIn("20 个有效小时", skill("prov", "P2"))
        self.assertIn("红色为 H200≥48 且 H300≥24", skill("city", "P3"))
        self.assertIn("省级 PM2.5≤115", skill("prov", "P3"))
        for role in ("city", "prov"):
            self.assertIn("18 时至次日 05 时", skill(role, "P3"))
            self.assertIn("168 个钟点", skill(role, "P1"))

    def test_six_hour_net_change(self):
        for last, expected in [(11, (1, "上升")), (10, (0, "持平")), (9, (-1, "回落")),
                               (None, (None, None))]:
            self.assertEqual(c.d1_trend([100, 10, 8, 12, 12, 15, last]), expected)
        self.assertEqual(c.d1_trend([1, 2]), (None, None))

    def test_final_block_only(self):
        for text in ('```json\n{}\n```\n后记', '```json\n[]\n```', '```json\n{"a":1,"a":2}\n```',
                     '```json\n{"v":NaN}\n```', '{}'):
            with self.subTest(text=text), self.assertRaises(ValueError):
                grade.extract(text)
        self.assertEqual(grade.extract("示例\n```json\n{}\n```\n" + WEEK_RESPONSE),
                         grade.extract(WEEK_RESPONSE))

    def test_precision_and_wrong_fields(self):
        expected = grade.parse('{"峰值上限":3.12,"AQI":100,"n":1,"未知":null,"名单":[]}')
        actual = grade.parse('{"峰值上限":3.125,"AQI":100.001,"n":true,"名单":["错误"],"多余":null}')
        rows = list(grade.compare(expected, actual))
        self.assertEqual(sum(r[-1] for r in rows), 1)
        self.assertEqual(len(rows), 6)
        self.assertTrue(next(r[-1] for r in rows if '峰值上限' in r[0]))

    def test_midnight_period(self):
        self.assertEqual(cases.period("2054010105"), "12月31日夜间")
        self.assertEqual(cases.period("2054010106"), "1月1日上午")


@unittest.skipUnless(sample_input.available(cases.models.ROOT), "本机未配置样板城市原始包")
class PackageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        cls.base = Path(cls.temp.name)
        cases.generate(cases.models.ROOT, cls.base)

    def test_inventory_and_skill_text(self):
        all_cases = {p.parent.relative_to(self.base).as_posix() for p in self.base.glob("*/*/prompt.md")}
        self.assertEqual(all_cases, {"city/"+card for card in cases.CARDS} | {"prov/"+k for k in ("W4", "P2", "P3")})
        for name in all_cases:
            with self.subTest(case=name):
                folder = self.base/name
                skill = (cases.REPO/"dist"/"skills"/(name+".md")).read_text("utf-8")
                self.assertTrue((folder/"prompt.md").read_text("utf-8").startswith(skill))
                self.assertTrue(any(p.is_file() for p in (folder/"input").rglob("*")))
                self.assertTrue((folder/"answer.md").is_file())
                self.assertTrue(json.loads((folder/"answer.json").read_text("utf-8")))

    def test_blind_input_periods(self):
        # 直接抽读模型将收到的输入，防止只更新 README 或答案中的日期。
        for name in ("city/D2", "city/W4", "prov/W4", "city/P1", "city/P2", "prov/P2"):
            models = c.read_models(self.base/name/"input")
            self.assertEqual(len(models), 7)
            self.assertEqual({m["issue"] for m in models.values()}, {"2054112620"})
        for card, filename, field, start, end in [
                ("D1", "样板城市.tsv", "time", "2054112421", "2054112620"),
                ("D3", "人工滚动预报.tsv", "目标日", "2054-11-21", "2054-11-27"),
                ("W1", "2054-11-21.tsv", "日期", "2054-11-21", "2054-11-27"),
                ("W2", "历史同期.tsv", "date", "12-01", "12-10"),
                ("P5", "样板城市.tsv", "time", "2054021900", "2054022523"),
                ("M2", "预报评估.tsv", "目标日", "2054-11-01", "2054-11-30"),
                ("M3", "模式评估.tsv", "目标日", "2054-11-16", "2054-11-30")]:
            with self.subTest(card=card):
                with (self.base/"city"/card/"input"/filename).open(encoding="utf-8") as f:
                    dates = [r[field] for r in csv.DictReader(f, delimiter="\t")]
                self.assertEqual((min(dates), max(dates)), (start, end))

    def test_grade_complete_response_and_wrong_sign(self):
        folder = self.base/"city"/"W1"
        for text, expected, count in ((WEEK_RESPONSE, 0, "13/13"),
                                      (WEEK_RESPONSE.replace('":-27,', '":27,'), 1, "12/13")):
            with self.subTest(expected=expected):
                response = self.base/"response.md"
                response.write_text(text, encoding="utf-8")
                run = subprocess.run([sys.executable, "-X", "utf8", grade.__file__, folder/"answer.json", response],
                                     capture_output=True, encoding="utf-8")
                self.assertEqual(run.returncode, expected, run.stdout + run.stderr)
                self.assertIn(count, run.stdout)

    def test_m1_uses_only_data_available_by_november_2053(self):
        folder = self.base/"city"/"M1"
        self.assertIn("练习用目标", (folder/"prompt.md").read_text("utf-8"))
        for file, start, end, count in [("已过实况", "2053-01-01", "2053-11-30", 334),
                                        ("去年全年", "2052-01-01", "2052-12-31", 366),
                                        ("近三年同期", "2050-12-01", "2052-12-31", 93)]:
            with (folder/"input"/f"{file}.tsv").open(encoding="utf-8") as stream:
                dates = [r["date"] for r in csv.DictReader(stream, delimiter="\t")]
            self.assertEqual((min(dates), max(dates), len(set(dates))), (start, end, count))
        answer = json.loads((folder/"answer.json").read_text("utf-8"))
        self.assertEqual((answer["已过天数"], answer["剩余日均上限"], answer["历史替代天数"]), (334, 31, 31))
        self.assertAlmostEqual(answer["三种情景"]["中性"]["mean"], 42.8)
        self.assertIsNone(answer["剩余过程次数"])

    def test_release_recomputed_from_exported_files(self):
        for role in ("city", "prov"):
            folder = self.base/role/"P3"
            source = folder/"input"
            lines = (source/"obs_C001.txt").read_text("utf-8").splitlines()
            obs = [dict(zip(lines[0].split(), line.split())) for line in lines[1:]]
            self.assertEqual((len(obs), obs[0]["time"], obs[-1]["time"]), (96, "2054013021", "2054020320"))
            runs = c.read_models(source)
            for model in runs.values():
                self.assertEqual(model["issue"], "2054020320")
                self.assertEqual(len(model["hours"]), 168 if role == "city" else 72)
            result = c.p3(obs, runs, "橙色", role)
            answer = json.loads((folder/"answer.json").read_text("utf-8"))
            self.assertEqual(set(answer["各模式"]), set(result["models"]))
            for n, row in result["models"].items():
                self.assertEqual(answer["各模式"][n]["release"], cases.period(row["release"]))
            self.assertEqual(answer["建议"], result["advice"])


if __name__ == "__main__":
    unittest.main()
