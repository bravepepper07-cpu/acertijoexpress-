"""Publicacion con la API oficial YouTube Data API v3 (OAuth 2.0).

- Autorizacion por 'flujo de dispositivo' (TV y dispositivos de entrada limitada): el codigo se
  escribe en google.com/device desde el celular. Ese flujo admite el permiso
  https://www.googleapis.com/auth/youtube (suficiente para subir, miniaturas y listas).
- El token se guarda cifrado; nunca en el codigo ni en los registros.
- Proyectos de API no verificados (creados despues del 28-jul-2020): YouTube deja los videos
  subidos como privados hasta aprobar la auditoria. El sistema NO intenta evadirlo.
- Idempotencia: cada video tiene una clave unica; si ya se subio, no se vuelve a subir.
- Interruptor de emergencia: archivo KILL_SWITCH, variable YTF_KILL=1 o ajuste en la BD.
"""
from __future__ import annotations
import base64
import hashlib
import json
import os
import time

from .db import DB, now

# El flujo por codigo (device flow) solo admite youtube / youtube.readonly: YouTube Analytics
# (retencion, CTR, ingresos) necesitaria otro tipo de conexion. Ver ytf/stats.py.
SCOPES = ["https://www.googleapis.com/auth/youtube"]
DEVICE_CODE_URL = "https://oauth2.googleapis.com/device/code"
TOKEN_URL = "https://oauth2.googleapis.com/token"


class PublishingBlocked(Exception):
    pass


# ------------------------------------------------------------------ interruptor de emergencia
def kill_switch_active(db: DB | None, root: str) -> bool:
    if os.environ.get("YTF_KILL", "0") == "1":
        return True
    if os.path.exists(os.path.join(root, "KILL_SWITCH")):
        return True
    return bool(db and db.get_setting("kill_switch", False))


# ------------------------------------------------------------------ token cifrado
def _fernet(passphrase: str):
    from cryptography.fernet import Fernet
    key = base64.urlsafe_b64encode(hashlib.sha256(("ytf-v1:" + passphrase).encode()).digest())
    return Fernet(key)


def _token_fernet(passphrase):
    """Con YTF_MASTER_KEY (repo publico) se usa la llave maestra derivada con scrypt."""
    if passphrase is None and os.environ.get("YTF_MASTER_KEY"):
        from .vault import master_fernet
        return master_fernet()
    return _fernet(passphrase or os.environ.get("YTF_VAULT_KEY", ""))


def save_token(path: str, token: dict, passphrase: str | None = None):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(_token_fernet(passphrase).encrypt(json.dumps(token).encode()))


def load_token(path: str, passphrase: str | None = None) -> dict:
    with open(path, "rb") as f:
        return json.loads(_token_fernet(passphrase).decrypt(f.read()))


# ------------------------------------------------------------------ flujo de dispositivo
def device_flow(client_id: str, client_secret: str, announce=print, http=None) -> dict:
    import requests
    http = http or requests
    r = http.post(DEVICE_CODE_URL, data={"client_id": client_id, "scope": " ".join(SCOPES)}, timeout=30)
    r.raise_for_status()
    d = r.json()
    announce(f"Abre {d['verification_url']} en tu celular y escribe el codigo: {d['user_code']}")
    print(f"::notice title=Codigo para conectar YouTube::{d['verification_url']}  codigo: {d['user_code']}", flush=True)
    interval = d.get("interval", 5)
    deadline = time.time() + d.get("expires_in", 1800)
    while time.time() < deadline:
        time.sleep(interval)
        t = http.post(TOKEN_URL, data={"client_id": client_id, "client_secret": client_secret,
                                       "device_code": d["device_code"],
                                       "grant_type": "urn:ietf:params:oauth:grant-type:device_code"}, timeout=30)
        js = t.json()
        if "refresh_token" in js:
            return {"refresh_token": js["refresh_token"], "client_id": client_id, "client_secret": client_secret,
                    "scopes": SCOPES, "created_at": now()}
        if js.get("error") == "slow_down":
            interval += 5
        elif js.get("error") not in ("authorization_pending",):
            raise RuntimeError(f"autorizacion fallida: {js.get('error')}")
    raise TimeoutError("el codigo expiro sin autorizacion")


def youtube_client(token: dict):
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    creds = Credentials(None, refresh_token=token["refresh_token"], token_uri=TOKEN_URL,
                        client_id=token["client_id"], client_secret=token["client_secret"], scopes=token["scopes"])
    return build("youtube", "v3", credentials=creds, cache_discovery=False)


