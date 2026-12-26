#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Export the data files of 「中國醫便民工具」 (/cmuh, DECISIONS D-36).

    python _export_cmuh.py <CMUHdermatology checkout>

The dermatology program is the source of the shuttle timetable, the floor guide,
the doctor directory and the diagnosis-code book. This writes what the page needs:

    assets/cmuh/base.json     shuttle, places, common diagnosis names, article links
    assets/cmuh/doctors.json  departments and doctors (code, name, departments)
    assets/cmuh/dx.json       ICD-10-CM codes with Chinese names, and the body map
    assets/cmuh/setup.zip     the program's first-run file, offered at the bottom of the overview

Run it by hand after the program's data changes; the build does not need the
program. The body map (data/cmuh/body.json) is drawn for this site.
"""
from __future__ import annotations

import json
import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "assets" / "cmuh"


def article_links() -> dict[str, list[list[str]]]:
    """ICD-10 code -> [slug, title] of the published articles about it."""
    source = (ROOT / "_normalize_medical_codes.py").read_text(encoding="utf-8")
    links: dict[str, list[list[str]]] = {}
    for slug, body in re.findall(r'^    "([a-z0-9-]+)": \[(.*?)^    \],', source, re.S | re.M):
        path = ROOT / "blog" / f"{slug}.html"
        if not path.exists():
            continue
        page = path.read_text(encoding="utf-8")
        if re.search(r'name="robots"[^>]*noindex', page):
            continue
        heading = re.search(r"<h1[^>]*>(.*?)</h1>", page, re.S)
        lines = re.sub(r"<[^>]+>", "\n", heading.group(1)).split("\n") if heading else []
        title = next((line.strip() for line in lines if line.strip()), slug)
        for code in re.findall(r'icd10="([^"]+)"', body):
            links.setdefault(code, []).append([slug, title])
    return links


SETUP = "第一次執行先點我.bat"


def setup_zip(program: str) -> None:
    """The one file a new PC needs. It fetches everything else, so it rarely changes."""
    entry = zipfile.ZipInfo(SETUP, (2026, 1, 1, 0, 0, 0))
    entry.compress_type = zipfile.ZIP_DEFLATED
    text = (Path(program) / SETUP).read_bytes().replace(b"\r\n", b"\n")
    if not text.isascii():
        raise SystemExit(f"{SETUP} must be plain ASCII")
    with zipfile.ZipFile(OUT / "setup.zip", "w") as bundle:
        bundle.writestr(entry, text.replace(b"\n", b"\r\n"))
    print("assets/cmuh/setup.zip")


LISTED = "ABC0123456789"


def main(program: str) -> None:
    sys.path.insert(0, str(Path(program) / "src"))
    from cmuh_common import floor_guide, shuttle
    from cmuh_common.doctor_directory_data import DOCTORS, GROUPS
    from dxcodes import catalog, general
    from dxcodes.book import Book

    def way(one) -> dict:
        return {"a": one.start, "b": one.end, "stops": one.stops, "wd": one.weekday.split(),
                "sat": one.saturday.split(), "sun": one.sunday.split(), "staff": one.staff.split(),
                "later": {key: value.split() for key, value in one.later.items()}, "ride": one.ride}

    def words(value) -> list[str]:
        return value.split() if isinstance(value, str) else list(value)

    alias = [[name, codes.split()[0]] for table in (catalog.ALIASES, general.ALIASES)
             for codes, names in table.items() for name in names.split("、")
             if re.search("[一-鿿]", name) and re.match(r"[A-Z]\d\w", codes)]  # "@..." opens a chooser in the program; "C" is a chapter
    alias.append(["蠶豆症", "D75.A"])  # the program keeps this one among its reviewed names, which are not exported
    base = {
        "alias": alias,
        "lines": [{"key": line.key, "name": line.name, "there": way(line.there), "back": way(line.back)}
                  for line in shuttle.LINES],
        "checked": str(shuttle.CHECKED),
        "places": [[e.place.building, e.place.letter, e.place.floor, e.place.name, list(e.place.levels),
                    e.text, sorted(e.codes)] for e in floor_guide._entries()],
        "says": floor_guide._SAYS,
        "unplaced": sorted(floor_guide.UNPLACED - floor_guide.WARDS.keys()),
        "levels": floor_guide.levels(),
        "buildings": [[name, letter, sorted(floors)] for name, letter, floors in floor_guide.buildings()],
        "arts": article_links(),
        "edition": Book().edition,
    }
    book = Book()
    later: dict[str, str] = {}
    for code in book.codes:
        if len(code) == 8 and code[7] not in LISTED:
            later[code[:7]] = later.get(code[:7], "") + code[7]
    dx = {
        # Of the injury codes that differ only in the last letter (encounter), only the initial
        # one is listed; `later` names the other letters that exist, so that the page can explain
        # them without borrowing the initial one's name. A digit there is part of the diagnosis.
        "dx": [[code, zh, en, *([later[code[:7]]] if code[7:] == "A" and code[:7] in later else [])]
               for code, zh, en in zip(book.codes, book.chinese, book.english)
               if not code.startswith("~") and (len(code) < 8 or code[7] in LISTED)],
        "heads": [[row[0], row[1], row[2]] for row in book._headings],
        "common": [code for code in dict.fromkeys(words(catalog.COMMON) + words(general.COMMON)) if code[0] != "@"],
        "body": json.loads((ROOT / "data" / "cmuh" / "body.json").read_text(encoding="utf-8")),
    }
    doctors = {
        "groups": [[title, list(departments)] for title, departments in GROUPS],
        "doctors": [{"id": code, "name": name, "dep": main_first(departments)}
                    for code, name, departments, _when in DOCTORS],
    }
    for name, value in (("base", base), ("dx", dx), ("doctors", doctors)):
        text = json.dumps(value, ensure_ascii=False, separators=(",", ":")) + "\n"
        (OUT / f"{name}.json").write_text(text, encoding="utf-8", newline="\n")
        print(f"assets/cmuh/{name}.json {len(text.encode('utf-8')):,} bytes")
    setup_zip(program)


SIDE = re.compile("特別|中心|門診$|自費|整合|注射|減重|戒菸")


def main_first(departments: str) -> str:
    """A doctor's own department before special clinics and centres."""
    names = departments.split("、")
    return "、".join(sorted(names, key=lambda name: name != "一般門診" and bool(SIDE.search(name))))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    main(sys.argv[1])
