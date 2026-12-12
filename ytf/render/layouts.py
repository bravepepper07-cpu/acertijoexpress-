"""Construye las capas de cada escena segun su layout y el formato (largo 16:9 / Short 9:16).
Cada capa registra su caja para que QC detecte textos cortados, salidas de zona segura
y superposiciones indebidas."""
from __future__ import annotations
import math
from dataclasses import dataclass, field
from typing import Callable, Optional
from PIL import Image

from . import draw as D
from .theme import BRAND, FONTS


@dataclass
class Layer:
    img: Optional[Image.Image]
    x: int
    y: int
    delay: float = 0.0
    anim: str = "slide_up"
    dyn: Optional[Callable[[float], Image.Image]] = None   # imagen dependiente del tiempo
    name: str = ""
    collide: bool = True        # participa en la deteccion de superposiciones
    persistent: bool = False    # no se desvanece al final de la escena

    def size(self):
        im = self.img if self.img is not None else self.dyn(0.0)
        return im.size

    def box(self):
        w, h = self.size()
        return (self.x, self.y, self.x + w, self.y + h)


@dataclass
class Frame:
    W: int
    H: int
    safe: tuple          # x0, y0, x1, y1
    scale: float
    vertical: bool
    caption_box: Optional[tuple] = None


def frame_for(fmt: str) -> Frame:
    if fmt == "short":
        # Zona segura de Shorts: evita la UI superior, la columna derecha de botones y la
        # descripcion inferior.
        return Frame(1080, 1920, (60, 220, 950, 1290), 1.0, True, caption_box=(70, 1310, 930, 1430))
    return Frame(1920, 1080, (90, 60, 1830, 1020), 1.0, False)


@dataclass
class Ctx:
    fam: object
    fr: Frame
    issues: list = field(default_factory=list)
    media: Optional[dict] = None     # medio real resuelto para la escena (autor, licencia)
    clock: bool = False              # video con reloj de cuenta regresiva (estilo lista rapida)


def media_boxes(layout, fr):
    """Cajas (x, y, w, h) donde el motor pone los clips en los layouts de lista rapida."""
    if layout == "media_marco":
        return [(70, 320, 940, 700)] if fr.vertical else [(420, 190, 1080, 620)]
    if layout == "media_doble":
        return [(70, 330, 940, 420), (70, 790, 940, 420)] if fr.vertical else [(110, 300, 830, 620), (980, 300, 830, 620)]
    if layout == "comparacion":
        return [(70, 380, 410, 440), (530, 380, 410, 440)] if fr.vertical else [(170, 200, 620, 440), (1130, 200, 620, 440)]
    return []


def _pct(item):
    """'Hoja de té: 4%' -> ('Hoja de té', 4.0, '4%')"""
    import re
    m = re.search(r"(-?[0-9]+(?:[.,][0-9]+)?)\s*%?\s*$", item)
    if not m:
        return item, None, ""
    lab = item[:m.start()].rstrip(" :|-")
    return lab or item, float(m.group(1).replace(",", ".")), item[m.start():].strip()


def _center_x(fr, w):
    sx0, _, sx1, _ = fr.safe
    return int(sx0 + (sx1 - sx0 - w) / 2)


