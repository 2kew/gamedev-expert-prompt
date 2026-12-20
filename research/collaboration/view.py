"""Render a standalone, offline HTML comparison of two kitchen scene states.

`render(before, after)` returns deterministic HTML with no scripts or external
assets. Each state shows a door-eye and a sink-eye view switched by a CSS radio
group. The readings come from `kitchen.measure`. The drawing is illustrative.
"""
from __future__ import annotations

from html import escape
import math
from pathlib import Path
import random
import sys

HERE = Path(__file__).resolve().parent
if __package__:
    from . import kitchen
else:
    if str(HERE) not in sys.path:
        sys.path.insert(0, str(HERE))
    import kitchen

W, H = 960, 540
GUARD = (560.0, 400.0)
EYES = {"door": (660.0, 470.0), "sink": (170.0, 170.0)}
EYE_NAMES = {"door": "Door eye", "sink": "Sink eye"}
ORDER = ("door", "sink")
KEY = (380.0, 80.0)
SPECKLE_SEED = 1742

CSS = """
*{box-sizing:border-box}
body{margin:0;padding:1rem;font:16px/1.45 system-ui,-apple-system,"Segoe UI",sans-serif;
background:#f5f4f0;color:#1a1a1a}
header,main{max-width:1500px;margin:0 auto}
h1{font-size:1.4rem;margin:.2rem 0}
.note{margin:.2rem 0 1rem;color:#444}
.compare{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,34rem),1fr));gap:1rem}
.state{background:#fff;border:1px solid #c9c6bd;border-radius:8px;padding:.75rem}
.state h2{margin:0 0 .5rem;font-size:1.2rem}
fieldset{border:0;margin:0;padding:0;min-width:0}
legend{font-weight:600;padding:0;margin-bottom:.35rem;float:left;margin-right:.6rem;line-height:2rem}
.eye-input{position:absolute;opacity:0;width:1px;height:1px;margin:0}
.eye-label{display:inline-block;padding:.25rem .8rem;margin:0 .35rem .5rem 0;border:2px solid #555;
border-radius:999px;cursor:pointer;background:#fff;color:#1a1a1a;line-height:1.3rem}
.eye-input:checked+.eye-label{background:#1d3b5c;border-color:#1d3b5c;color:#fff}
.eye-input:focus-visible+.eye-label{outline:3px solid #e07a00;outline-offset:2px}
.views{clear:both}
.view{display:none;margin:0}
.eye-door:checked~.views .view-door,.eye-sink:checked~.views .view-sink{display:block}
svg{display:block;width:100%;height:auto;background:#101114;border-radius:4px}
figcaption{margin-top:.4rem}
figcaption dl{display:grid;grid-template-columns:max-content 1fr;gap:.1rem .8rem;margin:.3rem 0 0}
figcaption dt{color:#444}
figcaption dd{margin:0;font-weight:600}
.lbl{font:600 15px system-ui,"Segoe UI",sans-serif;fill:#f4f4f4;paint-order:stroke;stroke:#000;
stroke-width:3.5px;stroke-linejoin:round}
.small{font-size:12px;font-weight:500}
.sign-title{font:800 26px system-ui,"Segoe UI",sans-serif;letter-spacing:.08em}
.sign-sub{font:700 15px system-ui,"Segoe UI",sans-serif}
table{border-collapse:collapse;margin-top:1rem;min-width:min(100%,32rem);background:#fff}
caption{text-align:left;font-weight:600;padding:.3rem 0}
th,td{border:1px solid #c9c6bd;padding:.3rem .6rem;text-align:left}
thead th{background:#ecebe5}
tbody th[colspan]{background:#f5f4f0;font-style:italic}
td.num{font-variant-numeric:tabular-nums}
@media print{
body{background:#fff;padding:0}
*{-webkit-print-color-adjust:exact;print-color-adjust:exact}
.compare{display:block}
.state{break-inside:avoid;border:0;padding:0;margin-bottom:1rem}
.eye-input,.eye-label,legend{display:none}
.view{display:block!important;break-inside:avoid;margin-bottom:.6rem}
}
"""


def _n(value):
    """Compact coordinate formatting."""
    text = f"{value:.2f}".rstrip("0").rstrip(".")
    return "0" if text in ("-0", "") else text


