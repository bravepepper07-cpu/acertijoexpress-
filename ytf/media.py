"""Clips y fotos reales con licencia libre para las escenas (campo scene.media).

Fuentes, en orden:
  1. Pexels (videos), solo si existe la variable PEXELS_API_KEY (cuenta gratuita).
  2. Wikimedia Commons (videos y fotos), sin clave. Solo licencias libres:
     dominio publico, CC0, CC BY y CC BY-SA. Se guarda autor y licencia para los creditos.

Se descarga una sola vez por consulta (cache en YTF_CACHE/media). Si no hay red o no se
encuentra nada, la escena se queda sin medio y el render usa el fondo normal: nunca se
inventa un credito ni se usa material sin licencia conocida.
"""
from __future__ import annotations
import hashlib
import html
import json
import os
import re
import subprocess
import time

import requests

# Wikimedia exige un User-Agent con forma de contacto; se usa la pagina publica de la herramienta.
UA = {"User-Agent": "AcertijoExpressUploader/1.0 (https://claude.ai/artifact/VssuD5dqr7bKBS2i1UUcjo) python-requests"}
_S = requests.Session()
_S.headers.update(UA)


def _get(url, **kw):
    """GET con pausa entre peticiones y reintentos ante 429/5xx (respeta Retry-After)."""
    for attempt in range(5):
        time.sleep(1.0)
        r = _S.get(url, timeout=kw.pop("timeout", 60), **kw)
        if r.status_code in (429, 500, 502, 503, 504):
            wait = float(r.headers.get("Retry-After") or 5 * 2 ** attempt)
            print(f"[media] {r.status_code}, reintento en {wait:.0f} s")
            r.close()
            time.sleep(min(wait, 90))
            continue
        r.raise_for_status()
        return r
    r.raise_for_status()
    return r
COMMONS = "https://commons.wikimedia.org/w/api.php"
OK_LICENSES = re.compile(r"^(public domain|pd|cc0|cc by(-sa)? ?\d(\.\d)?)", re.I)
# Contenido para ninos: se descartan archivos cuyo nombre sugiere algo inadecuado o que no es foto.
BAD_WORDS = re.compile(r"dead|death|carcass|corpse|blood|kill|hunt|slaughter|nude|naked|sex|war|weapon|gun|"
                       r"map|diagram|drawing|logo|chart|stamp|coin|skeleton|skull|museum|specimen|taxiderm|"
                       r"illustration|painting|engraving|plate|svg|scan|book", re.I)


def _cache_dir():
    d = os.path.join(os.environ.get("YTF_CACHE", ".cache"), "media")
    os.makedirs(d, exist_ok=True)
    return d


def _clean(s):
    s = re.sub(r"<[^>]+>", "", s or "")
    return html.unescape(re.sub(r"\s+", " ", s)).strip()[:120]


def _download(url, path):
    with _get(url, stream=True) as r:
        with open(path + ".part", "wb") as f:
            for chunk in r.iter_content(1 << 16):
                f.write(chunk)
    os.replace(path + ".part", path)


def _pexels(query):
    key = os.environ.get("PEXELS_API_KEY")
    if not key:
        return None
    r = requests.get("https://api.pexels.com/videos/search", headers={"Authorization": key, **UA},
                     params={"query": query, "per_page": 8, "orientation": "landscape", "size": "medium"}, timeout=30)
    r.raise_for_status()
    for v in r.json().get("videos", []):
        if not (4 <= v.get("duration", 0) <= 60):
            continue
        files = sorted([f for f in v.get("video_files", []) if f.get("file_type") == "video/mp4" and (f.get("width") or 0) >= 1280],
                       key=lambda f: f["width"])
        if files:
            return {"url": files[0]["link"], "ext": "mp4", "kind": "video",
                    "author": v.get("user", {}).get("name", "Pexels"), "license": "Licencia de Pexels",
                    "source": v.get("url", "https://www.pexels.com"), "provider": "Pexels"}
    return None


def _pixabay(query):
    """Clips de Pixabay (licencia de contenido de Pixabay: uso comercial gratis). Requiere PIXABAY_API_KEY."""
    key = os.environ.get("PIXABAY_API_KEY")
    if not key:
        return None
    r = requests.get("https://pixabay.com/api/videos/", headers=UA,
                     params={"key": key, "q": query[:100], "per_page": 10, "safesearch": "true"}, timeout=30)
    r.raise_for_status()
    for v in r.json().get("hits", []):
        if not (3 <= v.get("duration", 0) <= 60):
            continue
        vids = v.get("videos", {})
        f = next((vids[k] for k in ("medium", "large", "small") if vids.get(k, {}).get("url") and (vids[k].get("width") or 0) >= 960), None)
        if f:
            return {"url": f["url"], "ext": "mp4", "kind": "video", "author": v.get("user", "Pixabay"),
                    "license": "Licencia de contenido de Pixabay", "source": v.get("pageURL", "https://pixabay.com"), "provider": "Pixabay"}
    return None


