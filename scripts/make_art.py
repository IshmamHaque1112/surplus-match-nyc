"""Draws the banner (canned food, green tint) and the page background (produce, mustard tint).

All artwork is original. Needs: pip install playwright pillow && playwright install chromium
Run:  python scripts/make_art.py
"""
import io
import random
from pathlib import Path

from PIL import Image, ImageOps
from playwright.sync_api import sync_playwright

OUT = Path(__file__).resolve().parents[1] / "static"


def grad(i, light, mid, dark):
    return (f'<radialGradient id="{i}" cx=".35" cy=".3" r=".85"><stop offset="0" stop-color="{light}"/>'
            f'<stop offset=".5" stop-color="{mid}"/><stop offset="1" stop-color="{dark}"/></radialGradient>')


DEFS = "".join([
    grad("red", "#ff8a6b", "#e0402c", "#9c1c17"), grad("org", "#ffc073", "#f58220", "#b4500c"),
    grad("yel", "#fff0a0", "#f9cf35", "#c98d0c"), grad("grn", "#b9e07c", "#5ea53a", "#2a6220"),
    grad("dgr", "#7cc46a", "#2f7d3a", "#15461f"), grad("pur", "#a77bc0", "#5f2f7e", "#2c1243"),
    grad("pnk", "#ffb3c4", "#d9416e", "#8a1a40"), grad("crm", "#fffdf0", "#f3e6bd", "#c9b27a")])
LEAF = '<path d="M0 0C10-26 40-30 54-22C46-2 22 10 0 0Z" fill="url(#grn)"/><path d="M4-2C18-10 34-16 48-20" stroke="#2a6220" stroke-width="2" fill="none"/>'
STEM = '<path d="M0-34C0-46 4-54 10-58" stroke="#5b3a1a" stroke-width="6" stroke-linecap="round" fill="none"/>'
SHINE = '<ellipse cx="-18" cy="-12" rx="7" ry="13" fill="#fff" opacity=".45" transform="rotate(20 -18 -12)"/>'

