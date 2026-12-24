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
    tiny: list[tuple[float, float, float, float]] = field(default_factory=list)  # caixas (x, y, w, h) desses rostos
    boxed: bool = False          # imagem com barras pretas (inserção em outro formato: arquivo 4:3, cinema)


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
        self.last_tiny_boxes: list[tuple[float, float, float, float]] = []

    def __call__(self, img: np.ndarray) -> list[Face]:
        h, w = img.shape[:2]
        if self.size != (w, h):
            self.det.setInputSize((w, h))
            self.size = (w, h)
        _, res = self.det.detect(img)
        faces = []
        self.last_tiny = 0
        self.last_tiny_boxes = []
        for r in (res if res is not None else []):
            x, y, fw, fh = r[:4]
            if fw < w * 0.03:  # rosto minúsculo (plateia, plano muito aberto): não segue, mas conta como gente
                self.last_tiny += 1
                self.last_tiny_boxes.append((float(x / w), float(y / h), float(fw / w), float(fh / h)))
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


TRACK_MEMORY_S = 1.0  # uma faixa sobrevive a falhas do detector por até 1 s dentro do mesmo plano


def match_score(f: Face, pf: Face) -> float:
    """Quão provável é `f` ser a mesma pessoa de `pf` (0 = não é).

    Só IoU falha com rosto pequeno (plano aberto): 3 pixels de movimento já derrubam a sobreposição e a mesma
    pessoa vira dezenas de faixas curtas. Por isso, além da IoU, aceita centro próximo (até 0,8 largura de rosto)
    com tamanho parecido."""
    iou = _iou(f, pf)
    if iou >= 0.2:
        return 1.0 + iou
    r = f.w / max(1e-6, pf.w)
    if not (0.6 <= r <= 1.66):
        return 0.0
    lim = 0.8 * max(f.w, pf.w)
    d = ((f.cx - pf.cx) ** 2 + (f.cy - pf.cy) ** 2) ** 0.5
    return 1.0 - d / lim if d < lim else 0.0


BAR_FRAC = 0.10       # faixa de cada lado (ou em cima/embaixo) que precisa estar preta
BAR_DARK = 12.0       # brilho médio máximo da barra (0-255); medido: barras reais 0-2, estúdio 150-200
BAR_CONTENT = 25.0    # o miolo precisa ter imagem (quadro todo preto não é "inserção")


def is_boxed(img: np.ndarray) -> bool:
    """Barras pretas laterais (4:3 dentro de 16:9) ou em cima/embaixo (cinema): sinal de material inserido de
    outra fonte, mesmo com gente em cena (o detector de "sem ninguém" não pega esse caso)."""
    g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    h, w = g.shape
    sw, sh = max(1, int(w * BAR_FRAC)), max(1, int(h * BAR_FRAC))
    pillar = g[:, :sw].mean() < BAR_DARK and g[:, -sw:].mean() < BAR_DARK and g[:, sw:-sw].mean() > BAR_CONTENT
    letter = g[:sh].mean() < BAR_DARK and g[-sh:].mean() < BAR_DARK and g[sh:-sh].mean() > BAR_CONTENT
    return bool(pillar or letter)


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
    active: dict[int, tuple[Face, float]] = {}   # faixa -> (último rosto, instante), só do plano atual
    next_track = 0
    shot = 0
    for t, img in iter_frames(path, start, end):
        hst = _hist(img)
        thumb = cv2.resize(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), (64, 36), interpolation=cv2.INTER_AREA)
        if prev_hist is not None and is_shot_cut(prev_hist, hst, prev_thumb, thumb):
            shot += 1
            prev_mouth = {}
            active = {}
        prev_hist, prev_thumb = hst, thumb
        faces = det(img)
        next_track = assign_tracks(faces, active, t, next_track)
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
                              tiny_faces=det.last_tiny, tiny=list(det.last_tiny_boxes), boxed=is_boxed(img)))
    ms = refine_wide_shots(path, start, samples)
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
            "multi_face_ratio": round(sum(1 for x in samples if len(x.faces) >= 2) / n, 3), "fps": ANALYSIS_FPS,
            "multiscale": ms}


