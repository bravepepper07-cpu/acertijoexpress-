"""Control de calidad previo a publicacion. Genera un informe por video y lo clasifica:
aprobado_internamente / requiere_revision / rechazado. Aprobar aqui NO garantiza monetizacion."""
from __future__ import annotations
import json
import re
import subprocess

from .schema import VideoScript
from . import score as score_mod


def probe(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", path],
                       capture_output=True, text=True)
    if r.returncode != 0:
        return None
    return json.loads(r.stdout)


def technical(path, fmt, expected_dur):
    issues, info = [], {}
    p = probe(path)
    if not p:
        return ["archivo corrupto o ilegible"], info
    v = [s for s in p["streams"] if s["codec_type"] == "video"]
    a = [s for s in p["streams"] if s["codec_type"] == "audio"]
    if not v:
        issues.append("sin pista de video")
    if not a:
        issues.append("audio ausente")
    if v:
        w, h = v[0]["width"], v[0]["height"]
        info["resolucion"] = f"{w}x{h}"
        need = (1920, 1080) if fmt == "long" else (1080, 1920)
        if (w, h) != need:
            issues.append(f"resolucion {w}x{h} != {need[0]}x{need[1]}")
    dur = float(p["format"]["duration"])
    info["duracion_s"] = round(dur, 2)
    if abs(dur - expected_dur) > 0.5:
        issues.append(f"duracion {dur:.2f}s difiere de la planeada {expected_dur:.2f}s")
    if fmt == "short" and dur > 180:
        issues.append("Short de mas de 3 minutos")
    # decodificacion completa + fotogramas negros + silencios + sonoridad
    r = subprocess.run(["ffmpeg", "-hide_banner", "-v", "info", "-i", path, "-vf", "blackdetect=d=0.4:pix_th=0.08",
                        "-af", "silencedetect=n=-50dB:d=3,ebur128=peak=true", "-f", "null", "-"], capture_output=True, text=True)
    err = r.stderr
    blacks = re.findall(r"black_start:([\d.]+) black_end:([\d.]+)", err)
    if blacks:
        issues.append(f"fotogramas negros inesperados: {blacks[:3]}")
    sil = re.findall(r"silence_start: ([\d.]+)", err)
    info["silencios"] = sil[:10]
    tp = re.findall(r"Peak:\s+(-?[\d.]+) dBFS", err)
    if tp:
        info["pico_real_dbtp"] = float(tp[-1])
        if float(tp[-1]) > -0.9:
            issues.append(f"pico real {tp[-1]} dBTP por encima de -1")
    if sil:
        issues.append(f"silencios de mas de 3 s en: {sil[:3]}")
    m = re.findall(r"I:\s+(-?[\d.]+) LUFS", err)
    if m:
        lufs = float(m[-1])
        info["sonoridad_lufs"] = lufs
        if not (-17 <= lufs <= -11):
            issues.append(f"sonoridad fuera de rango: {lufs} LUFS")
    if "Error" in err and "error while decoding" in err.lower():
        issues.append("errores de decodificacion")
    return issues, info


POLICY_CHECKS = [
    ("contenido_original", "Concepto, guion, personajes, graficos, musica y efectos creados por el sistema; sin material de terceros."),
    ("no_repetitivo", "Control de originalidad contra todo lo publicado antes."),
    ("valor_narrativo", "Tiene reto, desarrollo, explicacion y cierre; no es un slideshow ni texto desplazandose."),
    ("titulo_veraz", "El titulo y la miniatura corresponden al contenido."),
    ("sintetico_realista", "Animacion no realista: no requiere etiqueta de contenido alterado/sintetico (verificar si cambia)."),
    ("apto_anunciantes", "Sin violencia grafica, lenguaje ofensivo ni temas sensibles."),
]


def evaluate(script: VideoScript, video_path: str, render_report: dict, facts: list, originality: dict,
             seo: dict, thumbs: dict | None, human_review_required=True) -> dict:
    blockers, warnings = [], []
    tech, info = technical(video_path, script.format, render_report["duration_planned"])
    for t in tech:
        (blockers if any(k in t for k in ("corrupto", "ausente", "resolucion", "sin pista")) else warnings).append(t)
    for i in render_report.get("layout_issues", []):
        blockers.append("diseno: " + i)
    for f in facts:
        if f["status"] == "fallida":
            blockers.append(f"respuesta no verificada: {f['question']} -> {f.get('error')}")
        elif f["status"] != "verificada":
            warnings.append(f"respuesta requiere revision humana: {f['question']}")
    if originality["status"] != "original":
        blockers += ["originalidad: " + r for r in originality["reasons"]]
    warnings += ["seo: " + i for i in seo.get("issues", [])]
    if script.synthetic_realistic:
        warnings.append("marcar 'contenido alterado o sintetico' al publicar")
    if script.format == "long":
        dur = info.get("duracion_s", 0)
        if dur < 240:
            warnings.append(f"video largo de {dur:.0f}s: mas corto que el objetivo; no se alarga artificialmente")
    sc = score_mod.evaluate(script, info, render_report, facts, originality, seo, thumbs)
    if not sc["aprueba"]:
        blockers.append(f"puntuacion: {sc['total']}/100 (minimo {sc['minimo']})"
                        + (f"; {sc['duracion_fuera']}" if sc["duracion_fuera"] else ""))
    if sc["sin_ficha"]:
        warnings.append("guion sin ficha editorial (gancho, promesa, fuentes)")
    if blockers:
        status = "rechazado"
    elif warnings or human_review_required:
        status = "requiere_revision"
    else:
        status = "aprobado_internamente"
    return {"video_id": script.id, "estado": status, "bloqueos": blockers, "advertencias": warnings,
            "tecnico": info, "puntuacion": sc, "verificacion_respuestas": facts, "originalidad": originality,
            "politicas": [{"control": k, "nota": v} for k, v in POLICY_CHECKS],
            "miniaturas": thumbs, "revision_humana_obligatoria": human_review_required,
            "aviso": "Pasar este filtro interno no garantiza la monetizacion ni la aprobacion de YouTube."}
