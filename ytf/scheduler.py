"""Calendario y flujo de revision (zona horaria de Mexico).

Modo 2 (revision humana, por defecto):
  1. upload_for_review: sube cada video producido como PRIVADO (sin fecha) -> lo ves en la app
     YouTube Studio del celular.
  2. approve: cuando respondes '/aprobar' en el Issue de GitHub, se le asigna el siguiente horario
     libre con status.publishAt y YouTube lo publica solo a esa hora.
Modo 3: los formatos validados se suben directamente con publishAt.
Si no hay suficientes videos aprobados, simplemente se publica menos (nunca se rellena)."""
from __future__ import annotations
import json
import os
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from .db import DB, now as db_now
from .pipeline import ROOT

DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
UTC = ZoneInfo("UTC")


def slots(settings, start: datetime, days=14):
    tz = ZoneInfo(settings["channel"]["timezone"])
    s = settings["schedule"]
    out = []
    base = start.astimezone(tz)
    for d in range(days):
        day = (base + timedelta(days=d)).date()
        for hm in s["shorts_times"][: s["shorts_per_day"]]:
            h, m = map(int, hm.split(":"))
            out.append(("short", datetime(day.year, day.month, day.day, h, m, tzinfo=tz)))
        if DAYS[day.weekday()] in s["long_days"][: s["long_per_week"]]:
            for hm in s.get("long_times") or [s["long_time"]]:
                h, m = map(int, hm.split(":"))
                out.append(("long", datetime(day.year, day.month, day.day, h, m, tzinfo=tz)))
    return sorted([x for x in out if x[1] > base + timedelta(minutes=45)], key=lambda x: x[1])


def _iso(dt):
    return dt.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def next_free_slot(db: DB, settings, fmt, now=None):
    now = now or datetime.now(UTC)
    with db.conn() as c:
        taken = {r[0] for r in c.execute("SELECT publish_at FROM publications WHERE publish_at IS NOT NULL")}
    for f, when in slots(settings, now):
        if f == fmt and _iso(when) not in taken:
            return _iso(when)
    return None


def _guard(db, settings):
    from .publish import kill_switch_active
    if settings["mode"] == 1:
        return "modo 1: solo generacion, no se publica"
    if kill_switch_active(db, ROOT):
        return "interruptor de emergencia activo"
    return None


def _meta(video_id, outroot):
    return json.load(open(os.path.join(outroot, video_id, "metadata.json"), encoding="utf-8"))


def usados_hoy(db: DB, settings, now=None) -> dict:
    """Subidas nuevas de hoy (hora de CDMX) por formato. Solo cuentan las que se subieron de verdad."""
    tz = ZoneInfo(settings.get("timezone", "America/Mexico_City"))
    hoy = (now or datetime.now(tz)).astimezone(tz).date().isoformat()
    usados = {"long": 0, "short": 0}
    with db.conn() as c:
        for f, ts in c.execute("SELECT v.format, p.updated_at FROM publications p JOIN videos v ON v.id=p.video_id "
                               "WHERE p.youtube_id IS NOT NULL AND p.status='subido'"):
            try:
                d = datetime.fromisoformat(ts.replace("Z", "+00:00"))
                d = d if d.tzinfo else d.replace(tzinfo=ZoneInfo("UTC"))
                if d.astimezone(tz).date().isoformat() == hoy:
                    usados[f] = usados.get(f, 0) + 1
            except Exception:
                pass
    return usados


