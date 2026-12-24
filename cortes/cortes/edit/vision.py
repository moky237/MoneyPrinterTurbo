"""Análise visual de um trecho (EDT-01/02/03): planos, rostos, faixas (pessoas) e quem está falando.

Tudo em CPU com OpenCV (YuNet, ~230 KB, MIT): sem PyTorch, sem GPU. Amostra o trecho em baixa resolução
(ANALYSIS_W de largura, ANALYSIS_FPS quadros/s), o suficiente para decidir o enquadramento.

Falante ativo (heurística audiovisual leve, documentada como tal):
- só conta quando há fala no instante (timestamps das palavras);
- movimento da boca = diferença média de pixels na região da boca (entre os cantos da boca do YuNet,
  estendida para baixo) entre amostras consecutivas da mesma faixa;
- o falante é a faixa com mais movimento de boca suavizado; num plano com 1 rosto, é ele.
Limitação conhecida: confunde quem gesticula/mastiga com quem fala; diarização por voz (TRX-05) melhora isso.
"""
from __future__ import annotations

import subprocess
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np

from ..config import ROOT
from ..media.probe import ffmpeg_exe

ANALYSIS_W = 640
ANALYSIS_FPS = 8.0
YUNET = ROOT / "assets" / "models" / "face_detection_yunet_2023mar.onnx"
SHOT_CUT_CORR = 0.55  # correlação de histograma abaixo disso = troca de plano
# 2º sinal: diferença média de pixels (0-255) entre miniaturas 64x36 em tons de cinza. Necessário em cenário de
# fundo único (ex.: estúdio verde), em que close e plano aberto têm histograma parecido. Calibrado em vídeo real
# (2026-12-24): cortes 50-91, movimento de gesto/fala até ~18 entre amostras a 8 fps.
SHOT_CUT_DIFF = 32.0


@dataclass
class Face:
    x: float  # coordenadas normalizadas 0-1 (relativas ao quadro)
    y: float
    w: float
    h: float
    score: float
    mouth: tuple[float, float, float, float] | None = None  # caixa da boca normalizada
    track: int = -1
    mouth_motion: float = 0.0

    @property
    def cx(self) -> float:
        return self.x + self.w / 2

    @property
    def cy(self) -> float:
        return self.y + self.h / 2


@dataclass
class Sample:
    t: float                     # segundos desde o início do trecho
    faces: list[Face] = field(default_factory=list)
    shot: int = 0
    speaking: bool = False       # há fala neste instante (pelas palavras)
    active_track: int = -1
    tiny_faces: int = 0          # rostos pequenos demais para enquadrar (plano muito aberto), mas há gente em cena


def iter_frames(path: str, start: float, end: float, width: int = ANALYSIS_W, fps: float = ANALYSIS_FPS):
    """Gera (t, frame BGR) do trecho em baixa resolução, via ffmpeg (sem carregar o vídeo todo)."""
    from ..media.probe import probe
    info = probe(path)
    h = int(round(info.height * width / info.width / 2) * 2)
    cmd = [ffmpeg_exe(), "-nostdin", "-hide_banner", "-loglevel", "error", "-ss", f"{start:.3f}", "-i", str(path),
           "-t", f"{end - start:.3f}", "-vf", f"fps={fps},scale={width}:{h}", "-f", "rawvideo", "-pix_fmt", "bgr24", "-"]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    size = width * h * 3
    i = 0
    try:
        while True:
            buf = proc.stdout.read(size)
            if len(buf) < size:
                break
            yield i / fps, np.frombuffer(buf, np.uint8).reshape(h, width, 3)
            i += 1
    finally:
        proc.stdout.close()
        proc.wait()


class FaceDetector:
    def __init__(self, score: float = 0.7):
        if not YUNET.is_file():
            raise FileNotFoundError(f"modelo YuNet ausente: {YUNET}")
        self.det = cv2.FaceDetectorYN.create(str(YUNET), "", (320, 320), score, 0.3, 50)
        self.size = None
        self.last_tiny = 0

    def __call__(self, img: np.ndarray) -> list[Face]:
        h, w = img.shape[:2]
        if self.size != (w, h):
            self.det.setInputSize((w, h))
            self.size = (w, h)
        _, res = self.det.detect(img)
        faces = []
        self.last_tiny = 0
        for r in (res if res is not None else []):
            x, y, fw, fh = r[:4]
            if fw < w * 0.03:  # rosto minúsculo (plateia, plano muito aberto): não enquadra, mas conta como gente
                self.last_tiny += 1
                continue
            # landmarks: olho dir (4,5), olho esq (6,7), nariz (8,9), canto dir boca (10,11), canto esq boca (12,13)
            mx1, my1, mx2, my2 = r[10], r[11], r[12], r[13]
            mw = abs(mx2 - mx1)
            mouth = (min(mx1, mx2) - 0.15 * mw, min(my1, my2) - 0.25 * mw, mw * 1.3, mw * 0.9)
            faces.append(Face(x / w, y / h, fw / w, fh / h, float(r[14]),
                              (mouth[0] / w, mouth[1] / h, mouth[2] / w, mouth[3] / h)))
        return faces


