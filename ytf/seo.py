"""Metadatos para YouTube: titulos, descripcion con capitulos, etiquetas, hashtags.
Incluye validaciones contra spam y clickbait enganoso."""
from __future__ import annotations
import re

from .schema import VideoScript

BANNED = ["no creerás", "no creeras", "100% real", "imposible de resolver", "nadie puede", "el 99%", "el 1%",
          "solo los genios", "te volará la cabeza", "urgente", "gratis dinero"]


def _fmt(t):
    t = int(t)
    return f"{t // 60}:{t % 60:02d}" if t < 3600 else f"{t // 3600}:{t % 3600 // 60:02d}:{t % 60:02d}"


def chapters(script: VideoScript, timings: list[dict]):
    ch = [(tm["start"], s.chapter) for s, tm in zip(script.scenes, timings) if s.chapter]
    if not ch or ch[0][0] > 0.01:
        ch.insert(0, (0.0, "Inicio"))
    ok = len(ch) >= 3 and all(b[0] - a[0] >= 10 for a, b in zip(ch, ch[1:]))
    return ch if ok else []


def build(script: VideoScript, timings: list[dict]) -> dict:
    issues = []
    for t in script.seo.titles:
        if len(t) > 100:
            issues.append(f"titulo > 100 caracteres: {t}")
        if any(b in t.lower() for b in BANNED):
            issues.append(f"titulo con frase de clickbait prohibida: {t}")
        if t.isupper():
            issues.append(f"titulo todo en mayusculas: {t}")
    desc = script.seo.description.strip()
    ch = chapters(script, timings) if script.format == "long" else []
    if ch:
        desc += "\n\nCapítulos:\n" + "\n".join(f"{_fmt(t)} {name}" for t, name in ch)
    if script.seo.hashtags:
        tags = [h if h.startswith("#") else "#" + h for h in script.seo.hashtags[:3]]
        if script.format == "short" and "#shorts" not in [x.lower() for x in tags]:
            tags.append("#Shorts")
        desc += "\n\n" + " ".join(tags)
    if len(desc) > 5000:
        issues.append("descripcion > 5000 caracteres")
    if "<" in desc or ">" in desc:
        issues.append("la descripcion no puede contener < o >")
    tags = []
    total = 0
    for t in script.seo.tags:
        t = re.sub(r"[<>]", "", t).strip()
        cost = len(t) + (2 if " " in t else 0) + 1
        if t and total + cost <= 480:
            tags.append(t); total += cost
    return {"titles": script.seo.titles, "title": script.seo.titles[0], "description": desc, "tags": tags,
            "category_id": script.seo.category_id, "default_language": script.seo.default_language,
            "default_audio_language": script.seo.default_language, "chapters": [(_fmt(t), n) for t, n in ch],
            "issues": issues}