def _fmt(value):
    """Readable setting/reading value."""
    if round(value, 2) == value:
        return f"{value:.2f}"
    return f"{value:.4f}".rstrip("0")


def _hex(rgb):
    return "#" + "".join(f"{max(0, min(255, round(c))):02x}" for c in rgb)


def _mix(a, b, t):
    t = max(0.0, min(1.0, t))
    return tuple(x + (y - x) * t for x, y in zip(a, b))


def _speckle():
    rng = random.Random(SPECKLE_SEED)
    dots = []
    for _ in range(18):
        x, y = rng.uniform(0, 28), rng.uniform(0, 28)
        r = rng.uniform(0.5, 1.5)
        shade = rng.choice(("#b9bbbf", "#6f7277", "#5a5c61", "#d2d3d6"))
        dots.append(f'<circle cx="{_n(x)}" cy="{_n(y)}" r="{_n(r)}" fill="{shade}"/>')
    return "".join(dots)


SPECKLE = _speckle()


def _guard_status(m):
    return "Seen" if m["detected"] else "Hidden"


def scene(state, eye, prefix):
    """Return one SVG view of `state` from `eye` ('door' or 'sink'); ids start with `prefix`."""
    s = kitchen.validate(state)
    readings = kitchen.measure(s)
    m = readings[eye]
    p = prefix
    energy, warmth = s["WindowLight.energy"], s["WindowLight.warmth"]
    bright, tint = s["Room.brightness"], s["Room.tint"]
    rough, glint, contrast = s["Counter.roughness"], s["Key.glint"], s["Key.contrast"]
    spill = readings["next_room"]
    ex, ey = EYES[eye]
    gx, gy = GUARD
    kx, ky = KEY
    seen = m["detected"]

    pool = _hex(_mix((222, 234, 255), (255, 172, 64), warmth))
    hall = _hex(_mix((20, 22, 27), (232, 218, 176), spill))
    plate = (217, 180, 55)
    ink = _hex(_mix(plate, (16, 16, 16), m["warning_contrast"]))
    blur = 0.5 + 6 * rough

    # Guard view cone toward the selected eye, clipped to the kitchen.
    ang = math.atan2(ey - gy, ex - gx)
    reach = max(170.0, min(520.0, math.hypot(ex - gx, ey - gy) + 50))
    half = math.radians(21)
    p1 = (gx + reach * math.cos(ang - half), gy + reach * math.sin(ang - half))
    p2 = (gx + reach * math.cos(ang + half), gy + reach * math.sin(ang + half))
    nose = (gx + 17 * math.cos(ang), gy + 17 * math.sin(ang))
    cheek1 = (gx + 9 * math.cos(ang - 1.2), gy + 9 * math.sin(ang - 1.2))
    cheek2 = (gx + 9 * math.cos(ang + 1.2), gy + 9 * math.sin(ang + 1.2))

    if bright < 1:
        shade = f'<rect x="20" y="20" width="680" height="500" fill="#000" opacity="{_n(0.65 * (1 - bright))}"/>'
    elif bright > 1:
        shade = f'<rect x="20" y="20" width="680" height="500" fill="#fff" opacity="{_n(0.3 * (bright - 1))}"/>'
    else:
        shade = ""
    tint_layer = (f'<rect x="20" y="20" width="680" height="500" fill="#6a3fa0" opacity="{_n(0.5 * tint)}"/>'
                  if tint > 0 else "")
    patch = (f'<rect x="{_n(kx - 22)}" y="{_n(ky - 16)}" width="44" height="32" rx="6" fill="#121214" '
             f'opacity="{_n(0.85 * contrast)}"/>' if contrast > 0 else "")
    if glint > 0:
        r = 6 + 16 * glint
        q = r * 0.22
        star = (f'<path d="M{_n(kx)} {_n(ky - r)}L{_n(kx + q)} {_n(ky - q)}L{_n(kx + r)} {_n(ky)}'
                f'L{_n(kx + q)} {_n(ky + q)}L{_n(kx)} {_n(ky + r)}L{_n(kx - q)} {_n(ky + q)}'
                f'L{_n(kx - r)} {_n(ky)}L{_n(kx - q)} {_n(ky - q)}Z" fill="#fffbe8" '
                f'opacity="{_n(0.35 + 0.65 * glint)}"/>')
    else:
        star = ""
    panes = "".join(
        f'<rect x="{270 + 20 * c + 2}" y="{52 + 24 * r + 2}" width="16" height="20" fill="#d6e6f5"/>'
        for r in range(2) for c in range(3))
    alert = "#ff5a4f" if seen else "#a9bccd"
    status = "Seen by guard" if seen else "Hidden from guard"
    name = EYE_NAMES[eye]
    # Keep the door-eye labels inside the kitchen wall.
    anchor, tx = ("end", ex + 34) if eye == "door" else ("middle", ex)
    title = f"{name} view"
    desc = (f"Guard {_guard_status(m).lower()}; key visibility {_fmt(m['key_visibility'])}; "
            f"warning sign contrast {_fmt(m['warning_contrast'])}; hall spill {_fmt(spill)}.")

    parts = [
        f'<svg viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" '
        f'aria-labelledby="{p}-t {p}-d">',
        f'<title id="{p}-t">{escape(title)}</title><desc id="{p}-d">{escape(desc)}</desc>',
        "<defs>",
        f'<pattern id="{p}-tile" width="40" height="40" patternUnits="userSpaceOnUse">'
        '<rect width="40" height="40" fill="#2c2e33"/><path d="M0 0H40M0 0V40" stroke="#1d1f23" stroke-width="2"/>'
        "</pattern>",
        f'<pattern id="{p}-speck" width="28" height="28" patternUnits="userSpaceOnUse">'
        f'<rect width="28" height="28" fill="#8e9196"/>{SPECKLE}</pattern>',
        f'<pattern id="{p}-hatch" width="10" height="10" patternUnits="userSpaceOnUse" '
        'patternTransform="rotate(45)"><path d="M0 0V10" stroke="#8ec8ff" stroke-width="2.5"/></pattern>',
        f'<filter id="{p}-blur" x="-40%" y="-40%" width="180%" height="180%">'
        f'<feGaussianBlur stdDeviation="{_n(blur)}"/></filter>',
        f'<linearGradient id="{p}-pool" x1="0" y1="0" x2="0" y2="1">'
        f'<stop offset="0" stop-color="{pool}"/><stop offset="1" stop-color="{pool}" stop-opacity=".35"/>'
        "</linearGradient>",
        f'<radialGradient id="{p}-corner" cx="20" cy="520" r="260" gradientUnits="userSpaceOnUse">'
        '<stop offset="0" stop-color="#000" stop-opacity=".8"/><stop offset="1" stop-color="#000" stop-opacity="0"/>'
        "</radialGradient>",
        f'<clipPath id="{p}-room"><rect x="20" y="20" width="680" height="500"/></clipPath>',
        "</defs>",
        # Kitchen floor, counter and fixtures.
        f'<rect x="20" y="20" width="680" height="500" fill="url(#{p}-tile)"/>',
        f'<path d="M40 40H520V120H120V420H40Z" fill="url(#{p}-speck)" stroke="#55585e" stroke-width="2"/>',
        f'<g filter="url(#{p}-blur)" opacity=".7"><rect x="270" y="52" width="60" height="48" fill="#46505a"/>'
        f"{panes}</g>",
        '<rect x="115" y="68" width="70" height="44" rx="10" fill="#c9ced4" stroke="#7c8288" stroke-width="2"/>'
        '<rect x="123" y="75" width="54" height="30" rx="7" fill="#6e767e"/>'
        '<circle cx="150" cy="90" r="3" fill="#2b2f33"/><rect x="146" y="50" width="8" height="18" fill="#b7bcc1"/>',
        '<rect x="620" y="40" width="70" height="120" fill="#f1f0ea" stroke="#a7a59d" stroke-width="2"/>'
        '<path d="M655 40V160M648 96V108M662 96V108" stroke="#a7a59d" stroke-width="2"/>',
        patch,
        f'<g transform="translate({_n(kx)} {_n(ky)}) rotate(-18)">'
        '<circle cx="-9" cy="0" r="6.5" fill="none" stroke="#c9a03c" stroke-width="3.5"/>'
        '<path d="M-3 0H13M8 0V5M12 0V4" stroke="#c9a03c" stroke-width="3.5" stroke-linecap="round"/></g>',
        f'<rect x="20" y="300" width="300" height="220" fill="url(#{p}-corner)"/>',
        shade,
        tint_layer,
        f'<path d="M300 125H460L500 300H260Z" fill="url(#{p}-pool)" opacity="{_n(0.35 * energy)}"/>',
        star,
        f'<rect x="700" y="20" width="240" height="500" fill="{hall}"/>',
        # Walls, window and doorway.
        '<path d="M20 20H300M460 20H700V400M700 500V520H20V20M700 20H940V520H700" '
        'fill="none" stroke="#5d6168" stroke-width="6"/>',
        '<rect x="300" y="15" width="160" height="10" fill="#cfe3f7" stroke="#8aa3ba" stroke-width="2"/>',
        # Hall with the warning sign.
        '<rect x="800" y="60" width="40" height="40" fill="#30343b" stroke="#9aa3ad" stroke-width="2"/>',
        '<path d="M820 190V112M812 122L820 110L828 122" fill="none" stroke="#9aa3ad" stroke-width="3"/>',
        f'<rect x="726" y="200" width="188" height="88" rx="6" fill="{_hex(plate)}" stroke="#4a3d10" stroke-width="3"/>',
        f'<text x="820" y="238" text-anchor="middle" class="sign-title" fill="{ink}">WARNING</text>',
        f'<text x="820" y="268" text-anchor="middle" class="sign-sub" fill="{ink}">GUARD POST AHEAD</text>',
        # Guard, cone, sight line and the selected eye.
        f'<g clip-path="url(#{p}-room)"><path d="M{_n(gx)} {_n(gy)}L{_n(p1[0])} {_n(p1[1])}'
        f'A{_n(reach)} {_n(reach)} 0 0 1 {_n(p2[0])} {_n(p2[1])}Z" fill="url(#{p}-hatch)" '
        'fill-opacity=".45" stroke="#8ec8ff" stroke-opacity=".7" stroke-width="1.5"/></g>',
        f'<line x1="{_n(gx)}" y1="{_n(gy)}" x2="{_n(ex)}" y2="{_n(ey)}" stroke="{alert}" '
        'stroke-width="2.5" stroke-dasharray="8 6"/>',
        f'<circle cx="{_n(gx)}" cy="{_n(gy)}" r="22" fill="none" stroke="{alert}" stroke-width="3"/>',
        f'<path d="M{_n(nose[0])} {_n(nose[1])}L{_n(cheek1[0])} {_n(cheek1[1])}'
        f'L{_n(cheek2[0])} {_n(cheek2[1])}Z" fill="#c8d6e4"/>',
        f'<circle cx="{_n(gx)}" cy="{_n(gy)}" r="11" fill="#2f4a66" stroke="#c8d6e4" stroke-width="2"/>',
        f'<path d="M{_n(ex - 16)} {_n(ey)}Q{_n(ex)} {_n(ey - 13)} {_n(ex + 16)} {_n(ey)}'
        f'Q{_n(ex)} {_n(ey + 13)} {_n(ex - 16)} {_n(ey)}Z" fill="#f4f4f4" stroke="{alert}" stroke-width="3"/>',
        f'<circle cx="{_n(ex)}" cy="{_n(ey)}" r="5" fill="#101114"/>',
        # Labels.
        '<text x="380" y="13" text-anchor="middle" class="lbl small">Window</text>',
        '<text x="192" y="96" class="lbl">Sink</text>',
        '<text x="655" y="182" text-anchor="middle" class="lbl">Cabinet</text>',
        '<text x="80" y="270" text-anchor="middle" class="lbl" transform="rotate(-90 80 270)">Counter</text>',
        f'<text x="{_n(kx + 18)}" y="{_n(ky + 30)}" class="lbl">Key {_fmt(m["key_visibility"])}</text>',
        f'<text x="{_n(gx)}" y="{_n(gy + 42)}" text-anchor="middle" class="lbl">Guard</text>',
        f'<text x="{_n(tx)}" y="{_n(ey - 22)}" text-anchor="{anchor}" class="lbl">{name}</text>',
        f'<text x="{_n(tx)}" y="{_n(ey + 34)}" text-anchor="{anchor}" class="lbl" fill="{alert}">{status}</text>',
        '<text x="820" y="45" text-anchor="middle" class="lbl">Hall</text>',
        f'<text x="820" y="314" text-anchor="middle" class="lbl">Sign contrast {_fmt(m["warning_contrast"])}</text>',
        f'<text x="820" y="470" text-anchor="middle" class="lbl">Hall spill {_fmt(spill)}</text>',
        f'<text x="932" y="534" text-anchor="end" class="lbl small">Illustrative</text>',
        "</svg>",
    ]
    return "".join(x for x in parts if x)


