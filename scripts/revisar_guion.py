"""Revision en seco de un guion: valida esquema, revisa diseno y estima la puntuacion de 100 sin renderizar.
Uso: PYTHONPATH=. python scripts/revisar_guion.py guion.json [...]"""
import sys, json
from ytf.schema import VideoScript
from ytf import factcheck, score, seo as seo_mod
from ytf.render.layouts import Ctx, build, check_layout, set_timing
from ytf.render.engine import frame_for
from ytf.render.theme import FAMILIES
for f in sys.argv[1:]:
    s = VideoScript.model_validate_json(open(f).read())
    from ytf import cta; cta.apply(s)   # igual que al producir
    facts = factcheck.verify_all(s.verifications)
    t = 0.0; tim = []
    for sc in s.scenes:
        nd = len(sc.narration.split()) / 3.3   # voz A medida: ~3.6 palabras/s, a velocidad 0.92
        d = max(sc.min_duration, 0.4 + nd + sc.countdown + sc.pause_after + 0.3)
        tim.append({"id": sc.id, "start": t, "dur": d, "narr_start": t + 0.4, "narr_dur": nd, "cd_start": 0}); t += d
    fr = frame_for(s.format); issues = []
    for sc, tm in zip(s.scenes, tim):
        ctx = Ctx(FAMILIES[s.family], fr, clock=bool(s.clock), media={"kind": "video", "author": "Autor de Prueba", "license": "CC BY 4.0", "provider": "c", "source": "s", "path": None} if sc.media else None)
        set_timing(sc.id, tm)
        try:
            L = build(sc, ctx); check_layout(L, ctx, sc.id)
        except Exception as e:
            ctx.issues.append(f"{sc.id}: {e}")
        issues += ctx.issues
    rr = {"timings": tim, "duration_planned": t, "layout_issues": issues, "media_ok": [x.id for x in s.scenes if x.media]}
    meta = seo_mod.build(s, tim)
    orig = {"status": "original", "comparisons": []}
    r = score.evaluate(s, {"duracion_s": t, "sonoridad_lufs": -14.0}, rr, facts, orig, meta,
                       {"variants": [1, 2, 3]} if s.format == "long" else None)
    print(f, f"dur={t:.0f}s", "score", r["total"], r["puntos"], "| layout:", issues[:4], "| facts:", [x["status"][:5] for x in facts if x["status"] != "verificada"].__len__(), "fallidas", [x for x in facts if x["status"] == "fallida"])
    print("  notas:", r["notas"])
