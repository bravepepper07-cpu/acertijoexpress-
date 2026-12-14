"""Control de calidad de 100 puntos (guia de Diego, seccion 23). Minimo interno: 85.

Cada rubro se calcula con lo que el sistema SI puede medir (audio, imagen, estructura, similitud,
verificacion, metadatos). Lo que solo una persona puede juzgar (si de verdad entretiene, si las
imagenes se ven bien) se marca como "provisional" y el video siempre queda pendiente de revision
humana. Este puntaje no garantiza la monetizacion ni la aprobacion de YouTube."""
from __future__ import annotations
import re

from .schema import VideoScript

MINIMO = 85
WEIGHTS = {"originalidad": 20, "entretenimiento": 15, "narrativa": 15, "calidad_visual": 10,
           "calidad_sonora": 10, "exactitud": 10, "gancho_retencion": 10, "titulo_presentacion": 10}
DUR = {"short": (15, 45, 60), "long": (360, 720, 900)}   # objetivo min, objetivo max, maximo tolerado
GENERIC_HOOKS = ["hola", "bienvenidos", "en este video", "hoy les traigo", "no olvides suscribirte",
                 "el 99%", "solo los genios", "nadie sabe", "nadie conoce"]
CLICKBAIT = ["99%", "1%", "solo los genios", "nadie puede", "no podrás creer", "no podras creer",
             "imposible", "te volará la cabeza", "inteligentes pueden"]


def _clamp(x, hi):
    return max(0.0, min(float(hi), x))