# --------------------------------------------------------------------------- multiescala no plano muito aberto
HIRES_W = 1920          # resolução original de uma fonte 1080p; medido (2026-12-24, plano muito aberto real):
                        # 640 px achou as 2 pessoas em 0/13 e 2/18 quadros; 1920 px em 13/13 e 18/18, sem rosto
                        # falso em close, animação ou imagem de arquivo. ~240 ms/quadro na CPU (5x o de 640 px)
HIRES_FPS = 2.0         # gente sentada em plano aberto quase não se mexe
HIRES_MAX_FRAMES = 16   # teto por plano (custo previsível)


def needs_hires(ss: list[Sample]) -> bool:
    """Plano sem pessoa enquadrável estável (nenhuma faixa em ≥ 30% das amostras), mas com sinal de gente."""
    if len(ss) < 4:
        return False
    counts: dict[int, int] = {}
    for smp in ss:
        for f in smp.faces:
            counts[f.track] = counts.get(f.track, 0) + 1
    if any(n >= max(2, 0.3 * len(ss)) for n in counts.values()):
        return False
    if sum(1 for smp in ss if smp.boxed) > 0.5 * len(ss):
        return False   # inserção em outro formato: não é para enquadrar
    return sum(1 for smp in ss if smp.faces or smp.tiny) >= 0.3 * len(ss)


def refine_wide_shots(path: str, start: float, samples: list[Sample], detector=None, frames=None) -> dict:
    """2º passe em resolução alta só nos planos que precisam: grava as pessoas achadas em `Sample.tiny`.

    `frames(a, b, fps)` (testes) devolve [(t relativo a `a`, imagem)]; padrão = decodificar a fonte."""
    import time
    t0 = time.perf_counter()
    shots: dict[int, list[Sample]] = {}
    for smp in samples:
        shots.setdefault(smp.shot, []).append(smp)
    todo = [ss for ss in shots.values() if needs_hires(ss)]
    if not todo:
        return {"shots": 0, "frames": 0, "seconds": 0.0}
    det = detector or FaceDetector()
    frames = frames or (lambda a, b, fps: iter_frames(path, a, b, width=HIRES_W, fps=fps))
    n_frames = 0
    for ss in todo:
        a, b = ss[0].t, ss[-1].t + 1.0 / ANALYSIS_FPS
        fps = min(HIRES_FPS, HIRES_MAX_FRAMES / max(b - a, 1e-3))
        found: list[tuple[float, list]] = []
        for t, img in frames(start + a, start + b, fps):
            faces = det(img)
            found.append((a + t, [(f.x, f.y, f.w, f.h) for f in faces] + list(det.last_tiny_boxes)))
            n_frames += 1
        if not found:
            continue
        for smp in ss:   # cada amostra herda a detecção de alta resolução mais próxima no tempo
            boxes = min(found, key=lambda fb: abs(fb[0] - smp.t))[1]
            if len(boxes) > len(smp.tiny) + len(smp.faces):
                smp.tiny = list(boxes)
                smp.tiny_faces = len(boxes)
    return {"shots": len(todo), "frames": n_frames, "seconds": round(time.perf_counter() - t0, 1)}


def assign_tracks(faces: list[Face], active: dict[int, tuple[Face, float]], t: float, next_track: int) -> int:
    """Associa cada rosto a uma faixa do plano atual (maiores primeiro) e devolve o próximo id livre."""
    for tr in [tr for tr, (_, pt) in active.items() if t - pt > TRACK_MEMORY_S]:
        del active[tr]
    used: set[int] = set()
    for f in sorted(faces, key=lambda f: -f.w):
        best, bi = 0.0, None
        for tr, (pf, _) in active.items():
            if tr in used:
                continue
            v = match_score(f, pf)
            if v > best:
                best, bi = v, tr
        if bi is None:
            bi, next_track = next_track, next_track + 1
        f.track = bi
        used.add(bi)
        active[bi] = (f, t)
    return next_track


