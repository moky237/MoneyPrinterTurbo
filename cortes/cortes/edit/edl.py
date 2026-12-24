"""Lista de edição (EDL) do corte: remoção de pausas (jump cuts) e mapeamento de tempo fonte -> saída (EDT-04).

Pausas entre palavras maiores que GAP_MAX viram KEEP_GAP (R4: 0,45 s -> 0,20 s). As bordas de cada trecho mantido
são alinhadas à grade de quadros (1/fps): áudio e vídeo cortam no mesmo instante e não acumulam
dessincronia (com 40 cortes, 1 quadro de erro por corte daria ~1,3 s de atraso no fim).
"""
from __future__ import annotations

import math
from dataclasses import dataclass

GAP_MAX = 0.45
KEEP_GAP = 0.20
PAD = 0.08          # respiro antes da 1ª palavra e depois da última de cada trecho
MIN_SEG = 0.25


@dataclass
class EDL:
    segments: list[tuple[float, float]]   # (início, fim) em segundos RELATIVOS ao início do corte na fonte
    fps: float

    @property
    def duration(self) -> float:
        return sum(b - a for a, b in self.segments)

    def frame_kept(self, i: int) -> bool:
        t = (i + 0.5) / self.fps
        return any(a <= t < b for a, b in self.segments)

    def map_time(self, t: float) -> float | None:
        """Tempo relativo na fonte -> tempo na saída (None se cai numa pausa removida)."""
        acc = 0.0
        for a, b in self.segments:
            if t < a:
                return None
            if t < b:
                return acc + (t - a)
            acc += b - a
        return None

    def map_clamped(self, t: float) -> float:
        """Como map_time, mas tempos dentro de pausas removidas grudam na borda seguinte."""
        acc = 0.0
        for a, b in self.segments:
            if t < a:
                return acc
            if t < b:
                return acc + (t - a)
            acc += b - a
        return acc


def build_edl(words: list[dict], clip_start: float, clip_end: float, fps: float, remove_pauses: bool = True) -> EDL:
    """words: [{w, s, e}] em segundos ABSOLUTOS. Devolve trechos relativos a clip_start, na grade de quadros."""
    dur = clip_end - clip_start
    ws = [w for w in words if w["e"] > clip_start and w["s"] < clip_end]
    snap_a = lambda t: max(0.0, math.floor(t * fps) / fps)
    snap_b = lambda t: min(math.floor(dur * fps) / fps, math.ceil(t * fps) / fps)
    if not remove_pauses or not ws:
        return EDL([(0.0, snap_b(dur))], fps)
    segs: list[list[float]] = []
    cur = [max(0.0, ws[0]["s"] - clip_start - PAD), ws[0]["e"] - clip_start]
    for w in ws[1:]:
        s, e = w["s"] - clip_start, w["e"] - clip_start
        if s - cur[1] > GAP_MAX:
            half = KEEP_GAP / 2
            cur[1] += half
            segs.append(cur)
            cur = [s - half, e]
        else:
            cur[1] = max(cur[1], e)
    cur[1] = min(dur, cur[1] + PAD + 0.12)  # deixa a última sílaba respirar
    segs.append(cur)
    out: list[tuple[float, float]] = []
    for a, b in segs:
        a, b = snap_a(a), snap_b(b)
        if b - a < MIN_SEG:
            continue
        if out and a <= out[-1][1]:
            out[-1] = (out[-1][0], max(out[-1][1], b))
        else:
            out.append((a, b))
    return EDL(out or [(0.0, snap_b(dur))], fps)
