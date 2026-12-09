"""Narracion local y gratuita. Dos motores:
- Kokoro (Apache-2.0): voces ef_dora, em_alex, em_santa.
- Piper (voces con acento mexicano/latino): 'piper:es_MX-claude-high', 'piper:es_MX-ald-medium',
  'piper:es_AR-daniela-high'. Licencias en docs/LICENCIAS.md.
Los modelos se descargan de releases publicos en GitHub (scripts/download_models.sh).
- Chatterbox Multilingual (MIT, Resemble AI): 'chatterbox:es'. Es la voz "A" que eligio Diego
  (2026-12-08) para TODOS los videos. Suena humana; va sin procesado extra.
Kokoro/Piper pasan por un procesado 'calido' (EQ, compresion suave y ambiente ligero)."""
from __future__ import annotations
import os
import re
import numpy as np

SR = 24000
_MODEL = None


def _model():
    global _MODEL
    if _MODEL is None:
        from kokoro_onnx import Kokoro
        d = _models_dir()
        onnx = os.path.join(d, "kokoro-v1.0.onnx")
        if not os.path.exists(onnx):
            onnx = os.path.join(d, "kokoro-v1.0.int8.onnx")
        _MODEL = Kokoro(onnx, os.path.join(d, "voices-v1.0.bin"))
    return _MODEL


def normalize_es(text: str) -> str:
    """Ajustes de pronunciacion para el motor TTS."""
    t = text.replace("·", ",").replace("—", ", ").replace("…", "...")
    t = re.sub(r"\b(\d{1,2}):(\d{2})\b", lambda m: f"{int(m.group(1))} y {int(m.group(2))}" if m.group(2) != "00" else f"{int(m.group(1))} en punto", t)
    return t


WARM = ("highpass=f=70,equalizer=f=180:t=q:w=1:g=2,equalizer=f=3200:t=q:w=1.2:g=2.5,"
        "equalizer=f=7000:t=q:w=2:g=-2,acompressor=threshold=-20dB:ratio=3:attack=8:release=120:makeup=3,"
        "aecho=0.85:0.5:28|52:0.10|0.06")
_PIPER = {}


def _models_dir():
    return os.environ.get("YTF_MODELS", os.path.join(os.path.dirname(__file__), "..", "models"))


def _piper(name):
    if name not in _PIPER:
        from piper import PiperVoice
        d = _models_dir()
        cands = [os.path.join(d, f"vits-piper-{name}", f"{name}.onnx"), os.path.join(d, f"{name}.onnx")]
        _PIPER[name] = PiperVoice.load(next(c for c in cands if os.path.exists(c)))
    return _PIPER[name]


def _piper_synth(name, text, speed):
    import io, wave
    import soundfile as sf
    from piper import SynthesisConfig
    v = _piper(name)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        v.synthesize_wav(text, w, syn_config=SynthesisConfig(length_scale=1 / speed, noise_scale=0.7, noise_w_scale=0.85))
    buf.seek(0)
    a, sr = sf.read(buf, dtype="float32")
    if sr != SR:
        from scipy.signal import resample_poly
        from math import gcd
        g = gcd(sr, SR)
        a = resample_poly(a, SR // g, sr // g).astype(np.float32)
    return a


def warm(a: np.ndarray) -> np.ndarray:
    """Aplica el procesado calido con ffmpeg (entrada/salida float32 mono a SR)."""
    import subprocess
    if len(a) == 0:
        return a
    r = subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", "-",
                        "-af", WARM, "-f", "f32le", "-ar", str(SR), "-ac", "1", "-"], input=a.astype(np.float32).tobytes(),
                       capture_output=True, check=True)
    return np.frombuffer(r.stdout, dtype=np.float32).copy()


DEFAULT_VOICE = "chatterbox:es"
_CB = None