# --------------------------------------------------------------------------- presença de gente no vídeo inteiro
SCAN_FPS = 2.0
SCAN_VERSION = "people-v2"   # v2: + barras pretas (inserção em outro formato)


def scan_people(path: str, duration: float, cache_dir: Path | None = None, cache_key: str | None = None,
                fps: float = SCAN_FPS) -> list[tuple[float, int, int]]:
    """Amostra o vídeo inteiro (fps baixo) e devolve [(t, pessoas em cena, barras 0/1)] em segundos ABSOLUTOS.

    "Pessoas" conta rostos enquadráveis e rostos minúsculos (plano aberto). Serve à seleção para evitar inserções
    sem ninguém em cena (filme, trailer, ilustração, reportagem) antes de gastar render. Resultado em cache."""
    import json
    cache = (cache_dir / f"{cache_key}.{SCAN_VERSION}.{fps:g}fps.json") if cache_dir and cache_key else None
    if cache and cache.is_file():
        try:
            return [(float(t), int(n), int(bx)) for t, n, bx in json.loads(cache.read_text(encoding="utf-8"))["samples"]]
        except (ValueError, KeyError, TypeError):
            pass  # cache corrompido: refaz
    det = FaceDetector()
    out = []
    for t, img in iter_frames(path, 0.0, duration, fps=fps):
        faces = det(img)
        out.append((round(t, 3), len(faces) + det.last_tiny, int(is_boxed(img))))
    expected = int(duration * fps)
    if len(out) < 0.9 * expected - 2:
        # ffmpeg falhou ou parou no meio: não grava (o cache desligaria a checagem para sempre neste arquivo)
        raise RuntimeError(f"varredura incompleta: {len(out)} de ~{expected} amostras")
    if cache:
        cache.parent.mkdir(parents=True, exist_ok=True)
        tmp = cache.with_suffix(".tmp")
        tmp.write_text(json.dumps({"version": SCAN_VERSION, "fps": fps, "samples": out}), encoding="utf-8")
        tmp.replace(cache)
    return out


def faceless_spans(samples: list[tuple], min_s: float, fps: float = SCAN_FPS) -> list[tuple[float, float]]:
    """Trechos contínuos de pelo menos `min_s` segundos sem ninguém em cena: [(início, fim)] absolutos."""
    return _runs([(x[0], x[1] == 0) for x in samples], min_s, fps)


def boxed_spans(samples: list[tuple], min_s: float, fps: float = SCAN_FPS) -> list[tuple[float, float]]:
    """Trechos de pelo menos `min_s` segundos com barras pretas (inserção em outro formato)."""
    return _runs([(x[0], bool(x[2])) for x in samples if len(x) > 2], min_s, fps)


def boxed_share(samples: list[tuple]) -> float:
    return round(sum(1 for x in samples if len(x) > 2 and x[2]) / max(1, len(samples)), 3)


def _runs(flags: list[tuple[float, bool]], min_s: float, fps: float) -> list[tuple[float, float]]:
    step = 1.0 / fps
    # 1 amostra isolada fora do padrão no meio de um trecho (detecção falsa num desenho) não o parte em pedaços
    samples = [(t, 0 if (not on and 0 < i < len(flags) - 1 and flags[i - 1][1] and flags[i + 1][1]) else int(not on))
               for i, (t, on) in enumerate(flags)]
    spans, run_start = [], None
    for t, n in samples:
        if n == 0 and run_start is None:
            run_start = t
        elif n > 0 and run_start is not None:
            if t - run_start >= min_s:
                spans.append((round(run_start, 2), round(t, 2)))
            run_start = None
    if run_start is not None and samples and samples[-1][0] + step - run_start >= min_s:
        spans.append((round(run_start, 2), round(samples[-1][0] + step, 2)))
    return spans


def people_coverage(samples: list[tuple]) -> float:
    return round(sum(1 for x in samples if x[1] > 0) / max(1, len(samples)), 3)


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
