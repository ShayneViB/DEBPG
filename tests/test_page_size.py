"""限制离线交付页和各卡实际发送的字符数。"""
import re
import unittest
from pathlib import Path

from build import CARDS


class PageSize(unittest.TestCase):
    def test_published_budget(self):
        page = (Path(__file__).resolve().parents[1] / "dist/index.html").read_text(encoding="utf-8")
        # 第二批检查后为 P2 省级版补了 PM2.5 滑动均值图（约 2.4 万字符），总预算由 120 万调为 125 万。
        # 超出时先压已有图（如 P1 仍为逐小时热区），不要再随意上调。
        self.assertLessEqual(len(page), 1_250_000, "整页超过 125 万字符：先把逐小时热区改为每图一份紧凑数据，再考虑其他办法")
        cards = re.findall(r"(<article class='route card' data-route='(\w+)'.*?</article>)", page, re.S)
        self.assertEqual([code.upper() for _, code in cards], list(CARDS))
        for markup, code in cards:
            with self.subTest(card=code):
                self.assertLessEqual(len(markup), 150_000)
