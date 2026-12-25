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
        self.last_rows: list[np.ndarray] = []   # saída crua do YuNet de cada rosto enquadrável (para a identidade)

    def __call__(self, img: np.ndarray) -> list[Face]:
        h, w = img.shape[:2]
        if self.size != (w, h):
            self.det.setInputSize((w, h))
            self.size = (w, h)
        _, res = self.det.detect(img)
        faces = []
        self.last_tiny = 0
        self.last_tiny_boxes = []
        self.last_rows = []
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
            self.last_rows.append(r)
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
SCAN_VERSION = "people-v3"   # v2: + barras pretas; v3: + identidade dos rostos e assinatura do cenário
SFACE = ROOT / "assets" / "models" / "face_recognition_sface_2021dec.onnx"   # OpenCV Zoo, Apache-2.0, 38,7 MB
ID_MIN_W = 0.05     # largura mínima (fração do quadro) para tirar identidade: 32 px a 640; menor que isso é ruído
ID_MIN_SCORE = 0.8  # confiança mínima do YuNet para a identidade
ID_MIN_EYES = 0.28  # distância entre os olhos / largura do rosto: abaixo disso é perfil ou nuca (vetor vira lixo)
ID_MAX_NOSE = 0.35  # nariz deslocado do meio dos olhos (fração da distância entre olhos): acima, rosto virado
SCENE_HS = (16, 4)  # matiz x saturação dos pixels coloridos
SCENE_GRAY = 8      # faixas de brilho dos pixels sem cor (paredes brancas/cinza)
SCENE_DARK = 40     # pixels mais escuros que isso não contam (barras pretas, sombras: não descrevem o lugar)


@dataclass
class Scan:
    """Varredura do vídeo inteiro. `samples`: [(t, pessoas, barras)]; `faces`: [(índice da amostra, x, y, w, h)]
    dos rostos com identidade, alinhados com as linhas de `emb` (128 floats normalizados, SFace); `scene`: uma
    assinatura de cor do cenário por amostra (histograma H-S sem as pessoas). `identity` = False se o modelo de
    identidade não estava disponível (a checagem de terceiros com rosto fica indisponível, as outras seguem)."""
    samples: list[tuple]
    faces: list[tuple] = field(default_factory=list)
    emb: np.ndarray = field(default_factory=lambda: np.zeros((0, 128), np.float32))
    scene: np.ndarray = field(default_factory=lambda: np.zeros((0, SCENE_HS[0] * SCENE_HS[1] + SCENE_GRAY), np.float32))
    identity: bool = False


class FaceEmbedder:
    """Identidade do rosto (SFace): vetor de 128 números; o mesmo rosto em planos diferentes dá vetores próximos.
    Só compara rostos DENTRO do mesmo vídeo (quem é recorrente); não identifica ninguém pelo nome."""

    def __init__(self):
        if not SFACE.is_file():
            raise FileNotFoundError(f"modelo SFace ausente: {SFACE}")
        self.rec = cv2.FaceRecognizerSF.create(str(SFACE), "")

    def __call__(self, img: np.ndarray, row: np.ndarray) -> np.ndarray:
        crop = self.rec.alignCrop(img, row)
        f = self.rec.feature(crop).flatten().astype(np.float32)
        return f / (float(np.linalg.norm(f)) + 1e-9)


def face_quality_ok(row: np.ndarray, frame_w: int) -> bool:
    """Rosto de frente e com detecção confiável (pelos pontos do YuNet). Perfil, nuca, desenho e borrão dão vetores
    de identidade parecidos ENTRE SI: sem este filtro, viram uma "pessoa" que aparece no vídeo todo."""
    fw = float(row[2])
    if fw < ID_MIN_W * frame_w or float(row[14]) < ID_MIN_SCORE:
        return False
    rex, lex, nx = float(row[4]), float(row[6]), float(row[8])
    eyes = abs(lex - rex)
    if eyes < ID_MIN_EYES * fw:
        return False
    return abs(nx - (rex + lex) / 2) <= ID_MAX_NOSE * eyes


