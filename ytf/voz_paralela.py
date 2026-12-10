"""Voz en paralelo: varias maquinas gratuitas de GitHub generan (y revisan) la voz de los guiones
pendientes al mismo tiempo; luego el trabajo principal solo arma y sube los videos.
  python -m ytf.voz_paralela plan [--max N]         -> matriz JSON para GitHub Actions
  python -m ytf.voz_paralela gen ARCHIVO PARTE DE   -> genera la voz de las escenas de esa parte
El registro es publico: solo se imprimen numeros, nunca el texto del guion."""
from __future__ import annotations
import glob, json, os, sys, time
from .pipeline import ROOT, load_settings
from .schema import VideoScript
from . import tts
from .render.engine import _tts_cached

PARTES_LARGO = 6


def _load(path):
    with open(path, encoding="utf-8") as f:
        s = VideoScript.model_validate_json(f.read())
    st = load_settings()
    if st.get("force_voice"):
        s.voice = st["force_voice"]
        s.voice_speed = st.get("force_voice_speed", s.voice_speed)
    if st.get("invitar_suscripcion", True):
        from . import cta
        cta.apply(s)
    return s


def export_rehacer():
    """Guiones de los videos que se van a rehacer (rehacer.txt), sacados de la base de datos."""
    p = os.path.join(ROOT, "rehacer.txt")
    if not os.path.exists(p):
        return []
    from .db import DB
    db = DB(os.environ.get("YTF_DB", os.path.join(ROOT, "data", "ytf.sqlite")))
    out = []
    os.makedirs(os.path.join(ROOT, "content", "_rehacer"), exist_ok=True)
    with db.conn() as c:
        for vid in open(p).read().split():
            r = c.execute("SELECT json FROM scripts WHERE concept_id=? ORDER BY version DESC LIMIT 1", (vid,)).fetchone()
            if r:
                f = os.path.join(ROOT, "content", "_rehacer", vid + ".json")
                open(f, "w", encoding="utf-8").write(r[0])
                out.append(f)
    return out


def plan(maxn=8):
    files = (export_rehacer() + sorted(glob.glob(os.path.join(ROOT, "content", "inbox", "*.json"))))[:maxn]
    m = []
    for f in files:
        n = PARTES_LARGO if _load(f).format == "long" else 1
        m += [{"guion": os.path.relpath(f, ROOT), "parte": i, "de": n} for i in range(n)]
    return m


def gen(path, parte, de):
    s = _load(path)
    cache = os.environ.get("YTF_TTS_CACHE", "tts_cache")
    os.makedirs(cache, exist_ok=True)
    t0, n = time.time(), 0
    for i, sc in enumerate(s.scenes):
        if i % de != parte or not sc.narration.strip():
            continue
        _tts_cached(sc.narration, s.voice, s.voice_speed, cache)
        n += 1
    st = tts.STATS
    print(json.dumps({"escenas": n, "frases": st["frases"], "reintentos": st["reintentos"],
                      "dudosas": len(st["dudosas"]), "motivos": st.get("motivos", []),
                      "minutos": round((time.time() - t0) / 60, 1)}))


if __name__ == "__main__":
    if sys.argv[1] == "plan":
        mx = int(sys.argv[3]) if len(sys.argv) > 3 and sys.argv[2] == "--max" else 8
        print(json.dumps({"include": plan(mx)}))
    elif sys.argv[1] == "export-rehacer":
        print(len(export_rehacer()))
    elif sys.argv[1] == "gen":
        gen(sys.argv[2], int(sys.argv[3]), int(sys.argv[4]))
