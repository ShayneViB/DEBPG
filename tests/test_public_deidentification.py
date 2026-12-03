"""扫描 Git 跟踪的文本、路径以及实际发布目录。私有清单缺席时按最小指纹集检查。"""
import calendar
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import unittest
from datetime import date

from pipeline import sample_input

ROOT = Path(__file__).resolve().parents[1]
# 仅保留指纹，使公开测试自身也不会披露来源。数字须是完整标识，不能误报测量小数。
MINIMUM = {
    "129f394a20dc282488354893662a75e829f5201bcaa6c712da843232e8ace491",
    "148b1936e68858f2389397620fac2503c820834698213d17da0b6694e6ef61c3",
    "18ccab662f456f253f14a9d18fb7ab01028c9ff52394d5ba1a04f8abe1e2cead",
    "20cf004c0df242b7d9ee6141e6887dcdb3f1e700ab5183a2388f9a4accd9de4c",
    "2308af5a22cbc2556647bad2fa55eb4cfc8540626f9973bcc079f215b65bc5df",
    "254821508ae6f58468531a4b1ce47c62e6d323d23cea6c737900a6c84b5ad1e4",
    "2d3b0fd944ccc36b3099f3db9669dc242909a486209c3810f72e09345492e637",
    "2f459ce349d9a2b4a7a9831a396f19dc120498ae0936b8441b07661a41825f3c",
    "3b29c7a56fdd1e99011341fed89b86930cb695abdbacef0dc46783e898554c73",
    "48afd8d3b9269706441edbb837722c1019c53fc8cb8ca02b64acd3250f55d7a9",
    "4cdd6ed2d220996dd8ae3a2ebdf3e9caef5c418306bb3dc490e09de332bfca26",
    "568fa7ae922dbcb4261b3a06703f50d9ca5fb884d79f9806293abc00107b3e1d",
    "655536fed18fd5d3b1363c5d2c95d5b7ba29f41dd98be68ad688989f6558e141",
    "66071267b316e1ba81cdc5898c797c7efe87e7f999a26859e8868c854b752f85",
    "7049339bb48df0e4d39531682f55dd2a96183143b133f419b997f102e500622b",
    "7b0d98ba3f8ae23c2528e416af35b59a1dfd9fa66a0e8fceb978058795151075",
    "7d5d5e61c628686d134a1f5105f5f1754791880b736a1cb3ed8776e099fd5daa",
    "84a591f642ed83787f24ba7fe9c23927a19cbb4e80731631a64b55176ec65288",
    "85da183b0683e5f74b8ebdf5e3ec9fc2978e1deb4fa8de9a502401c4ae827734",
    "88c837b24b4dab1ae05604e1d6c1a94f16f2e4031a210c1e610cc8a544d19143",
    "9eeb41f8da9ff2ad365247d196863fbbf822ebe4c4ec37dea9ec0810b4063651",
    "a8027f71a8e38bcb912f7c24ae1415cd151af10b84f30d5f2429a532b2be3a5c",
    "a9b01d90ceb1bb6db7250b145bbc4a35d8852258df337568c8068cbeadc8fa52",
    "be3eb25b41e9308697d449cf8fb5c1f0881494a1507f5bbd9b21f998c9e8c781",
    "c314d9dc739577d53b765b0b1391fdd580b9c92a02626edec25f9c6dbd657b59",
    "c690fe6240419c660085033ab46d8fd7a71c95f32da22d48e107267b9faec133",
    "d222587118255cbd586896d7436a27a9b32ac3b9c6e1e8dea586a81320dbc494",
    "d3ef559a4a51fe76653745c2490bc934632ec741ed37d3ff6e926df6a0d8ce88",
    "da76ec3235104d1258ec2fd7cc5d9f8950e438a6cc0ac403fec82862a38d99eb",
    "e2d11378ac1898ded6544f9f63b6d7f3fba098c7aa1be7afd41ce585da40a7bc",
    "e701d57614c2f9bdd910c037817639b8b5dc723820f4aa7ef6df141ff4f5f84f",
    "e868dd926e70a69ccf36224eb5a828841684270f9889d906963ee012dc01b3f5",
    "eee4f90829f0c9855cc89fe95f7367047bed6b9b8a4c75912ad5213d04f60e0b",
}
DATES = re.compile(
    r"(?<!\d)(?P<year>(?:19|20)\d{2})(?:"
    r"(?P<month>\d{2})(?P<day>\d{2})(?:\d{2}(?:\d{2}(?:\d{2})?)?)?(?!\d)"
    r"|\s*[-/.年]\s*(?P<m>\d{1,2})\s*[-/.月]\s*(?P<d>\d{1,2})(?!\d))"
)
MONTHS = re.compile(r"(?<!\d)((?:19|20)\d{2})(?:\s*[-/年]\s*(\d{1,2})|([01]\d))(?!\d)")
CONSTRUCTORS = re.compile(r"\b(?:date|datetime)\(\s*((?:19|20)\d{2})\s*,\s*(\d{1,2})\s*,\s*(\d{1,2})\b")
TOKENS = re.compile(r"[\u3400-\u9fff]+|[A-Za-z]+|(?<!\d)(?<!\d\.)\d+(?!\d|\.\d)")


