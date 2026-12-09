"""Estadisticas reales de cada video a las 24 h, 72 h, 7 dias y 30 dias de publicado (guia, seccion 25).

- Con el permiso actual (youtube) se leen vistas, me gusta y comentarios (YouTube Data API).
- Impresiones, CTR, retencion, duracion media, suscriptores por video, fuentes de trafico e
  ingresos necesitan el permiso de YouTube Analytics (yt-analytics.readonly y, para ingresos,
  yt-analytics-monetary.readonly). Si el token no lo tiene, se registra como "sin permiso":
  nunca se inventan cifras.
Uso: python -m ytf.stats   (lo corre el workflow estadisticas.yml una vez al dia)"""
from __future__ import annotations
import json
import os
from datetime import datetime, timedelta, timezone

from .db import DB, now

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WINDOWS = [("24h", timedelta(hours=24)), ("72h", timedelta(hours=72)), ("7d", timedelta(days=7)), ("30d", timedelta(days=30))]
ANALYTICS_SCOPE = "https://www.googleapis.com/auth/yt-analytics.readonly"
METRICS_LONG = "views,estimatedMinutesWatched,averageViewDuration,averageViewPercentage,subscribersGained"


def _analytics(token, yid, start, end):
    if ANALYTICS_SCOPE not in token.get("scopes", []):
        return {"estado": "sin permiso de YouTube Analytics"}
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    from .publish import TOKEN_URL
    creds = Credentials(None, refresh_token=token["refresh_token"], token_uri=TOKEN_URL, client_id=token["client_id"],
                        client_secret=token["client_secret"], scopes=token["scopes"])
    ya = build("youtubeAnalytics", "v2", credentials=creds, cache_discovery=False)
    r = ya.reports().query(ids="channel==MINE", startDate=start, endDate=end, metrics=METRICS_LONG,
                           filters=f"video=={yid}").execute()
    cols = [h["name"] for h in r.get("columnHeaders", [])]
    rows = r.get("rows") or [[0] * len(cols)]
    return dict(zip(cols, rows[0]))


def collect(db: DB, yt, token, at: datetime | None = None) -> list[dict]:
    at = at or datetime.now(timezone.utc)
    with db.conn() as c:
        pubs = [dict(r) for r in c.execute(
            "SELECT video_id, youtube_id FROM publications WHERE youtube_id IS NOT NULL AND status IN ('subido','programado','publicado')")]
    if not pubs:
        return []
    info = {}
    for i in range(0, len(pubs), 50):
        ids = ",".join(p["youtube_id"] for p in pubs[i:i + 50])
        for it in yt.videos().list(part="statistics,status,snippet", id=ids).execute().get("items", []):
            info[it["id"]] = it
    out = []
    for p in pubs:
        it = info.get(p["youtube_id"])
        if not it or it["status"].get("privacyStatus") != "public":
            continue   # solo cuenta desde que es publico
        published = datetime.fromisoformat(it["snippet"]["publishedAt"].replace("Z", "+00:00"))
        for name, delta in WINDOWS:
            if at < published + delta:
                continue
            with db.conn() as c:
                if c.execute("SELECT 1 FROM stats WHERE video_id=? AND ventana=?", (p["video_id"], name)).fetchone():
                    continue
            st = it.get("statistics", {})
            try:
                an = _analytics(token, p["youtube_id"], published.date().isoformat(), (published + delta).date().isoformat())
            except Exception as e:   # no detiene el resto
                an = {"estado": f"error: {type(e).__name__}"}
            row = (p["video_id"], p["youtube_id"], name, now(), int(st.get("viewCount", 0)), int(st.get("likeCount", 0)),
                   int(st.get("commentCount", 0)), json.dumps(an))
            with db.conn() as c:
                c.execute("INSERT OR IGNORE INTO stats(video_id,youtube_id,ventana,fetched_at,views,likes,comments,analytics) "
                          "VALUES(?,?,?,?,?,?,?,?)", row)
            out.append({"video": p["video_id"], "ventana": name, "vistas": row[4]})
    return out


def summary(db: DB, days=7) -> dict:
    """Resumen para el informe diario/semanal: solo datos registrados, nada estimado."""
    since = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
    with db.conn() as c:
        produced = c.execute("SELECT COUNT(*) FROM videos WHERE created_at>=?", (since,)).fetchone()[0]
        rejected = c.execute("SELECT COUNT(*) FROM videos WHERE created_at>=? AND qc_status='rechazado'", (since,)).fetchone()[0]
        uploaded = c.execute("SELECT COUNT(*) FROM publications WHERE updated_at>=? AND youtube_id IS NOT NULL", (since,)).fetchone()[0]
        pending = c.execute("SELECT COUNT(*) FROM videos WHERE review_status='pendiente' AND qc_status!='rechazado'").fetchone()[0]
        cost = c.execute("SELECT COALESCE(SUM(amount_usd),0) FROM costs WHERE ts>=?", (since,)).fetchone()[0]
        by_format = [dict(r) for r in c.execute(
            "SELECT f.format_name AS formato, COUNT(s.id) AS mediciones, SUM(s.views) AS vistas FROM stats s "
            "JOIN fichas f ON f.video_id=s.video_id WHERE s.ventana='7d' GROUP BY f.format_name ORDER BY vistas DESC")]
        scores = [dict(r) for r in c.execute("SELECT video_id, score FROM fichas WHERE created_at>=? ORDER BY score DESC", (since,))]
    return {"dias": days, "producidos": produced, "rechazados_qc": rejected, "subidos_privado": uploaded,
            "pendientes_revision": pending, "costo_usd": round(cost, 2), "rendimiento_por_formato_7d": by_format,
            "puntuaciones": scores}


def main():
    from .publish import load_token, youtube_client
    db = DB(os.path.join(ROOT, "data", "ytf.sqlite"))
    tok_p = os.path.join(ROOT, "data", "secrets", "token.enc")
    if os.path.exists(tok_p):
        tok = load_token(tok_p)
        res = collect(db, youtube_client(tok), tok)
        print("mediciones nuevas:", len(res))
    s = summary(db)
    print(json.dumps({k: v for k, v in s.items() if k != "puntuaciones"}, ensure_ascii=False))


if __name__ == "__main__":
    main()
