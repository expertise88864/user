# -*- coding: utf-8 -*-
"""The design-spec check must catch a stray value and leave approved exceptions alone."""
import unittest
from pathlib import Path

import _check_design_spec as spec_check

ROOT = Path(__file__).resolve().parent
SPEC = spec_check.load_spec((ROOT / "DESIGN.md").read_text(encoding="utf-8"))


def css(text):
    return spec_check.check_css(text, SPEC)


class DesignSpecTest(unittest.TestCase):
    def test_values_in_the_spec_pass(self):
        self.assertEqual([], css(".a{color:#262523;background:#f5f2ec;border:1px solid #e0dbd1;"
                                 "border-radius:0 8px 8px 0;font-size:14px}"))

    def test_stray_values_are_named(self):
        self.assertEqual(["color: #0f172a"], css(".a{color:#0f172a}"))
        self.assertEqual(["background: #fafaf6"], css(".a{background:linear-gradient(#fff,#fafaf6)}"))
        self.assertEqual(["border-bottom: #e8e4dc"], css(".a{border-bottom:1px solid #e8e4dc}"))
        self.assertEqual(["border-radius: 12px"], css(".a{border-radius:0 12px 8px 0 !important}"))
        self.assertEqual(["font-size: 12.5px"], css(".a{font-size:12.5px}"))
        self.assertEqual(["font: 21px"], css(".a{font:700 21px/1.4 serif}"))

    def test_severity_and_dark_colours_are_left_alone_but_not_their_corners(self):
        self.assertEqual([], css(".sev-card.severe .lbl{color:#b91c1c}"))
        self.assertEqual([], css(':root[data-theme="dark"] .a{color:#123456}'))
        self.assertEqual(["border-radius: 14px"], css(".sev-card{color:#b91c1c;border-radius:14px}"))
        self.assertEqual(["border-radius: 6px"],
                         css(':root[data-theme="dark"] .a{color:#123456;border-radius:6px}'))

    def test_a_rule_for_everything_but_dark_is_still_a_light_rule(self):
        self.assertEqual(["color: #123456"], css(':root:not([data-theme="dark"]) .a{color:#123456}'))

    def test_relative_and_print_sizes_are_not_judged(self):
        self.assertEqual([], css(".a{font-size:.88em}.b{font-size:11pt}.c{font-size:clamp(28px,4vw,58px)}"))

    def test_html_reads_style_blocks_and_attributes_but_not_drawings(self):
        page = ('<style>.a{color:#111111}</style><p style="color:#222222">x</p>'
                '<svg style="color:#333333"><text style="color:#444444">x</text></svg>')
        self.assertEqual(["color: #111111", "color: #222222"],
                         spec_check.check_source("x.html", page, SPEC))

    def test_scripts_are_read_past_an_unclosed_drawing(self):
        script = "a='<svg>';\nb='.x{border-radius:14px}';\nc='</svg>';\nd.style.cssText='color:#123456';"
        self.assertEqual(["border-radius: 14px", "color: #123456"],
                         spec_check.check_source("x.js", script, SPEC))

    def test_script_styles_are_read_to_the_end_of_the_statement(self):
        def found(script):
            return spec_check.check_source("x.js", script, SPEC)
        self.assertEqual(["border-radius: 14px"],
                         found("t.style.cssText = 'margin:0;' + // why\n  'border-radius:14px;' +\n  'color:#262523';"))
        self.assertEqual(["font-size: 11px"], found("t.style.cssText = ['margin:0', 'font-size:11px'].join(';');"))
        self.assertEqual(["color: #123456"],
                         found("t.style.cssText = 'font-family:\"Noto Sans\",serif;color:#123456';"))
        self.assertEqual(["border-radius: 22px"],
                         found("h = '<p style=\"margin:0;' +\n  'border-radius:22px\">';"))
        self.assertEqual(["background-color: #123456"], found("t.style.backgroundColor = '#123456';"))
        self.assertEqual([], found(
            "t.style.cssText = 'border:1px solid ' + (on ? '#46607a;color:#fff' : 'var(--b,#e0dbd1);color:inherit');"))
        self.assertEqual([], found("t.style.cssText = 'color:#262523'; u = 'border-radius:14px';"))

    def test_missing_list_fails(self):
        with self.assertRaises(ValueError):
            spec_check.load_spec("# no list\n")
        with self.assertRaises(ValueError):
            spec_check.load_spec("---\ncorners: 8px\n---\n")

    def test_the_hospital_tool_and_the_editor_are_outside(self):
        names = spec_check.sources()
        self.assertNotIn("cmuh.html", names)
        self.assertNotIn("admin.html", names)
        self.assertIn("about.html", names)
        self.assertIn("blog/urticaria-overview.html", names)


if __name__ == "__main__":
    unittest.main()
