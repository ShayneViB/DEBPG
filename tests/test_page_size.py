"""限制离线交付页和各卡实际发送的字符数。"""
import re
import unittest
from pathlib import Path

from build import CARDS


class PageSize(unittest.TestCase):
    def test_published_budget(self):
        page = (Path(__file__).resolve().parents[1] / "dist/index.html").read_text(encoding="utf-8")
        self.assertLessEqual(len(page), 1_200_000)
        cards = re.findall(r"(<article class='route card' data-route='(\w+)'.*?</article>)", page, re.S)
        self.assertEqual([code.upper() for _, code in cards], list(CARDS))
        for markup, code in cards:
            with self.subTest(card=code):
                self.assertLessEqual(len(markup), 150_000)