def _hist(img: np.ndarray) -> np.ndarray:
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    hst = cv2.calcHist([hsv], [0, 1], None, [32, 32], [0, 180, 0, 256])
    return cv2.normalize(hst, hst).flatten()


def _crop(gray: np.ndarray, box) -> np.ndarray | None:
    h, w = gray.shape
    x, y, bw, bh = box
    x0, y0 = max(0, int(x * w)), max(0, int(y * h))
    x1, y1 = min(w, int((x + bw) * w)), min(h, int((y + bh) * h))
    if x1 - x0 < 4 or y1 - y0 < 4:
        return None
    return cv2.resize(gray[y0:y1, x0:x1], (24, 16))


def _iou(a: Face, b: Face) -> float:
    ix = max(0.0, min(a.x + a.w, b.x + b.w) - max(a.x, b.x))
    iy = max(0.0, min(a.y + a.h, b.y + b.h) - max(a.y, b.y))
    inter = ix * iy
    return inter / max(1e-9, a.w * a.h + b.w * b.h - inter)


def is_shot_cut(prev_hist, hist, prev_thumb, thumb) -> bool:
    if cv2.compareHist(prev_hist, hist, cv2.HISTCMP_CORREL) < SHOT_CUT_CORR:
        return True
    diff = float(np.mean(cv2.absdiff(prev_thumb, thumb)))
    return diff > SHOT_CUT_DIFF


def analyze(path: str, start: float, end: float, speech: list[tuple[float, float]]) -> dict:
    """Analisa o trecho [start, end]. `speech` = intervalos com fala, em segundos ABSOLUTOS do arquivo."""
    det = FaceDetector()
    samples: list[Sample] = []
    prev_hist = None
    prev_thumb = None
    prev_mouth: dict[int, np.ndarray] = {}
    next_track = 0
    shot = 0
    for t, img in iter_frames(path, start, end):
        hst = _hist(img)
        thumb = cv2.resize(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), (64, 36), interpolation=cv2.INTER_AREA)
        if prev_hist is not None and is_shot_cut(prev_hist, hst, prev_thumb, thumb):
            shot += 1
            prev_mouth = {}
        prev_hist, prev_thumb = hst, thumb
        faces = det(img)
        # associação de faixas: dentro do mesmo plano, por sobreposição com a amostra anterior
        prev = samples[-1].faces if samples and samples[-1].shot == shot else []
        used = set()
        for f in sorted(faces, key=lambda f: -f.w):
            best, bi = 0.2, None
            for pf in prev:
                if pf.track in used:
                    continue
                v = _iou(f, pf)
                if v > best:
                    best, bi = v, pf.track
            if bi is None:
                bi, next_track = next_track, next_track + 1
            f.track = bi
            used.add(bi)
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        for f in faces:
            m = _crop(gray, f.mouth) if f.mouth else None
            if m is not None:
                pm = prev_mouth.get(f.track)
                if pm is not None:
                    f.mouth_motion = float(np.mean(cv2.absdiff(m, pm)))
                prev_mouth[f.track] = m
        abs_t = start + t
        samples.append(Sample(t=t, faces=faces, shot=shot, speaking=any(a <= abs_t <= b for a, b in speech),
                              tiny_faces=det.last_tiny))
    _active_speaker(samples)
    tracks = {}
    for smp in samples:
        for f in smp.faces:
            tr = tracks.setdefault(f.track, {"track": f.track, "n": 0, "cx": 0.0, "w": 0.0, "speaking_n": 0})
            tr["n"] += 1
            tr["cx"] += f.cx
            tr["w"] += f.w
            tr["speaking_n"] += smp.active_track == f.track
    for tr in tracks.values():
        tr["cx"] = round(tr["cx"] / tr["n"], 3)
        tr["w"] = round(tr["w"] / tr["n"], 3)
    n = max(1, len(samples))
    return {"samples": samples, "shots": shot + 1, "tracks": sorted(tracks.values(), key=lambda x: -x["n"]),
            "face_coverage": round(sum(1 for x in samples if x.faces) / n, 3),
            "multi_face_ratio": round(sum(1 for x in samples if len(x.faces) >= 2) / n, 3), "fps": ANALYSIS_FPS}


def _active_speaker(samples: list[Sample], window: int = 5) -> None:
    """Falante = faixa com maior movimento de boca suavizado (janela de ~0,6 s) enquanto há fala."""
    for i, smp in enumerate(samples):
        if not smp.faces:
            continue
        if len(smp.faces) == 1:
            smp.active_track = smp.faces[0].track
            continue
        if not smp.speaking:
            continue
        lo, hi = max(0, i - window // 2), min(len(samples), i + window // 2 + 1)
        score: dict[int, float] = {}
        for s2 in samples[lo:hi]:
            if s2.shot != smp.shot:
                continue
            for f in s2.faces:
                score[f.track] = score.get(f.track, 0.0) + f.mouth_motion
        cands = {f.track for f in smp.faces}
        best = max(cands, key=lambda tr: score.get(tr, 0.0))
        if score.get(best, 0.0) > 0:
            smp.active_track = best