def _chatterbox():
    global _CB
    if _CB is None:
        import torch
        from chatterbox.mtl_tts import ChatterboxMultilingualTTS
        torch.set_num_threads(os.cpu_count() or 2)
        _CB = ChatterboxMultilingualTTS.from_pretrained(device="cpu")
    return _CB


_ASR = None
MAX_TRIES = 8          # intentos por frase antes de quedarse con el mejor (en paralelo sale barato)
MAX_ERR = 0.10         # proporcion maxima de palabras distintas al guion
CHECK_VERSION = "v2"   # cambia la clave de la cache de voz cuando cambia el control


def _asr():
    """Transcriptor local (faster-whisper, MIT) para comprobar que la voz dijo exactamente el guion."""
    global _ASR
    if _ASR is None:
        try:
            from faster_whisper import WhisperModel
            _ASR = WhisperModel(os.environ.get("YTF_ASR_MODEL", "small"), device="cpu", compute_type="int8")
        except Exception as e:   # sin transcriptor no hay control: el video NO se produce (Diego, 2026-12-09)
            raise RuntimeError(f"sin transcriptor para revisar la voz: {type(e).__name__}") from e
    return _ASR


def _words(t):
    import unicodedata
    t = unicodedata.normalize("NFD", t.lower())
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    out = []
    for w in re.sub(r"[^a-z0-9ñ ]+", " ", t).split():
        if w.isdigit() and int(w) < 1_000_000:   # el transcriptor escribe "28" donde el guion dice "veintiocho"
            out += numero_es(int(w)).split()
            continue
        out.append(w)
    return out


_U = "cero uno dos tres cuatro cinco seis siete ocho nueve diez once doce trece catorce quince dieciseis diecisiete dieciocho diecinueve veinte".split()
_V = {21: "veintiuno", 22: "veintidos", 23: "veintitres", 24: "veinticuatro", 25: "veinticinco", 26: "veintiseis",
      27: "veintisiete", 28: "veintiocho", 29: "veintinueve"}
_D = {30: "treinta", 40: "cuarenta", 50: "cincuenta", 60: "sesenta", 70: "setenta", 80: "ochenta", 90: "noventa"}
_C = {100: "ciento", 200: "doscientos", 300: "trescientos", 400: "cuatrocientos", 500: "quinientos",
      600: "seiscientos", 700: "setecientos", 800: "ochocientos", 900: "novecientos"}


def numero_es(n: int) -> str:
    """Numero entero (0 a 999 999) en palabras, sin acentos, para comparar transcripciones."""
    if n <= 20:
        return _U[n]
    if n < 30:
        return _V[n]
    if n < 100:
        d, u = n // 10 * 10, n % 10
        return _D[d] + ("" if not u else " y " + _U[u])
    if n < 1000:
        if n == 100:
            return "cien"
        c, r = n // 100 * 100, n % 100
        return _C[c] + ("" if not r else " " + numero_es(r))
    m, r = divmod(n, 1000)
    head = "mil" if m == 1 else re.sub(r"uno$", "un", numero_es(m)) + " mil"
    return head + ("" if not r else " " + numero_es(r))


def word_error(ref: str, hyp: str) -> float:
    """Distancia de edicion por palabras / palabras del guion (0 = identico)."""
    r, h = _words(ref), _words(hyp)
    if not r:
        return 0.0 if not h else 1.0
    prev = list(range(len(h) + 1))
    for i in range(1, len(r) + 1):
        cur = [i] + [0] * len(h)
        for j in range(1, len(h) + 1):
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (r[i - 1] != h[j - 1]))
        prev = cur
    return prev[-1] / len(r)


def _transcribe(a):
    """Devuelve [(palabra_normalizada, inicio_s, fin_s)] del audio a 24 kHz."""
    asr = _asr()
    from scipy.signal import resample_poly
    a16 = resample_poly(a, 2, 3).astype(np.float32)   # 24 kHz -> 16 kHz
    segs, _ = asr.transcribe(a16, language="es", beam_size=5, vad_filter=False,
                             condition_on_previous_text=False, word_timestamps=True)
    out = []
    for sg in segs:
        for w in (sg.words or []):
            for n in _words(w.word):
                out.append((n, float(w.start), float(w.end)))
    return out