ITEMS = {
    "apple": f'<path d="M0-34C20-50 52-38 48 0C45 34 22 52 0 42C-22 52-45 34-48 0C-52-38-20-50 0-34Z" fill="url(#red)"/>{STEM}<g transform="translate(6 -44) scale(.6)">{LEAF}</g>{SHINE}',
    "pear": f'<path d="M0-52C18-52 20-34 24-18C30 0 46 10 42 32C38 54 18 58 0 56C-18 58-38 54-42 32C-46 10-30 0-24-18C-20-34-18-52 0-52Z" fill="url(#yel)"/><g transform="translate(0 -14)">{STEM}</g><g transform="translate(4 -60) scale(.55)">{LEAF}</g>{SHINE}',
    "tomato": f'<ellipse rx="50" ry="43" fill="url(#red)"/><path d="M0-46L9-32L30-38L18-24L32-12L10-18L0-4L-10-18L-32-12L-18-24L-30-38L-9-32Z" fill="url(#dgr)"/><g transform="translate(-10 12)">{SHINE}</g>',
    "carrot": '<g transform="rotate(28)"><g stroke="#2f7d3a" stroke-width="7" stroke-linecap="round" fill="none"><path d="M0-44C-4-66-18-78-26-84"/><path d="M0-44C0-70 2-84 4-96"/><path d="M0-44C6-66 20-76 30-80"/></g><path d="M-21-40C-12-52 12-52 21-40C24-20 10 44 0 72C-10 44-24-20-21-40Z" fill="url(#org)"/><g stroke="#b4500c" stroke-width="3" stroke-linecap="round"><path d="M-19-18H-5"/><path d="M4-4H16"/><path d="M-12 14H-1"/><path d="M1 32H8"/></g></g>',
    "eggplant": f'<g transform="rotate(-24)"><path d="M-10-50C8-60 20-50 22-34C26-6 44 8 38 36C32 62-28 66-36 34C-42 8-18-8-18-34C-18-42-16-46-10-50Z" fill="url(#pur)"/><path d="M-20-40C-8-64 18-62 24-38C14-44 10-30 2-34C-4-28-12-40-20-40Z" fill="url(#dgr)"/><path d="M2-56C2-66 8-72 14-74" stroke="#2f7d3a" stroke-width="8" stroke-linecap="round" fill="none"/></g><g transform="translate(-8 26)">{SHINE}</g>',
    "pepper": f'<path d="M0-30C14-46 48-38 46-4C44 30 30 54 16 50C8 48 6 44 0 46C-6 44-8 48-16 50C-30 54-44 30-46-4C-48-38-14-46 0-30Z" fill="url(#yel)"/><path d="M-10-30C-14 0-12 28-8 44M10-30C14 0 12 28 8 44" stroke="#c98d0c" stroke-width="3" fill="none" opacity=".7"/><path d="M-12-34C-4-26 4-26 12-34C8-40 6-50 12-58L2-60C-4-50-4-42-12-34Z" fill="url(#dgr)"/>{SHINE}',
    "broccoli": '<path d="M-12 10L-16 50C-8 58 8 58 16 50L12 10Z" fill="url(#grn)"/><g fill="url(#dgr)"><circle cx="-32" cy="2" r="22"/><circle cx="32" cy="2" r="22"/><circle cx="-18" cy="-24" r="24"/><circle cx="18" cy="-24" r="24"/><circle cx="0" cy="-4" r="26"/></g><g fill="#a6dc8a" opacity=".55"><circle cx="-26" cy="-30" r="4"/><circle cx="-10" cy="-36" r="4"/><circle cx="12" cy="-34" r="4"/><circle cx="-36" cy="-4" r="4"/><circle cx="0" cy="-14" r="4"/><circle cx="28" cy="-8" r="4"/></g>',
    "corn": '<g transform="rotate(18)"><path d="M0-62C18-52 22 10 12 44H-12C-22 10-18-52 0-62Z" fill="url(#yel)"/><g stroke="#c98d0c" stroke-width="2.4" fill="none" opacity=".8"><path d="M-7-56V44M0-62V44M7-56V44"/>' + "".join(f'<path d="M-17 {y}H17"/>' for y in range(-42, 36, 10)) + '</g><path d="M-4 62C-34 46-34-2-26-20C-14 0-6 20-4 62Z" fill="url(#grn)"/><path d="M4 62C34 46 34-2 26-20C14 0 6 20 4 62Z" fill="url(#grn)"/></g>',
    "lemon": f'<g transform="rotate(-20)"><path d="M-56 0C-46-8-40-34 0-36C40-34 46-8 56 0C46 8 40 34 0 36C-40 34-46 8-56 0Z" fill="url(#yel)"/></g>{SHINE}',
    "beet": f'<g stroke="#8a1a40" stroke-width="6" stroke-linecap="round" fill="none"><path d="M0-28C-4-50-16-64-22-76"/><path d="M0-28C4-50 12-62 22-72"/></g><g transform="translate(-22 -62) rotate(-70) scale(.7)">{LEAF}</g><g transform="translate(16 -58) rotate(-20) scale(.7)">{LEAF}</g><path d="M0-32C30-34 44-12 36 12C28 34 8 40 2 66C-8 40-28 34-36 12C-44-12-30-34 0-32Z" fill="url(#pnk)"/>{SHINE}',
    "orange": f'<circle r="44" fill="url(#org)"/><g transform="translate(0 -36) scale(.6)">{LEAF}</g>{SHINE}',
    "peas": '<g transform="rotate(-18)"><path d="M-66-4C-40-34 40-34 66-4C40 30-40 30-66-4Z" fill="url(#dgr)"/><g fill="url(#grn)"><circle cx="-34" cy="-2" r="13"/><circle cx="-12" cy="0" r="16"/><circle cx="14" cy="0" r="16"/><circle cx="37" cy="-2" r="13"/></g></g>',
    "fish": '<path d="M-58 0C-34-34 22-32 40 0C22 32-34 34-58 0Z" fill="url(#crm)"/><path d="M32 0L62-24V24Z" fill="url(#crm)"/><circle cx="-36" cy="-7" r="5" fill="#333"/><path d="M-20-17C-12-6-12 6-20 17" stroke="#8d7a4a" stroke-width="3" fill="none"/>',
}


def svg(w, h, body):
    return f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}"><defs>{DEFS}{CAN_DEFS}<filter id="drop" x="-30%" y="-30%" width="160%" height="160%"><feDropShadow dx="3" dy="7" stdDeviation="4" flood-color="#4a3000" flood-opacity=".45"/></filter></defs>{body}</svg>'


CAN_DEFS = ('<linearGradient id="metal"><stop offset="0" stop-color="#70797a"/><stop offset=".18" stop-color="#eef2f2"/>'
            '<stop offset=".45" stop-color="#a5afb0"/><stop offset=".7" stop-color="#dfe5e5"/><stop offset="1" stop-color="#5d6667"/></linearGradient>'
            '<linearGradient id="shade"><stop offset="0" stop-color="#000" stop-opacity=".5"/><stop offset=".2" stop-color="#fff" stop-opacity=".28"/>'
            '<stop offset=".42" stop-color="#fff" stop-opacity="0"/><stop offset="1" stop-color="#000" stop-opacity=".55"/></linearGradient>'
            '<radialGradient id="lid"><stop offset="0" stop-color="#f7fafa"/><stop offset="1" stop-color="#98a3a4"/></radialGradient>')
LABELS = [("#d8432f", "tomato"), ("#f3c53a", "corn"), ("#3f8a46", "peas"), ("#e98a2d", "carrot"),
          ("#2f7f86", "fish"), ("#c23b63", "beet"), ("#f0dba0", "pear"), ("#efe7cf", "apple"), ("#e8a43a", "orange")]


