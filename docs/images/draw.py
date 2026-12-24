"""Draws the pictures of the guide, each in a light and a dark version, next to this file:

    python docs/images/draw.py

All shapes are original. The position of the small button inside the battery compartment is only indicative.
"""
from math import cos, pi, sin
from pathlib import Path

THEMES = {
    "light": {"ink": "#141414", "paper": "#ffffff", "shade": "#dcdcd7", "faint": "#a9a9a3", "amber": "#f5a000", "red": "#dc3626"},
    "dark": {"ink": "#eef1f4", "paper": "#161b22", "shade": "#3b434d", "faint": "#69727d", "amber": "#ffb327", "red": "#ff6a5a"},
}
LINE = 4

STYLE = """
.ink{{fill:{ink}}}.paper{{fill:{paper};stroke:{ink}}}.shade{{fill:{shade};stroke:{ink}}}.tone{{fill:{shade};stroke:none}}
.line{{fill:none;stroke:{ink}}}.faint{{fill:none;stroke:{faint}}}.amber{{fill:{amber};stroke:{ink}}}.red{{fill:{red};stroke:{ink}}}
.glow{{fill:{amber};opacity:.32}}.glow.hot{{fill:{red}}}.ray{{fill:none;stroke:{amber}}}.stop{{fill:none;stroke:{red}}}
text{{font-family:"Helvetica Neue",Helvetica,Arial,sans-serif;font-weight:700;fill:{ink}}}
@media (prefers-reduced-motion:no-preference){{{motion}}}
"""
BLINK = ".blink{animation:blink 1.1s steps(1) infinite}@keyframes blink{50%{opacity:0}}"


def group(x, y, scale, body, turn=0):
    """Lines keep the same thickness at every scale."""
    rotate = f" rotate({turn})" if turn else ""
    return f'<g transform="translate({x} {y}){rotate} scale({scale})" stroke-width="{LINE / scale:.3f}">{body}</g>'


def text(x, y, size, what, anchor="middle"):
    return f'<text x="{x}" y="{y}" font-size="{size}" text-anchor="{anchor}">{what}</text>'


def led(x, y, r, state):
    """. off, a amber, A blinking amber, r red, R blinking red"""
    off = f'<circle cx="{x}" cy="{y}" r="{r}" class="paper"/>'
    if state == ".":
        return off
    name, hot = ("red", " hot") if state in "rR" else ("amber", "")
    on = f'<circle cx="{x}" cy="{y}" r="{r * 2.1:.1f}" class="glow{hot}"/><circle cx="{x}" cy="{y}" r="{r}" class="{name}"/>'
    return off + f'<g class="{"blink" if state in "AR" else ""}">{on}</g>'


def leds(x, y, states, r=11, gap=44):
    return "".join(led(x + i * gap, y, r, s) for i, s in enumerate(states))


def front(x, y, scale, states="...", pressed=False):
    """The remote from the front, 100 by 158: the wheel, the three LEDs (larger than the real ones), the smooth part that is a button."""
    body = (
        '<rect x="6" y="4" width="100" height="158" rx="50" class="shade"/><rect width="100" height="158" rx="50" class="paper"/>'
        '<circle cx="50" cy="50" r="42" class="paper"/>'
        + "".join(led(32 + 18 * i, 107, 5.4, s) for i, s in enumerate(states))
        + ('<circle cx="50" cy="134" r="14" class="faint" stroke-dasharray="4 5"/>' if pressed else "")
    )
    return group(x, y, scale, body)


def battery(x, y, up):
    nub, plus, minus = (y - 5, y + 16, y + 64) if up else (y + 74, y + 58, y + 10)
    return (
        f'<rect x="{x + 7}" y="{nub}" width="9" height="6" class="paper"/><rect x="{x}" y="{y}" width="23" height="74" rx="3" class="paper"/>'
        f'<path d="M{x + 7} {plus}h9M{x + 11.5} {plus - 4.5}v9M{x + 7} {minus}h9" class="line"/>'
    )


def back(x, y, scale):
    """The remote from behind without its cover: two AAA batteries and the small button."""
    body = (
        '<rect x="6" y="4" width="100" height="158" rx="50" class="shade"/><rect width="100" height="158" rx="50" class="paper"/>'
        '<rect x="17" y="27" width="66" height="107" rx="9" class="shade"/>' + battery(23, 52, True) + battery(54, 52, False)
        + '<circle cx="50" cy="38" r="5" class="ink"/>'
    )
    return group(x, y, scale, body)


