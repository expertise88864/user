"""The speed test measures every page three times and judges the middle one.

Lighthouse CI silently takes the BEST run when "aggregationMethod" is left out,
so a page that is slow two times out of three would still pass.
"""
import json
import unittest
from pathlib import Path

CONFIG = Path(__file__).resolve().parent / '.lighthouserc.json'
# Timings vary with the runner: the middle run. The rest do not: the worst run.
METHODS = {
    'categories:performance': 'median',
    'total-blocking-time': 'median',
    'categories:accessibility': 'pessimistic',
    'categories:best-practices': 'pessimistic',
    'categories:seo': 'pessimistic',
}


class LighthouseConfigTests(unittest.TestCase):
    def setUp(self):
        self.ci = json.loads(CONFIG.read_text(encoding='utf-8'))['ci']

    def test_three_runs(self):
        self.assertEqual(self.ci['collect']['numberOfRuns'], 3)

    def test_every_limit_names_how_runs_are_combined(self):
        found = {}
        for name, (level, options) in self.ci['assert']['assertions'].items():
            self.assertEqual(level, 'error', name)
            found[name] = options.get('aggregationMethod')
        self.assertEqual(found, METHODS)


if __name__ == '__main__':
    unittest.main()