def _align(ref, hyp):
    """Alinea palabras (distancia de edicion). Devuelve (errores, insertadas_en_medio, indice_hyp_del_ultimo_acierto_final)."""
    n, m = len(ref), len(hyp)
    D = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(n + 1):
        D[i][0] = i
    for j in range(m + 1):
        D[0][j] = j
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            D[i][j] = min(D[i - 1][j] + 1, D[i][j - 1] + 1, D[i - 1][j - 1] + (ref[i - 1] != hyp[j - 1]))
    # el final del guion puede quedar antes del final de la transcripcion: lo que sobra al final es "cola"
    jbest = min(range(m + 1), key=lambda j: (D[n][j] + 0, -j)) if m else 0
    # recorrido hacia atras para saber cual palabra de hyp corresponde a la ultima del guion
    i, j, last_hit, ins = n, jbest, None, 0
    while i > 0 and j > 0:
        if D[i][j] == D[i - 1][j - 1] + (ref[i - 1] != hyp[j - 1]):
            if ref[i - 1] == hyp[j - 1] and last_hit is None:
                last_hit = j - 1
            i, j = i - 1, j - 1
        elif D[i][j] == D[i][j - 1] + 1:
            ins += 1
            j -= 1
        else:
            i -= 1
    ins += j
    return D[n][jbest], ins, last_hit, m - jbest


def _cut_after(a, t_end):
    """Corta en el primer silencio despues del final de la ultima palabra correcta (max. 0.45 s despues)."""
    sr = SR
    i0, i1 = int(max(0.0, t_end - 0.05) * sr), int((t_end + 0.45) * sr)
    win = int(0.04 * sr)
    cut = min(len(a), int((t_end + 0.2) * sr))
    for k in range(i0, min(i1, len(a) - win), int(0.01 * sr)):
        if np.sqrt(np.mean(a[k:k + win] ** 2)) < 0.012:
            cut = k + win // 2
            break
    b = a[:cut].copy()
    f = min(len(b), int(0.03 * sr))
    if f:
        b[-f:] *= np.linspace(1, 0, f, dtype=np.float32)
    return b


def check_phrase(text, a):
    """Revisa una frase: devuelve (ok, error, audio_recortado, motivo)."""
    ref = _words(text)
    hw = _transcribe(_trim(a))
    hyp = [w for w, _, _ in hw]
    if not ref:
        return True, 0.0, a, ""
    err, ins, last_hit, tail = _align(ref, hyp)
    rate = err / len(ref)
    motivo = ""
    t = _trim(a)
    if last_hit is not None and hyp[last_hit] == ref[-1]:
        t = _cut_after(t, hw[last_hit][2])          # quita cualquier balbuceo despues de la ultima palabra
        if tail:
            rate = (err) / len(ref)                     # la cola ya se recorto; no cuenta
    else:
        motivo = "final distinto"
    if ins - tail >= 1:
        motivo = motivo or "palabras agregadas"
    # balbuceo que el transcriptor no escribe: la duracion delata (la voz dice ~3.6 palabras/s)
    dur = len(_trim(t)) / SR
    esperado = len(ref) / 3.6
    if dur > esperado * 1.6 + 0.9:
        motivo = motivo or "audio demasiado largo"
    ok = rate <= MAX_ERR and not motivo
    return ok, rate, t, motivo


def _chatterbox_once(m, lang, text, seed, temperature):
    import torch
    torch.manual_seed(seed)
    with torch.inference_mode():
        return m.generate(text, language_id=lang, temperature=temperature,
                          cfg_weight=0.5, exaggeration=0.5).squeeze().cpu().numpy().astype(np.float32)