def press(x, y, turn=0, size=1.0):
    """A solid arrow whose tip is at x, y."""
    return group(x, y, size, '<path d="M0 0L-15 -22H-6V-52H6V-22H15Z" class="ink"/>', turn)


def then(x, y):
    """The arrow from one action to the next."""
    return f'<path d="M{x} {y - 9}h26v-13l26 22-26 22v-13h-26Z" class="paper" stroke-width="3.5"/>'


def detail(x, y, scale, cx, cy, r, count):
    """The back of the remote with the small button enlarged, and how many times to press it."""
    bx, by = x + 50 * scale, y + 38 * scale
    dx, dy = cx - bx, cy - by
    d = (dx * dx + dy * dy) ** 0.5
    return (
        back(x, y, scale)
        + f'<circle cx="{bx}" cy="{by}" r="{11 * scale:.1f}" class="line" stroke-width="3"/>'
        f'<path d="M{bx + dx * 11 * scale / d:.1f} {by + dy * 11 * scale / d:.1f}L{cx - dx * r / d:.1f} {cy - dy * r / d:.1f}" class="line" stroke-width="3"/>'
        f'<circle cx="{cx}" cy="{cy}" r="{r}" class="paper"/><circle cx="{cx}" cy="{cy + r * 0.42:.1f}" r="{r * 0.33:.1f}" class="shade"/>'
        + press(cx, cy + r * 0.38, size=r / 62)
        + (text(cx, cy + r + 58, 58, count) if count else "")
    )


def waves(x, y, turn, size=1.0, name="line"):
    return group(x, y, size, "".join(f'<path d="M{r * 0.77:.1f} {-r * 0.64:.1f}A{r} {r} 0 0 1 {r * 0.77:.1f} {r * 0.64:.1f}" class="{name}"/>' for r in (18, 34, 50)), turn)


def dongle(x, y, scale):
    """A USB Zigbee stick with its antenna, 44 by 190; x, y is the top left corner of the body."""
    body = (
        '<rect x="15" y="-84" width="14" height="80" rx="7" class="paper"/><rect x="11" y="-14" width="22" height="16" rx="3" class="shade"/>'
        '<rect x="10" y="84" width="24" height="24" class="paper"/><path d="M17 91v7M27 91v7" class="line"/>'
        '<rect width="44" height="86" rx="7" class="paper"/><circle cx="22" cy="17" r="3.5" class="ink"/>'
    )
    return group(x, y, scale, body)


def cross(x, y, r, width=13):
    return f'<path d="M{x - r} {y - r}L{x + r} {y + r}M{x + r} {y - r}L{x - r} {y + r}" class="line" stroke-width="{width}"/>'


def never(x, y, r, what):
    d = r * 0.707
    return (
        f'<circle cx="{x}" cy="{y}" r="{r}" class="stop" stroke-width="8"/>'
        f'<path d="M{x - d:.1f} {y - d:.1f}L{x + d:.1f} {y + d:.1f}" class="stop" stroke-width="8"/>' + text(x, y + r * 0.36, r * 1.04, what)
    )


def tick(x, y, size=1.0, width=13):
    return f'<path d="M{x - 24 * size} {y}l{17 * size} {18 * size}l{33 * size} {-40 * size}" class="line" stroke-width="{width}"/>'


def bulb(x, y, scale):
    """A light bulb, centre of the glass at x, y."""
    body = (
        '<path d="M-19 41C-19 24 -44 16 -44 -10A44 44 0 0 1 44 -10C44 16 19 24 19 41Z" class="paper"/>'
        '<rect x="-21" y="41" width="42" height="28" rx="4" class="shade"/><path d="M-21 50H21M-21 60H21" class="line"/><path d="M-9 69H9V76H-9Z" class="ink"/>'
    )
    return group(x, y, scale, body)


def screen(x, y, inside=""):
    """A computer, 190 by 150."""
    return group(
        x, y, 1,
        '<rect width="190" height="122" rx="9" class="paper"/><rect x="13" y="13" width="164" height="96" rx="3" class="paper" stroke-width="3"/>'
        '<path d="M-26 138H216L206 152H-16Z" class="shade"/>' + inside,
    )


