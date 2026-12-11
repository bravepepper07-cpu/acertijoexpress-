"""Motor de render: guion JSON -> narracion -> linea de tiempo -> fotogramas (Pillow)
-> H.264 (ffmpeg) -> mezcla de audio -> MP4 final + SRT + registro de problemas."""
from __future__ import annotations
import json
import math
import os
import subprocess
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, asdict

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from ..schema import VideoScript
from .. import tts, audio
from . import draw as D
from .layouts import Ctx, Layer, build, check_layout, frame_for, set_timing
from .theme import FAMILIES, FONTS, BRAND

FPS = 30
LEAD = 0.35      # silencio antes de la narracion en cada escena
FADE_IN = 0.45
FADE_OUT = 0.25


@dataclass
class SceneTiming:
    id: str
    start: float
    dur: float
    narr_start: float
    narr_dur: float
    cd_start: float     # relativo a la escena


def ease_out(p):
    p = max(0.0, min(1.0, p))
    return 1 - (1 - p) ** 3


def ease_back(p):
    p = max(0.0, min(1.0, p))
    c = 1.7
    return 1 + (c + 1) * (p - 1) ** 3 + c * (p - 1) ** 2


def plan(script: VideoScript, workdir: str):
    """Sintetiza la narracion de cada escena y calcula duraciones reales."""
    os.makedirs(workdir, exist_ok=True)
    timings, raw = [], []
    t = 0.0
    for s in script.scenes:
        a = _tts_cached(s.narration, script.voice, script.voice_speed, workdir)
        nd = len(a) / tts.SR
        cd_start = LEAD + nd + (0.4 if nd else 0.0)
        dur = LEAD + nd + s.pause_after
        if s.countdown:
            dur = cd_start + s.countdown + 0.4
        n_items = max(len(s.items), len(s.suspects), len(s.table))
        if s.layout in ("evidence", "suspects", "table") and n_items:
            dur = max(dur, 0.6 + 0.55 * n_items + 1.6)
        dur = max(dur, s.min_duration, 1.2)
        timings.append(SceneTiming(s.id, round(t, 3), round(dur, 3), LEAD, nd, cd_start))
        raw.append(a)
        t += dur
    # duracion alineada a fotogramas
    total = 0.0
    voices = []
    for tm, s in zip(timings, script.scenes):
        tm.dur = round(math.ceil(tm.dur * FPS) / FPS, 4)
        tm.start = round(total, 4)
        tm.narr_start = round(tm.start + LEAD, 4)
        total += tm.dur
    for tm, a in zip(timings, raw):
        voices.append((tm.narr_start, audio.resample(a, tts.SR)))
    return timings, voices, total


def _tts_cached(text, voice, speed, workdir):
    import hashlib
    key = hashlib.sha1(f"{voice}|{speed}|{tts.CHECK_VERSION}|{text}".encode()).hexdigest()[:16]
    cache = os.environ.get("YTF_TTS_CACHE") or os.environ.get("YTF_CACHE", os.path.join(workdir, "..", "..", "_tts_cache"))
    os.makedirs(cache, exist_ok=True)
    p = os.path.join(cache, key + ".npy")
    if os.path.exists(p):
        return np.load(p)
    a = tts.synth(text, voice, speed)
    np.save(p, a)
    return a


def caption_chunks(text, start, dur, max_words=5):
    words = text.split()
    if not words:
        return []
    chunks, cur = [], []
    for w in words:
        cur.append(w)
        if len(cur) >= max_words or w.endswith((".", "?", "!", ",", ":")):
            chunks.append(" ".join(cur)); cur = []
    if cur:
        chunks.append(" ".join(cur))
    total_chars = sum(len(c) + 3 for c in chunks)
    out, t = [], start
    for c in chunks:
        d = dur * (len(c) + 3) / total_chars
        out.append((t, t + d, c))
        t += d
    return out


def _layer_alpha_img(img, a):
    if a >= 0.999:
        return img
    r, g, b, al = img.split()
    al = al.point(lambda v: int(v * a))
    return Image.merge("RGBA", (r, g, b, al))


