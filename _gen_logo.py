#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Draw the site's logo in every size it is served (approved 2026-12-27, D-48).

The mark is C, Y and J, each in its own square of a two by two grid, with a
skin-coloured spot in the fourth. Small sizes use a heavier stroke, or the
letters break up. The lettering beside it (皮膚筆記) is drawn, not a font.

    python _gen_logo.py     # writes icon.svg, assets/wordmark.svg, the PNGs and favicon.ico

Local authoring work, like the share cards: needs Pillow, never runs in CI.
When the drawing changes, raise ICON_VERSION in _normalize_css_links.py too:
browsers keep icons for 30 days.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PAPER, INK, SKIN = "#fdfcfa", "#3a3a3a", "#d8a184"
CELL, STEP = 92, 108                     # a square, and the distance to the next one: the mark is 200 wide

WORD = (  # 皮膚筆記, each character on a 100 unit square
    "M14 22H92V40M14 22V62L4 97M52 3V50M28 50H82L32 97M36 64L96 97",
    "M50 1V17M50 9H78M12 17H92V28M12 17V62L4 97M28 30H84M48 22V40H86M28 48H82V67H28ZM55 48V67M28 57.5H82"
    "M32 97V75H78V97M32 83H78M32 90H78",
    "M18 1L7 17M14 9H44M29 9V19M62 1L51 17M58 9H92M74 9V19M50 22V99M22 31H80V53M5 42H95M22 53H80M18 66H82M5 80H95",
    "M24 2V11M5 18H43M10 32H38M10 45H38M10 59H38V88H10ZM55 14H92V48H57V88H97V74",
)
WORD_STEP, WORD_STROKE = 130, 5.6


def y_arms(w: float) -> list[tuple[float, float]]:
    """The V of the Y, cut level with the top of the C."""
    half, drop = CELL / 2, 54.0
    side = w * (half ** 2 + drop ** 2) ** .5 / drop       # stroke width measured along the top
    return [(0, 0), (side, 0), (half, drop - side * drop / half), (CELL - side, 0), (CELL, 0), (half, drop)]


def svg_mark(w: float) -> str:
    r, m, far = CELL / 2, w / 2, CELL - w / 2
    a = r - m
    arms = "L".join(f"{x + STEP:.2f} {y:.2f}" for x, y in y_arms(w))
    line = (f"M{CELL} {m}H{r}A{a} {a} 0 0 0 {r} {far}H{CELL}"
            f"M{STEP + r} 64V{CELL}"
            f"M40 {STEP + m}H{far}V{STEP + r}A{a} {a} 0 0 1 {m} {STEP + r}")
    return (f'<path d="{line}" fill="none" stroke="{INK}" stroke-width="{w}"/><path d="M{arms}Z" fill="{INK}"/>'
            f'<circle cx="{STEP + r}" cy="{STEP + r}" r="{r}" fill="{SKIN}"/>')


def draw_mark(im, x: float, y: float, size: float, w: float) -> None:
    """Paint the mark on a Pillow image, `size` pixels wide (draw large, then scale down)."""
    from PIL import ImageDraw

    d, k, r = ImageDraw.Draw(im), size / 200, CELL / 2

    def box(cx, cy, x0, y0, x1, y1):
        return [x + (cx * STEP + x0) * k, y + (cy * STEP + y0) * k, x + (cx * STEP + x1) * k, y + (cy * STEP + y1) * k]
    d.arc(box(0, 0, 0, 0, CELL, CELL), 90, 270, fill=INK, width=round(w * k))
    d.rectangle(box(0, 0, r, 0, CELL, w), fill=INK)
    d.rectangle(box(0, 0, r, CELL - w, CELL, CELL), fill=INK)
    d.polygon([(x + (STEP + px) * k, y + py * k) for px, py in y_arms(w)], fill=INK)
    d.rectangle(box(1, 0, r - w / 2, 64, r + w / 2, CELL), fill=INK)
    d.arc(box(0, 1, 0, 0, CELL, CELL), 0, 180, fill=INK, width=round(w * k))
    d.rectangle(box(0, 1, 40, 0, CELL, w), fill=INK)
    d.rectangle(box(0, 1, CELL - w, 0, CELL, r), fill=INK)
    d.ellipse(box(1, 1, 0, 0, CELL, CELL), fill=SKIN)


def draw_word(im, x: float, y: float, height: float, stroke: float = WORD_STROKE) -> float:
    """Paint 皮膚筆記 on a Pillow image; returns its width."""
    import re

    from PIL import ImageDraw

    d, k = ImageDraw.Draw(im), height / 100
    for i, path in enumerate(WORD):
        for run in re.findall(r"M[^M]+", path):
            pts, cx, cy = [], 0.0, 0.0
            for op, args in re.findall(r"([MLHVZ])([^MLHVZ]*)", run):
                v = [float(n) for n in args.split()]
                if op == "Z":
                    pts += pts[:2]
                    break
                cx, cy = (v[0], cy) if op == "H" else (cx, v[0]) if op == "V" else (v[0], v[1])
                pts.append((x + (i * WORD_STEP + cx) * k, y + cy * k))
            d.line(pts, fill=INK, width=round(stroke * k), joint="curve")
    return (3 * WORD_STEP + 100) * k


def tile(size: int, part: float, w: float, corner: float = 0):
    """A square icon: paper ground, the mark filling `part` of the width."""
    from PIL import Image, ImageDraw

    big = size * 8 if size > 64 else size * 32
    im = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    ImageDraw.Draw(im).rounded_rectangle((0, 0, big - 1, big - 1), radius=big * corner, fill=PAPER)
    draw_mark(im, big * (1 - part) / 2, big * (1 - part) / 2, big * part, w)
    return im.resize((size, size), Image.LANCZOS)


def main() -> None:
    pad = 24
    (ROOT / "icon.svg").write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{-pad} {-pad} {200 + 2 * pad} {200 + 2 * pad}">'
        f'<rect x="{-pad}" y="{-pad}" width="{200 + 2 * pad}" height="{200 + 2 * pad}" rx="44" fill="{PAPER}"/>'
        f'{svg_mark(14)}</svg>\n', encoding="utf-8", newline="\n")
    word = "".join(f'<path transform="translate({i * WORD_STEP})" d="{p}"/>' for i, p in enumerate(WORD))
    (ROOT / "assets" / "wordmark.svg").write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {3 * WORD_STEP + 100} 100" fill="none" stroke="#000" '
        f'stroke-width="{WORD_STROKE}">{word}</svg>\n', encoding="utf-8", newline="\n")
    for size in (16, 32, 48, 64, 96, 128, 256):
        tile(size, .88 if size < 48 else .81, 20 if size == 16 else 17 if size == 32 else 14, .18).save(
            ROOT / f"icon-{size}.png", optimize=True)
    tile(48, .81, 14, .18).save(ROOT / "favicon.ico", sizes=[(16, 16), (32, 32), (48, 48)],
                                append_images=[tile(32, .88, 17, .18), tile(16, .88, 20, .18)])
    # Phones cut these to their own shape (a circle, on Android), so the ground reaches the edge.
    for name, size in (("icon-180", 180), ("apple-touch-icon", 180), ("icon-192", 192), ("icon-512", 512)):
        tile(size, .55, 12).convert("RGB").save(ROOT / f"{name}.png", optimize=True)
    tile(512, .7, 10).convert("RGB").save(ROOT / "logo-512.png", optimize=True)


if __name__ == "__main__":
    main()
