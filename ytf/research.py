"""Investigacion de oportunidades con fuentes autorizadas (YouTube Data API v3, clave gratuita).
Solo guarda datos publicos devueltos por la API, con fecha y consulta. No inventa volumenes
de busqueda ni estadisticas: si la API no responde, el informe lo dice."""
from __future__ import annotations
import json
import re
from collections import Counter
from datetime import datetime, timedelta, timezone

from .db import DB, now

QUERIES = ["acertijos", "acertijos de lógica", "misterios para resolver", "retos mentales", "trivia cultura general",
           "encuentra la diferencia", "qué harías si", "acertijos de detective"]


def fetch(api_key: str, region="MX", lang="es", days=30, http=None):
    import requests
    http = http or requests
    base = "https://www.googleapis.com/youtube/v3"
    after = (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    results = {}
    for q in QUERIES:   # search.list cuesta 100 unidades de cuota cada una (cuota diaria gratuita: 10,000)
        r = http.get(f"{base}/search", params={"part": "snippet", "q": q, "type": "video", "order": "viewCount",
                                                "regionCode": region, "relevanceLanguage": lang,
                                                "publishedAfter": after, "maxResults": 25, "key": api_key}, timeout=30)
        r.raise_for_status()
        ids = [it["id"]["videoId"] for it in r.json().get("items", [])]
        if not ids:
            results[q] = []
            continue
        v = http.get(f"{base}/videos", params={"part": "snippet,statistics,contentDetails", "id": ",".join(ids),
                                               "key": api_key}, timeout=30)
        v.raise_for_status()
        results[q] = v.json().get("items", [])
    return results


def _dur_s(iso):
    m = re.match(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso or "")
    return sum(int(x or 0) * k for x, k in zip(m.groups(), (3600, 60, 1))) if m else None


def analyze(results: dict) -> dict:
    """Rasgos publicos observables por tema. Sin causalidad: solo descripcion."""
    report = {}
    for q, items in results.items():
        if not items:
            report[q] = {"videos": 0, "nota": "sin resultados en el periodo"}
            continue
        views = sorted(int(i["statistics"].get("viewCount", 0)) for i in items)
        durs = [d for d in (_dur_s(i["contentDetails"].get("duration")) for i in items) if d]
        titles = [i["snippet"]["title"] for i in items]
        words = Counter(w for t in titles for w in re.findall(r"[a-záéíóúñ]{4,}", t.lower()))
        channels = Counter(i["snippet"]["channelTitle"] for i in items)
        report[q] = {
            "videos": len(items),
            "vistas_mediana": views[len(views) // 2],
            "duracion_mediana_s": sorted(durs)[len(durs) // 2] if durs else None,
            "porcentaje_shorts": round(100 * sum(1 for d in durs if d <= 180) / len(durs)) if durs else None,
            "titulos_con_pregunta_pct": round(100 * sum("?" in t for t in titles) / len(titles)),
            "titulos_con_numero_pct": round(100 * sum(bool(re.search(r"\d", t)) for t in titles) / len(titles)),
            "palabras_frecuentes": words.most_common(10),
            "concentracion_canales": round(channels.most_common(1)[0][1] / len(items), 2),
            "ejemplos": [{"titulo": i["snippet"]["title"], "canal": i["snippet"]["channelTitle"],
                          "url": f"https://www.youtube.com/watch?v={i['id']}"} for i in items[:5]],
        }
    return report


def run(db: DB, api_key: str) -> dict:
    res = fetch(api_key)
    with db.conn() as c:
        for q, items in res.items():
            c.execute("INSERT INTO research_sources(ts,source,query,payload) VALUES(?,?,?,?)",
                      (now(), "youtube_data_api_v3", q, json.dumps(items, ensure_ascii=False)))
    rep = analyze(res)
    rep["_fuente"] = "YouTube Data API v3 (search.list + videos.list), datos publicos al " + now()
    return rep