def fallback(line):
    for match in TOKENS.finditer(line):
        token = match[0]
        if token.isascii():
            candidates = [token.lower()]
        else:
            candidates = (token[i:i+width] for width in (2, 3, 4)
                          for i in range(len(token) - width + 1))
        for value in candidates:
            if hashlib.sha256(value.encode()).hexdigest() in MINIMUM:
                yield value, "使用该项在私有对照表中的公开代号"


def make_checker(config):
    if config is None:
        return fallback
    terms = config["terms"]
    # 数字代码与日期、长标识及浮点尾数分开。最长名称优先，以便给出完整替换建议。
    identifiers = re.compile("|".join(
        (r"(?<!\d)(?<!\d\.)"+raw+r"(?!\d|\.\d)") if raw.isdigit() else re.escape(raw)
        for raw in sorted(terms, key=len, reverse=True)))
    rules = sample_input.Mapping(config)

    def findings(line):
        for match in identifiers.finditer(line):
            yield match[0], terms[match[0]]
        spans = []
        for match in DATES.finditer(line):
            spans.append(match.span())
            try:
                day = date(int(match['year']), int(match['month'] or match['m']), int(match['day'] or match['d']))
            except ValueError:
                continue
            if rules.start <= day <= rules.end:
                yield match[0], (day + rules.offset).isoformat() + "（保留原钟点和书写格式）"
        for pattern in (MONTHS, CONSTRUCTORS):
            for match in pattern.finditer(line):
                if any(start <= match.start() < end for start, end in spans):
                    continue
                try:
                    if pattern is CONSTRUCTORS:
                        first = last = date(*map(int, match.groups()))
                    else:
                        first = date(int(match[1]), int(match[2] or match[3]), 1)
                        last = first.replace(day=calendar.monthrange(first.year, first.month)[1])
                except ValueError:
                    continue
                if first <= rules.end and last >= rules.start:
                    yield match[0], (max(first, rules.start) + rules.offset).isoformat()
    return findings


def configured_mapping():
    path = sample_input.mapping_file(sample_input.data_root())
    if not path.is_file() and not os.environ.get("DEBPG_MAP"):
        git_dir = subprocess.check_output(
            ["git", "rev-parse", "--path-format=absolute", "--git-common-dir"], cwd=ROOT, text=True).strip()
        path = Path(git_dir).parent.parent / "验证数据" / "脱敏对照.json"
    if os.environ.get("DEBPG_MAP") or path.is_file():
        return json.loads(path.read_text("utf-8"))


def public_files():
    names = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT).decode().split("\0")
    return sorted({ROOT / name for name in names if name}
                  | {p for p in (ROOT / "dist").rglob("*") if p.is_file()})


class PublicRelease(unittest.TestCase):
    def test_public_tree_has_no_private_identifiers(self):
        check = make_checker(configured_mapping())
        errors = []
        for path in public_files():
            name = path.relative_to(ROOT).as_posix()
            for value, replacement in check(name):
                errors.append(f"{name}:1 文件名 {value} → {replacement}")
            contents = path.read_bytes()
            if contents.startswith((b"\xff\xfe", b"\xfe\xff")):
                content = contents.decode("utf-16")
            elif b"\0" in contents:
                continue
            else:
                content = contents.decode("utf-8-sig")
            for i, line in enumerate(content.splitlines(), 1):
                for value, replacement in set(check(line)):
                    errors.append(f"{name}:{i} {value} → {replacement}")
        self.assertFalse(errors, "\n" + "\n".join(errors))

    def test_scanner_reports_names_codes_and_calendar_dates(self):
        config = dict(terms={"虚拟地名": "样板城市", "012321": "S001"},
                      packages={}, date_range=["2080-02-01", "2080-03-01"], date_offset_days=7)
        check = make_checker(config)
        for token in ("2080年2月29日", "2080-02-29", "2080022918", "2080/2/29"):
            with self.subTest(token=token):
                self.assertTrue(list(check(token))[0][1].startswith("2080-03-07"))
        self.assertEqual(list(check("虚拟地名 012321 0.012321 10123215")), list(config["terms"].items()))
        self.assertEqual(list(check("2080-03-02")), [])
        for token in ("2080 年 2 月", "208002", "date(2080, 2, 29)"):
            self.assertTrue(list(check(token)), token)