def upload_pending(db: DB, settings, outroot, yt, now=None):
    """Sube los videos producidos que aun no estan en YouTube."""
    from .publish import upload
    why = _guard(db, settings)
    if why:
        return {"accion": "ninguna", "motivo": why}
    with db.conn() as c:
        rows = [dict(r) for r in c.execute(
            "SELECT v.* FROM videos v "
            "WHERE NOT EXISTS (SELECT 1 FROM publications p WHERE p.video_id=v.id AND p.youtube_id IS NOT NULL) AND v.qc_status!='rechazado' ORDER BY v.created_at")]
    # Diego (2026-12-09): reserva grande, pero solo 3 largos y 3 Shorts al dia (hora de CDMX)
    cupo = settings.get("subidas_por_dia", {"long": 3, "short": 3})
    usados = usados_hoy(db, settings, now)
    res = []
    diag = {"pendientes": len(rows), "sin_archivo": 0, "cupo_lleno": 0, "en_espera": 0, "usados_hoy": dict(usados)}
    espera = set(settings.get("shorts_en_espera_pilares") or [])
    if espera:
        with db.conn() as c:
            pil = {r[0]: r[1] for r in c.execute("SELECT video_id, pillar FROM fichas")}
        quedan = [v for v in rows if not (v["format"] == "short" and pil.get(v["id"]) in espera)]
        diag["en_espera"] = len(rows) - len(quedan)
        rows = quedan
    for v in rows:
        if not v["path"] or not os.path.exists(v["path"]):
            diag["sin_archivo"] += 1
            continue
        if usados.get(v["format"], 0) >= cupo.get(v["format"], 3):
            diag["cupo_lleno"] += 1
            continue
        rep = json.loads(v["qc_report"])
        validated = settings["mode"] == 3 and v["qc_status"] == "aprobado_internamente" and \
            any(v["format"] == x.split(":")[0] for x in settings.get("validated_formats", []))
        publish_at = next_free_slot(db, settings, v["format"], now) if validated else None
        try:
            r = upload(db, yt, ROOT, v["id"], v["path"], _meta(v["id"], outroot), v["thumbnail"], publish_at,
                       settings["youtube"]["made_for_kids"], bool(rep.get("sintetico_realista", False)))
        except Exception as e:   # limite diario de YouTube: se deja pendiente y se reintenta en la proxima ronda
            if "uploadLimitExceeded" in str(e) or "quotaExceeded" in str(e):
                r = {"status": "limite", "motivo": "YouTube no deja subir mas por hoy; se reintenta despues"}
            else:
                raise
        r["video"] = v["id"]
        if r.get("status") == "subido":   # "ya_en_canal" no es una subida nueva: no gasta cupo
            usados[v["format"]] = usados.get(v["format"], 0) + 1
        if r.get("status") == "limite":
            res.append(r)
            break
        r["modo"] = "programado" if publish_at else "privado_para_revision"
        res.append(r)
    return {"subidos": res, "diagnostico": diag}


def approve(db: DB, settings, video_id, yt, thumb_choice=None, outroot=None, now=None):
    """Aprobacion humana: asigna horario y deja que YouTube lo publique a esa hora."""
    why = _guard(db, settings)
    if why:
        return {"accion": "ninguna", "motivo": why}
    with db.conn() as c:
        p = c.execute("SELECT * FROM publications WHERE video_id=? AND youtube_id IS NOT NULL", (video_id,)).fetchone()
        v = c.execute("SELECT * FROM videos WHERE id=?", (video_id,)).fetchone()
    if not p:
        return {"error": "el video aun no esta subido"}
    if v["qc_status"] == "rechazado":
        return {"error": "video rechazado por control de calidad: no se puede aprobar"}
    when = next_free_slot(db, settings, v["format"], now)
    if not when:
        return {"error": "no hay horarios libres en los proximos 14 dias"}
    yt.videos().update(part="status", body={"id": p["youtube_id"], "status": {
        "privacyStatus": "private", "publishAt": when,
        "selfDeclaredMadeForKids": settings["youtube"]["made_for_kids"]}}).execute()
    if thumb_choice and outroot:
        from googleapiclient.http import MediaFileUpload
        path = os.path.join(outroot, video_id, f"thumb_{thumb_choice}.jpg")
        if os.path.exists(path):
            yt.thumbnails().set(videoId=p["youtube_id"], media_body=MediaFileUpload(path, mimetype="image/jpeg")).execute()
    with db.conn() as c:
        c.execute("UPDATE publications SET publish_at=?, status='programado', updated_at=? WHERE id=?", (when, db_now(), p["id"]))
        c.execute("UPDATE videos SET review_status='aprobado' WHERE id=?", (video_id,))
    db.log("approve", f"{video_id} programado para {when}")
    return {"video": video_id, "youtube_id": p["youtube_id"], "publishAt": when}


def reject(db: DB, video_id, reason=""):
    with db.conn() as c:
        c.execute("UPDATE videos SET review_status='rechazado' WHERE id=?", (video_id,))
    db.log("reject", f"{video_id} rechazado en revision: {reason}")
    return {"video": video_id, "estado": "rechazado (queda privado en YouTube)"}
