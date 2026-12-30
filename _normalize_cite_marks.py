#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Citation numbers stay with the word they follow, and neighbours share one bracket.

「…約 1% <sup>[1][14]</sup>。」 let the number fall to the start of the next line, often alone
with the full stop (2026-12-30: 56 times on one article at 390px). The space before the number goes
(dn-below-fold.css forbids a break there) and [1][14] becomes [1,14]. Runs on blog/*.html, whose
data-zh/data-en copies hold the same markup escaped, and on the Korean and Japanese tables, whose keys
are those Chinese texts; so before the language mirrors are made. Idempotent; --check reports only.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SUP = r'(?:<sup class=\\?"dn-cite\\?">|&lt;sup class=&quot;dn-cite&quot;&gt;)'
SPACE_RE = re.compile(r'(?<=[^\s>])[ \u00a0]+(?=' + SUP + ')|(?<=>)[ \u00a0]+(?=' + SUP + ')')
GROUP_RE = re.compile('(' + SUP + r')((?:\[[0-9,\u2013-]+\])+)')


def tidy(text: str) -> str:
    text = SPACE_RE.sub('', text)
    return GROUP_RE.sub(lambda m: m.group(1) + '[' + m.group(2)[1:-1].replace('][', ',') + ']', text)


def main() -> int:
    check = '--check' in sys.argv[1:]
    paths = sorted((ROOT / 'blog').glob('*.html'))
    for lang in ('ko', 'ja'):
        paths += sorted((ROOT / 'data' / lang / 'site').glob('*.json'))
    changed = []
    for path in paths:
        source = path.read_bytes().decode('utf-8')
        if 'dn-cite' not in source:
            continue
        result = tidy(source)
        if result == source:
            continue
        if path.suffix == '.json' and len(json.loads(result)) != len(json.loads(source)):
            print(f'[FAIL] {path.name}: two texts became the same key')
            return 1
        changed.append(path.name)
        if not check:
            path.write_bytes(result.encode('utf-8'))
    if check and changed:
        print(f'[FAIL] citation numbers to tidy in {len(changed)} files: {", ".join(changed[:5])}')
        return 1
    print(f'[OK] citation numbers: {len(changed)} files {"to tidy" if check else "updated"}')
    return 0


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    raise SystemExit(main())
