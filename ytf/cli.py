"""Linea de comandos. Ejemplos:
  python -m ytf.cli produce content/inbox/short_carrera_001.json
  python -m ytf.cli produce-inbox
  python -m ytf.cli connect-youtube          (flujo de dispositivo, desde el celular)
  python -m ytf.cli upload-pending           (sube como privado para revision)
  python -m ytf.cli approve <id> [--thumb B_sospechosos]  (programa la publicacion)
  python -m ytf.cli kill on|off
  python -m ytf.cli status
"""
from __future__ import annotations
import argparse
import glob
import json
import os
import shutil
import sys

from .db import DB
from .pipeline import ROOT, produce, load_settings
from .media import SinClips

DB_PATH = os.environ.get("YTF_DB", os.path.join(ROOT, "data", "ytf.sqlite"))
OUT = os.environ.get("YTF_OUT", os.path.join(ROOT, "output"))


REINTENTOS_VOZ = 2


def _reintentar_voz(f, rep):
    """La voz sintetica a veces dice mal unas frases (frases dudosas) y eso baja calidad_sonora hasta 0.
    Al reintentar, las frases se vuelven a generar y casi siempre pasa (2026-12-19: 99, 100, 101, 119).
    Si el guion solo se rechazo por eso, se deja en la fila hasta REINTENTOS_VOZ veces."""
    if rep.get("estado") != "rechazado":
        return False
    sc = rep.get("puntuacion") or {}
    pts = sc.get("puntos") or {}
    if "calidad_sonora" not in pts or sc.get("total") is None:
        return False
    if sc["total"] + (10 - pts["calidad_sonora"]) < 85:
        return False
    reg = os.path.join(ROOT, "data", "reintentos_voz.json")
    n = json.load(open(reg)) if os.path.exists(reg) else {}
    k = os.path.basename(f)
    if n.get(k, 0) >= REINTENTOS_VOZ:
        return False
    n[k] = n.get(k, 0) + 1
    os.makedirs(os.path.dirname(reg), exist_ok=True)
    json.dump(n, open(reg, "w"), indent=1)
    return True


