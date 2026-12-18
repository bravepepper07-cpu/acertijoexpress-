"""Lista las vistas reales de los videos PUBLICOS del canal (YouTube Data API), del mas nuevo al mas viejo.
Solo imprime datos que ya son publicos en YouTube: fecha, tipo, duracion, vistas, me gusta y titulo.
Uso (en Actions, tras `python -m ytf.vault unlock`): python scripts/vistas.py"""
import os, re, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from ytf.publish import load_token, youtube_client

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def segundos(iso):
    m = re.match(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso or "")
    h, mi, s = (int(x or 0) for x in m.groups()) if m else (0, 0, 0)
    return h * 3600 + mi * 60 + s


yt = youtube_client(load_token(os.path.join(ROOT, "data", "secrets", "token.enc")))
up = yt.channels().list(part="contentDetails", mine=True).execute()["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
ids, tok = [], None
while True:
    r = yt.playlistItems().list(part="contentDetails", playlistId=up, maxResults=50, pageToken=tok).execute()
    ids += [i["contentDetails"]["videoId"] for i in r["items"]]
    tok = r.get("nextPageToken")
    if not tok:
        break
filas = []
for i in range(0, len(ids), 50):
    for it in yt.videos().list(part="snippet,statistics,contentDetails,status", id=",".join(ids[i:i + 50])).execute()["items"]:
        if it["status"].get("privacyStatus") != "public":
            continue
        d = segundos(it["contentDetails"]["duration"])
        st = it["statistics"]
        filas.append((it["snippet"]["publishedAt"][:16], "SHORT" if d <= 180 else "LARGO", d,
                      int(st.get("viewCount", 0)), int(st.get("likeCount", 0)), it["id"], it["snippet"]["title"]))
filas.sort(reverse=True)
print(f"videos subidos: {len(ids)}; publicos: {len(filas)}")
for f in filas:
    print("\t".join(str(x) for x in f))