def _commons(query, want_video=True):
    for ftype in (["video", "bitmap"] if want_video else ["bitmap"]):
        _params = {
            "action": "query", "format": "json", "generator": "search", "gsrnamespace": 6, "gsrlimit": 25,
            "gsrsearch": f"filetype:{ftype} {query}", "prop": "imageinfo",
            "iiprop": "url|size|mime|extmetadata", "iiurlwidth": 1920}
        r = _get(COMMONS, params=_params)
        js = r.json()
        for intento in range(3):   # Commons a veces responde "too busy": se espera y se reintenta
            if js.get("error", {}).get("code") not in ("cirrussearch-too-busy-error", "ratelimited", "maxlag"):
                break
            time.sleep(min(15 * 2 ** intento, 120))
            js = _get(COMMONS, params=_params).json()
        if "error" in js:   # que se vea en el registro
            raise RuntimeError(f"Commons respondio error {js['error'].get('code')}")
        pages = sorted(js.get("query", {}).get("pages", {}).values(), key=lambda p: p.get("index", 99))
        for p in pages:
            title = p.get("title", "")
            ii = (p.get("imageinfo") or [{}])[0]
            meta = ii.get("extmetadata", {})
            lic = _clean(meta.get("LicenseShortName", {}).get("value", ""))
            if not OK_LICENSES.match(lic) or BAD_WORDS.search(title):
                continue
            if ftype == "video":
                if ii.get("mime") not in ("video/webm", "video/ogg") or (ii.get("width") or 0) < 854 \
                        or (ii.get("size") or 0) > 150 * 1024 * 1024:
                    continue
                dur = float(meta.get("Duration", {}).get("value", 0) or ii.get("duration", 0) or 0)
                if dur and not (3 <= dur <= 300):
                    continue
                url, ext, kind = ii["url"], "webm", "video"
            else:
                if ii.get("mime") != "image/jpeg" or (ii.get("width") or 0) < 1600 or (ii.get("height") or 0) < 900:
                    continue
                url, ext, kind = ii.get("thumburl") or ii["url"], "jpg", "photo"
            return {"url": url, "ext": ext, "kind": kind, "author": _clean(meta.get("Artist", {}).get("value", "")) or "autor desconocido",
                    "license": lic, "source": ii.get("descriptionurl", ""), "provider": "Wikimedia Commons"}
    return None


def fetch(query: str) -> dict | None:
    """Devuelve {'path','kind','author','license','source','provider'} o None."""
    key = hashlib.sha1(query.lower().encode()).hexdigest()[:12]
    meta_path = os.path.join(_cache_dir(), key + ".json")
    if os.path.exists(meta_path):
        m = json.load(open(meta_path, encoding="utf-8"))
        if m.get("path") and os.path.exists(m["path"]):
            return m
        # un fallo anterior no se da por definitivo: se vuelve a buscar (quiza con otra fuente o consulta)
    info = None
    words = query.split()
    variants = [query] + ([" ".join(words[:2])] if len(words) > 2 else [])
    for q in variants:   # consulta completa y, si nada aparece, una mas corta (Commons falla con frases largas)
        for src in (_pexels, _pixabay, _commons):
            try:
                info = src(q)
            except Exception as e:  # sin red o API caida: se sigue sin medio
                print(f"[media] {src.__name__} fallo para '{q}': {e}")
                info = None
            if info:
                break
        if info:
            break
    if not info:
        json.dump({"query": query, "path": None}, open(meta_path, "w"))
        return None
    path = os.path.join(_cache_dir(), f"{key}.{info['ext']}")
    try:
        _download(info["url"], path)
        if info["kind"] == "video":   # normaliza a mp4 1920x1080, 30 fps, sin audio, max 20 s
            mp4 = os.path.join(_cache_dir(), f"{key}_n.mp4")
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", path, "-t", "20", "-an",
                            "-vf", "scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,fps=30",
                            "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", mp4], check=True)
            path = mp4
    except Exception as e:
        print(f"[media] descarga fallo para '{query}': {e}")
        json.dump({"query": query, "path": None}, open(meta_path, "w"))
        return None
    m = {"query": query, "path": path, **{k: info[k] for k in ("kind", "author", "license", "source", "provider")}}
    json.dump(m, open(meta_path, "w"), ensure_ascii=False)
    return m


def resolve(script) -> dict:
    """Resuelve el medio de cada escena con scene.media. Devuelve {scene_id: meta}."""
    out = {}
    for s in script.scenes:
        if getattr(s, "media", None):
            m = fetch(s.media)
            if m:
                out[s.id] = m
        if getattr(s, "media2", None):
            m = fetch(s.media2)
            if m:
                out[s.id + "#2"] = m
    pedidos = sum(1 for s in script.scenes if getattr(s, "media", None))
    ok = sum(1 for s in script.scenes if getattr(s, "media", None) and s.id in out)
    print(f"[media] clips encontrados: {ok} de {pedidos}")
    return out


class SinClips(RuntimeError):
    """La fuente de clips no respondio: el video se deja para otra ejecucion en vez de rechazarlo."""


def exigir(script, resolved):
    pedidos = [s.id for s in script.scenes if getattr(s, "media", None)]
    # los clips faltantes bajan la calidad visual: si falta mas del 30%, mejor esperar a otra ejecucion
    faltan = len(pedidos) - sum(1 for i in pedidos if i in resolved)
    if pedidos and faltan > max(1, int(len(pedidos) * 0.3)):
        raise SinClips(f"solo {sum(1 for i in pedidos if i in resolved)} de {len(pedidos)} clips")


def credits(resolved: dict) -> str:
    seen, lines = set(), []
    for m in resolved.values():
        k = m["source"]
        if k in seen:
            continue
        seen.add(k)
        lines.append(f"- {m['author']} ({m['license']}, {m['provider']}): {m['source']}")
    return ("Créditos de imágenes y clips:\n" + "\n".join(lines)) if lines else ""