def clock(x, y, r, seconds, label):
    """A dial of 60 seconds."""
    a = 2 * pi * seconds / 60
    edge = f"{x + r * sin(a):.1f} {y - r * cos(a):.1f}"
    marks = "".join(f'<path d="M{x + r * 0.82 * sin(m):.1f} {y - r * 0.82 * cos(m):.1f}L{x + r * sin(m):.1f} {y - r * cos(m):.1f}" class="line" stroke-width="3"/>' for m in (0, pi / 2, pi, 3 * pi / 2))
    return (
        f'<circle cx="{x}" cy="{y}" r="{r}" class="paper"/><path d="M{x} {y}V{y - r}A{r} {r} 0 0 1 {edge}Z" class="tone"/>'
        f'<circle cx="{x}" cy="{y}" r="{r}" class="line"/>{marks}<path d="M{x} {y - r * 0.66:.1f}V{y}L{x + r * 0.66 * sin(a):.1f} {y - r * 0.66 * cos(a):.1f}" class="line"/>'
        + text(x, y + r + 38, 34, label)
    )


def panels(drawings):
    """Four numbered steps, two by two."""
    out = ['<path d="M600 24V336M600 384V696M24 360H576M624 360H1176" class="faint" stroke-width="3"/>']
    for i, drawing in enumerate(drawings):
        out.append(f'<g transform="translate({600 * (i % 2)} {360 * (i // 2)})">{text(30, 72, 64, i + 1, "start")}{drawing}</g>')
    return "".join(out)


def convert():
    """From Matter to Zigbee."""
    hold = (
        detail(105, 66, 1.4, 345, 114, 62, "")
        + clock(484, 98, 46, 10, "10 s")
        + leds(290, 272, "RRR", 9, 32) + then(388, 272) + leds(470, 272, "aaa", 9, 32)
    )
    four = detail(105, 66, 1.4, 345, 114, 62, "4×") + leds(452, 272, "A..", 13, 44)
    eight = detail(105, 66, 1.4, 345, 114, 62, "8×") + leds(452, 272, "...", 13, 44) + never(496, 114, 50, "1×")
    joined = dongle(140, 160, 1.15) + waves(166, 84, -25, 0.85) + screen(312, 92, front(42, 20, 0.52) + tick(134, 62, 0.8, 10))
    return 720, "Four steps to convert the remote from Matter to Zigbee", panels([hold, four, eight, joined])


def unlock():
    """The three channels, without a bulb."""

    def channel(n):
        out = [detail(86, 82, 1.1, 260, 124, 50, "4×")]
        out.append(then(330, 150) if n == 1 else clock(355, 92, 32, 5, "&lt; 5 s") + then(330, 196))
        states = "".join("A" if i == n - 1 else "." for i in range(3))
        out.append(front(400, 72, 1.25, states, n > 1))
        if n > 1:
            out.append(press(462, 244, 180, 1.05) + text(498, 328, 58, f"{n - 1}×", "start"))
        out.append(dongle(536, 142, 0.9) + waves(556, 54, -90, 0.6))
        return "".join(out)

    click = front(110, 66, 1.4) + press(180, 128, 25, 1.15) + text(252, 104, 58, "1×", "start") + then(284, 194) + screen(360, 112, tick(95, 66, 1.25))
    return 720, "Four steps to unlock the three channels with the Zigbee coordinator", panels([click, channel(1), channel(2), channel(3)])