def can(x, base, w, h, color, icon):
    """A can standing on y=base, with a paper label and an invented picture. No brands."""
    r, e, top = w / 2, w * .13, base - h
    def band(y1, y2, fill, extra=""):
        return (f'<path d="M{x-r} {y1}A{r} {e} 0 0 0 {x+r} {y1}V{y2}A{r} {e} 0 0 1 {x-r} {y2}Z" fill="{fill}" {extra}/>')
    ribs = "".join(f'<path d="M{x-r} {y}A{r} {e} 0 0 0 {x+r} {y}" stroke="#4d5657" stroke-width="2" opacity=".5" fill="none"/>'
                   for y in (top + h * .07, top + h * .11, base - h * .11, base - h * .07))
    l1, l2 = top + h * .15, base - h * .15
    cy = (l1 + l2) / 2 + e
    s = w / 175
    return (f'<ellipse cx="{x}" cy="{base+e*.9}" rx="{r*1.08}" ry="{e*.8}" fill="#000" opacity=".35"/>'
            + band(top, base, "url(#metal)") + ribs + band(l1, l2, color)
            + band(l1, l1 + h * .07, "#fffaf0", 'opacity=".85"') + band(l2 - h * .07, l2, "#fffaf0", 'opacity=".85"')
            + f'<circle cx="{x}" cy="{cy}" r="{w*.31}" fill="#fffaf0" opacity=".95"/>'
            + f'<g transform="translate({x} {cy}) scale({s*.72})">{ITEMS[icon]}</g>'
            + band(top, base, "url(#shade)")
            + f'<ellipse cx="{x}" cy="{top}" rx="{r}" ry="{e}" fill="url(#metal)" stroke="#5d6667" stroke-width="2"/>'
            + f'<ellipse cx="{x}" cy="{top}" rx="{r*.86}" ry="{e*.8}" fill="url(#lid)" stroke="#869192" stroke-width="2"/>'
            + f'<ellipse cx="{x}" cy="{top}" rx="{r*.55}" ry="{e*.5}" fill="none" stroke="#a9b3b4" stroke-width="2"/>')


def banner(w=2720, h=560):
    rng, body = random.Random(7), f'<rect width="{w}" height="{h}" fill="#5a6b5c"/>'
    for base, size, dim in ((250, 150, .45), (545, 190, 0)):
        body += f'<rect y="{base}" width="{w}" height="26" fill="#8a7350"/><rect y="{base+26}" width="{w}" height="16" fill="#000" opacity=".35"/>'
        x, last = -30, None
        while x < w + 100:
            color, icon = rng.choice([p for p in LABELS if p[1] != last])
            last, cw = icon, size * rng.choice([.9, 1, 1, 1.15])
            ch = cw * rng.choice([1.05, 1.25, 1.3])
            ch = min(ch, 205 if base < 300 else 235)
            body += can(x + cw / 2, base - 4, cw, ch, color, icon)
            x += cw + rng.randint(4, 16)
        if dim:
            body += f'<rect width="{w}" height="{base+26}" fill="#000" opacity="{dim*.6}"/>'
    return svg(w, h, body)


def produce(w=1500, h=1200):
    """A seamless tile: anything crossing an edge is drawn again on the other side."""
    rng, names, body = random.Random(11), [n for n in ITEMS if n != "fish"], f'<rect width="{w}" height="{h}" fill="#b98a2c"/>'
    cols, rows, i = 8, 6, 0
    order = []
    while len(order) < cols * rows:
        rng.shuffle(names)
        order += names
    for r in range(rows):
        for c in range(cols):
            x = (c + (.5 if r % 2 else 0) + .25) * w / cols + rng.randint(-14, 14)
            y = (r + .5) * h / rows + rng.randint(-12, 12)
            art = f'rotate({rng.randint(-35, 35)}) scale({rng.uniform(1.25, 1.5):.2f})'
            for dx in (-w, 0, w):
                for dy in (-h, 0, h):
                    if -130 < x + dx < w + 130 and -130 < y + dy < h + 130:
                        body += f'<g transform="translate({x+dx:.0f} {y+dy:.0f}) {art}" filter="url(#drop)">{ITEMS[order[i]]}</g>'
            i += 1
    return svg(w, h, body)


def tint(im, dark, mid, light, keep):
    """Maps brightness onto one color family and keeps a little of the original color."""
    toned = ImageOps.colorize(ImageOps.autocontrast(im.convert("L"), cutoff=1), dark, light, mid)
    return Image.blend(toned, im, keep)


def main():
    OUT.mkdir(exist_ok=True)
    with sync_playwright() as p:
        b = p.chromium.launch()
        def shoot(markup, w, h):
            pg = b.new_page(viewport={"width": w, "height": h})
            pg.set_content(f"<style>*{{margin:0}}svg{{display:block}}</style>{markup}")
            return Image.open(io.BytesIO(pg.screenshot())).convert("RGB")
        tint(shoot(banner(), 2720, 560), "#06251a", "#2f7a55", "#d6efd0", .16).save(OUT / "banner.webp", quality=82)
        tint(shoot(produce(), 1500, 1200), "#b27c10", "#d9a425", "#f0c65a", .14).save(OUT / "background.webp", quality=80)
        b.close()
    for f in OUT.glob("*.webp"):
        print(f.name, f.stat().st_size // 1024, "KB")


if __name__ == "__main__":
    main()