def scene_signature(img: np.ndarray, boxes: list[tuple[float, float, float, float]]) -> np.ndarray:
    """Cores do quadro SEM as pessoas (rosto alargado + corpo até a base): descreve o lugar, não quem está nele.
    Pixels coloridos entram por matiz x saturação; os sem cor, por brilho; os muito escuros (barras, sombras) não
    entram. O mesmo estúdio em ângulos diferentes dá assinaturas parecidas; uma reportagem na praia, não."""
    h, w = img.shape[:2]
    mask = np.full((h, w), 255, np.uint8)
    for x, y, bw, bh in boxes:
        x0, x1 = int(max(0.0, x - 0.6 * bw) * w), int(min(1.0, x + 1.6 * bw) * w)
        mask[int(max(0.0, y - 0.3 * bh) * h):, x0:x1] = 0
    if cv2.countNonZero(mask) < 0.1 * h * w:   # quadro tomado pela pessoa (close): usa o quadro todo
        mask[:] = 255
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    lit = cv2.inRange(hsv, (0, 0, SCENE_DARK), (180, 255, 255))
    color = cv2.bitwise_and(mask, cv2.inRange(hsv, (0, 40, SCENE_DARK), (180, 255, 255)))
    gray = cv2.bitwise_and(cv2.bitwise_and(mask, lit), cv2.bitwise_not(color))
    hs = cv2.calcHist([hsv], [0, 1], color, list(SCENE_HS), [0, 180, 40, 256]).flatten()
    gv = cv2.calcHist([hsv], [2], gray, [SCENE_GRAY], [SCENE_DARK, 256]).flatten()
    v = np.concatenate([hs, gv])
    return (v / max(1.0, float(v.sum()))).astype(np.float32)


