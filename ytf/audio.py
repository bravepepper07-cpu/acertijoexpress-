"""Musica y efectos 100% sintetizados por el sistema (sin derechos de terceros),
mezcla con ducking bajo la voz, limitador y normalizacion final con loudnorm (ffmpeg)."""
from __future__ import annotations
import numpy as np

SR = 48000


def _env(n, a=0.01, r=0.3):
    t = np.arange(n) / SR
    e = np.minimum(1, t / max(a, 1e-4)) * np.exp(-t / max(r, 1e-4))
    return e


def _tone(freq, dur, kind="sine", a=0.01, r=0.4, vol=1.0):
    n = int(dur * SR)
    t = np.arange(n) / SR
    if kind == "pluck":
        w = np.sin(2 * np.pi * freq * t) + 0.35 * np.sin(4 * np.pi * freq * t) + 0.12 * np.sin(6 * np.pi * freq * t)
    elif kind == "bell":
        w = np.sin(2 * np.pi * freq * t) + 0.5 * np.sin(2 * np.pi * freq * 2.76 * t) + 0.25 * np.sin(2 * np.pi * freq * 5.4 * t)
    elif kind == "pad":
        w = sum(np.sin(2 * np.pi * freq * (1 + d) * t) for d in (-0.003, 0, 0.004)) / 3
    else:
        w = np.sin(2 * np.pi * freq * t)
    return (w * _env(n, a, r) * vol).astype(np.float32)


def _lowpass(x, alpha=0.08):
    y = np.empty_like(x)
    acc = 0.0
    # filtro de un polo vectorizado por bloques
    from scipy.signal import lfilter  # type: ignore
    return lfilter([alpha], [1, alpha - 1], x).astype(np.float32)


def _add(out, s, a):
    if s >= len(out) or len(a) == 0:
        return
    e = min(len(out), s + len(a))
    out[s:e] += a[: e - s]


def sfx(name: str) -> np.ndarray:
    rng = np.random.default_rng(len(name))
    if name == "whoosh":
        n = int(0.45 * SR)
        noise = rng.normal(0, 1, n).astype(np.float32)
        t = np.linspace(0, 1, n)
        env = np.sin(np.pi * t) ** 2
        y = _lowpass(noise, 0.05) * 3.0 * env
        return (y * 0.35).astype(np.float32)
    if name == "pop":
        n = int(0.12 * SR)
        t = np.arange(n) / SR
        f = 900 * np.exp(-t * 18) + 300
        return (np.sin(2 * np.pi * np.cumsum(f) / SR) * _env(n, 0.002, 0.04) * 0.5).astype(np.float32)
    if name == "tick":
        return _tone(1800, 0.05, a=0.001, r=0.012, vol=0.45) + _tone(900, 0.05, a=0.001, r=0.02, vol=0.25)
    if name == "type":
        n = int(0.04 * SR)
        return (rng.normal(0, 1, n) * _env(n, 0.001, 0.008) * 0.3).astype(np.float32)
    if name == "ding":
        return (_tone(1046.5, 1.6, "bell", r=0.5, vol=0.35) + _tone(1568, 1.6, "bell", r=0.4, vol=0.2)).astype(np.float32)
    if name == "sting":
        out = np.zeros(int(1.4 * SR), dtype=np.float32)
        for f in (146.8, 174.6, 207.7, 293.7):
            out += _tone(f, 1.4, "pluck", a=0.005, r=0.6, vol=0.22)
        return out
    raise ValueError(name)


def music_bed(mood: str, dur: float, seed: int = 0) -> np.ndarray:
    """Pista de fondo original generada por algoritmo (progresion + arpegio + pad)."""
    n = int(dur * SR) + SR
    out = np.zeros(n, dtype=np.float32)
    if mood == "none":
        return out[: int(dur * SR)]
    rng = np.random.default_rng(seed)
    if mood == "tension":
        bpm, roots, scale = 84, [110.0, 98.0, 87.31, 98.0], [0, 3, 7, 10, 12]
    else:
        bpm, roots, scale = 104, [130.81, 174.61, 196.0, 220.0], [0, 4, 7, 12, 16]
    beat = 60 / bpm
    bar = beat * 4
    t = 0.0
    i = 0
    while t < dur + bar:
        root = roots[i % len(roots)]
        s = int(t * SR)
        pad = sum(_tone(root * 2 ** (k / 12), bar * 1.05, "pad", a=0.6, r=bar, vol=0.06) for k in scale[:3])
        _add(out, s, pad)
        bass = _tone(root / 2, beat * 0.9, "pluck", a=0.005, r=0.25, vol=0.16)
        for b in range(4):
            bs = int((t + b * beat) * SR)
            if mood == "tension" and b % 2:
                continue
            _add(out, bs, bass)
        for st in range(8):
            if rng.random() < (0.45 if mood == "tension" else 0.7):
                f = root * 2 * 2 ** (scale[rng.integers(len(scale))] / 12)
                nt = _tone(f, beat, "pluck", a=0.004, r=0.18, vol=0.05)
                ps = int((t + st * beat / 2) * SR)
                _add(out, ps, nt)
        t += bar
        i += 1
    return out[: int(dur * SR)]


def resample(x: np.ndarray, sr_in: int, sr_out: int = SR) -> np.ndarray:
    if sr_in == sr_out or len(x) == 0:
        return x.astype(np.float32)
    from scipy.signal import resample_poly  # type: ignore
    from math import gcd
    g = gcd(sr_in, sr_out)
    return resample_poly(x, sr_out // g, sr_in // g).astype(np.float32)


def mix(total_dur, voice_events, sfx_events, music_segments):
    """voice_events: [(t, samples)], sfx_events: [(t, name)], music_segments: [(t0, t1, mood)]."""
    n = int(total_dur * SR) + 1
    voice = np.zeros(n, np.float32)
    fx = np.zeros(n, np.float32)
    mus = np.zeros(n, np.float32)
    for t, a in voice_events:
        _add(voice, int(t * SR), a)
    for t, name in sfx_events:
        _add(fx, int(t * SR), sfx(name))
    for k, (t0, t1, mood) in enumerate(music_segments):
        seg = music_bed(mood, t1 - t0, seed=k)
        s = int(t0 * SR); e = min(n, s + len(seg))
        fade = int(0.6 * SR)
        if len(seg) > 2 * fade:
            seg[:fade] *= np.linspace(0, 1, fade); seg[-fade:] *= np.linspace(1, 0, fade)
        _add(mus, s, seg)
    # ducking: envolvente de la voz controla la musica
    from scipy.signal import lfilter  # type: ignore
    env = np.abs(voice)
    env = lfilter([0.002], [1, -0.998], env)
    env = env / (env.max() + 1e-9)
    duck = 1.0 - 0.65 * np.clip(env * 6, 0, 1)
    out = voice * 1.0 + fx * 0.8 + mus * 0.55 * duck
    peak = np.max(np.abs(out)) + 1e-9
    out = out / max(1.0, peak / 0.95)
    out = np.tanh(out * 1.1) / np.tanh(1.1)  # limitador suave contra picos
    return out.astype(np.float32)


def write_wav(path, x, sr=SR):
    import soundfile as sf
    sf.write(path, x, sr, subtype="PCM_16")
