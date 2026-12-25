#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Heading font links: one small file per page, exactly that page's heading characters."""
import html
import re
import unittest
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from _inject_heading_font import inject
from _normalize_css_links import normalize_font_loading

ROOT = Path(__file__).resolve().parent
INTER = '<link href="https://fonts.googleapis.com/css2?family=Inter&amp;display=optional" rel="stylesheet">'


def page(body: str, lang: str = "zh-Hant-TW") -> str:
    return normalize_font_loading(f'<html lang="{lang}"><head>{INTER}</head><body>{body}</body></html>')


def request(source: str) -> dict:
    link = re.findall(r'<link[^>]*data-dn-serif=""[^>]*>', source)
    assert len(link) == 1, link
    return parse_qs(urlsplit(html.unescape(re.search(r'href="([^"]*)"', link[0])[1])).query)


class HeadingFontTests(unittest.TestCase):
    def test_only_heading_characters_are_requested(self):
        result = inject(page('<h1>乾癬 A&amp;B</h1><p>內文</p><h2>甲<span>乙</span></h2><script>"<h2>腳本</h2>"</script><h3>丙</h3>'))
        text = request(result)["text"][0]
        for char in "乾癬A&B甲乙丙ChenDermatologist":
            self.assertIn(char, text)
        for char in "內文腳本":
            self.assertNotIn(char, text)
        self.assertEqual(len(set(text)), len(text))

    def test_it_is_idempotent_with_the_css_normalizer_in_either_order(self):
        once = inject(page("<h1>乾癬</h1>"))
        self.assertEqual(inject(once), once)
        self.assertEqual(normalize_font_loading(once), once)
        changed = inject(once.replace("<h1>乾癬</h1>", "<h1>圓禿</h1>"))
        self.assertIn("圓", request(changed)["text"][0])
        self.assertNotIn("癬", request(changed)["text"][0])

    def test_each_language_gets_its_own_family(self):
        for lang, family in (("zh-Hant-TW", "TC"), ("zh-Hans", "SC"), ("ko", "KR"), ("ja", "JP"), ("en", "TC")):
            self.assertEqual(request(inject(page("<h1>x</h1>", lang)))["family"], [f"Noto Serif {family}:wght@700"], lang)

    def test_a_page_without_web_fonts_stays_on_system_fonts(self):
        source = '<html lang="zh-Hant"><head></head><body><h1>離線</h1></body></html>'
        self.assertEqual(inject(source), source)

    def test_no_other_rule_names_the_subset_font(self):
        """A rule that named it for other text would mix two typefaces in one line."""
        for file in [*ROOT.glob("*.html"), *ROOT.glob("blog/*.html"), *ROOT.glob("exam/*.html"), *ROOT.glob("blog/blog-*.js"),
                     ROOT / "assets/tw-mini.css", ROOT / "assets/dn-below-fold.css"]:
            if file.name == "admin.html":
                continue
            source = file.read_text(encoding="utf-8")
            source = re.sub(r"--serif:[^;}]*", "", source)
            self.assertNotRegex(source, r"Noto Serif", file.name)


    def test_pages_download_no_font_for_their_text(self):
        """The author chose the reader's own fonts for text on 2026-12-25 (D-39)."""
        for file in [*ROOT.glob("*.html"), *ROOT.glob("blog/*.html"), *ROOT.glob("exam/*.html")]:
            if file.name == "admin.html":
                continue
            source = file.read_text(encoding="utf-8")
            for family in re.findall(r"fonts\.googleapis\.com/css2\?family=([^:&\"]+)", source):
                self.assertRegex(family, r"^Noto\+Serif\+(TC|SC|KR|JP)$", file.name)
            self.assertNotRegex(source, r"font-family[=:]\s*[\"']*Inter\b", file.name)
            if "var(--sans)" in source:
                self.assertRegex(source, r"--sans:|/assets/tw-mini\.css", file.name + ": the text font is defined")


if __name__ == "__main__":
    unittest.main()