# ------------------------------------------------------------------ subida
def idempotency_key(video_path: str, video_id: str) -> str:
    h = hashlib.sha256()
    with open(video_path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return f"{video_id}:{h.hexdigest()[:16]}"


_CANAL = None


def titulos_en_canal(yt) -> dict:
    """Titulo -> id de los ultimos videos del canal (incluye privados). Evita subir dos veces el mismo video
    aunque la base de datos no se haya guardado (Diego, 2026-12-09: 'no tienes que duplicarlos')."""
    global _CANAL
    if _CANAL is None or _CANAL.get("__yt") is not yt:
        _CANAL = {"__yt": yt}
        if not hasattr(yt, "channels"):
            return _CANAL
        ch = yt.channels().list(part="contentDetails", mine=True).execute()["items"][0]
        pl = ch["contentDetails"]["relatedPlaylists"]["uploads"]
        tok = None
        for _ in range(4):   # hasta 200 videos recientes
            r = yt.playlistItems().list(part="snippet", playlistId=pl, maxResults=50, pageToken=tok).execute()
            for it in r.get("items", []):
                _CANAL[it["snippet"]["title"].strip().lower()] = it["snippet"]["resourceId"]["videoId"]
            tok = r.get("nextPageToken")
            if not tok:
                break
    return _CANAL



def limpiar_descripcion(texto, max_bytes=4800):
    """YouTube rechaza descripciones con < o > o de mas de 5000 bytes (no caracteres)."""
    t = (texto or "").replace("<", "").replace(">", "").replace("\r", "")
    b = t.encode("utf-8")
    if len(b) > max_bytes:
        t = b[:max_bytes].decode("utf-8", "ignore")
        t = t[:t.rfind("\n")] if "\n" in t[-400:] else t
    return t.strip()


def limpiar_titulo(texto):
    return (texto or "").replace("<", "").replace(">", "").strip()[:100]


def upload(db: DB, yt, root: str, video_id: str, video_path: str, meta: dict, thumb_path: str | None,
           publish_at: str | None, made_for_kids: bool, synthetic: bool, privacy="private", max_retries=5,
           sleep=time.sleep) -> dict:
    if kill_switch_active(db, root):
        raise PublishingBlocked("interruptor de emergencia activo: no se publica nada")
    key = idempotency_key(video_path, video_id)
    with db.conn() as c:
        row = c.execute("SELECT * FROM publications WHERE idempotency_key=?", (key,)).fetchone()
        if row and row["youtube_id"]:
            return {"status": "ya_publicado", "youtube_id": row["youtube_id"]}
        if not row:
            c.execute("INSERT INTO publications(video_id,idempotency_key,status,privacy,publish_at,updated_at) VALUES(?,?,?,?,?,?)",
                      (video_id, key, "pendiente", privacy, publish_at, now()))
    from googleapiclient.http import MediaFileUpload
    from googleapiclient.errors import HttpError
    ya = titulos_en_canal(yt).get(meta["title"].strip().lower())
    if ya:
        with db.conn() as c:
            c.execute("UPDATE publications SET youtube_id=?,status=?,updated_at=? WHERE idempotency_key=?",
                      (ya, "ya_en_canal", now(), key))
        db.log("publish", f"{video_id} ya estaba en el canal como {ya}: no se sube otra vez")
        return {"status": "ya_en_canal", "youtube_id": ya}
    status = {"privacyStatus": privacy, "selfDeclaredMadeForKids": made_for_kids,
              "containsSyntheticMedia": synthetic}
    if publish_at:
        status["privacyStatus"] = "private"   # publishAt exige privado; YouTube lo hace publico a la hora
        status["publishAt"] = publish_at
    body = {"snippet": {"title": limpiar_titulo(meta["title"]), "description": limpiar_descripcion(meta["description"]), "tags": meta["tags"],
                        "categoryId": meta["category_id"], "defaultLanguage": meta["default_language"],
                        "defaultAudioLanguage": meta["default_audio_language"]},
            "status": status}
    media = MediaFileUpload(video_path, mimetype="video/mp4", chunksize=8 * 1024 * 1024, resumable=True)
    req = yt.videos().insert(part="snippet,status", body=body, media_body=media)
    response, attempt = None, 0
    while response is None:
        try:
            _, response = req.next_chunk()
        except HttpError as e:
            attempt += 1
            code = getattr(e, "status_code", None) or e.resp.status
            with db.conn() as c:
                c.execute("UPDATE publications SET attempts=attempts+1,last_error=?,updated_at=? WHERE idempotency_key=?",
                          (f"HTTP {code}", now(), key))
            if code in (500, 502, 503, 504) and attempt <= max_retries:
                sleep(min(60, 2 ** attempt))
                continue
            raise
    yid = response["id"]
    titulos_en_canal(yt)[meta["title"].strip().lower()] = yid
    with db.conn() as c:
        c.execute("UPDATE publications SET youtube_id=?,status=?,updated_at=? WHERE idempotency_key=?",
                  (yid, "subido", now(), key))
    db.log("publish", f"{video_id} subido como {yid} ({status['privacyStatus']}, publishAt={publish_at})")
    result = {"status": "subido", "youtube_id": yid, "upload_status": response.get("status", {})}
    if thumb_path:
        try:
            yt.thumbnails().set(videoId=yid, media_body=MediaFileUpload(thumb_path, mimetype="image/jpeg")).execute()
            result["thumbnail"] = "ok"
        except HttpError as e:
            # Requiere canal verificado (funciones intermedias). Se registra, no se oculta.
            result["thumbnail"] = f"error HTTP {e.resp.status}: verifica tu canal para miniaturas personalizadas"
    return result


def processing_status(yt, youtube_id: str) -> dict:
    r = yt.videos().list(part="status,processingDetails", id=youtube_id).execute()
    items = r.get("items", [])
    return items[0] if items else {}
