#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""No blank answer in an article table (D-52).

A clean-up once removed the cross and tick symbols and left the pregnancy column of the topical
acids article empty. A cell may be blank only in the header corner, in a row that is a group
heading (nothing after its first cell), or where it is listed in KNOWN.
"""
import html
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
KNOWN = {('photodynamic-therapy-overview', '5-FU5%')}  # never had a value; waiting for the physician


def words(cell):
    return re.sub(r'[\s\ufe0e\ufe0f~]+', '', html.unescape(re.sub(r'<[^>]*>', '', cell)))


def blanks(source):
    for table in re.findall(r'<table\b[\s\S]*?</table>', source):
        for row in re.findall(r'<tr\b[\s\S]*?</tr>', table)[1:]:
            cells = [words(c) if not re.search(r'<(?:svg|img|input)\b', c) else 'x'
                     for c in re.findall(r'<t[dh]\b[^>]*>([\s\S]*?)</t[dh]>', row)]
            if any(cells[1:]) and not all(cells[1:]):
                yield cells


def main():
    assert list(blanks('<table><tr><th></th><th>a</th></tr><tr><td>A</td><td></td><td>b</td></tr></table>'))
    assert not list(blanks('<table><tr><th></th></tr><tr><td>group</td><td></td></tr></table>'))
    bad = [(path.stem, cells) for path in sorted((ROOT / 'blog').glob('*.html'))
           for cells in blanks(path.read_text(encoding='utf-8')) if (path.stem, cells[0]) not in KNOWN]
    for slug, cells in bad:
        print(f'[FAIL] {slug}: blank cell in row {cells}')
    acids = (ROOT / 'blog/topical-acids-patient.html').read_text(encoding='utf-8')
    row = re.search(r'<tr><td data-zh="外用 A 酸（Tretinoin[\s\S]*?</tr>', acids)
    assert row and row[0].count('data-zh="避免"') == 2, 'the pregnancy and lactation cells of topical retinoids'
    print('Article tables: no blank answers' if not bad else f'{len(bad)} rows')
    return 1 if bad else 0


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    raise SystemExit(main())