def scene_similarity(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Coeficiente de Bhattacharyya entre assinaturas (linhas de a x linhas de b): 1 = mesmas cores, 0 = nada em
    comum. Não é dominado por uma única cor como a correlação."""
    return np.sqrt(np.clip(a, 0, None)) @ np.sqrt(np.clip(b, 0, None)).T


def load_cached_scan(path: str, duration: float, cache_dir: Path | None, cache_key: str | None,
                     fps: float = SCAN_FPS) -> Scan | None:
    """Só o cache da varredura (sem decodificar o vídeo); None se não houver."""
    import json
    base = (cache_dir / f"{cache_key}.{SCAN_VERSION}.{fps:g}fps") if cache_dir and cache_key else None
    if base and base.with_name(base.name + ".json").is_file() and base.with_name(base.name + ".npz").is_file():
        try:
            d = json.loads(base.with_name(base.name + ".json").read_text(encoding="utf-8"))
            with np.load(base.with_name(base.name + ".npz")) as z:
                return Scan([(float(t), int(n), int(bx)) for t, n, bx in d["samples"]],
                            [tuple(f) for f in d["faces"]], z["emb"].astype(np.float32),
                            z["scene"].astype(np.float32), bool(d["identity"]))
        except (ValueError, KeyError, TypeError, OSError):
            return None  # cache corrompido: quem chamou refaz
    return None


def scan_video(path: str, duration: float, cache_dir: Path | None = None, cache_key: str | None = None,
               fps: float = SCAN_FPS) -> Scan:
    """Amostra o vídeo inteiro (fps baixo) numa passada só: presença de gente, barras pretas, identidade dos rostos
    e assinatura do cenário. Tempos em segundos ABSOLUTOS. Resultado em cache (JSON + NPZ)."""
    import json
    base = (cache_dir / f"{cache_key}.{SCAN_VERSION}.{fps:g}fps") if cache_dir and cache_key else None
    cached = load_cached_scan(path, duration, cache_dir, cache_key, fps)
    if cached is not None:
        return cached
    det = FaceDetector()
    try:
        emb_model = FaceEmbedder()
    except Exception:   # sem o modelo de identidade: o resto da varredura segue
        emb_model = None
    out, faces, embs, scenes = [], [], [], []
    for t, img in iter_frames(path, 0.0, duration, fps=fps):
        found = det(img)
        i = len(out)
        out.append((round(t, 3), len(found) + det.last_tiny, int(is_boxed(img))))
        boxes = [(f.x, f.y, f.w, f.h) for f in found] + list(det.last_tiny_boxes)
        scenes.append(scene_signature(img, boxes))
        if emb_model is not None:
            for f, row in zip(found, det.last_rows):
                if face_quality_ok(row, img.shape[1]):
                    faces.append((i, *(round(float(v), 4) for v in (f.x, f.y, f.w, f.h))))
                    embs.append(emb_model(img, row))
    expected = int(duration * fps)
    if len(out) < 0.9 * expected - 2:
        # ffmpeg falhou ou parou no meio: não grava (o cache desligaria a checagem para sempre neste arquivo)
        raise RuntimeError(f"varredura incompleta: {len(out)} de ~{expected} amostras")
    scan = Scan(out, faces, np.array(embs, np.float32).reshape(-1, 128),
                np.array(scenes, np.float32).reshape(len(out), -1), emb_model is not None)
    if base:
        base.parent.mkdir(parents=True, exist_ok=True)
        tmpz = base.with_name(base.name + ".tmp.npz")
        np.savez_compressed(tmpz, emb=scan.emb.astype(np.float16), scene=scan.scene.astype(np.float16))
        tmpj = base.with_name(base.name + ".tmp.json")
        tmpj.write_text(json.dumps({"version": SCAN_VERSION, "fps": fps, "identity": scan.identity,
                                    "samples": out, "faces": faces}), encoding="utf-8")
        tmpz.replace(base.with_name(base.name + ".npz"))
        tmpj.replace(base.with_name(base.name + ".json"))   # o JSON por último: sem ele, o cache não vale
    return scan


def scan_people(path: str, duration: float, cache_dir: Path | None = None, cache_key: str | None = None,
                fps: float = SCAN_FPS) -> list[tuple[float, int, int]]:
    """[(t, pessoas em cena, barras 0/1)] do vídeo inteiro (ver scan_video)."""
    return scan_video(path, duration, cache_dir, cache_key, fps).samples


# --------------------------------------------------------------------------- terceiros com rosto, mesmo formato
ID_JOIN = 0.40        # similaridade (cosseno SFace) para juntar um rosto a uma pessoa; o limiar oficial é 0,363
ID_MERGE = 0.45       # duas "pessoas" com centros acima disso são a mesma (luz/ângulo diferentes)
CAST_MIN_S = 15.0     # elenco: aparece pelo menos 15 s no vídeo...
CAST_SPREAD_S = 120.0  # ...espalhado por pelo menos 2 min (ou 30% de um vídeo curto). Inserção é compacta.
# semelhança (Bhattacharyya) do cenário com algum quadro do elenco a partir da qual é "o mesmo lugar". Medido no vídeo
# real (2026-12-24): quadros do estúdio com gente não reconhecida 0,82-0,90 (573 amostras; 1 desenho isolado 0,32);
# reportagem de outro programa 0,31-0,72 (40-47 amostras). Limiar no meio do vão.
SCENE_FAMILIAR = 0.75
GAP_S = 2.0           # buracos de até 2 s (sem rosto, ou rosto no cenário do elenco) não partem um trecho


def cluster_faces(emb: np.ndarray) -> np.ndarray:
    """Agrupa os rostos por pessoa (dentro do vídeo). Devolve um rótulo por linha de `emb`."""
    n = len(emb)
    labels = np.full(n, -1, int)
    sums: list[np.ndarray] = []
    for i in range(n):
        if sums:
            cents = np.array([v / (np.linalg.norm(v) + 1e-9) for v in sums])
            sims = cents @ emb[i]
            j = int(np.argmax(sims))
            if sims[j] >= ID_JOIN:
                labels[i] = j
                sums[j] = sums[j] + emb[i]
                continue
        labels[i] = len(sums)
        sums.append(emb[i].copy())
    while len(sums) > 1:   # junta grupos que são a mesma pessoa
        cents = np.array([v / (np.linalg.norm(v) + 1e-9) for v in sums])
        sim = cents @ cents.T
        np.fill_diagonal(sim, -1)
        a, b = np.unravel_index(int(np.argmax(sim)), sim.shape)
        if sim[a, b] < ID_MERGE:
            break
        a, b = min(a, b), max(a, b)
        sums[a] = sums[a] + sums[b]
        sums.pop(b)
        labels[labels == b] = a
        labels[labels > b] -= 1
    return labels


def third_party_faces(scan: Scan, duration: float, min_s: float, fps: float = SCAN_FPS) -> dict:
    """Trechos com gente que NÃO é do elenco recorrente, num cenário onde o elenco nunca aparece (possível material
    de terceiros no mesmo formato: reportagem, trecho de filme, vídeo de outro canal em tela cheia).

    Elenco = pessoa que aparece >= CAST_MIN_S espalhada por >= CAST_SPREAD_S. Uma amostra é "de fora" quando tem
    rosto identificável, nenhum do elenco, e o cenário (sem as pessoas) não se parece com nenhum quadro do elenco.
    Os dois sinais juntos evitam falso alarme com o elenco de perfil (identidade ruim, mas mesmo estúdio) e com
    gente de fora no próprio cenário (plateia, equipe). Devolve spans e o porquê."""
    info = {"status": "indisponível (modelo de identidade ausente)", "spans": []}
    if not scan.identity:
        return info
    if not scan.faces:
        return {**info, "status": "sem rostos identificáveis"}
    labels = cluster_faces(scan.emb)
    times = np.array([scan.samples[f[0]][0] for f in scan.faces])
    spread_need = min(CAST_SPREAD_S, 0.3 * duration)
    people, cast = [], set()
    for lab in sorted(set(labels.tolist())):
        idx = np.where(labels == lab)[0]
        screen = len({scan.faces[i][0] for i in idx}) / fps
        first, last = float(times[idx].min()), float(times[idx].max())
        is_cast = screen >= CAST_MIN_S and last - first >= spread_need
        if is_cast:
            cast.add(lab)
        if screen >= 2.0:
            people.append({"id": lab, "screen_s": round(screen, 1), "first": round(first, 1),
                           "last": round(last, 1), "cast": is_cast})
    if not cast:
        return {**info, "status": "desligado (sem elenco recorrente)", "people": people}
    by_sample: dict[int, list[int]] = {}
    for f, lab in zip(scan.faces, labels):
        by_sample.setdefault(f[0], []).append(int(lab))
    cast_samples = sorted(i for i, labs in by_sample.items() if any(lb in cast for lb in labs))
    cast_set = set(cast_samples)
    # a identidade diz só se o ELENCO está em cena; qualquer rosto detectado (de perfil, pequeno) conta como gente
    cand = [i for i, smp in enumerate(scan.samples) if smp[1] > 0 and i not in cast_set]
    fam: dict[int, float] = {}
    if cand:
        sims = scene_similarity(scan.scene[cand], scan.scene[cast_samples])
        fam = {i: float(v) for i, v in zip(cand, sims.max(axis=1))}
    # estado por amostra: 1 = gente, sem o elenco, num cenário onde o elenco nunca aparece; -1 = elenco em cena;
    # 0 = neutro (ninguém; ou gente no cenário do elenco; ou barras pretas, que a checagem de barras já bloqueia)
    state = []
    for i, smp in enumerate(scan.samples):
        if len(smp) > 2 and smp[2]:
            state.append(0)
        elif i in cast_set:
            state.append(-1)
        elif i in fam and fam[i] < SCENE_FAMILIAR:
            state.append(1)
        else:
            state.append(0)
    spans, start, last_on = [], None, None
    step = 1.0 / fps
    for (t, *_), st in zip(scan.samples, state):
        if st == 1:
            if start is None:
                start = t
            last_on = t
        elif start is not None and (st == -1 or t - last_on > GAP_S):
            if last_on + step - start >= min_s:
                spans.append((round(start, 2), round(last_on + step, 2)))
            start = None
    if start is not None and last_on + step - start >= min_s:
        spans.append((round(start, 2), round(last_on + step, 2)))
    return {"status": "ativo", "spans": spans, "people": people, "cast": len(cast),
            "outsider_samples": sum(1 for x in state if x == 1),
            "familiarity": {round(scan.samples[i][0], 1): round(v, 2) for i, v in sorted(fam.items())}}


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
