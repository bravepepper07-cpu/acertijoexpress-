"""Control de originalidad. Compara cada guion nuevo contra todo lo producido antes en:
1) texto (TF-IDF de n-gramas de caracteres + palabras, coseno),
2) estructura (mecanicas + secuencia de layouts),
3) respuestas (no repetir la misma respuesta/acertijo).
Si supera umbrales, el guion se bloquea para reescritura sustancial o descarte.
Cambiar colores, nombres o numeros NO baja la similitud estructural: esa es la idea."""
from __future__ import annotations
import json
import math
import re
import unicodedata
from collections import Counter

from .schema import VideoScript

TEXT_MAX = 0.55
STRUCT_MAX = 0.85
COMBINED_MAX = 0.62


def _norm(s):
    s = unicodedata.normalize("NFD", s.lower())
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9ñ ]+", " ", s)


STOP = set("el la los las un una unos unas de del y o a en que es por con para se su sus al lo le no si mas pero como ya fue era muy esta este estos estas eso".split())


def _features(text):
    t = _norm(text)
    words = [w for w in t.split() if w not in STOP and len(w) > 2]
    f = Counter(words)
    f.update(Counter(" ".join(words[i:i + 2]) for i in range(len(words) - 1)))
    compact = " ".join(words)
    f.update(Counter("#" + compact[i:i + 5] for i in range(0, max(0, len(compact) - 4), 2)))
    return f


def _cos(a: Counter, b: Counter, idf=None):
    idf = idf or {}
    dot = sum(a[k] * b[k] * idf.get(k, 1.0) ** 2 for k in a.keys() & b.keys())
    na = math.sqrt(sum((v * idf.get(k, 1.0)) ** 2 for k, v in a.items()))
    nb = math.sqrt(sum((v * idf.get(k, 1.0)) ** 2 for k, v in b.items()))
    return dot / (na * nb) if na and nb else 0.0


def structure_signature(s: VideoScript):
    return {"mechanics": sorted(_norm(m).strip() for m in s.concept.mechanics),
            "layouts": [sc.layout for sc in s.scenes],
            "answers": sorted(_norm(v.answer).strip() for v in s.verifications)}


def _jaccard(a, b):
    a, b = set(a), set(b)
    return len(a & b) / len(a | b) if a | b else 0.0


def _seq_sim(a, b):
    # similitud de secuencias de layouts por LCS
    n, m = len(a), len(b)
    dp = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(n):
        for j in range(m):
            dp[i + 1][j + 1] = dp[i][j] + 1 if a[i] == b[j] else max(dp[i][j + 1], dp[i + 1][j])
    return 2 * dp[n][m] / (n + m) if n + m else 0.0


def check(script: VideoScript, corpus: list[dict]) -> dict:
    mine = _features(script.full_text())
    sig = structure_signature(script)
    docs = []
    for row in corpus:
        other = VideoScript.model_validate_json(row["json"])
        docs.append((other, _features(other.full_text())))
    df = Counter()
    for _, f in docs + [(None, mine)]:
        df.update(set(f))
    N = len(docs) + 1
    idf = {k: math.log((N + 1) / (v + 0.5)) + 1 for k, v in df.items()}
    worst = {"id": None, "combined": 0.0}
    rows = []
    for other, f in docs:
        osig = structure_signature(other)
        text = _cos(mine, f, idf)
        struct = 0.5 * _jaccard(sig["mechanics"], osig["mechanics"]) + 0.5 * _seq_sim(sig["layouts"], osig["layouts"])
        ans = _jaccard(sig["answers"], osig["answers"])
        combined = 0.45 * text + 0.35 * struct + 0.20 * ans
        r = {"id": other.id, "texto": round(text, 3), "estructura": round(struct, 3), "respuestas": round(ans, 3),
             "combinada": round(combined, 3)}
        rows.append(r)
        if combined > worst["combined"]:
            worst = {"id": other.id, "combined": combined}
    reasons = []
    for r in rows:
        if r["texto"] > TEXT_MAX:
            reasons.append(f"texto demasiado parecido a {r['id']} ({r['texto']})")
        if r["estructura"] > STRUCT_MAX and r["texto"] > 0.35:
            reasons.append(f"misma estructura y contenido similar a {r['id']}")
        if r["respuestas"] > 0.5:
            reasons.append(f"repite respuestas/acertijos de {r['id']}")
        if r["combinada"] > COMBINED_MAX:
            reasons.append(f"similitud combinada alta con {r['id']} ({r['combinada']})")
    status = "original" if not reasons else "demasiado_similar"
    return {"status": status, "reasons": reasons, "comparisons": sorted(rows, key=lambda r: -r["combinada"])[:5],
            "compared_against": len(rows), "fingerprint": json.dumps(sig, ensure_ascii=False)}