def hero():
    """One remote, three channels, no bulb: the coordinator is enough."""

    def pendant(x, y):
        rays = "".join(f'<path d="M{x + dx} {y + 78}l{dx * 0.34:.0f} {abs(26 - abs(dx) * 0.12):.0f}" class="ray" stroke-width="6"/>' for dx in (-58, -20, 20, 58))
        return (
            f'<g class="on1">{rays}<path d="M{x - 26} {y + 48}a26 26 0 0 0 52 0Z" class="amber"/></g><path d="M{x} {y - 58}V{y - 14}" class="line"/>'
            f'<path d="M{x - 18} {y - 14}H{x + 18}L{x + 70} {y + 48}H{x - 70}Z" class="paper"/>'
        )

    def blind(x, y):
        slats = "".join(f'<path d="M{x - 58} {y - 30 + 17 * i}H{x + 58}" class="line" stroke-width="3"/>' for i in range(4))
        return (
            f'<rect x="{x - 70}" y="{y - 58}" width="140" height="164" rx="4" class="paper"/><rect x="{x - 58}" y="{y - 30}" width="116" height="124" class="paper" stroke-width="3"/>'
            f'<path d="M{x} {y - 30}V{y + 94}" class="line" stroke-width="3"/><g class="on2"><rect x="{x - 58}" y="{y - 46}" width="116" height="78" class="amber"/>{slats}</g>'
            f'<rect x="{x - 64}" y="{y - 50}" width="128" height="14" rx="4" class="shade"/>'
        )

    def speaker(x, y):
        return (
            f'<rect x="{x - 48}" y="{y - 58}" width="96" height="164" rx="12" class="paper"/><circle cx="{x}" cy="{y - 22}" r="16" class="shade"/>'
            f'<circle cx="{x}" cy="{y + 50}" r="34" class="shade"/><circle cx="{x}" cy="{y + 50}" r="13" class="paper"/>'
            f'<g class="on3">{waves(x + 44, y + 24, 0, 0.95, "ray")}{waves(x - 44, y + 24, 180, 0.95, "ray")}</g>'
        )

    s = 2.0
    x0, y0 = 500, 18
    dots = [x0 + (32 + 18 * i) * s for i in range(3)]
    top, turn, rows = y0 + 107 * s, y0 + 158 * s + 34, 470
    routes = (
        f'<path d="M{dots[0]} {top}V{turn - 14}q0 14 -14 14H214q-14 0 -14 14V{rows - 64}" class="line on1" stroke-width="3"/>'
        f'<path d="M{dots[1]} {top}V{rows - 64}" class="line on2" stroke-width="3"/>'
        f'<path d="M{dots[2]} {top}V{turn - 14}q0 14 14 14H986q14 0 14 14V{rows - 64}" class="line on3" stroke-width="3"/>'
    )
    lights = "".join(led(d, top, 9.5, ".") + f'<g class="on{i + 1}">{led(d, top, 9.5, "a")}</g>' for i, d in enumerate(dots))
    numbers = "".join(text(x, rows - 62, 46, i + 1, "end") for i, x in enumerate((178, 578, 978)))
    around = (
        f'<path d="M{x0 - 30} {y0 + 150}A130 130 0 0 1 {x0 - 8} {y0 + 24}" class="line"/><path d="M{x0 - 27} {y0 + 38}l20 -15l5 25" class="line"/>'
        f'<path d="M{x0 + 242} {y0 + 24}A130 130 0 0 1 {x0 + 264} {y0 + 150}" class="line"/><path d="M{x0 + 245} {y0 + 140}l19 11l16 -20" class="line"/>'
    )
    body = (
        front(x0, y0, s) + routes + lights + numbers + around
        + bulb(210, 150, 1.45) + cross(210, 158, 92)
        + dongle(930, 150, 1.45) + waves(905, 100, 180, 1.1) + tick(1070, 196, 1.5, 14)
        + pendant(200, rows + 6) + blind(600, rows + 6) + speaker(1000, rows + 6)
    )
    return 600, "One remote with three channels: a lamp, a blind and a speaker. No bulb is needed to unlock them, only the Zigbee coordinator", body


TURNS = "".join(f".on{i + 1}{{animation:turn 9s {3 * i - 9}s infinite}}" for i in range(3)) + "@keyframes turn{0%,30%{opacity:1}35%,96%{opacity:.18}}"

for name, (height, title, body) in {"hero": hero(), "convert": convert(), "unlock": unlock()}.items():
    for theme, colours in THEMES.items():
        style = STYLE.format(**colours, motion=TURNS if name == "hero" else BLINK)
        svg = (
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 {height}" width="1200" height="{height}" role="img"><title>{title}</title><style>{style}</style>'
            f'<g stroke-width="{LINE}" stroke-linecap="round" stroke-linejoin="round">{body}</g></svg>\n'
        )
        Path(__file__).with_name(f"{name}-{theme}.svg").write_bytes(svg.encode())