def _cover(img, w, h):
    sc = max(w / img.width, h / img.height)
    img = img.resize((max(w, int(img.width * sc + 0.5)), max(h, int(img.height * sc + 0.5))), Image.LANCZOS)
    x, y = (img.width - w) // 2, (img.height - h) // 2
    return img.crop((x, y, x + w, y + h))


class _MediaSource:
    """Fondo real: foto con zoom lento (Ken Burns) o clip de video en bucle."""
    def __init__(self, meta, W, H, dur, dim):
        self.W, self.H, self.dur, self.dim, self.kind = W, H, max(dur, 0.1), dim, meta["kind"]
        if self.kind == "video":
            self.p = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-stream_loop", "-1", "-i", meta["path"],
                                       "-vf", f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},fps={FPS}",
                                       "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE,
                                      stderr=subprocess.DEVNULL)
        else:
            self.big = _cover(Image.open(meta["path"]).convert("RGB"), int(W * 1.12), int(H * 1.12))

    def frame(self, t):
        if self.kind == "video":
            raw = self.p.stdout.read(self.W * self.H * 3)
            im = Image.frombytes("RGB", (self.W, self.H), raw) if len(raw) == self.W * self.H * 3 else Image.new("RGB", (self.W, self.H))
        else:
            z = 1.12 - 0.12 * min(1.0, t / self.dur)
            cw, ch = int(self.W * z), int(self.H * z)
            x, y = (self.big.width - cw) // 2, (self.big.height - ch) // 2
            im = self.big.crop((x, y, x + cw, y + ch)).resize((self.W, self.H), Image.BILINEAR)
        if self.dim:
            im = Image.blend(im, Image.new("RGB", im.size, (0, 0, 0)), self.dim)
        return im.convert("RGBA")

    def close(self):
        if self.kind == "video":
            self.p.stdout.close(); self.p.kill()


