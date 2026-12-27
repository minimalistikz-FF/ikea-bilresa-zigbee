"""The letters of minimalistikz, drawn from scratch for this repository with the same round pen as its pictures.

draw.py uses them as they are. The page (docs/index.html) uses them as a font; to write that file again (it needs fonttools):

    python docs/images/letters.py
"""
from math import atan2, cos, hypot, pi, sin
from pathlib import Path

# Thickness of the pen; capitals are 640 high and small letters 400, from the middle of the line. Each letter: path, width, how close it goes to its neighbours.
PEN = 108
GAPS = {"|": 104, "(": 84, "c": 74, "v": 54, "T": 42, "r": 52, ".": 78}
BOWL = "M{0} 200A200 200 0 1 0 {1} 200A200 200 0 1 0 {0} 200"
RIGHT, LEFT = BOWL.format(400, 0), BOWL.format(0, 400)
GLYPHS = {
    "A": ("M0 0L250 640L500 0M84 215H416", 500, "vv"),
    "B": ("M0 330H235A165 165 0 0 0 235 0H0V640H210A155 155 0 0 0 210 330", 400, "|("),
    "C": ("M554 538A320 320 0 1 1 554 102", 554, "(c"),
    "D": ("M0 0V640H190A320 320 0 0 0 190 0Z", 510, "|("),
    "E": ("M380 640H0V0H380M0 330H340", 380, "|c"),
    "F": ("M380 640H0V0M0 320H330", 380, "|T"),
    "G": ("M554 538A320 320 0 1 1 640 320H370", 640, "(("),
    "H": ("M0 0V640M450 0V640M0 330H450", 450, "||"),
    "I": ("M0 0V640", 0, "||"),
    "J": ("M280 640V170C280 60 225 0 140 0C65 0 18 40 0 105", 280, "T|"),
    "K": ("M0 0V640M410 640L0 240M140 377L430 0", 430, "|v"),
    "L": ("M0 640V0H340", 340, "|T"),
    "M": ("M0 0V640L290 190L580 640V0", 580, "||"),
    "N": ("M0 0V640L400 0V640", 400, "||"),
    "O": ("M0 320A320 320 0 1 0 640 320A320 320 0 1 0 0 320", 640, "(("),
    "P": ("M0 0V640H230A175 175 0 0 0 230 290H0", 405, "|r"),
    "Q": ("M0 320A320 320 0 1 0 640 320A320 320 0 1 0 0 320M410 210L610 10", 640, "(("),
    "R": ("M0 0V640H230A175 175 0 0 0 230 290H0M225 290L410 0", 410, "|v"),
    "S": ("M398 505C376 592 305 640 205 640C95 640 18 580 18 483C18 385 98 356 212 327C332 296 418 262 418 165C418 65 332 0 213 0C103 0 24 50 0 143", 418, "(("),
    "T": ("M0 640H430M215 640V0", 430, "TT"),
    "U": ("M0 640V225C0 88 88 0 225 0C362 0 450 88 450 225V640", 450, "||"),
    "V": ("M0 640L250 0L500 640", 500, "vv"),
    "W": ("M0 640L190 0L380 640L570 0L760 640", 760, "vv"),
    "X": ("M0 640L440 0M440 640L0 0", 440, "vv"),
    "Y": ("M0 640L230 290L460 640M230 290V0", 460, "TT"),
    "Z": ("M0 640H420L0 0H430", 430, "cc"),
    "a": (RIGHT + "M400 400V0", 400, "(|"),
    "b": (LEFT + "M0 640V0", 400, "|("),
    "c": ("M338 340A200 200 0 1 1 338 60", 338, "(c"),
    "d": (RIGHT + "M400 640V0", 400, "(|"),
    "e": ("M4 200H400A200 200 0 1 1 332 50", 400, "(("),
    "f": ("M255 632C150 660 95 600 95 500V0M0 400H225", 245, "TT"),
    "g": (RIGHT + "M400 400V0C400 -115 325 -180 210 -180C135 -180 75 -156 35 -112", 400, "(|"),
    "h": ("M0 0V640M0 205C0 325 72 400 176 400C284 400 346 328 346 215V0", 346, "||"),
    "i": ("M0 0V400M0 590h.1", 0, "||"),
    "j": ("M100 400V-60C100 -145 60 -180 0 -180M100 590h.1", 100, "T|"),
    "k": ("M0 0V640M300 400L0 150M110 242L325 0", 325, "|v"),
    "l": ("M0 0V640", 0, "||"),
    "m": ("M0 0V400M0 215C0 325 62 400 155 400C248 400 300 335 300 225V0M300 215C300 325 362 400 455 400C548 400 600 335 600 225V0", 600, "||"),
    "n": ("M0 0V400M0 205C0 325 72 400 176 400C284 400 346 328 346 215V0", 346, "||"),
    "o": (LEFT, 400, "(("),
    "p": (LEFT + "M0 400V-180", 400, "|("),
    "q": (RIGHT + "M400 400V-180", 400, "(|"),
    "r": ("M0 0V400M0 195C0 325 74 400 196 400", 196, "|r"),
    "s": ("M286 318C270 372 222 402 156 402C78 402 22 362 22 302C22 236 78 216 158 200C240 183 302 160 302 96C302 34 240 -2 154 -2C78 -2 24 32 6 92", 302, "(("),
    "t": ("M100 560V140C100 45 150 -10 250 6M0 400H240", 250, "TT"),
    "u": ("M0 400V185C0 72 62 0 170 0C274 0 346 75 346 195M346 400V0", 346, "||"),
    "v": ("M0 400L175 0L350 400", 350, "vv"),
    "w": ("M0 400L145 0L290 400L435 0L580 400", 580, "vv"),
    "x": ("M0 400L330 0M330 400L0 0", 330, "vv"),
    "y": ("M0 400L180 0M360 400L99 -180", 360, "vv"),
    "z": ("M0 400H315L0 0H325", 325, "cc"),
    "0": ("M0 320C0 130 70 0 200 0C330 0 400 130 400 320C400 510 330 640 200 640C70 640 0 510 0 320", 400, "(("),
    "1": ("M0 500L150 640V0", 150, "||"),
    "2": ("M6 474C14 576 92 640 194 640C302 640 378 572 378 470C378 386 326 326 252 254L0 0H392", 392, "(c"),
    "3": ("M14 540C48 606 110 640 190 640C292 640 360 580 360 494C360 402 286 346 176 346C298 346 382 284 382 176C382 70 300 0 188 0C96 0 28 44 0 118", 382, "(("),
    "4": ("M290 0V640L0 180H400", 400, "cc"),
    "5": ("M345 640H55L30 350C75 393 128 415 190 415C302 415 380 330 380 210C380 85 300 0 185 0C100 0 35 40 0 110", 380, "(("),
    "6": ("M280 640C110 510 0 360 0 200A200 200 0 1 0 400 200A200 200 0 1 0 0 200", 400, "(("),
    "7": ("M0 640H390L130 0", 390, "cT"),
    "8": ("M20 490A150 150 0 1 0 320 490A150 150 0 1 0 20 490M0 170A170 170 0 1 0 340 170A170 170 0 1 0 0 170", 340, "(("),
    "9": ("M120 0C290 130 400 280 400 440A200 200 0 1 0 0 440A200 200 0 1 0 400 440", 400, "(("),
    ".": ("M0 0h.1", 0, ".."),
    ",": ("M20 6L-10 -120", 20, ".."),
    ":": ("M0 0h.1M0 340h.1", 0, ".."),
    "?": ("M0 498C10 588 80 640 175 640C280 640 350 575 350 480C350 340 180 335 180 185M180 0h.1", 350, "cc"),
    "!": ("M0 640V190M0 0h.1", 0, "||"),
    "'": ("M0 640V520", 0, ".."),
    "-": ("M0 220H190", 190, ".."),
    "%": ("M0 540A100 100 0 1 0 200 540A100 100 0 1 0 0 540M350 100A100 100 0 1 0 550 100A100 100 0 1 0 350 100M455 640L95 0", 550, "(("),
}
SPACE = 214


