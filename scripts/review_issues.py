"""Abre un Issue de revision por cada video producido (para revisar desde la app de GitHub)."""
import json
import os
import sqlite3
import subprocess

repo = os.environ.get("GITHUB_REPOSITORY", "")
db = sqlite3.connect("data/ytf.sqlite")
db.row_factory = sqlite3.Row
subprocess.run(["gh", "label", "create", "revision", "--color", "FFC531", "--force"], check=False)
existing = subprocess.run(["gh", "issue", "list", "--label", "revision", "--state", "all", "--limit", "500",
                           "--json", "title"], capture_output=True, text=True).stdout
for v in db.execute("SELECT v.*, p.youtube_id FROM videos v LEFT JOIN publications p ON p.video_id=v.id"):
    if f"[{v['id']}]" in existing:
        continue
    rep = json.loads(v["qc_report"])
    meta_p = f"output/{v['id']}/metadata.json"
    meta = json.load(open(meta_p, encoding="utf-8")) if os.path.exists(meta_p) else {}
    thumbs = (rep.get("miniaturas") or {}).get("variants", [])
    lines = [f"**Estado del control de calidad:** {rep['estado']}", ""]
    if v["youtube_id"]:
        lines.append(f"**Ver en YouTube Studio (privado):** https://studio.youtube.com/video/{v['youtube_id']}/edit")
    else:
        lines.append("**Video:** descárgalo en la pestaña Actions > esta ejecución > Artifacts (se guarda 3 días).")
    # Repositorio publico: el Issue no muestra titulos, textos del guion ni imagenes.
    # Todo eso se revisa en YouTube Studio (solo lo ve el dueno del canal).
    if thumbs:
        lines += ["", "**Miniaturas disponibles:** " + ", ".join(
            t["variant"] + (" (puesta)" if t["variant"] == rep["miniaturas"]["selected"] else "") for t in thumbs)]
    sc = rep.get("puntuacion")
    if sc:
        lines += ["", f"**Puntuación interna:** {sc['total']}/100 (mínimo {sc['minimo']})",
                  " · ".join(f"{k.replace('_', ' ')} {v}/{sc['maximos'][k]}" for k, v in sc["puntos"].items()),
                  f"_Provisional hasta que lo veas: {', '.join(p.replace('_', ' ') for p in sc['provisional'])}._"]
    lines += ["", f"**Bloqueos:** {len(rep.get('bloqueos') or [])} · **Advertencias:** {len(rep.get('advertencias') or [])}"]
    lines += ["", "---", "Responde **/aprobar** para programarlo (o **/aprobar B_sospechosos** para elegir miniatura),",
              "o **/rechazar motivo** para descartarlo.",
              "_La aprobación interna no garantiza la monetización._"]
    subprocess.run(["gh", "issue", "create", "--title", f"Revisar video [{v['id']}]", "--label", "revision",
                    "--body", "\n".join(lines)], check=False)