def _clock_badge(sec):
    sec = max(0, int(math.ceil(sec)))
    txt = f"{sec // 60}:{sec % 60:02d}"
    f = D.font(FONTS["black"], 52)
    w = int(D.text_w(f, "00:00") + 56)
    img = Image.new("RGBA", (w, 80), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((0, 0, w - 1, 79), 18, fill=(255, 122, 0, 255), outline=(255, 255, 255, 255), width=5)
    d.text((w / 2, 40), txt, font=f, fill=BRAND["white"], anchor="mm")
    return img


def _render_scene(args):
    script_json, idx, timing, out_path, captions, media_meta = args[:6]
    media2 = args[6] if len(args) > 6 else None
    script = VideoScript.model_validate_json(script_json)
    scene = script.scenes[idx]
    fam = FAMILIES[script.family]
    fr = frame_for(script.format)
    ctx = Ctx(fam, fr, media=media_meta, clock=bool(script.clock))
    set_timing(scene.id, timing)
    try:
        layers = build(scene, ctx)
        check_layout(layers, ctx, scene.id)
    except D.LayoutError as e:   # texto cortado: se registra como bloqueo de QC
        ctx.issues.append(f"{scene.id}: texto cortado/no cabe: {e}")
        layers = []
    bg = D.background(fam, fr.W, fr.H, seed=sum(map(ord, script.id)) % 1000)
    BW, BH = bg.size
    dur = timing["dur"]
    boxed = scene.layout in ("media_marco", "media_doble", "comparacion")
    msrc = _MediaSource(media_meta, fr.W, fr.H, dur, 0.0 if scene.layout == "media_reveal" else 0.45) if (media_meta and not boxed) else None
    # estilo lista rapida: clips dentro de marcos sobre un fondo de colores que se mueve
    boxes = []
    if boxed:
        from .layouts import media_boxes
        for (bx, by, bw, bh), meta in zip(media_boxes(scene.layout, fr), (media_meta, media2)):
            if not meta or not meta.get("path"):
                continue
            fimg = D.framed(Image.new("RGB", (bw, bh)))
            m = Image.new("L", (bw, bh), 0)
            ImageDraw.Draw(m).rounded_rectangle((0, 0, bw - 1, bh - 1), 26, fill=255)
            boxes.append((bx - 10, by - 10, _MediaSource(meta, bw, bh, dur, 0.0), fimg, m))
    bg_kind = "mosaico" if scene.layout == "media_doble" else "ondas"
    nframes = int(round(dur * FPS))
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", f"{fr.W}x{fr.H}", "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "veryfast",
           "-crf", "19", "-pix_fmt", "yuv420p", "-g", str(FPS * 2), out_path]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    cap_font = D.font(FONTS["black"], 58)
    cache = {}
    for fi in range(nframes):
        t = fi / FPS
        gt = timing["start"] + t
        # camara digital: deriva lenta del fondo + leve respiracion
        ox = (BW - fr.W) / 2 + math.sin(gt * 0.12) * (BW - fr.W) * 0.45
        oy = (BH - fr.H) / 2 + math.cos(gt * 0.09) * (BH - fr.H) * 0.45
        if boxed:
            if scene.layout == "comparacion":
                frame = Image.new("RGBA", (fr.W, fr.H), (255, 128, 0, 255))
                ImageDraw.Draw(frame).rectangle((0, 0, fr.W // 2, fr.H), fill=(46, 190, 80, 255))
            else:
                frame = D.anim_bg(fr.W, fr.H, gt, bg_kind)
            for (bx, by, src, fimg, m) in boxes:
                fi = fimg.copy()
                fi.paste(src.frame(t).convert("RGB"), (10, 10), m)
                frame.alpha_composite(fi, (bx, by))
        elif msrc:
            frame = msrc.frame(t)
        else:
            frame = bg.crop((int(ox), int(oy), int(ox) + fr.W, int(oy) + fr.H)).convert("RGBA")
        out_fade = 1.0
        if scene.transition != "cut" and t > dur - FADE_OUT:
            out_fade = max(0.0, (dur - t) / FADE_OUT)
        for li, L in enumerate(layers):
            p_in = 1.0 if L.anim == "none" else (t - L.delay) / FADE_IN
            if p_in <= 0:
                continue
            img = L.dyn(t) if L.dyn else L.img
            x, y = L.x, L.y
            a = min(1.0, p_in)
            if L.anim in ("slide_up", "stagger", "typewriter"):
                y = int(y + (1 - ease_out(p_in)) * 60)
            elif L.anim == "pop" and p_in < 1:
                sc = max(0.05, ease_back(p_in))
                key = (li, round(sc, 2)) if not L.dyn else None
                if key and key in cache:
                    img2 = cache[key]
                else:
                    img2 = img.resize((max(1, int(img.width * sc)), max(1, int(img.height * sc))), Image.BILINEAR)
                    if key:
                        cache[key] = img2
                x += (img.width - img2.width) // 2
                y += (img.height - img2.height) // 2
                img = img2
            if not L.persistent:
                a *= out_fade
            if a <= 0.01:
                continue
            if a < 0.999:
                key = (li, "a", round(a, 2)) if not L.dyn else None
                if key and key in cache:
                    img = cache[key]
                else:
                    im3 = _layer_alpha_img(img, a)
                    if key:
                        cache[key] = im3
                    img = im3
            frame.alpha_composite(img, (int(x), int(y)))
        if script.clock and timing.get("total"):
            cb = _clock_badge(timing["total"] - gt)
            frame.alpha_composite(cb, (fr.safe[2] - cb.width, fr.safe[1] - 10))
        if scene.transition == "blur":
            r = 16 * max(0.0, (0.3 - t) / 0.3, (t - (dur - 0.3)) / 0.3)
            if r > 0.5:
                frame = frame.filter(ImageFilter.GaussianBlur(r))
        # subtitulos (Shorts)
        if captions and fr.caption_box:
            for (c0, c1, txt) in captions:
                if c0 <= gt < c1:
                    x0, y0, x1, y1 = fr.caption_box
                    d = ImageDraw.Draw(frame)
                    f = cap_font
                    while f.getlength(txt) > (x1 - x0 - 40) and f.size > 30:
                        f = D.font(FONTS["black"], f.size - 4)
                    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
                    d.text((cx, cy), txt, font=f, fill=BRAND["white"], anchor="mm", stroke_width=7, stroke_fill=BRAND["ink"])
                    break
        p.stdin.write(frame.convert("RGB").tobytes())
    p.stdin.close()
    if msrc:
        msrc.close()
    for b in boxes:
        b[2].close()
    if p.wait() != 0:
        raise RuntimeError(f"ffmpeg fallo en escena {scene.id}")
    return {"scene": scene.id, "issues": ctx.issues, "frames": nframes}


def render(script: VideoScript, outdir: str, workers: int = 4, media: dict | None = None) -> dict:
    os.makedirs(outdir, exist_ok=True)
    work = os.path.join(outdir, "_work")
    os.makedirs(work, exist_ok=True)
    timings, voices, total = plan(script, work)
    caps = []
    if script.format == "short":
        for s, tm in zip(script.scenes, timings):
            caps += caption_chunks(s.narration, tm.narr_start, tm.narr_dur)
    srt = []
    for s, tm in zip(script.scenes, timings):
        srt += caption_chunks(s.narration, tm.narr_start, tm.narr_dur, max_words=9)
    sj = script.model_dump_json()
    jobs = []
    for i, tm in enumerate(timings):
        td = asdict(tm); td["total"] = total
        sid = script.scenes[i].id
        jobs.append((sj, i, td, os.path.join(work, f"scene_{i:03d}.mp4"), caps, (media or {}).get(sid), (media or {}).get(sid + "#2")))
    with ProcessPoolExecutor(workers) as ex:
        results = list(ex.map(_render_scene, jobs))
    # concatenar
    lst = os.path.join(work, "list.txt")
    with open(lst, "w") as f:
        for j in jobs:
            f.write(f"file '{os.path.abspath(j[3])}'\n")
    silent = os.path.join(work, "video_silent.mp4")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", silent], check=True)
    # audio
    sfx_ev, music = [], []
    cur_mood, mood_start = "none", 0.0
    for s, tm in zip(script.scenes, timings):
        if s.transition != "cut":
            sfx_ev.append((tm.start, "whoosh"))
        for k, name in enumerate(s.sfx):
            sfx_ev.append((tm.start + 0.25 + 0.1 * k, name))
        if s.countdown:
            for k in range(s.countdown):
                sfx_ev.append((tm.start + tm.cd_start + k, "tick"))
        if s.music != "keep" and s.music != cur_mood:
            if cur_mood != "none":
                music.append((mood_start, tm.start, cur_mood))
            cur_mood, mood_start = s.music, tm.start
    if cur_mood != "none":
        music.append((mood_start, total, cur_mood))
    mixed = audio.mix(total, voices, sfx_ev, music)
    wav = os.path.join(work, "mix.wav")
    audio.write_wav(wav, mixed)
    final = os.path.join(outdir, f"{script.id}.mp4")
    # loudnorm en dos pasadas: -14 LUFS, pico real -1.5 dBTP
    meas = subprocess.run(["ffmpeg", "-hide_banner", "-i", wav, "-af", "loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json", "-f", "null", "-"],
                          capture_output=True, text=True).stderr
    js = json.loads(meas[meas.rfind("{"): meas.rfind("}") + 1])
    ln = (f"loudnorm=I=-14:TP=-1.5:LRA=11:measured_I={js['input_i']}:measured_TP={js['input_tp']}:"
          f"measured_LRA={js['input_lra']}:measured_thresh={js['input_thresh']}:offset={js['target_offset']}:linear=true")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", silent, "-i", wav, "-map", "0:v", "-map", "1:a",
                    "-c:v", "copy", "-af", ln + ",aresample=48000", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart",
                    "-shortest", final], check=True)
    srt_path = os.path.join(outdir, f"{script.id}.es.srt")
    with open(srt_path, "w", encoding="utf-8") as f:
        for k, (a, b, txt) in enumerate(srt, 1):
            f.write(f"{k}\n{_ts(a)} --> {_ts(b)}\n{txt}\n\n")
    report = {"video": final, "srt": srt_path, "duration_planned": round(total, 3),
              "timings": [asdict(t) for t in timings],
              "layout_issues": [i for r in results for i in r["issues"]],
              "voz": {"frases": tts.STATS["frases"], "reintentos": tts.STATS["reintentos"],
                      "dudosas": list(tts.STATS["dudosas"])}}
    with open(os.path.join(outdir, "render_report.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    return report


def _ts(t):
    h = int(t // 3600); m = int(t % 3600 // 60); s = t % 60
    return f"{h:02d}:{m:02d}:{s:06.3f}".replace(".", ",")