def letters(what, x, y, height, anchor="start", colour=None):
    """One line of text for an SVG; height is that of the capitals, pen included."""
    size = height / (640 + PEN)
    at, out = 0.0, []
    for c in what:
        if c == " ":
            at += SPACE
            continue
        path, width, (before, after) = GLYPHS[c]
        at += GAPS[before]
        out.append(f'<path transform="translate({at:.0f} 0)" d="{path}"/>')
        at += width + GAPS[after]
    first, last = GAPS[GLYPHS[what[0]][2][0]], GAPS[GLYPHS[what[-1]][2][1]]
    wide = at - first - last + PEN
    left = x - (first - PEN / 2 + {"start": 0, "middle": wide / 2, "end": wide}[anchor]) * size
    look = f'fill="none" stroke="{colour}"' if colour else 'class="line"'
    return f'<g transform="translate({left:.1f} {y - PEN / 2 * size:.1f}) scale({size:.4f} {-size:.4f})" {look} stroke-width="{PEN}" stroke-linecap="round" stroke-linejoin="round">{"".join(out)}</g>'


def runs(path):
    """The path as smooth runs of points, cut at every corner."""
    from fontTools.pens.recordingPen import RecordingPen
    from fontTools.svgLib.path import parse_path

    pen = RecordingPen()
    parse_path(path, pen)
    out, here, start = [], None, None

    def add(points):
        a, b = points[0], points[1]
        if out and out[-1][-1] == a:
            p, q = out[-1][-2], out[-1][-1]
            turn = atan2(b[1] - a[1], b[0] - a[0]) - atan2(q[1] - p[1], q[0] - p[0])
            if abs((turn + pi) % (2 * pi) - pi) < 0.35:
                out[-1].extend(points[1:])
                return
        out.append(list(points))

    for name, args in pen.value:
        if name == "moveTo":
            here = start = args[0]
        elif name == "lineTo" and args[0] != here:
            add([here, args[0]])
            here = args[0]
        elif name in ("curveTo", "qCurveTo"):
            p = [here, *args]
            n, steps = len(p) - 1, 12
            weights = {2: (1, 2, 1), 3: (1, 3, 3, 1)}[n]
            add([here] + [tuple(sum(w * (1 - t) ** (n - k) * t**k * q[i] for k, (w, q) in enumerate(zip(weights, p))) for i in (0, 1)) for t in (s / steps for s in range(1, steps))] + [args[-1]])
            here = args[-1]
        elif name == "closePath" and here != start:
            add([here, start])
    return out


