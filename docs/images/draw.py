"""Draws the pictures of this repository next to this file:

    python docs/images/draw.py

The two sheets of the guide come in a light and a dark version. The opening picture and the social preview have a colour of their own, that of the LEDs.
All shapes and letters are original, by minimalistikz. The position of the small button inside the battery compartment is only indicative.
"""
from math import cos, pi, sin
from pathlib import Path

from letters import letters

THEMES = {
    "light": {"ink": "#141414", "paper": "#ffffff", "shade": "#dcdcd7", "faint": "#a9a9a3", "amber": "#f5a000", "red": "#dc3626"},
    "dark": {"ink": "#eef1f4", "paper": "#161b22", "shade": "#3b434d", "faint": "#69727d", "amber": "#ffb327", "red": "#ff6a5a"},
}
POSTER = {"ink": "#000", "paper": "#fff", "shade": "#e4ddcb", "faint": "#000", "amber": "#ff8c00", "red": "#dc3626"}
FIELD, LIGHT = "#ffb31a", "#fff0b8"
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
            out.append(press(462, 244, 180, 1.05) + text(436, 328, 58, "1×" if n == 2 else "1–2×", "end"))
        out.append(dongle(536, 142, 0.9) + waves(556, 54, -90, 0.6))
        return "".join(out)

    click = front(110, 66, 1.4) + press(180, 128, 25, 1.15) + text(252, 104, 58, "1×", "start") + then(284, 194) + screen(360, 112, tick(95, 66, 1.25))
    return 720, "Four steps to unlock the three channels with the Zigbee coordinator", panels([click, channel(1), channel(2), channel(3)])


def padlock(x, y, name):
    return (
        f'<g class="{name}"><path d="M{x - 13} {y - 8}V{y - 20}a13 13 0 0 1 26 0V{y - 8}" class="line" stroke-width="6"/>'
        f'<rect x="{x - 22}" y="{y - 10}" width="44" height="34" rx="6" class="ink"/></g>'
    )


def pendant(x, y):
    """Hangs from the top edge, and its light reaches the lower one; y is the lower edge of the shade."""
    return (
        f'<path d="M{x - 60} {y}L{x - 146} 600H{x + 146}L{x + 60} {y}Z" class="beam"/><path d="M{x - 27} {y}a27 27 0 0 0 54 0Z" class="amber"/>'
        f'<path d="M{x} -10V{y - 62}" class="line"/><path d="M{x - 19} {y - 62}H{x + 19}L{x + 74} {y}H{x - 74}Z" class="paper"/>'
    )


def window(x, y):
    """A window with a blind that comes down from its box, 150 by 190; x is the middle, y the top."""
    slats = "".join(f'<path d="M{x - 62} {y + 34 + 19 * i}h124" class="line" stroke-width="3"/>' for i in range(-8, 5))
    return (
        f'<clipPath id="glass"><rect x="{x - 62}" y="{y + 12}" width="124" height="166"/></clipPath>'
        f'<rect x="{x - 75}" y="{y}" width="150" height="190" rx="5" class="paper"/><path d="M{x} {y + 12}V{y + 178}M{x - 62} {y + 100}h124" class="line" stroke-width="3"/>'
        f'<g clip-path="url(#glass)"><g class="slats"><rect x="{x - 64}" y="{y - 166}" width="128" height="290" class="shade"/>{slats}<path d="M{x - 64} {y + 122}h128" class="line" stroke-width="7"/></g></g>'
        f'<rect x="{x - 62}" y="{y + 12}" width="124" height="166" class="line" stroke-width="3"/><rect x="{x - 69}" y="{y + 6}" width="138" height="16" rx="4" class="paper"/>'
    )


def speaker(x, y):
    """98 by 190; x is the middle, y the top."""
    return (
        f'<g class="sound">{waves(x + 52, y + 96, 0, 0.92)}{waves(x - 52, y + 96, 180, 0.92)}</g><rect x="{x - 49}" y="{y}" width="98" height="190" rx="13" class="paper"/>'
        f'<circle cx="{x}" cy="{y + 44}" r="17" class="shade"/><circle cx="{x}" cy="{y + 122}" r="36" class="shade"/><circle cx="{x}" cy="{y + 122}" r="14" class="paper"/>'
    )


