"""English text for what the page scripts add to English articles (data/en/runtime.json)."""
from __future__ import annotations

import html
import json
import re
import unittest
from pathlib import Path

import _gen_en_pages as gen

ROOT = Path(__file__).resolve().parent
# The scripts that add reader-facing text to an article after load.
SCRIPTS = ("blog/blog-diagrams.js", "blog/blog-calculators.js", "blog/blog-article-reading.js",
           "blog/blog-article-footer.js", "blog/blog-support.js", "blog/blog-article-visuals.js")
CJK = re.compile(r"[\u3400-\u9fff]")
WIDE = re.compile(r"[\u3000-\u303f\u3400-\u9fff\uff00-\uffef]")


def shown_strings(text: str) -> set[str]:
    """Texts between tags of a script's markup, without those that carry their own English."""
    paired = {html.unescape(m) for m in re.findall(r'data-zh="([^"]*)"', text)}
    found = {html.unescape(m).strip() for m in re.findall(r">([^<>'\"+{}]*[\u3400-\u9fff][^<>'\"+{}]*)<", text)}
    return found - paired


class EnRuntimeTest(unittest.TestCase):
    table = json.loads((ROOT / "data/en/runtime.json").read_text(encoding="utf-8"))

    def test_entries_are_english(self):
        for zh, en in self.table.items():
            self.assertRegex(zh, CJK, zh)
            self.assertNotRegex(en, WIDE, zh)

    def test_script_markup_has_english(self):
        for name in SCRIPTS:
            text = (ROOT / name).read_text(encoding="utf-8")
            # A comparison such as "VASI > 25" also looks like a tag end: match the end of an entry too.
            missing = sorted(s for s in shown_strings(text)
                             if s not in self.table and not any(zh.endswith("> " + s) for zh in self.table))
            self.assertEqual(missing, [], f"{name}: add these to data/en/runtime.json")

    def test_generated_script_and_tag(self):
        self.assertEqual((ROOT / gen.RUNTIME_FILE).read_text(encoding="utf-8"), gen.runtime_script())
        self.assertNotIn("</", gen.runtime_script().split("var T = ", 1)[1].split("\n", 1)[0])
        pages = [p for p in (ROOT / "en/blog").glob("*.html") if p.name != "index.html"]
        self.assertGreater(len(pages), 40)
        for page in pages:
            text = page.read_text(encoding="utf-8")
            tag = text.find(f"/{gen.RUNTIME_FILE}?v=")
            self.assertGreater(tag, 0, page.name)
            self.assertLess(tag, text.find("/blog/blog-shared.min.js"), page.name)


if __name__ == "__main__":
    unittest.main()
