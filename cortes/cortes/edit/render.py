"""Renderização 1080x1920 (EDT-06): decodifica o trecho, compõe cada quadro (recorte/split/fundo desfocado),
remove as pausas pela EDL, queima as legendas ASS (libass) e codifica com NVENC (h264_nvenc; cai para libx264
se a GPU não estiver disponível).

Pipeline: ffmpeg (decodifica, rawvideo BGR) -> Python/OpenCV (composição por quadro) -> ffmpeg (ASS + NVENC + áudio).
A GPU só codifica (NVENC); análise e composição são CPU. Uma GPU futura (GTX 1070) entra pelo mesmo NVENC.
"""
from __future__ import annotations

import shutil
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

from ..config import ROOT
from ..media.probe import ffmpeg_exe, nvenc_available
from .camera import Key, key_at
from .edl import EDL

OUT_W, OUT_H = 1080, 1920
FONTS = ROOT / "assets" / "fonts"


@dataclass
class RenderResult:
    path: Path
    thumb: Path
    frames: int
    seconds: float
    encoder: str
    fps: float


def _crop_resize(img: np.ndarray, cx: float, cy: float, crop_w: float, crop_h: float, out_w: int, out_h: int,
                 face_pos: float = 0.42) -> np.ndarray:
    H, W = img.shape[:2]
    crop_w, crop_h = min(crop_w, W), min(crop_h, H)
    x0 = int(round(min(max(cx * W - crop_w / 2, 0), W - crop_w)))
    y0 = int(round(min(max(cy * H - face_pos * crop_h, 0), H - crop_h)))
    roi = img[y0:y0 + int(crop_h), x0:x0 + int(crop_w)]
    return cv2.resize(roi, (out_w, out_h), interpolation=cv2.INTER_LINEAR)


def compose(img: np.ndarray, k: Key) -> np.ndarray:
    H, W = img.shape[:2]
    if k.layout == "single":
        ch = H / max(1.0, k.zoom)
        return _crop_resize(img, k.cx, k.cy, ch * 9 / 16, ch, OUT_W, OUT_H)
    if k.layout == "split":
        ch = H * 0.82 / max(1.0, k.zoom)   # plano aberto: aproxima cada pessoa (zoom vem da câmera)
        cw = ch * 9 / 8            # cada metade é 1080x960 (9:8)
        top = _crop_resize(img, k.cx, k.cy, cw, ch, OUT_W, OUT_H // 2, face_pos=0.45)
        bot = _crop_resize(img, k.cx2, k.cy2, cw, ch, OUT_W, OUT_H // 2, face_pos=0.45)
        out = np.vstack([top, bot])
        out[OUT_H // 2 - 3:OUT_H // 2 + 3, :] = 0
        return out
    # fit: quadro inteiro sobre fundo desfocado (blur barato: reduz, desfoca, amplia)
    scale = OUT_H / H
    bw = int(W * scale)
    small = cv2.resize(img, (max(2, bw // 8), OUT_H // 8), interpolation=cv2.INTER_AREA)
    small = cv2.GaussianBlur(small, (0, 0), 6)
    bw = max(bw, OUT_W)            # fonte estreita: o fundo precisa cobrir 1080 de largura
    bg = cv2.resize(small, (bw, OUT_H), interpolation=cv2.INTER_LINEAR)
    x0 = (bw - OUT_W) // 2
    bg = (bg[:, x0:x0 + OUT_W].astype(np.float32) * 0.55).astype(np.uint8)
    # primeiro plano inteiro dentro da área útil (fonte vertical/quadrada também cabe)
    s_fg = min(OUT_W / W, (OUT_H - 180) / H)
    fw, fh = max(2, int(W * s_fg)), max(2, int(H * s_fg))
    fg = cv2.resize(img, (fw, fh), interpolation=cv2.INTER_AREA)
    x0f = (OUT_W - fw) // 2
    y0 = max(0, (OUT_H - fh) // 2 - 90)
    bg[y0:y0 + fh, x0f:x0f + fw] = fg
    return bg


def render(src: str, clip_start: float, src_w: int, src_h: int, fps: float, keys: list[Key], edl: EDL,
           audio_wav: Path, ass_text: str, out_path: Path, work: Path, progress_bar: bool = True,
           on_progress=None) -> RenderResult:
    t0 = time.perf_counter()
    work.mkdir(parents=True, exist_ok=True)
    (work / "subs.ass").write_text(ass_text, encoding="utf-8")
    fonts = work / "fonts"
    if not fonts.exists():
        shutil.copytree(FONTS, fonts)
    clip_dur = edl.segments[-1][1] + 0.05
    dec = subprocess.Popen([ffmpeg_exe(), "-nostdin", "-hide_banner", "-loglevel", "error", "-ss", f"{clip_start:.3f}",
                            "-i", str(src), "-t", f"{clip_dur:.3f}", "-an",
                            # taxa constante = a do cálculo da EDL (fonte VFR de celular não escorrega do áudio)
                            "-vf", f"fps={fps:.5f}", "-f", "rawvideo", "-pix_fmt", "bgr24", "-"],
                           stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    use_nvenc = nvenc_available()
    venc = (["-c:v", "h264_nvenc", "-preset", "p5", "-tune", "hq", "-rc", "vbr", "-cq", "20", "-b:v", "8M",
             "-maxrate", "12M", "-bufsize", "16M", "-profile:v", "high"] if use_nvenc
            else ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-profile:v", "high"])
    tmp_out = out_path.with_suffix(".part.mp4")
    enc = subprocess.Popen([ffmpeg_exe(), "-nostdin", "-hide_banner", "-loglevel", "error", "-y",
                            "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{OUT_W}x{OUT_H}", "-r", f"{fps:.5f}", "-i", "-",
                            "-i", str(audio_wav), "-vf", "ass=subs.ass:fontsdir=fonts", *venc, "-pix_fmt", "yuv420p",
                            "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-movflags", "+faststart", "-shortest",
                            str(tmp_out.resolve())], stdin=subprocess.PIPE, stderr=subprocess.PIPE, cwd=str(work))
    frame_bytes = src_w * src_h * 3
    total_out = int(round(edl.duration * fps))
    i = written = 0
    thumb = out_path.with_suffix(".jpg")
    thumb_at = min(total_out - 1, int(fps * 1.2))
    try:
        while True:
            buf = dec.stdout.read(frame_bytes)
            if len(buf) < frame_bytes:
                break
            if edl.frame_kept(i):
                img = np.frombuffer(buf, np.uint8).reshape(src_h, src_w, 3)
                frame = compose(img, key_at(keys, i / fps))
                if progress_bar and total_out > 0:
                    frame = frame.copy() if not frame.flags.writeable else frame
                    w = int(OUT_W * min(1.0, (written + 1) / total_out))
                    frame[0:10, :w] = (255, 255, 255)
                if written == thumb_at:
                    cv2.imwrite(str(thumb), frame, [cv2.IMWRITE_JPEG_QUALITY, 85])
                enc.stdin.write(frame.tobytes())
                written += 1
                if on_progress and written % 60 == 0:
                    on_progress(written / max(1, total_out))
            i += 1
    finally:
        dec.stdout.close()
        dec.wait()
        try:
            enc.stdin.close()
        except OSError:
            pass
        err = enc.stderr.read().decode("utf-8", "replace")
        enc.wait()
    if enc.returncode != 0:
        raise RuntimeError(f"encoder falhou: {err[-1500:]}")
    tmp_out.replace(out_path)
    return RenderResult(out_path, thumb, written, round(time.perf_counter() - t0, 2),
                        "h264_nvenc" if use_nvenc else "libx264", fps)