def _panel(state, prefix, heading):
    readings = kitchen.measure(state)
    out = [f'<section class="state" aria-labelledby="{prefix}-h"><h2 id="{prefix}-h">{heading}</h2>',
           '<fieldset class="eye-switch">', "<legend>Viewpoint</legend>"]
    for i, eye in enumerate(ORDER):
        rid = f"{prefix}-eye-{eye}"
        checked = " checked" if i == 0 else ""
        out.append(f'<input class="eye-input eye-{eye}" type="radio" name="{prefix}-eye" id="{rid}"'
                   f'{checked}><label class="eye-label" for="{rid}">{EYE_NAMES[eye]}</label>')
    out.append('<div class="views">')
    for eye in ORDER:
        m = readings[eye]
        out.append(
            f'<figure class="view view-{eye}">{scene(state, eye, f"{prefix}-{eye}")}'
            f"<figcaption><strong>{heading}: {EYE_NAMES[eye]}</strong><dl>"
            f"<dt>Guard</dt><dd>{_guard_status(m)}</dd>"
            f"<dt>Key visibility</dt><dd>{_fmt(m['key_visibility'])}</dd>"
            f"<dt>Sign contrast</dt><dd>{_fmt(m['warning_contrast'])}</dd>"
            f"<dt>Hall spill</dt><dd>{_fmt(readings['next_room'])}</dd>"
            "</dl></figcaption></figure>")
    out.append("</div></fieldset></section>")
    return "".join(out)