def remote(x, y, scale):
    """The remote with its three LEDs lit, each in its own group, and a mark on the wheel."""
    leds = "".join(led(32 + 18 * i, 107, 5.4, ".") + f'<g class="led{i + 1}">{led(32 + 18 * i, 107, 5.4, "a")}</g>' for i in range(3))
    return front(x, y, scale) + group(x, y, scale, f'<path d="M50 17v13" class="line mark" stroke-width="{7 / scale:.2f}"/>{leds}<circle cx="50" cy="133" r="13" class="line tap"/>')


def stick(x, y):
    """The Zigbee stick in the computer it belongs to; x, y is the top left corner of its body."""
    return (
        f'<rect x="{x - 62}" y="{y + 162}" width="194" height="64" rx="10" class="paper"/><path d="M{x - 38} {y + 205}h52" class="line"/><circle cx="{x + 108}" cy="{y + 205}" r="5" class="ink"/>'
        + dongle(x, y, 1.6)
    )


def hero():
    """The whole story, twelve seconds: channels 2 and 3 are locked, the remote touches the stick, the LEDs light up one after the other, everything works."""
    things = (
        f'<g class="thing1">{pendant(690, 178)}</g><g class="thing2">{window(884, 150)}</g><g class="thing3">{speaker(1078, 150)}</g>'
        + letters("1", 690, 470, 62, "middle") + letters("2", 884, 470, 62, "middle") + letters("3", 1078, 470, 62, "middle")
        + padlock(944, 446, "lock2") + padlock(1138, 446, "lock3")
    )
    near = f'<g class="near">{waves(121, 122, -90, 1.0)}</g>'
    body = stick(86, 268) + near + f'<g class="remote">{remote(164, 92, 2.6)}</g>' + things
    return 600, "The remote touches the Zigbee stick, its three LEDs light up one after the other, and a lamp, a blind and a speaker start to work", body


def social():
    """The preview for links, 1280 by 640. It is turned into social.png with a browser."""
    body = (
        letters("Three", 84, 204, 116) + letters("channels.", 84, 354, 116) + letters("No bulb.", 84, 504, 116)
        + letters("IKEA BILRESA on Zigbee, with Zigbee2MQTT", 84, 580, 25)
        + f'<g transform="translate(742 46) scale(.93)">{stick(86, 268)}<g class="near">{waves(121, 122, -90, 1.0)}</g>{remote(164, 92, 2.6)}</g>'
    )
    return body


# Seconds of the opening picture: 0 locked, 1 to the stick, 2.2 to 4.4 the LEDs, 5 back, 5.6 lamp, 7.4 blind, 9.2 speaker, 11.4 to 12 locked again.
STORY = """
.remote,.mark,.tap,.led1,.led2,.led3,.lock2,.lock3,.thing2,.thing3,.beam,.slats,.sound,.near{animation:12s infinite both}
.mark{transform-box:view-box;transform-origin:50px 50px;animation-name:mark;animation-timing-function:ease-in-out}
.remote{animation-name:remote;animation-timing-function:ease-in-out}@keyframes remote{0%,7%,45%,100%{transform:translateX(96px)}14%,38%{transform:none}}
@keyframes mark{0%,46%{transform:rotate(-120deg)}58%{transform:rotate(60deg)}62%{transform:rotate(60deg)}69%{transform:rotate(-60deg)}75%{transform:rotate(20deg)}78%{transform:rotate(20deg)}91%,95%{transform:rotate(170deg)}100%{transform:rotate(240deg)}}
.led1{animation-name:led1}@keyframes led1{0%,60%{opacity:1}61%,95%{opacity:0}96%,100%{opacity:1}}
.led2{animation-name:led2}@keyframes led2{0%,26%{opacity:0}27%,45%{opacity:1}46%,60%{opacity:0}61%,75%{opacity:1}76%,100%{opacity:0}}
.led3{animation-name:led3}@keyframes led3{0%,35%{opacity:0}36%,45%{opacity:1}46%,75%{opacity:0}76%,95%{opacity:1}96%,100%{opacity:0}}
.lock2{animation-name:lock2}@keyframes lock2{0%,26%{opacity:1;transform:none}30%,95%{opacity:0;transform:translateY(-26px)}96%{opacity:0;transform:none}100%{opacity:1}}
.lock3{animation-name:lock3}@keyframes lock3{0%,35%{opacity:1;transform:none}39%,95%{opacity:0;transform:translateY(-26px)}96%{opacity:0;transform:none}100%{opacity:1}}
.thing2{animation-name:thing2}@keyframes thing2{0%,26%{opacity:.3}29%,95%{opacity:1}100%{opacity:.3}}
.thing3{animation-name:thing3}@keyframes thing3{0%,35%{opacity:.3}38%,95%{opacity:1}100%{opacity:.3}}
.beam{animation-name:beam}@keyframes beam{0%,46%{opacity:.35}58%,95%{opacity:1}100%{opacity:.35}}
.slats{animation-name:slats}@keyframes slats{0%,62%{transform:translateY(-112px)}69%{transform:translateY(50px)}75%,95%{transform:none}100%{transform:translateY(-112px)}}
.sound{animation-name:sound}@keyframes sound{0%,76%{opacity:0}80%{opacity:1}83%{opacity:.4}86%{opacity:1}89%{opacity:.4}92%,95%{opacity:1}97%,100%{opacity:0}}
.tap{transform-box:fill-box;transform-origin:center;animation-name:tap}@keyframes tap{0%,44%,48%,59%,63%,74%,78%,100%{opacity:0;transform:scale(1.35)}45%,60%,75%{opacity:1;transform:scale(.8)}}
.near{animation-name:near}@keyframes near{0%,13%,39%,100%{opacity:0}16%{opacity:1}20%{opacity:.2}24%{opacity:1}29%{opacity:.2}33%{opacity:1}36%{opacity:.6}}
"""