def _chatterbox_synth(lang, text, speed):
    """Genera la frase y la escucha con el transcriptor (Diego, 2026-12-09: la voz agregaba palabras raras).
    Se corta todo lo que venga despues de la ultima palabra del guion, y se repite con otra semilla y
    temperatura mas baja si hay palabras distintas, agregadas o audio sobrante."""
    import hashlib
    m = _chatterbox()
    base = int(hashlib.sha1(text.encode()).hexdigest()[:8], 16)
    best = None
    for k in range(MAX_TRIES):
        try:
            a = _chatterbox_once(m, lang, text, base + k * 7919, 0.8 if k == 0 else max(0.4, 0.7 - 0.05 * k))
        except (IndexError, RuntimeError) as e:   # falla interna del modelo en algunas semillas: se prueba otra
            STATS.setdefault("motivos", []).append(f"fallo del modelo: {type(e).__name__}")
            continue
        a = _resample(a, m.sr)
        ok, rate, cut, motivo = check_phrase(text, a)
        score = rate + (1.0 if motivo else 0.0)
        if best is None or score < best[0]:
            best = (score, cut, motivo)
        if ok:
            break
    if best is None:
        raise RuntimeError("el modelo de voz fallo en todos los intentos de una frase")
    STATS["frases"] += 1
    STATS["reintentos"] += k
    if best[0] > MAX_ERR:
        STATS["dudosas"].append(round(best[0], 2))
        STATS.setdefault("motivos", []).append(best[2] or "palabras distintas")
    a = best[1]
    return _tempo(a, speed) if abs(speed - 1.0) > 0.01 else a


STATS = {"frases": 0, "reintentos": 0, "dudosas": []}


def _resample(a, sr):
    if sr == SR:
        return a
    from math import gcd
    from scipy.signal import resample_poly
    g = gcd(sr, SR)
    return resample_poly(a, SR // g, sr // g).astype(np.float32)


def _tempo(a, speed):
    """Cambia la velocidad sin cambiar el tono (ffmpeg atempo)."""
    import subprocess
    r = subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", "-",
                        "-af", f"atempo={speed:.3f}", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-"],
                       input=a.astype(np.float32).tobytes(), capture_output=True, check=True)
    return np.frombuffer(r.stdout, dtype=np.float32).copy()


def synth(text: str, voice: str = DEFAULT_VOICE, speed: float = 1.0, processing: bool = True) -> np.ndarray:
    if not text.strip():
        return np.zeros(0, dtype=np.float32)
    a = _synth_raw(text, voice, speed)
    return warm(a) if processing and not voice.startswith("chatterbox:") else a


def _synth_raw(text, voice, speed):
    if voice.startswith("chatterbox:"):
        engine = lambda p: _chatterbox_synth(voice.split(":", 1)[1], p, speed)
    elif voice.startswith("piper:"):
        engine = lambda p: _piper_synth(voice.split(":", 1)[1], p, speed)
    else:
        k = _model()
        def engine(p):
            a, sr = k.create(p, voice=voice, speed=speed, lang="es")
            assert sr == SR
            return np.asarray(a, dtype=np.float32)
    # sintetiza por oraciones para pausas naturales
    parts = [p.strip() for p in re.split(r"(?<=[.!?¿¡])\s+(?=[A-ZÁÉÍÓÚÑ¿¡\"“])", normalize_es(text)) if p.strip()]
    out = []
    for p in parts:
        a = _trim(engine(p))
        out.append(a)
        pause = 0.38 if p.endswith(("?", "!")) else 0.3
        out.append(np.zeros(int(SR * pause), dtype=np.float32))
    return np.concatenate(out[:-1]) if out else np.zeros(0, dtype=np.float32)


def _trim(a, thr=0.01):
    idx = np.where(np.abs(a) > thr)[0]
    if len(idx) == 0:
        return a
    s, e = max(0, idx[0] - int(0.02 * SR)), min(len(a), idx[-1] + int(0.05 * SR))
    return a[s:e]
