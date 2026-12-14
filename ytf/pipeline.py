"""Orquestador: guion -> verificacion -> originalidad -> render -> miniaturas -> SEO -> QC -> BD."""
from __future__ import annotations
import json
import os
import shutil

import yaml

from .db import DB, now
from .schema import VideoScript
from . import factcheck, originality, seo, qc, thumbnails, costs
from .render import engine

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


def load_settings():
    with open(os.path.join(ROOT, "config", "settings.yaml"), encoding="utf-8") as f:
        return yaml.safe_load(f)


def produce(script_path: str, outroot: str, db: DB, workers=4, keep_work=False) -> dict:
    settings = load_settings()
    with open(script_path, encoding="utf-8") as f:
        script = VideoScript.model_validate_json(f.read())
    out = os.path.join(outroot, script.id)
    os.makedirs(out, exist_ok=True)
    db.log("produce", f"inicio {script.id}")
    facts = factcheck.verify_all(script.verifications)
    if any(f["status"] == "fallida" for f in facts):
        db.log("produce", f"{script.id} rechazado: verificacion fallida", "warn")
        rep = {"video_id": script.id, "estado": "rechazado", "verificacion_respuestas": facts}
        json.dump(rep, open(os.path.join(out, "qc_report.json"), "w"), ensure_ascii=False, indent=2)
        return rep
    orig = originality.check(script, db.corpus(exclude_id=script.id))
    if orig["status"] != "original":
        db.save_concept(script, orig["fingerprint"], "rechazado")
        rep = {"video_id": script.id, "estado": "rechazado", "originalidad": orig}
        json.dump(rep, open(os.path.join(out, "qc_report.json"), "w"), ensure_ascii=False, indent=2)
        return rep
    costs.guard(db, 0.0, settings["budget"])
    from . import media as media_mod
    resolved = media_mod.resolve(script)
    media_mod.exigir(script, resolved)   # sin clips no se rechaza: se reintenta despues
    if settings.get("force_voice"):
        script.voice = settings["force_voice"]
        script.voice_speed = settings.get("force_voice_speed", script.voice_speed)
    if settings.get("invitar_suscripcion", True):
        from . import cta
        cta.apply(script)
    rr = engine.render(script, out, workers=workers, media=resolved)
    if settings.get("invitar_suscripcion", True):
        open(os.path.join(out, "cta.txt"), "w").write(cta.VERSION)
    costs.record(db, "narracion", "kokoro_local", 0.0, script.id)
    costs.record(db, "renderizado", "render_local", 0.0, script.id)
    try:
        th = thumbnails.make_thumbnails(script, out, resolved)
    except Exception as e:   # una miniatura fallida no debe tirar el render ya hecho
        th = None
        rr["layout_issues"].append(f"miniatura: {e}")
    meta = seo.build(script, rr["timings"])
    cred = media_mod.credits(resolved)
    if cred:
        meta["description"] = (meta["description"] + "\n\n" + cred)[:4900]
    missing = [s.id for s in script.scenes if s.media and s.id not in resolved]
    if missing:
        meta.setdefault("issues", []).append(f"sin foto/clip real para: {', '.join(missing)} (se uso fondo normal)")
    with open(os.path.join(out, "metadata.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)
    rr["media_ok"] = list(resolved)
    report = qc.evaluate(script, rr["video"], rr, facts, orig, meta, th,
                         human_review_required=settings["quality"]["human_review_required"])
    with open(os.path.join(out, "qc_report.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    db.save_concept(script, orig["fingerprint"], "producido" if report["estado"] != "rechazado" else "rechazado")
    with db.conn() as c:
        c.execute("INSERT OR REPLACE INTO videos(id,concept_id,format,path,duration,qc_status,qc_report,title,thumbnail,created_at) "
                  "VALUES(?,?,?,?,?,?,?,?,?,?)",
                  (script.id, script.id, script.format, rr["video"], report["tecnico"].get("duracion_s"), report["estado"],
                   json.dumps(report, ensure_ascii=False), meta["title"],
                   next((v["path"] for v in (th or {}).get("variants", []) if v["variant"] == th.get("selected")), None),
                   # al re-renderizar se conserva la fecha original: si no, el video pierde su turno en la fila
                   (c.execute("SELECT created_at FROM videos WHERE id=?", (script.id,)).fetchone() or [now()])[0]))
        f_ = script.ficha
        sc = report.get("puntuacion", {})
        c.execute("INSERT OR REPLACE INTO fichas VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                  (script.id, f_.pillar if f_ else None, f_.format_name if f_ else None, f_.topic if f_ else None,
                   f_.audience if f_ else None, f_.entertainment_goal if f_ else None, f_.hook if f_ else None,
                   json.dumps(f_.hook_candidates if f_ else [], ensure_ascii=False), f_.promise if f_ else None,
                   json.dumps(f_.sources if f_ else [], ensure_ascii=False), f_.estimated_cost_usd if f_ else 0.0,
                   sc.get("total"), json.dumps(sc, ensure_ascii=False), now()))
        for sid, m in resolved.items():
            c.execute("INSERT INTO assets(video_id,kind,path,provenance,license) VALUES(?,?,?,?,?)",
                      (script.id, "clip_real" if m["kind"] == "video" else "foto_real", m["path"],
                       f"{m['provider']}: {m['author']} {m['source']}", m["license"]))
        for kind, prov, lic in (("narracion", ("Chatterbox Multilingual (Resemble AI), local" if script.voice.startswith("chatterbox:")
                                              else "Kokoro TTS local (voz " + script.voice + ")"),
                                 "MIT" if script.voice.startswith("chatterbox:") else "Apache-2.0"),
                                ("musica", "sintetizada por ytf/audio.py", "original del canal"),
                                ("efectos", "sintetizados por ytf/audio.py", "original del canal"),
                                ("graficos", "generados por ytf/render", "original del canal"),
                                ("tipografias", "Inter / JetBrains Mono", "SIL Open Font License")):
            c.execute("INSERT INTO assets(video_id,kind,path,provenance,license) VALUES(?,?,?,?,?)",
                      (script.id, kind, out, prov, lic))
    if not keep_work:
        shutil.rmtree(os.path.join(out, "_work"), ignore_errors=True)
    db.log("produce", f"fin {script.id}: {report['estado']}")
    return report