def _readings(state):
    r = kitchen.measure(state)
    rows = []
    for eye in ORDER:
        m = r[eye]
        rows.append((f"{EYE_NAMES[eye]}: guard", _guard_status(m)))
        rows.append((f"{EYE_NAMES[eye]}: key visibility", _fmt(m["key_visibility"])))
        rows.append((f"{EYE_NAMES[eye]}: sign contrast", _fmt(m["warning_contrast"])))
    rows.append(("Hall spill", _fmt(r["next_room"])))
    return rows


def _changes(before, after):
    settings = [(k, _fmt(before[k]), _fmt(after[k])) for k in kitchen.BASE if before[k] != after[k]]
    readings = [(name, b, a) for (name, b), (_, a) in zip(_readings(before), _readings(after)) if b != a]
    if not settings and not readings:
        return '<p class="changes">No values changed.</p>'
    out = ['<table class="changes"><caption>Changed values</caption><thead><tr>'
           '<th scope="col">Value</th><th scope="col">Before</th><th scope="col">After</th></tr></thead>']
    for group, rows in (("Settings", settings), ("Readings", readings)):
        if rows:
            out.append(f'<tbody><tr><th scope="rowgroup" colspan="3">{group}</th></tr>')
            out.extend(f'<tr><th scope="row">{escape(n)}</th><td class="num">{b}</td>'
                       f'<td class="num">{a}</td></tr>' for n, b, a in rows)
            out.append("</tbody>")
    out.append("</table>")
    return "".join(out)


def render(before, after):
    """Return standalone HTML comparing two kitchen states. Raises ValueError on invalid states."""
    b = kitchen.validate(before)
    a = kitchen.validate(after)
    return "\n".join([
        "<!DOCTYPE html>",
        '<html lang="en"><head><meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        "<title>Kitchen scene comparison</title>",
        f"<style>{CSS}</style></head><body>",
        "<header><h1>Kitchen scene comparison</h1>",
        '<p class="note">Illustrative top-down diagram. Readings are the scene diagnostics.</p></header>',
        '<main><div class="compare">',
        _panel(b, "b", "Before"),
        _panel(a, "a", "After"),
        "</div>",
        _changes(b, a),
        "</main></body></html>",
        "",
    ])