def signature(width, height, site=False):
    """In the corner, as in every comic. With the site below it on the pictures that travel alone, away from this page."""
    name = letters("minimalistikz", width - 34, height - (46 if site else 24), 19, "end")
    return f'<g opacity=".75">{name}{letters("www.zornetta.com", width - 34, height - 24, 15, "end") if site else ""}</g>'


def save(name, width, height, title, style, body):
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" role="img"><title>{title}</title>{f"<style>{style}</style>" if style else ""}'
        f'<g stroke-width="{LINE}" stroke-linecap="round" stroke-linejoin="round">{body}</g></svg>\n'
    )
    Path(__file__).with_name(name).write_bytes(svg.encode())


def field(width, height, corner):
    return f'<rect width="{width}" height="{height}" rx="{corner}" fill="{FIELD}"/>'


for name, (height, title, body) in {"convert": convert(), "unlock": unlock()}.items():
    for theme, colours in THEMES.items():
        save(f"{name}-{theme}.svg", 1200, height + 32, title, STYLE.format(**colours, motion=BLINK), body + signature(1200, height + 32))

still = f".beam{{fill:{LIGHT}}}.lock2,.lock3,.tap{{opacity:0}}"
poster = still + STYLE.format(**POSTER, motion=STORY)
height, title, body = hero()
save("hero.svg", 1200, height, title, poster, field(1200, height, 28) + body + signature(1200, height, site=True))
save("icon.svg", 64, 64, "BILRESA on Zigbee", STYLE.format(**POSTER, motion=""), field(64, 64, 14) + group(16, 5, 0.33, '<rect width="100" height="164" rx="50" class="paper"/><circle cx="50" cy="50" r="19" class="line"/>' + "".join(f'<circle cx="{26 + 24 * i}" cy="118" r="9" class="ink"/>' for i in range(3))))
save("social.svg", 1280, 640, "Three channels. No bulb.", still + STYLE.format(**POSTER, motion=""), field(1280, 640, 0) + social() + signature(1280, 640, site=True))

# The buttons of the README: the main one has the colour of the poster, the others follow the theme of the page.
for name, label, width in (("unlock", "Unlock yours", 176), ("try", "Try the wheel", 178), ("blueprint", "Import the blueprint", 246)):
    for theme in ("",) if name == "unlock" else ("-light", "-dark"):
        ink = THEMES[theme[1:]]["ink"] if theme else "#000"
        shape = f'<rect x="1.5" y="1.5" width="{width - 3}" height="49" rx="24.5" fill="{"none" if theme else FIELD}" stroke="{ink if theme else FIELD}" stroke-width="3"/>'
        save(f"button-{name}{theme}.svg", width, 52, label, "", shape + letters(label, width / 2, 33, 15.5, "middle", ink))
