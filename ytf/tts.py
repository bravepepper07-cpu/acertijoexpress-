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


def _chatterbox_synth(lang, text, speed):
    import hashlib
    import torch
    m = _chatterbox()
    # semilla fija por frase: el mismo texto siempre suena igual (reproducible)
    torch.manual_seed(int(hashlib.sha1(text.encode()).hexdigest()[:8], 16))
    with torch.inference_mode():
        a = m.generate(text, language_id=lang).squeeze().cpu().numpy().astype(np.float32)
    a = _resample(a, m.sr)
    return _tempo(a, speed) if abs(speed - 1.0) > 0.01 else a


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
