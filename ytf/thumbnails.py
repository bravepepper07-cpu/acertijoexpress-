"""Miniaturas 1280x720: tres composiciones distintas por video + evaluacion con criterios
internos (legibilidad en movil, contraste, cantidad de texto, composicion, correspondencia).
La puntuacion es una heuristica interna: NO predice ni garantiza CTR."""
from __future__ import annotations
import json
import os
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from .schema import VideoScript
from .render import draw as D
from .render.theme import FAMILIES, BRAND, FONTS

W, H = 1280, 720


def _lum(c):
    def ch(v):
        v = v / 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = c[:3]
    return 0.2126 * ch(r) + 0.7152 * ch(g) + 0.0722 * ch(b)


def contrast(a, b):
    la, lb = sorted([_lum(a), _lum(b)], reverse=True)
    return (la + 0.05) / (lb + 0.05)


def _headline(img, text, box, color, stroke=10, start=200, minimum=80):
    x0, y0, x1, y1 = box
    t = D.text_layer(text, FONTS["black"], x1 - x0, y1 - y0, start, minimum, color, align="left",
                     stroke=stroke, stroke_color=BRAND["ink"], line_gap=1.0)
    img.alpha_composite(t, (x0, y0 + (y1 - y0 - t.height) // 2))
    return t, (x0, y0 + (y1 - y0 - t.height) // 2)


def variant_a(script, fam):
    """Personaje + pregunta grande."""
    img = D.background(fam, W, H, seed=7).crop((0, 0, W, H)).convert("RGBA")
    insp = D.inspector(700, fam, point=1.0)
    img.alpha_composite(insp, (W - insp.width - 30, H - insp.height + 40))
    spec = script.thumbnail
    t, pos = _headline(img, spec.headline, (60, 90, 760, 470), BRAND["yellow"])
    if spec.subline:
        s = D.chip(spec.subline.upper(), fam, 1.25)
        img.alpha_composite(s, (60, 520))
    return img, {"headline_color": BRAND["yellow"], "bg_sample": fam.bg_top, "words": len(spec.headline.split()),
                 "headline_px": t.height}


def variant_b(script, fam):
    """Tablero de sospechosos con uno marcado."""
    img = D.background(fam, W, H, seed=11).crop((0, 0, W, H)).convert("RGBA")
    d = ImageDraw.Draw(img)
    cols = fam.suspect_colors
    for i in range(3):
        av = D.avatar(f"s{i}", cols[i], 260, style=i)
        x = 90 + i * 300
        img.alpha_composite(av, (x, 380))
    d.ellipse((370, 360, 670, 660), outline=BRAND["red"], width=14)
    q = D.text_layer("?", FONTS["black"], 300, 300, 260, 120, BRAND["white"], stroke=10, stroke_color=BRAND["ink"])
    img.alpha_composite(q, (980, 330))
    t, pos = _headline(img, script.thumbnail.headline, (60, 40, 1220, 330), BRAND["white"])
    return img, {"headline_color": BRAND["white"], "bg_sample": fam.bg_top, "words": len(script.thumbnail.headline.split()),
                 "headline_px": t.height}


def variant_c(script, fam):
    """Objeto protagonista grande + numero."""
    img = D.background(fam, W, H, seed=3).crop((0, 0, W, H)).convert("RGBA")
    ic = D.icon(script.thumbnail.prop or "magnifier", 560, fam)
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(glow).ellipse((620, 60, 1240, 680), fill=(*fam.accent, 90))
    img.alpha_composite(glow.filter(ImageFilter.GaussianBlur(60)))
    img.alpha_composite(ic, (660, 80))
    if script.thumbnail.badge:
        b = D.text_layer(script.thumbnail.badge, FONTS["black"], 580, 420, 380, 90, BRAND["yellow"], stroke=12,
                         stroke_color=BRAND["ink"])
        img.alpha_composite(b, (50, 40))
    sub = script.thumbnail.subline or script.thumbnail.headline
    if script.thumbnail.badge and sub.startswith(script.thumbnail.badge):
        sub = sub[len(script.thumbnail.badge):].strip()   # evita repetir el numero
    t, pos = _headline(img, sub.upper(), (60, 430, 700, 690), BRAND["white"], stroke=8, start=110, minimum=60)
    return img, {"headline_color": BRAND["white"], "bg_sample": fam.bg_top, "words": len(sub.split()),
                 "headline_px": t.height}


def _frame(path):
    """Un fotograma (o la foto) del clip, como imagen RGB."""
    import subprocess, tempfile
    if path.lower().endswith((".jpg", ".jpeg", ".png")):
        return Image.open(path).convert("RGB")
    tmp = tempfile.mktemp(suffix=".jpg")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", "1.5", "-i", path, "-frames:v", "1", tmp], check=True)
    return Image.open(tmp).convert("RGB")


def variant_d(script, fam, resolved):
    """Foto real del tema a pantalla completa + titular enorme + emoji (estilo de listas de datos)."""
    spec = script.thumbnail
    want = [spec.media] if spec.media else []
    want += [s.id for s in script.scenes if getattr(s, "reaction", None) == "sorpresa"] + [s.id for s in script.scenes]
    sid = next((k for k in want if k in resolved and resolved[k].get("path")), None)
    if not sid:
        return None
    ph = _frame(resolved[sid]["path"])
    sc = max(W / ph.width, H / ph.height)
    ph = ph.resize((int(ph.width * sc) + 1, int(ph.height * sc) + 1), Image.LANCZOS)
    x0, y0 = (ph.width - W) // 2, (ph.height - H) // 2
    img = ph.crop((x0, y0, x0 + W, y0 + H)).convert("RGBA")
    shade = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shade)
    for x in range(W):   # oscurece la izquierda para que el texto se lea
        a = int(200 * max(0.0, 1 - x / (W * 0.75)))
        sd.line([(x, 0), (x, H)], fill=(0, 0, 0, a))
    img.alpha_composite(shade)
    ImageDraw.Draw(img).rectangle((0, 0, W - 1, H - 1), outline=BRAND["yellow"], width=14)
    t, pos = _headline(img, spec.headline.upper(), (50, 60, 820, 420), BRAND["yellow"], stroke=12, start=230, minimum=90)
    sub = spec.subline or ""
    if sub:
        s2 = D.text_layer(sub.upper(), FONTS["black"], 760, 150, 110, 60, BRAND["white"], stroke=10, stroke_color=BRAND["ink"])
        img.alpha_composite(s2, (50, 450))
    face = D.emoji_face("sorpresa", 260, 0.0)
    img.alpha_composite(face, (W - 300, H - 300))
    return img, {"headline_color": BRAND["yellow"], "bg_sample": (20, 20, 20), "words": len(spec.headline.split()),
                 "headline_px": t.height}


def score(img, meta, script):
    """Criterios internos (0-10 cada uno)."""
    small = img.convert("RGB").resize((320, 180), Image.LANCZOS)   # tamano aproximado en movil
    arr = np.asarray(small).astype(float)
    # legibilidad: el titular debe medir >= 18 px a tamano movil
    head_small = meta["headline_px"] * 180 / H
    legib = min(10, head_small / 18 * 7)
    cr = contrast(meta["headline_color"], meta["bg_sample"])
    contr = min(10, cr / 7 * 10)
    texto = 10 if meta["words"] <= 4 else max(0, 10 - (meta["words"] - 4) * 2.5)
    # composicion: preferir peso visual no centrado y bordes ni vacios ni saturados
    gray = arr.mean(axis=2)
    edges = np.abs(np.diff(gray, axis=0)).mean() + np.abs(np.diff(gray, axis=1)).mean()
    comp = float(np.clip(10 - abs(edges - 14) / 2, 0, 10))
    # correspondencia: el titular sale del guion y del tema del video (verificado por construccion)
    corr = 10
    total = round(0.3 * legib + 0.25 * contr + 0.15 * texto + 0.15 * comp + 0.15 * corr, 2)
    return {"legibilidad_movil": round(legib, 1), "contraste": round(contr, 1), "ratio_contraste": round(cr, 1),
            "texto_breve": texto, "composicion": round(comp, 1), "correspondencia": corr, "total_interno": total}


def make_thumbnails(script: VideoScript, outdir: str, resolved: dict | None = None) -> dict:
    if script.format != "long" or not script.thumbnail:
        return {"note": "Los Shorts no admiten miniatura personalizada por la API; YouTube usa un fotograma elegido en la app."}
    fam = FAMILIES[script.family]
    res = []
    for name, fn in (("A_personaje", variant_a), ("B_sospechosos", variant_b), ("C_objeto", variant_c)):
        img, meta = fn(script, fam)
        path = os.path.join(outdir, f"thumb_{name}.jpg")
        img.convert("RGB").save(path, "JPEG", quality=92)
        if os.path.getsize(path) > 2 * 1024 * 1024:
            img.convert("RGB").save(path, "JPEG", quality=80)
        res.append({"variant": name, "path": path, "scores": score(img, meta, script)})
    foto = None
    if resolved and script.family == "fiesta":
        try:
            foto = variant_d(script, fam, resolved)
        except Exception as e:   # sin clip usable: se quedan las tres de siempre
            print("[miniatura] foto no disponible:", type(e).__name__)
    if foto:
        img, meta = foto
        path = os.path.join(outdir, "thumb_D_foto.jpg")
        img.convert("RGB").save(path, "JPEG", quality=90)
        res.append({"variant": "D_foto", "path": path, "scores": score(img, meta, script)})
    # en el estilo de listas con clips, la foto real del tema va primero (Diego pidio videos mas atractivos)
    best = next((r for r in res if r["variant"] == "D_foto"), None) or max(res, key=lambda r: r["scores"]["total_interno"])
    out = {"variants": res, "selected": best["variant"],
           "aviso": "Seleccion por criterios internos; no es una prediccion de CTR. Puedes elegir otra manualmente."}
    with open(os.path.join(outdir, "thumbnails.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    return out