def build(scene, ctx: Ctx) -> list[Layer]:
    fam, fr = ctx.fam, ctx.fr
    L: list[Layer] = []
    sx0, sy0, sx1, sy1 = fr.safe
    SW, SH = sx1 - sx0, sy1 - sy0
    v = fr.vertical
    # elementos de marca persistentes
    bug = D.brand_bug(0.9 if v else 1.0)
    L.append(Layer(bug, sx0, sy0 - (0 if v else 10), anim="none", name="brand", collide=False, persistent=True))
    if scene.score_chip:
        c = D.chip(scene.score_chip, fam, 0.9 if v else 1.0)
        L.append(Layer(c, sx1 - c.width - (210 if ctx.clock else 0), sy0 - (0 if v else 6), anim="pop", name="score", collide=False, persistent=True))
    top = sy0 + (90 if v else 100)
    lay = scene.layout
    head_font = fam.heading_font

    def heading(text, y, max_h, start, minimum, color=None, width=None):
        t = D.text_layer(text, head_font, width or SW, max_h, start, minimum, color or fam.text, stroke=0)
        L.append(Layer(t, _center_x(fr, t.width), y, delay=0.05, anim=scene.animation if scene.animation != "stagger" else "slide_up", name="heading"))
        return y + t.height

    if lay == "title" and ctx.clock:
        # portada de lista rapida: texto grande apilado y reloj despertador
        ic = D.clock_icon(260 if v else 230)
        y = top + (80 if v else 30)
        L.append(Layer(ic, _center_x(fr, ic.width), y, delay=0.0, anim="pop", name="reloj"))
        y += ic.height + 10
        if scene.heading:
            t = D.text_layer(scene.heading.upper(), FONTS["black"], SW, 470 if v else 380, 150 if v else 140, 60, BRAND["white"], stroke=10)
            L.append(Layer(t, _center_x(fr, t.width), y, delay=0.15, anim="pop", name="heading"))
            y += t.height + 20
        if scene.body:
            t = D.text_layer(scene.body.upper(), FONTS["black"], SW, 160, 80, 40, BRAND["yellow"], stroke=8)
            L.append(Layer(t, _center_x(fr, t.width), y, delay=0.4, anim="pop", name="body"))
        return _extras(scene, ctx, L)

    if lay in ("title", "outro"):
        if v:
            y = top + 60
            insp_h = 520
            if scene.heading:
                y = heading(scene.heading, y, 420, 120, 64, fam.accent if lay == "title" else fam.text) + 30
            if scene.body:
                t = D.text_layer(scene.body, fam.body_font, SW - 40, 300, 60, 36, fam.text)
                L.append(Layer(t, _center_x(fr, t.width), y, delay=0.35, name="body"))
                y += t.height + 30
            ih = min(insp_h, sy1 - y)
            if ih > 220:
                L.append(Layer(None, _center_x(fr, int(ih * .8)), sy1 - ih, delay=0.2, anim="pop", name="inspector",
                               dyn=lambda t, ih=ih: D.inspector(ih, fam, blink=(t % 3.1) < 0.12, point=0.5 + 0.5 * math.sin(t * 2))))
        else:
            ih = 640
            L.append(Layer(None, sx1 - int(ih * .8) - 20, sy1 - ih, delay=0.2, anim="pop", name="inspector",
                           dyn=lambda t: D.inspector(ih, fam, blink=(t % 3.1) < 0.12, point=0.5 + 0.5 * math.sin(t * 2))))
            colw = SW - int(ih * .8) - 80
            y = top + 120
            if scene.heading:
                t = D.text_layer(scene.heading, head_font, colw, 420, 130, 60, fam.accent if lay == "title" else fam.text, align="left")
                L.append(Layer(t, sx0, y, delay=0.05, anim=scene.animation, name="heading"))
                y += t.height + 20
            if scene.body:
                t = D.text_layer(scene.body, fam.body_font, colw, 300, 54, 30, fam.text, align="left")
                L.append(Layer(t, sx0, y, delay=0.35, name="body"))
        return _extras(scene, ctx, L)

    # encabezado comun
    y = top
    if scene.heading:
        y = heading(scene.heading, y, 260 if v else 170, 88 if v else 72, 40, fam.accent) + 30

    if lay == "statement":
        avail = sy1 - y - (230 if (v and scene.prop) else 0)
        if scene.prop and not v:
            ic = D.icon(scene.prop, 300, fam)
            L.append(Layer(ic, sx1 - 330, y + 40, delay=0.25, anim="pop", name="prop"))
            cw = SW - 380
        else:
            cw = SW
        ch = min(avail, 620 if v else 640)
        card = D.card_with_text(scene.body or "", cw, ch, fam, start=60 if v else 58, minimum=30)
        L.append(Layer(card, sx0 - 24, y - 24, delay=0.2, name="card"))
        if scene.prop and v:
            ic = D.icon(scene.prop, 220, fam)
            L.append(Layer(ic, _center_x(fr, 220), y + ch + 10, delay=0.4, anim="pop", name="prop"))

    elif lay == "evidence":
        n = max(1, len(scene.items))
        gap = 22
        avail = sy1 - y
        ih = min(300 if v else 190, (avail - gap * (n - 1)) / n)
        for i, it in enumerate(scene.items):
            hl = scene.highlight == i
            label = it if scene.role == "score" else f"{i + 1}.  {it}"
            card = D.card_with_text(label, SW, int(ih), fam, start=64 if v else 54, minimum=30,
                                    outline=fam.accent if hl else None)
            L.append(Layer(card, sx0 - 24, int(y + i * (ih + gap)) - 24, delay=stagger(scene, i, n), name=f"item{i}"))

    elif lay == "table":
        rows = scene.table
        ncol = max(len(r) for r in rows)
        rh = 96 if v else 92
        lens = [max(len(r[c]) if c < len(r) else 0 for r in rows) + 6 for c in range(ncol)]
        widths = [SW * l / sum(lens) for l in lens]
        xs = [sum(widths[:c]) for c in range(ncol)]
        rh = min(rh, int((sy1 - y) / len(rows)))
        for r, row in enumerate(rows):
            for c, cell in enumerate(row):
                colw = widths[c]
                hdr = r == 0
                fill = (*fam.accent, 255) if hdr else fam.card
                col = BRAND["ink"] if hdr else fam.card_text
                if scene.highlight is not None and r == scene.highlight:
                    fill = (*fam.accent2, 255); col = BRAND["white"]
                card = D.card_with_text(cell, int(colw - 14), rh - 12, fam, start=40 if v else 44, minimum=22,
                                        align="center", fill=fill, color=col)
                L.append(Layer(card, int(sx0 + xs[c]) - 24, int(y + r * rh) - 24, delay=stagger(scene, r, len(rows), 0.2, 0.35),
                               name=f"cell{r}_{c}"))

    elif lay == "suspects":
        n = len(scene.suspects)
        if v:
            rowh = min(260, (sy1 - y) / max(1, n))
            av = int(min(180, rowh - 40))
            for i, s in enumerate(scene.suspects):
                col = s.color and tuple(int(s.color[k:k + 2], 16) for k in (1, 3, 5)) or fam.suspect_colors[i % 4]
                yy = int(y + i * rowh)
                L.append(Layer(None, sx0, yy, delay=stagger(scene, i, n, 0.2), anim="pop", name=f"av{i}",
                               dyn=lambda t, nm=s.name, col=col, i=i: D.avatar(nm, col, av, blink=((t + i * 0.9) % 2.7) < 0.12, style=D.style_for(nm))))
                txt = s.name + (f': "{s.note}"' if s.note else "")
                hl = scene.highlight == i
                card = D.card_with_text(txt, SW - av - 30, int(rowh - 34), fam, start=64, minimum=30,
                                        outline=BRAND["red"] if hl else None)
                L.append(Layer(card, sx0 + av + 30 - 24, yy - 24, delay=stagger(scene, i, n, 0.2) + 0.15, name=f"sus{i}"))
        else:
            colw = SW / n
            av = int(min(230, colw - 80))
            for i, s in enumerate(scene.suspects):
                col = s.color and tuple(int(s.color[k:k + 2], 16) for k in (1, 3, 5)) or fam.suspect_colors[i % 4]
                cx = int(sx0 + colw * i + (colw - av) / 2)
                L.append(Layer(None, cx, y + 10, delay=stagger(scene, i, n, 0.2), anim="pop", name=f"av{i}",
                               dyn=lambda t, nm=s.name, col=col, i=i: D.avatar(nm, col, av, blink=((t + i * 0.9) % 2.7) < 0.12, style=D.style_for(nm))))
                nm = D.text_layer(s.name, FONTS["xbold"], colw - 30, 70, 46, 28, fam.text)
                L.append(Layer(nm, int(sx0 + colw * i + (colw - nm.width) / 2), y + av + 20, delay=stagger(scene, i, n, 0.2) + 0.1, name=f"nm{i}"))
                if s.note:
                    hl = scene.highlight == i
                    card = D.card_with_text(f'"{s.note}"', int(colw - 30), int(sy1 - (y + av + 100)), fam, start=38,
                                            minimum=22, align="center", outline=BRAND["red"] if hl else None)
                    L.append(Layer(card, int(sx0 + colw * i + 15) - 24, y + av + 96 - 24, delay=stagger(scene, i, n, 0.2) + 0.25, name=f"note{i}"))

    elif lay == "code":
        code = "  ".join(scene.items)
        t = D.text_layer(code, FONTS["mono"], SW, 300, 150 if not v else 110, 50, fam.accent, stroke=0)
        L.append(Layer(t, _center_x(fr, t.width), y + 30, delay=0.2, anim="pop", name="code"))
        if scene.body:
            b = D.card_with_text(scene.body, SW, 150 if not v else 220, fam, start=44, minimum=24, align="center")
            L.append(Layer(b, sx0 - 24, y + 30 + t.height + 40 - 24, delay=0.6, name="hint"))

    elif lay == "countdown":
        size = 520 if v else 380
        cy = y + 20
        if scene.body and fam.pattern == "confetti":
            b = D.card_with_text(scene.body, SW, 300 if v else 250, fam, start=60 if v else 64, minimum=30, align="center")
            L.append(Layer(b, sx0 - 24, cy - 24, delay=0.15, anim="pop", name="body"))
            cy += b.height + 6
        elif scene.body:
            b = D.text_layer(scene.body, fam.body_font, SW, 220 if v else 170, 54 if v else 64, 28, fam.text)
            L.append(Layer(b, _center_x(fr, b.width), cy, delay=0.15, name="body"))
            cy += b.height + 30
        size = int(min(size, sy1 - cy))
        total = max(1, scene.countdown)
        L.append(Layer(None, _center_x(fr, size), cy, delay=0.0, anim="pop", name="timer",
                       dyn=lambda t, total=total: D.ring_timer(total - max(0.0, t - ctx_cd_start(scene)), total, size, fam)))

    elif lay == "reveal":
        c = D.chip("RESPUESTA", fam, 1.2 if not v else 1.1, fill=(*BRAND["green"], 255))
        L.append(Layer(c, _center_x(fr, c.width), y, delay=0.05, anim="pop", name="chip"))
        y += c.height + 30
        if scene.items:
            t = D.text_layer(scene.items[0], head_font, SW, 260, 130 if not v else 120, 60, BRAND["yellow"], stroke=0)
            L.append(Layer(t, _center_x(fr, t.width), y, delay=0.25, anim="pop", name="answer"))
            y += t.height + 30
        if scene.body:
            b = D.card_with_text(scene.body, SW, int(min(sy1 - y, 560 if v else 330)), fam, start=60 if v else 48, minimum=28, align="center")
            L.append(Layer(b, sx0 - 24, y - 24, delay=0.7, name="explain"))
    elif lay in ("media_marco", "media_doble"):
        # los clips los pone el motor en media_boxes(); aqui el titulo del dato y los creditos
        if scene.body:
            bx = media_boxes(lay, fr)
            by = max(b[1] + b[3] for b in bx) + 40
            if by + 90 < sy1:
                t = D.text_layer(scene.body, FONTS["black"], SW, sy1 - by, 64 if v else 54, 30, BRAND["white"], stroke=7)
                L.append(Layer(t, _center_x(fr, t.width), by, delay=0.3, name="body"))
    elif lay == "comparacion":
        # las dos mitades de color las pinta el motor como fondo (debajo de los clips)
        bx = media_boxes(lay, fr)
        vals = [_pct(it) for it in scene.items[:2]]
        mx = max([x[1] for x in vals if x[1] is not None] or [1.0]) or 1.0
        for i, (lab, val, txt) in enumerate(vals):
            x, yb, w, h = bx[i]
            ly = yb + h + 24
            t = D.text_layer(lab, FONTS["black"], w, 100, 56 if v else 58, 28, BRAND["white"], stroke=6)
            L.append(Layer(t, x + (w - t.width) // 2, ly, delay=0.2 + 0.3 * i, anim="pop", name=f"lab{i}"))
            if val is not None:
                bw, bh = w, 48
                d0 = 0.8 + 0.3 * i
                frac = val / mx
                L.append(Layer(None, x, ly + t.height + 18, delay=d0, anim="none", name=f"bar{i}", collide=False,
                               dyn=lambda tt, frac=frac, d0=d0, bw=bw, bh=bh: D.bar(bw, bh, frac * min(1.0, max(0.0, (tt - d0) / 1.6)), (240, 60, 60))))
                L.append(Layer(None, x + (w - 260) // 2, ly + t.height + 18 + bh + 4, delay=d0, anim="none", name=f"pct{i}", collide=False,
                               dyn=lambda tt, val=val, txt=txt, d0=d0: D.text_layer(
                                   (txt if tt - d0 >= 1.6 else (f"{val * max(0.0, (tt - d0) / 1.6):.{2 if val % 1 else 0}f}".rstrip("0").rstrip(".") + ("%" if "%" in txt else ""))) or " ",
                                   FONTS["black"], 260, 100, 76 if v else 72, 40, BRAND["white"], stroke=7)))
    elif lay == "media_reveal":
        # foto/clip real a pantalla completa (lo pone el motor); aqui solo la franja con la respuesta
        band_h = 300 if v else 250
        by = sy1 - band_h
        band = Image.new("RGBA", (fr.W, band_h + 120), (0, 0, 0, 0))
        import numpy as _np
        a = (_np.linspace(0, 1, band_h + 120) ** 0.8 * 200).astype("uint8")
        band.putalpha(Image.fromarray(_np.repeat(a[:, None], fr.W, axis=1), "L"))
        L.append(Layer(band, 0, by - 60, delay=0.0, anim="none", name="band", collide=False))
        c = D.chip("RESPUESTA", fam, 1.1, fill=(*BRAND["green"], 255))
        ay = sy1
        if scene.items:
            t = D.text_layer(scene.items[0], head_font, SW, 170, 120 if not v else 110, 56, BRAND["yellow"], stroke=8)
            ay = sy1 - t.height + 24
            L.append(Layer(t, _center_x(fr, t.width), ay, delay=0.2, anim="pop", name="answer"))
        L.append(Layer(c, _center_x(fr, c.width), ay - c.height + 6, delay=0.05, anim="pop", name="chip"))
        if ctx.media:
            cr = f"{'Clip' if ctx.media.get('kind') == 'video' else 'Foto'}: {ctx.media['author'][:40]} · {ctx.media['license']}"
            ct = D.text_layer(cr, FONTS["semi"], int(SW * 0.6), 40, 22, 16, BRAND["white"], align="left", stroke=2)
            # en vertical la parte baja la tapa la interfaz de Shorts: el credito va sobre la etiqueta
            cy_ = sy1 - 36 if not v else ay - c.height + 6 - ct.height - 14
            L.append(Layer(ct, sx0, cy_, anim="none", name="credit", collide=False))
    return _extras(scene, ctx, L)


def _extras(scene, ctx, L):
    """Emoji de reaccion y sello de falso/cierto (estilo lista rapida)."""
    sx0, sy0, sx1, sy1 = ctx.fr.safe
    v = ctx.fr.vertical
    if getattr(scene, "stamp", None):
        sz = 420 if v else 360
        L.append(Layer(D.stamp(scene.stamp, sz), _center_x(ctx.fr, sz), (sy0 + sy1) // 2 - sz // 2, delay=0.9, anim="pop",
                       name="stamp", collide=False))
    if getattr(scene, "reaction", None):
        sz = 240 if v else 220
        rx, ry = sx1 - sz - 10, sy1 - sz - 10
        if scene.layout == "comparacion":   # entre las dos mitades
            rx, ry = _center_x(ctx.fr, sz), sy0 + 60
        elif scene.layout in ("media_marco", "media_doble"):   # sobre la esquina del clip, sin tapar el texto
            bx, by, bw, bh = media_boxes(scene.layout, ctx.fr)[0]
            rx, ry = min(sx1 - sz, bx + bw - sz + 30), by - 40
        L.append(Layer(None, rx, ry, delay=0.5, anim="pop", name="reaction", collide=False,
                       dyn=lambda t, k=scene.reaction, sz=sz: D.emoji_face(k, sz, t).rotate(6 * math.sin(t * 4), resample=Image.BICUBIC)))
    return L


_TIMING = {}


def ctx_cd_start(scene):
    return _TIMING.get(scene.id, {}).get("cd_start", 0.0)


def set_timing(scene_id, timing: dict):
    _TIMING[scene_id] = timing


def stagger(scene, i, n, base=0.25, step=0.6):
    """Retraso de aparicion del elemento i sincronizado con la narracion."""
    tm = _TIMING.get(scene.id)
    if not tm or not tm.get("narr_dur"):
        return base + step * i
    lead = tm["narr_start"] - tm["start"]
    return max(base + 0.25 * i, lead + tm["narr_dur"] * i / max(1, n) - 0.1)


def check_layout(layers, ctx: Ctx, scene_id: str):
    """Detecta elementos fuera de la zona segura y superposiciones entre elementos de contenido."""
    sx0, sy0, sx1, sy1 = ctx.fr.safe
    tol = 30  # tolerancia por sombras de tarjetas
    boxes = []
    for l in layers:
        x0, y0, x1, y1 = l.box()
        if l.name == "band":   # degradado decorativo a sangre completa
            continue
        if x0 < sx0 - tol or y0 < sy0 - tol or x1 > sx1 + tol or y1 > sy1 + tol:
            ctx.issues.append(f"{scene_id}: '{l.name}' sale de la zona segura {l.box()}")
        if l.collide:
            boxes.append((l.name, (x0 + tol, y0 + tol, x1 - tol, y1 - tol)))
    for i in range(len(boxes)):
        for j in range(i + 1, len(boxes)):
            a, b = boxes[i][1], boxes[j][1]
            if a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]:
                ctx.issues.append(f"{scene_id}: superposicion '{boxes[i][0]}' / '{boxes[j][0]}'")
