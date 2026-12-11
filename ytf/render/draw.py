"""Primitivas de dibujo: texto con ajuste automatico, tarjetas, iconos y personajes
generados por programa (sin recursos de terceros)."""
from __future__ import annotations
import math
from functools import lru_cache
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from .theme import BRAND, FONTS


class LayoutError(Exception):
    """El texto no cabe en el area asignada: se reporta como 'texto cortado' en QC."""


@lru_cache(maxsize=256)
def font(path: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(path, size)


def text_w(f, s):
    return f.getlength(s)


def wrap(text: str, f, max_w: float) -> list[str]:
    lines = []
    for para in text.split("\n"):
        words, cur = para.split(), ""
        for w in words:
            trial = (cur + " " + w).strip()
            if text_w(f, trial) <= max_w:
                cur = trial
            else:
                if cur:
                    lines.append(cur)
                if text_w(f, w) > max_w:
                    raise LayoutError(f"palabra demasiado larga: {w}")
                cur = w
        lines.append(cur)
    return lines


def fit_text(text, font_path, max_w, max_h, start, minimum, line_gap=1.15):
    size = start
    while size >= minimum:
        f = font(font_path, size)
        try:
            lines = wrap(text, f, max_w)
        except LayoutError:
            size -= 2
            continue
        lh = size * line_gap
        if len(lines) * lh <= max_h:
            return f, lines, lh
        size -= 2
    raise LayoutError(f"texto no cabe ({max_w:.0f}x{max_h:.0f}): {text[:60]}")


def text_layer(text, font_path, max_w, max_h, start, minimum, color, align="center",
               stroke=0, stroke_color=(0, 0, 0), shadow=True, line_gap=1.15):
    f, lines, lh = fit_text(text, font_path, max_w, max_h, start, minimum, line_gap)
    w = int(max(text_w(f, l) for l in lines)) + 2 * stroke + 16
    h = int(len(lines) * lh + f.size * 0.35) + 2 * stroke + 16
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    y = 8 + stroke
    for l in lines:
        lw = text_w(f, l)
        x = {"center": (w - lw) / 2, "left": 8 + stroke}[align]
        d.text((x, y), l, font=f, fill=color, stroke_width=stroke, stroke_fill=stroke_color)
        y += lh
    if shadow:
        sh = Image.new("RGBA", img.size, (0, 0, 0, 0))
        sh.paste((0, 0, 0, 150), mask=img.split()[3])
        sh = sh.filter(ImageFilter.GaussianBlur(6))
        out = Image.new("RGBA", (w + 6, h + 8), (0, 0, 0, 0))
        out.alpha_composite(sh, (4, 6))
        out.alpha_composite(img, (0, 0))
        return out
    return img


def rounded_card(w, h, fill, radius=28, outline=None, width=0, shadow=True):
    pad = 24 if shadow else 0
    img = Image.new("RGBA", (w + 2 * pad, h + 2 * pad), (0, 0, 0, 0))
    if shadow:
        sh = Image.new("RGBA", img.size, (0, 0, 0, 0))
        ImageDraw.Draw(sh).rounded_rectangle((pad, pad + 8, pad + w, pad + h + 8), radius, fill=(0, 0, 0, 140))
        img = Image.alpha_composite(img, sh.filter(ImageFilter.GaussianBlur(14)))
    ImageDraw.Draw(img).rounded_rectangle((pad, pad, pad + w, pad + h), radius, fill=fill,
                                          outline=outline, width=width)
    return img, pad


def card_with_text(text, w, h, fam, font_path=None, start=56, minimum=26, align="left", fill=None,
                   color=None, outline=None):
    fill = fill or fam.card
    color = color or fam.card_text
    img, pad = rounded_card(w, h, fill, outline=outline, width=4 if outline else 0)
    inner = int(min(36, h * 0.16, w * 0.06))
    t = text_layer(text, font_path or fam.body_font, w - 2 * inner, h - 2 * inner, start, minimum,
                   color, align=align, shadow=False)
    x = pad + (inner if align == "left" else (w - t.width) // 2)
    y = pad + (h - t.height) // 2
    img.alpha_composite(t, (int(x), int(y)))
    return img


# ---------------------------------------------------------------- fondos
def gradient(w, h, top, bottom):
    t = np.linspace(0, 1, h)[:, None]
    a = np.array(top)[None, None, :] * (1 - t[..., None]) + np.array(bottom)[None, None, :] * t[..., None]
    a = np.repeat(a, w, axis=1)
    return Image.fromarray(a.astype(np.uint8), "RGB")


def background(fam, w, h, seed=0):
    """Fondo mas grande que el cuadro para permitir movimiento de camara digital."""
    rng = np.random.default_rng(seed)
    W, H = int(w * 1.08), int(h * 1.08)
    img = gradient(W, H, fam.bg_top, fam.bg_bottom).convert("RGBA")
    d = ImageDraw.Draw(img, "RGBA")
    if fam.pattern == "spotlight":
        spot = Image.new("L", (W, H), 0)
        ImageDraw.Draw(spot).ellipse((W * 0.15, -H * 0.4, W * 0.85, H * 0.75), fill=70)
        spot = spot.filter(ImageFilter.GaussianBlur(W // 10))
        light = Image.new("RGBA", (W, H), (255, 236, 190, 255))
        light.putalpha(spot)
        img.alpha_composite(light)
        for _ in range(3):  # cinta de escena
            y = rng.uniform(0.75, 0.95) * H
            ang = rng.uniform(-6, 6)
            tape = Image.new("RGBA", (int(W * 1.4), 46), (*BRAND["yellow"], 38))
            tape = tape.rotate(ang, expand=True)
            img.alpha_composite(tape, (int(-W * 0.2), int(y)))
    elif fam.pattern == "grid":
        hor = H * 0.55
        for i in range(1, 22):
            y = hor + (H - hor) * (i / 21) ** 1.8
            d.line((0, y, W, y), fill=(*fam.accent, 46), width=2)
        for i in range(-20, 21):
            d.line((W / 2 + i * 26, hor, W / 2 + i * W / 12, H), fill=(*fam.accent2, 40), width=2)
        for _ in range(90):
            x, y = rng.uniform(0, W), rng.uniform(0, hor)
            r = rng.uniform(1, 3)
            d.ellipse((x - r, y - r, x + r, y + r), fill=(255, 255, 255, int(rng.uniform(40, 160))))
    elif fam.pattern == "confetti":
        # rafaga de rayos suaves + confeti (estilo propio del canal)
        rays = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        rd = ImageDraw.Draw(rays)
        cx, cy, R = W * 0.5, H * 0.45, W * 1.2
        for k in range(0, 24, 2):
            a0 = k * 2 * math.pi / 24
            rd.polygon([(cx, cy), (cx + R * math.cos(a0), cy + R * math.sin(a0)),
                        (cx + R * math.cos(a0 + math.pi / 12), cy + R * math.sin(a0 + math.pi / 12))], fill=(255, 255, 255, 34))
        img.alpha_composite(rays)
        d = ImageDraw.Draw(img, "RGBA")
        cols = [(*fam.accent, 230), (*fam.accent2, 230), (120, 60, 220, 230), (255, 255, 255, 200)]
        for _ in range(70):
            x, y = rng.uniform(0, W), rng.uniform(0, H)
            r = rng.uniform(6, 16)
            c = cols[int(rng.integers(0, len(cols)))]
            kind = int(rng.integers(0, 3))
            if kind == 0:
                d.ellipse((x - r, y - r, x + r, y + r), fill=c)
            elif kind == 1:
                ang = rng.uniform(0, math.pi)
                d.line((x, y, x + 2.4 * r * math.cos(ang), y + 2.4 * r * math.sin(ang)), fill=c, width=int(r * 0.8))
            else:
                d.polygon([(x, y - r), (x + r, y + r), (x - r, y + r)], fill=c)
    elif fam.pattern == "chalk":
        step = int(min(W, H) / 18)
        for x in range(0, W, step):
            d.line((x, 0, x, H), fill=(255, 255, 255, 14), width=1)
        for y in range(0, H, step):
            d.line((0, y, W, y), fill=(255, 255, 255, 14), width=1)
        for _ in range(40):  # trazos de gis
            x, y = rng.uniform(0, W), rng.uniform(0, H)
            l = rng.uniform(30, 140)
            a = rng.uniform(0, math.pi)
            d.line((x, y, x + l * math.cos(a), y + l * math.sin(a)), fill=(255, 255, 255, 10), width=3)
    # vineta
    if fam.pattern == "confetti":   # estilo brillante: sin vineta oscura
        return img.convert("RGB")
    vig = Image.new("L", (W, H), 0)
    ImageDraw.Draw(vig).rectangle((0, 0, W, H), fill=255)
    ImageDraw.Draw(vig).ellipse((-W * 0.1, -H * 0.1, W * 1.1, H * 1.1), fill=0)
    vig = vig.filter(ImageFilter.GaussianBlur(W // 12))
    dark = Image.new("RGBA", (W, H), (0, 0, 0, 255))
    dark.putalpha(vig.point(lambda v: int(v * 0.75)))
    img.alpha_composite(dark)
    noise = (rng.normal(0, 6, (H, W)) + 128).clip(0, 255).astype(np.uint8)
    n = Image.fromarray(noise, "L").convert("RGBA")
    n.putalpha(18)
    img.alpha_composite(n)
    return img.convert("RGB")


def brand_bug(scale=1.0):
    f = font(FONTS["black"], int(30 * scale))
    tw = int(text_w(f, BRAND["name"]))
    w, h = tw + int(64 * scale), int(52 * scale)
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((0, 0, w - 1, h - 1), h // 2, fill=BRAND["yellow"])
    r = h * 0.28
    cx, cy = h * 0.5, h / 2
    d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=BRAND["ink"], width=max(2, int(4 * scale)))
    d.line((cx + r * 0.7, cy + r * 0.7, cx + r * 1.5, cy + r * 1.5), fill=BRAND["ink"], width=max(2, int(5 * scale)))
    d.text((h * 0.95, h / 2), BRAND["name"], font=f, fill=BRAND["ink"], anchor="lm")
    return img


def chip(text, fam, scale=1.0, fill=None, color=None):
    f = font(FONTS["xbold"], int(32 * scale))
    w = int(text_w(f, text) + 48 * scale)
    h = int(58 * scale)
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(img).rounded_rectangle((0, 0, w - 1, h - 1), h // 2, fill=fill or (*fam.accent, 255))
    ImageDraw.Draw(img).text((w / 2, h / 2), text, font=f, fill=color or BRAND["ink"], anchor="mm")
    return img


# ---------------------------------------------------------------- iconos
def icon(name: str, size: int, fam) -> Image.Image:
    S = 4  # supersampling
    s = size * S
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    ink, acc, acc2, wht = BRAND["ink"], fam.accent, fam.accent2, BRAND["white"]
    lw = int(s * 0.035)
    if name == "jar":
        d.rounded_rectangle((s * .22, s * .3, s * .78, s * .92), int(s * .12), fill=(170, 210, 230, 200), outline=wht, width=lw)
        d.rounded_rectangle((s * .3, s * .16, s * .7, s * .3), int(s * .04), fill=acc2, outline=wht, width=lw)
        for (x, y) in [(.38, .8), (.55, .76), (.47, .66)]:
            d.ellipse((s * (x - .07), s * (y - .07), s * (x + .07), s * (y + .07)), fill=(196, 140, 80), outline=(120, 80, 40), width=lw // 2)
    elif name == "window":
        d.rectangle((s * .18, s * .12, s * .82, s * .88), fill=(120, 170, 220), outline=wht, width=lw * 2)
        d.line((s * .5, s * .12, s * .5, s * .88), fill=wht, width=lw)
        d.line((s * .18, s * .5, s * .82, s * .5), fill=wht, width=lw)
        d.line((s * .25, s * .2, s * .45, s * .45), fill=ink, width=lw)
        d.line((s * .45, s * .45, s * .33, s * .48), fill=ink, width=lw)
        d.line((s * .45, s * .45, s * .42, s * .3), fill=ink, width=lw)
    elif name == "safe":
        d.rounded_rectangle((s * .14, s * .14, s * .86, s * .86), int(s * .06), fill=(90, 100, 120), outline=wht, width=lw)
        d.ellipse((s * .34, s * .34, s * .66, s * .66), fill=(60, 66, 80), outline=acc, width=lw)
        for k in range(8):
            a = k * math.pi / 4
            d.line((s * .5 + s * .1 * math.cos(a), s * .5 + s * .1 * math.sin(a),
                    s * .5 + s * .15 * math.cos(a), s * .5 + s * .15 * math.sin(a)), fill=acc, width=lw // 2)
        d.rectangle((s * .74, s * .45, s * .8, s * .55), fill=acc)
    elif name == "calendar":
        d.rounded_rectangle((s * .14, s * .18, s * .86, s * .88), int(s * .05), fill=wht, outline=ink, width=lw)
        d.rectangle((s * .14, s * .18, s * .86, s * .36), fill=acc2)
        f = font(FONTS["black"], int(s * .3))
        d.text((s * .5, s * .63), "31", font=f, fill=ink, anchor="mm")
        d.line((s * .28, s * .45, s * .72, s * .82), fill=BRAND["red"], width=lw * 2)
    elif name == "bench":
        d.rectangle((s * .1, s * .42, s * .9, s * .52), fill=(170, 110, 60), outline=wht, width=lw // 2)
        d.rectangle((s * .1, s * .28, s * .9, s * .36), fill=(170, 110, 60), outline=wht, width=lw // 2)
        for x in (.18, .78):
            d.rectangle((s * x, s * .52, s * (x + .05), s * .82), fill=(80, 80, 90))
        d.rectangle((s * .45, s * .56, s * .6, s * .66), fill=acc)
    elif name == "note":
        d.polygon([(s * .2, s * .12), (s * .72, s * .12), (s * .82, s * .24), (s * .82, s * .88), (s * .2, s * .88)], fill=fam.card if hasattr(fam, "card") else wht, outline=ink)
        for i in range(5):
            y = s * (.32 + i * .11)
            d.line((s * .3, y, s * (.72 - (i % 2) * .12), y), fill=ink, width=lw // 2)
    elif name == "flag":
        d.line((s * .25, s * .1, s * .25, s * .92), fill=wht, width=lw)
        for r in range(3):
            for c in range(4):
                col = ink if (r + c) % 2 == 0 else wht
                d.rectangle((s * (.25 + c * .14), s * (.12 + r * .12), s * (.39 + c * .14), s * (.24 + r * .12)), fill=col)
    elif name == "trophy":
        d.pieslice((s * .25, s * .05, s * .75, s * .6), 0, 180, fill=acc)
        d.rectangle((s * .45, s * .55, s * .55, s * .75), fill=acc)
        d.rectangle((s * .3, s * .75, s * .7, s * .85), fill=acc)
    else:  # magnifier
        d.ellipse((s * .14, s * .14, s * .62, s * .62), outline=acc, width=lw * 2, fill=(200, 230, 255, 60))
        d.line((s * .56, s * .56, s * .86, s * .86), fill=acc, width=lw * 3)
    return img.resize((size, size), Image.LANCZOS)


def style_for(name: str) -> int:
    """Estilo de personaje estable por nombre (mismo personaje = misma apariencia)."""
    return sum(ord(c) * (i + 1) for i, c in enumerate(name)) % 8


def avatar(name: str, color, size: int, blink=False, mood="neutral", style=0):
    """Personaje sospechoso simple y original: cabeza, cabello, ojos y boca."""
    S = 4
    s = size * S
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.ellipse((0, 0, s - 1, s - 1), fill=(*color, 255))
    d.pieslice((s * .12, s * .62, s * .88, s * 1.3), 180, 360, fill=(30, 30, 40))
    skin = [(238, 196, 160), (198, 146, 108), (226, 178, 136), (150, 104, 74)][style % 4]
    hair = [(60, 40, 30), (20, 20, 25), (150, 90, 40), (90, 50, 30)][(style * 3 + 1) % 4]
    if style % 2 == 1:   # cabello largo
        d.rounded_rectangle((s * .22, s * .16, s * .78, s * .74), int(s * .12), fill=hair)
    d.ellipse((s * .27, s * .18, s * .73, s * .66), fill=skin)
    if style % 4 == 2:   # chino / rizado
        for k in range(7):
            cx = s * (.28 + k * .074)
            d.ellipse((cx - s * .06, s * .1, cx + s * .06, s * .26), fill=hair)
    else:
        d.chord((s * .25, s * .12, s * .75, s * .5), 180, 360, fill=hair)
    if style % 4 == 3:   # lentes
        for ex in (.41, .59):
            d.ellipse((s * (ex - .06), s * .37, s * (ex + .06), s * .47), outline=(30, 30, 30), width=S * 2)
    ey = s * .42
    for ex in (.41, .59):
        if blink:
            d.line((s * (ex - .03), ey, s * (ex + .03), ey), fill=(30, 30, 30), width=S * 3)
        else:
            d.ellipse((s * (ex - .025), ey - s * .03, s * (ex + .025), ey + s * .03), fill=(30, 30, 30))
    if mood == "smile":
        d.arc((s * .42, s * .46, s * .58, s * .58), 20, 160, fill=(120, 40, 40), width=S * 3)
    else:
        d.line((s * .45, s * .55, s * .55, s * .55), fill=(120, 40, 40), width=S * 3)
    return img.resize((size, size), Image.LANCZOS)


def inspector(size: int, fam, blink=False, point=0.0):
    """'Inspectora Lince': personaje original del canal (sombrero, gabardina, lupa)."""
    S = 3
    w, h = int(size * .8) * S, size * S
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    coat = (176, 132, 82)
    d.polygon([(w * .18, h), (w * .3, h * .52), (w * .7, h * .52), (w * .82, h)], fill=coat)
    d.polygon([(w * .44, h * .52), (w * .5, h * .7), (w * .56, h * .52)], fill=(245, 245, 240))
    d.ellipse((w * .32, h * .2, w * .68, h * .52), fill=(236, 190, 150))
    d.chord((w * .3, h * .18, w * .7, h * .44), 180, 360, fill=(70, 40, 30))
    d.rectangle((w * .18, h * .2, w * .82, h * .24), fill=(60, 50, 44))   # ala del sombrero
    d.rounded_rectangle((w * .32, h * .04, w * .68, h * .22), int(w * .04), fill=(60, 50, 44))
    d.rectangle((w * .32, h * .16, w * .68, h * .19), fill=fam.accent2)
    ey = h * .36
    for ex in (.43, .57):
        if blink:
            d.line((w * (ex - .03), ey, w * (ex + .03), ey), fill=(30, 30, 30), width=S * 4)
        else:
            d.ellipse((w * (ex - .022), ey - h * .018, w * (ex + .022), ey + h * .018), fill=(30, 30, 30))
    d.arc((w * .44, h * .38, w * .56, h * .46), 20, 160, fill=(130, 50, 50), width=S * 4)
    # brazo con lupa (point 0..1 lo levanta)
    ax, ay = w * .7, h * .62
    hx, hy = w * (.86 + .04 * point), h * (.6 - .14 * point)
    d.line((ax, ay, hx, hy), fill=coat, width=int(w * .09))
    d.ellipse((hx - w * .1, hy - w * .22, hx + w * .1, hy - w * .02), outline=fam.accent, width=S * 6,
              fill=(200, 230, 255, 70))
    d.line((hx, hy - w * .02, hx, hy + w * .02), fill=fam.accent, width=S * 6)
    return img.resize((w // S, h // S), Image.LANCZOS)


def ring_timer(remaining: float, total: float, size: int, fam):
    S = 3
    s = size * S
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    lw = int(s * .08)
    d.ellipse((lw, lw, s - lw, s - lw), fill=(0, 0, 0, 150), outline=(255, 255, 255, 50), width=lw)
    frac = max(0.0, min(1.0, remaining / total))
    col = fam.accent if frac > .35 else BRAND["red"]
    if frac > 0:
        d.arc((lw, lw, s - lw, s - lw), -90, -90 + 360 * frac, fill=col, width=lw)
    n = max(0, math.ceil(remaining - 1e-6))
    f = font(FONTS["black"], int(s * .42))
    d.text((s / 2, s / 2), str(n), font=f, fill=BRAND["white"], anchor="mm")
    return img.resize((size, size), Image.LANCZOS)


# ---- estilo de lista rapida (Diego, 2026-12-11): fondos animados, emojis, sellos, barras, reloj ----
_ORANGE = (255, 122, 0)
_ORANGE2 = (255, 160, 30)
_RED = (238, 52, 70)


def anim_bg(W, H, t, kind="ondas"):
    """Fondo de colores en movimiento detras de los clips: ondas naranjas o mosaico morado."""
    if kind == "mosaico":
        img = Image.new("RGB", (W, H), (70, 40, 200))
        d = ImageDraw.Draw(img)
        cs = max(60, W // 16)
        for gy in range(0, H + cs, cs):
            for gx in range(0, W + cs, cs):
                ph = math.sin(gx * 0.013 + gy * 0.021 + t * 1.3)
                c = (int(90 + 60 * ph), int(50 + 30 * ph), int(210 + 40 * ph))
                d.rectangle((gx, gy, gx + cs - 2, gy + cs - 2), fill=tuple(max(0, min(255, v)) for v in c))
        return img.convert("RGBA")
    img = Image.new("RGB", (W, H), _ORANGE)
    d = ImageDraw.Draw(img)
    for k, col in enumerate([(255, 70, 70), (255, 100, 40), _ORANGE2, (255, 190, 60)]):
        pts = []
        base = H * (0.15 + 0.25 * k)
        for x in range(0, W + 41, 40):
            pts.append((x, base + math.sin(x * 0.006 + t * (0.8 + 0.2 * k) + k) * H * 0.07))
        d.polygon([(0, 0), *pts, (W, 0)] if k == 0 else [(0, H), *pts, (W, H)], fill=col)
    return img.convert("RGBA")


def emoji_face(kind, size, t=0.0):
    """Cara de reaccion dibujada (original del canal): sorpresa, risa, ojos, pensando."""
    S = size * 2
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.ellipse((S * .04, S * .04, S * .96, S * .96), fill=(255, 204, 51), outline=(200, 130, 20), width=int(S * .025))
    ink = (60, 40, 20)
    look = math.sin(t * 3) * S * .02
    if kind == "ojos":
        for cx in (S * .34, S * .66):
            d.ellipse((cx - S * .14, S * .24, cx + S * .14, S * .56), fill=(255, 255, 255), outline=ink, width=int(S * .02))
            d.ellipse((cx - S * .06 + look, S * .34, cx + S * .06 + look, S * .48), fill=ink)
        d.line((S * .38, S * .74, S * .62, S * .74), fill=ink, width=int(S * .04))
    else:
        for cx in (S * .35, S * .65):
            if kind == "risa":
                d.arc((cx - S * .09, S * .30, cx + S * .09, S * .46), 200, 340, fill=ink, width=int(S * .04))
            else:
                d.ellipse((cx - S * .05, S * .30, cx + S * .05, S * .44), fill=ink)
        if kind == "sorpresa":
            r = S * (.09 + .01 * math.sin(t * 6))
            d.ellipse((S * .5 - r, S * .62 - r * 1.2, S * .5 + r, S * .62 + r * 1.2), fill=ink)
        elif kind == "risa":
            d.chord((S * .27, S * .48, S * .73, S * .84), 0, 180, fill=ink)
            d.chord((S * .33, S * .66, S * .67, S * .84), 0, 180, fill=(230, 80, 90))
        else:  # pensando
            d.line((S * .38, S * .70, S * .62, S * .66), fill=ink, width=int(S * .04))
            d.ellipse((S * .62, S * .70, S * .90, S * .92), fill=(255, 214, 90), outline=(200, 130, 20), width=int(S * .02))
    return img.resize((size, size), Image.LANCZOS)


def stamp(kind, size):
    """Tacha roja (falso) o palomita verde (cierto)."""
    S = size * 2
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    w = int(S * .16)
    if kind == "falso":
        for a, b in (((S * .12, S * .12), (S * .88, S * .88)), ((S * .88, S * .12), (S * .12, S * .88))):
            d.line((a, b), fill=(255, 255, 255), width=w + int(S * .05))
        for a, b in (((S * .12, S * .12), (S * .88, S * .88)), ((S * .88, S * .12), (S * .12, S * .88))):
            d.line((a, b), fill=_RED, width=w)
    else:
        pts = [(S * .12, S * .55), (S * .40, S * .82), (S * .90, S * .20)]
        d.line(pts, fill=(255, 255, 255), width=w + int(S * .05), joint="curve")
        d.line(pts, fill=(64, 205, 130), width=w, joint="curve")
    return img.resize((size, size), Image.LANCZOS)


def clock_icon(size):
    """Reloj despertador para la portada."""
    S = size * 2
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    for cx in (S * .25, S * .75):
        d.ellipse((cx - S * .14, S * .05, cx + S * .14, S * .30), fill=_RED, outline=(255, 255, 255), width=int(S * .02))
    d.ellipse((S * .1, S * .14, S * .9, S * .94), fill=(255, 255, 255), outline=_RED, width=int(S * .07))
    c = (S * .5, S * .54)
    d.line((c, (S * .5, S * .30)), fill=(30, 30, 40), width=int(S * .05))
    d.line((c, (S * .68, S * .62)), fill=(30, 30, 40), width=int(S * .05))
    d.ellipse((c[0] - S * .04, c[1] - S * .04, c[0] + S * .04, c[1] + S * .04), fill=_RED)
    return img.resize((size, size), Image.LANCZOS)


def framed(img, radius=26, border=10):
    """Marco blanco redondeado con sombra para un clip o foto."""
    w, h = img.size
    out = Image.new("RGBA", (w + border * 2 + 24, h + border * 2 + 24), (0, 0, 0, 0))
    sh = Image.new("L", out.size, 0)
    ImageDraw.Draw(sh).rounded_rectangle((16, 20, w + border * 2 + 16, h + border * 2 + 20), radius + border, fill=120)
    sh = sh.filter(ImageFilter.GaussianBlur(10))
    out.paste((0, 0, 0, 255), (0, 0), sh)
    ImageDraw.Draw(out).rounded_rectangle((0, 0, w + border * 2, h + border * 2), radius + border, fill=(255, 255, 255, 255))
    m = Image.new("L", (w, h), 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, w - 1, h - 1), radius, fill=255)
    out.paste(img.convert("RGB"), (border, border), m)
    return out


def bar(w, h, frac, col):
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((0, 0, w - 1, h - 1), h // 2, fill=(255, 255, 255, 230), outline=(30, 30, 40, 255), width=4)
    fw = int((w - 12) * max(0.0, min(1.0, frac)))
    if fw > h // 2:
        d.rounded_rectangle((6, 6, 6 + fw, h - 7), (h - 12) // 2, fill=(*col, 255))
    return img
