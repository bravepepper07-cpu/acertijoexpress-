"""Registro de costos y limites de presupuesto. Con la configuracion gratuita todos los
costos son 0, pero el registro existe para cuando se autorice algun servicio de pago."""
from __future__ import annotations
from datetime import datetime, timezone
from .db import DB, now


class BudgetExceeded(Exception):
    pass


# Tarifas conocidas (USD). Solo se usan si se activa un proveedor de pago con autorizacion.
RATES = {
    "kokoro_local": 0.0, "render_local": 0.0, "github_actions_free": 0.0, "youtube_api": 0.0,
    "claude_session_suscripcion": 0.0,
}


def record(db: DB, category, provider, amount_usd, video_id=None, note=""):
    with db.conn() as c:
        c.execute("INSERT INTO costs(ts,category,provider,amount_usd,video_id,note) VALUES(?,?,?,?,?,?)",
                  (now(), category, provider, float(amount_usd), video_id, note))


def spent(db: DB, period="day"):
    fmt = "%Y-%m-%d" if period == "day" else "%Y-%m"
    key = datetime.now(timezone.utc).strftime(fmt)
    with db.conn() as c:
        r = c.execute("SELECT COALESCE(SUM(amount_usd),0) FROM costs WHERE substr(ts,1,?)=?", (len(key), key)).fetchone()
    return r[0]


def guard(db: DB, estimated_usd: float, limits: dict):
    """Detiene la tarea si excede el presupuesto diario o mensual autorizado."""
    if estimated_usd <= 0:
        return
    if spent(db, "day") + estimated_usd > limits.get("daily_usd", 0):
        raise BudgetExceeded("presupuesto diario excedido")
    if spent(db, "month") + estimated_usd > limits.get("monthly_usd", 0):
        raise BudgetExceeded("presupuesto mensual excedido")


def per_video(db: DB):
    with db.conn() as c:
        rows = c.execute("SELECT v.format, v.id, COALESCE(SUM(c.amount_usd),0) total FROM videos v "
                         "LEFT JOIN costs c ON c.video_id=v.id GROUP BY v.id").fetchall()
    out = {}
    for r in rows:
        out.setdefault(r["format"], []).append(r["total"])
    return {k: {"videos": len(v), "costo_promedio_usd": round(sum(v) / len(v), 4)} for k, v in out.items()}