def main(argv=None):
    ap = argparse.ArgumentParser("ytf")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("produce"); p.add_argument("script"); p.add_argument("--workers", type=int, default=os.cpu_count())
    p = sub.add_parser("produce-inbox"); p.add_argument("--limit", type=int, default=0)
    p = sub.add_parser("rebuild-missing"); p.add_argument("--solo-muestras", action="store_true")
    p = sub.add_parser("rehacer"); p.add_argument("ids", nargs="+")
    sub.add_parser("connect-youtube")
    sub.add_parser("upload-pending")
    p = sub.add_parser("approve"); p.add_argument("video_id"); p.add_argument("--thumb", default=None)
    p = sub.add_parser("reject"); p.add_argument("video_id"); p.add_argument("--reason", default="")
    p = sub.add_parser("kill"); p.add_argument("state", choices=["on", "off"])
    sub.add_parser("status")
    a = ap.parse_args(argv)
    db = DB(DB_PATH)
    if a.cmd == "produce":
        print(json.dumps(produce(a.script, OUT, db, workers=a.workers), ensure_ascii=False, indent=2)[:4000])
    elif a.cmd == "produce-inbox":
        files = sorted(glob.glob(os.path.join(ROOT, "content", "inbox", "*.json")))
        for f in files[:a.limit] if a.limit else files:
            try:
                rep = produce(f, OUT, db)
            except SinClips as e:
                print(os.path.basename(f), "-> se queda en la fila (sin clips:", str(e) + ")")
                sys.exit(3)
            except Exception as e:   # un guion roto no detiene a los demas ni se reintenta cada noche
                import traceback; traceback.print_exc()
                db.log("produce", f"{os.path.basename(f)} fallo: {e}", "error")
                rep = {"estado": "rechazado"}
            if _reintentar_voz(f, rep):
                print(os.path.basename(f), "-> rechazado solo por la voz: se queda en la fila para otro intento")
                continue
            dest = "approved" if rep["estado"] != "rechazado" else "rejected"
            os.makedirs(os.path.join(ROOT, "content", dest), exist_ok=True)
            shutil.move(f, os.path.join(ROOT, "content", dest, os.path.basename(f)))
            print(os.path.basename(f), "->", rep["estado"])
            # solo numeros (sin texto del guion): para saber por que baja el puntaje real
            sc = rep.get("puntuacion") or {}
            if sc.get("puntos"):
                print("   puntos:", json.dumps(sc["puntos"]))
                print("   notas:", json.dumps({k: sc.get("notas", {}).get(k) for k in ("entretenimiento", "calidad_visual", "calidad_sonora", "gancho_retencion")}, ensure_ascii=False)[:400])
            # el registro es publico: solo el tipo de bloqueo y la escena, nunca el texto del guion
            for b in rep.get("bloqueos", []):
                print("   bloqueo:", ":".join(b.split(":")[:2])[:60])
    elif a.cmd == "rehacer":
        # Vuelve a producir y subir (en privado) videos ya subidos, p. ej. tras corregir la voz.
        # El video anterior queda en YouTube como privado; se anota su id para borrarlo con permiso de Diego.
        with db.conn() as c:
            for vid in a.ids:
                old = [r[0] for r in c.execute("SELECT youtube_id FROM publications WHERE video_id=?", (vid,))]
                c.execute("DELETE FROM publications WHERE video_id=?", (vid,))
                c.execute("UPDATE videos SET path=NULL WHERE id=?", (vid,))
                db.log("rehacer", f"{vid}: anterior {','.join(x or '' for x in old)}", "info")
                print(vid, "se rehace; anterior:", ",".join(x or "" for x in old))
    elif a.cmd == "rebuild-missing":
        # Los videos no se guardan en el repositorio: si uno aun no se subio y su archivo ya no existe
        # (otra ejecucion de GitHub Actions), se vuelve a renderizar desde su guion guardado.
        import tempfile
        with db.conn() as c:
            rows = [dict(r) for r in c.execute(
                "SELECT v.id, v.path, s.json FROM videos v "
                "JOIN scripts s ON s.concept_id=v.id WHERE NOT EXISTS (SELECT 1 FROM publications p WHERE p.video_id=v.id AND p.youtube_id IS NOT NULL) AND v.qc_status!='rechazado' AND v.review_status!='rechazado' "
                "AND s.version=(SELECT MAX(version) FROM scripts WHERE concept_id=v.id) ORDER BY v.created_at")]
        # solo los que se pueden subir hoy (3 largos + 3 Shorts): el resto se arma el dia que le toque
        tope = load_settings().get("subidas_por_dia", {"long": 3, "short": 3})
        # lo que ya se subio hoy no se vuelve a armar: si el cupo esta lleno, no se re-renderiza nada
        from .scheduler import usados_hoy
        cuenta = dict(usados_hoy(db, load_settings()))
        elegidos = []
        # las muestras pedidas para revisar (muestras.txt) se arman primero y no cuentan para el tope
        ml = os.path.join(ROOT, "muestras.txt")
        pedidas = set(open(ml).read().split()) if os.path.exists(ml) else set()
        elegidos = [r for r in rows if r["id"] in pedidas]
        rows = [] if a.solo_muestras else [r for r in rows if r["id"] not in pedidas]
        espera = set(load_settings().get("shorts_en_espera_pilares") or [])
        for r in rows:
            sj = json.loads(r["json"])
            fmt = sj.get("format", "long")
            if fmt == "short" and (sj.get("ficha") or {}).get("pillar") in espera:
                continue   # Shorts en espera (settings): no se re-renderizan
            if cuenta.get(fmt, 0) < tope.get(fmt, 3):
                cuenta[fmt] = cuenta.get(fmt, 0) + 1
                elegidos.append(r)
        rows = elegidos
        for r in rows:
            if r["path"] and os.path.exists(r["path"]):
                # tambien se rehace si se hizo antes de las invitaciones a suscribirse (Diego, 2026-12-10)
                from . import cta
                mk = os.path.join(os.path.dirname(r["path"]), "cta.txt")
                if os.path.exists(mk) and open(mk).read().strip() == cta.VERSION:
                    continue
            with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as f:
                f.write(r["json"])
            try:
                rep = produce(f.name, OUT, db)
            except SinClips as e:
                print(r["id"], "no se re-renderizo (sin clips:", str(e) + ")")
                break
            print(r["id"], "re-renderizado ->", rep["estado"])
    elif a.cmd == "connect-youtube":
        from .publish import device_flow, save_token
        import subprocess

        def announce(msg):
            print(msg, flush=True)
            # El registro en vivo no se ve bien en el celular: el codigo se publica como Issue.
            subprocess.run(["gh", "issue", "create", "--title", "Codigo para conectar YouTube",
                            "--body", msg + "\n\nEl codigo caduca en 30 minutos."], check=False)

        tok = device_flow(os.environ["YT_CLIENT_ID"], os.environ["YT_CLIENT_SECRET"], announce=announce)
        save_token(os.path.join(ROOT, "data", "secrets", "token.enc"), tok)
        print("Canal conectado. Token guardado cifrado en data/secrets/token.enc")
    elif a.cmd in ("upload-pending", "approve"):
        from . import scheduler
        from .publish import load_token, youtube_client
        yt = youtube_client(load_token(os.path.join(ROOT, "data", "secrets", "token.enc")))
        if a.cmd == "upload-pending":
            r = scheduler.upload_pending(db, load_settings(), OUT, yt)
        else:
            r = scheduler.approve(db, load_settings(), a.video_id, yt, a.thumb, OUT)
        print(json.dumps(r, ensure_ascii=False, indent=2))
    elif a.cmd == "reject":
        from . import scheduler
        print(json.dumps(scheduler.reject(db, a.video_id, a.reason), ensure_ascii=False))
    elif a.cmd == "kill":
        db.set_setting("kill_switch", a.state == "on")
        flag = os.path.join(ROOT, "KILL_SWITCH")
        if a.state == "on":
            open(flag, "w").write("publicacion detenida\n")
        elif os.path.exists(flag):
            os.remove(flag)
        print("interruptor de emergencia:", a.state)
    elif a.cmd == "status":
        with db.conn() as c:
            vids = [dict(r) for r in c.execute("SELECT id,format,qc_status,review_status,title FROM videos")]
            pubs = [dict(r) for r in c.execute("SELECT video_id,youtube_id,status,publish_at FROM publications")]
        print(json.dumps({"videos": vids, "publicaciones": pubs, "kill_switch": db.get_setting("kill_switch", False)},
                         ensure_ascii=False, indent=2))


if __name__ == "__main__":
    sys.exit(main())