def outline(points, r):
    """The trace of a round pen along the points, clockwise."""
    ends = [atan2(b[1] - a[1], b[0] - a[0]) for a, b in zip(points, points[1:])]
    angles = [ends[0]]
    for a, b in zip(ends, ends[1:]):
        angles.append(a + ((b - a + pi) % (2 * pi) - pi) / 2)
    angles.append(ends[-1])
    side = [(x - r * sin(a), y + r * cos(a)) for (x, y), a in zip(points, angles)]
    back = [(x + r * sin(a), y - r * cos(a)) for (x, y), a in zip(points, angles)]
    cap = lambda p, a: [(p[0] + r * cos(a + pi / 2 - pi * i / 10), p[1] + r * sin(a + pi / 2 - pi * i / 10)) for i in range(1, 10)]
    return side + cap(points[-1], angles[-1]) + back[::-1] + cap(points[0], angles[0] + pi)


def font(target):
    from fontTools.fontBuilder import FontBuilder
    from fontTools.pens.ttGlyphPen import TTGlyphPen

    drawn, widths, codes = {".notdef": TTGlyphPen(None).glyph(), "space": TTGlyphPen(None).glyph()}, {".notdef": (400, 0), "space": (SPACE, 0)}, {32: "space", 160: "space"}
    for c, (path, width, (before, after)) in GLYPHS.items():
        pen, name = TTGlyphPen(None), f"uni{ord(c):04X}"
        for run in runs(path):
            shape = [(round(x + GAPS[before]), round(y + PEN / 2)) for x, y in outline(run, PEN / 2)]
            shape = [p for i, p in enumerate(shape) if hypot(p[0] - shape[i - 1][0], p[1] - shape[i - 1][1]) > 1.5]
            pen.moveTo(shape[0])
            for p in shape[1:]:
                pen.lineTo(p)
            pen.closePath()
        glyph = pen.glyph()
        glyph.flags[0] |= 0x40  # the strokes overlap on purpose
        drawn[name], widths[name], codes[ord(c)] = glyph, (GAPS[before] + width + GAPS[after], 0), name
    codes[0x2019] = "uni0027"
    build = FontBuilder(1000, isTTF=True)
    build.setupGlyphOrder(list(drawn))
    build.setupCharacterMap(codes)
    build.setupGlyf(drawn)
    build.setupHorizontalMetrics({name: (width, drawn[name].xMin if hasattr(drawn[name], "xMin") else 0) for name, (width, _) in widths.items()})
    build.setupHorizontalHeader(ascent=860, descent=-240)
    build.setupNameTable({"familyName": "Minimalistikz", "styleName": "Regular"})
    build.setupOS2(sTypoAscender=860, sTypoDescender=-240, sTypoLineGap=0, usWinAscent=860, usWinDescent=240, sxHeight=508, sCapHeight=748)
    build.setupPost(keepGlyphNames=False)
    build.font.flavor = "woff"
    build.font["head"].created = build.font["head"].modified = 0  # the same letters make the same file
    build.font.recalcTimestamp = False
    build.save(target)


if __name__ == "__main__":
    font(Path(__file__).with_name("letters.woff"))