def evaluate(script: VideoScript, tech: dict, render_report: dict, facts: list, orig: dict,
             seo: dict, thumbs: dict | None) -> dict:
    notes, provisional = {}, []
    scenes, timings = script.scenes, render_report.get("timings", [])
    dur = float(tech.get("duracion_s") or render_report.get("duration_planned") or 0)

    # 1. Originalidad (20): similitud combinada maxima contra todo el historial
    if orig.get("status") != "original":
        o = 0.0
    else:
        worst = max([c["combinada"] for c in orig.get("comparisons", [])] or [0.0])
        o = 20 * (1 - max(0.0, worst - 0.15) / 0.5)
    notes["originalidad"] = f"similitud maxima {max([c['combinada'] for c in orig.get('comparisons', [])] or [0.0]):.2f}"

    # 2. Entretenimiento (15, provisional): interaccion, variedad y ritmo
    roles = [s.role for s in scenes]
    interactive = sum(r in ("challenge", "countdown", "clue") for r in roles)
    layouts = {s.layout for s in scenes}
    scene_durs = [t["dur"] for t in timings] or [5.0]
    slow = sum(d > (14 if script.format == "long" else 9) for d in scene_durs) / len(scene_durs)
    e = 5 * min(1, interactive / (3 if script.format == "short" else 6)) + 5 * min(1, len(layouts) / (3 if script.format == "short" else 5)) \
        + 5 * (1 - slow)
    provisional.append("entretenimiento")
    notes["entretenimiento"] = f"{interactive} momentos interactivos, {len(layouts)} tipos de escena, {slow:.0%} escenas lentas"

    # 3. Narrativa (15): gancho, promesa, desarrollo, climax, revelaciones explicadas, cierre
    n = 0
    n += 3 if roles and roles[0] == "hook" else 0
    n += 3 if roles and roles[-1] == "outro" else 0
    reveals = [i for i, s in enumerate(scenes) if s.role == "reveal"]
    explained = [i for i in reveals if len(scenes[i].narration.split()) >= 8
                 or (i + 1 < len(scenes) and scenes[i + 1].role == "explanation")]
    n += 4 * (len(explained) / len(reveals)) if reveals else 2
    n += 3 if script.ficha and script.ficha.promise else 0
    outro_lines = (scenes[-1].narration or "").lower() if scenes else ""
    n += 2 if outro_lines and "suscrib" not in outro_lines[:40] else 1
    notes["narrativa"] = f"{len(explained)}/{len(reveals)} respuestas explicadas"

    # 4. Calidad visual (10, provisional): errores de diseno detectados y medios faltantes
    lay = len(render_report.get("layout_issues", []))
    missing_media = sum(1 for s in scenes if s.media) - len(render_report.get("media_ok", [])) if "media_ok" in render_report else 0
    pedidos_media = sum(1 for s in scenes if s.media)
    # proporcional: en un largo con 30 clips, 3 faltantes no deben valer lo mismo que en un Short con 3
    v = 10 - 3 * lay - (min(max(0, missing_media), 10 * max(0, missing_media) / pedidos_media) if pedidos_media else 0)
    provisional.append("calidad_visual")
    notes["calidad_visual"] = f"{lay} problemas de diseno, {max(0, missing_media)} medios faltantes"

    # 5. Calidad sonora (10): sonoridad y silencios
    lufs = tech.get("sonoridad_lufs")
    a = 10.0
    if lufs is None:
        a = 5.0
    else:
        a -= min(6, abs(lufs + 14) * 2)
    a -= 2 * len(tech.get("silencios", []) or [])
    voz = render_report.get("voz") or {}
    dudosas = len(voz.get("dudosas", []))
    a -= 3 * dudosas            # frases donde la voz no dijo exactamente el guion
    notes["calidad_sonora"] = f"{lufs} LUFS (objetivo -14); {dudosas} frases dudosas de {voz.get('frases', '?')}"

    # 6. Exactitud (10): respuestas verificadas y fuentes de los datos
    if any(f["status"] == "fallida" for f in facts):
        x = 0.0
    else:
        ok = sum(f["status"] == "verificada" for f in facts)
        manual = len(facts) - ok
        x = 10 * (ok + 0.8 * manual) / max(1, len(facts))
        needs_sources = script.ficha and script.ficha.pillar in ("datos_curiosos", "cultura_general",
                                                                 "experimentos_mentales", "misterios_historias") \
            and script.ficha.format_name not in ("misterio_interactivo",)
        if needs_sources and not script.ficha.sources:
            x -= 4
        if manual:
            provisional.append("exactitud")
    notes["exactitud"] = f"{sum(f['status'] == 'verificada' for f in facts)}/{len(facts)} verificadas automaticamente"

    # 7. Gancho y retencion (10): gancho breve y no generico, 5 candidatos, primer reto temprano, duracion
    g = 0.0
    hook_t = timings[0]["narr_dur"] if timings else len(scenes[0].narration.split()) / 2.6
    hook_txt = scenes[0].narration.lower() if scenes else ""
    g += 3 if hook_t <= 5.5 else (1.5 if hook_t <= 8 else 0)
    g += 2 if not any(h in hook_txt for h in GENERIC_HOOKS) else 0
    g += 2 if script.ficha else 0
    first_int = next((t["start"] for s, t in zip(scenes, timings) if s.role in ("challenge", "clue", "reveal", "story")), 99)
    g += 1.5 if first_int <= (7 if script.format == "short" else 20) else 0
    lo, hi, mx = DUR[script.format]
    g += 1.5 if lo <= dur <= hi else (0.75 if dur <= mx else 0)
    notes["gancho_retencion"] = f"gancho {hook_t:.1f} s, primer reto en {first_int:.0f} s, duracion {dur:.0f} s"

    # 8. Titulo y presentacion (10)
    t = 10.0
    titles = script.seo.titles
    t -= 2 * sum(any(c in x.lower() for c in CLICKBAIT) for x in titles)
    t -= 1 * sum(len(x) > 70 for x in titles)
    t -= 2 if len(set(x.lower() for x in titles)) < 5 else 0
    if script.format == "long":
        nv = len((thumbs or {}).get("variants", []))
        t -= 0 if nv >= 3 else 3
    t -= 2 if len(script.seo.description) < 80 else 0
    t -= len(seo.get("issues", []))
    notes["titulo_presentacion"] = f"{len(titles)} titulos, {len((thumbs or {}).get('variants', []))} miniaturas"

    raw = {"originalidad": o, "entretenimiento": e, "narrativa": n, "calidad_visual": v, "calidad_sonora": a,
           "exactitud": x, "gancho_retencion": g, "titulo_presentacion": t}
    pts = {k: round(_clamp(raw[k], WEIGHTS[k]), 1) for k in WEIGHTS}
    total = round(sum(pts.values()), 1)
    duration_issue = None
    if dur > mx:
        duration_issue = f"duracion {dur:.0f} s fuera del maximo ({mx} s)"
    return {"total": total, "minimo": MINIMO, "aprueba": total >= MINIMO and not duration_issue,
            "puntos": pts, "maximos": WEIGHTS, "notas": notes, "provisional": provisional,
            "duracion_fuera": duration_issue, "sin_ficha": script.ficha is None,
            "aviso": "Puntaje interno. Lo provisional lo confirma la revision humana."}
