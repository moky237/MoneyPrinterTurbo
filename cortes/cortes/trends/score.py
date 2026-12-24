"""Trend Score (versão trend-v2): previsão EXPERIMENTAL de oportunidade, 0-100.

Não usa views absolutas como critério. Cada componente vai de 0 a 1 e fica gravado (components) para
auditoria e calibração posterior com resultados reais (docs/03-TREND-DISCOVERY.md, docs/09-ANALYTICS.md).
Componentes sem dados suficientes ficam de fora e os pesos são renormalizados; `confidence` diz quanto
do peso total foi efetivamente medido.

Hipóteses a calibrar (não são fatos):
- crescimento de views ~ idade^alpha (alpha=0.5) para comparar vídeos de idades diferentes do mesmo canal;
- janela de oportunidade decai com tau=48h.

trend-v2 (2026-12-24, após revisão): linha de base do canal separada por formato (Short x longo) e obtida do
histórico recente do canal mesmo para vídeos achados por busca; saturação, relevância de nicho e potencial de
reaproveitamento passaram a ser calculados (trends/signals.py, trends/topics.py); peso da velocidade absoluta
reduzido (favorecia canais grandes) e o do desempenho relativo ao canal aumentado.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import datetime
from statistics import median
from typing import Sequence

VERSION = "trend-v2"
SHORT_MAX_S = 180.0  # Shorts podem ter até 3 min (2024-10); acima disso é vídeo longo


@dataclass(frozen=True)
class Snap:
    taken_at: datetime
    views: int
    likes: int | None = None
    comments: int | None = None


@dataclass
class TrendParams:
    vph_ref: float = 20_000.0        # views/hora que vale 1.0 em "velocity" (escala log)
    engagement_ref: float = 0.05     # (likes + 3*comentários)/views que vale 1.0
    age_tau_h: float = 48.0
    alpha: float = 0.5
    saturation_weight: float = 0.6   # quanto a saturação derruba a nota (multiplicativo)
    weights: dict[str, float] = field(default_factory=lambda: {
        "velocity": 0.12, "growth": 0.12, "acceleration": 0.10, "engagement": 0.08, "freshness": 0.12,
        "outperformance": 0.24, "niche_relevance": 0.12, "reuse_potential": 0.10,
    })


@dataclass
class TrendResult:
    score: float
    confidence: float
    components: dict[str, float]
    metrics: dict[str, float]
    version: str = VERSION

    def as_dict(self) -> dict:
        return {"score": self.score, "confidence": self.confidence, "components": self.components,
                "metrics": self.metrics, "version": self.version}


def _hours(a: datetime, b: datetime) -> float:
    return (b - a).total_seconds() / 3600.0


def _clip01(x: float) -> float:
    return 0.0 if x != x else max(0.0, min(1.0, x))  # x != x -> NaN


def _sigmoid(x: float) -> float:
    x = max(-60.0, min(60.0, x))  # evita OverflowError (ex.: velocidade cai a zero entre snapshots próximos)
    return 1.0 / (1.0 + math.exp(-x))


def _log_ratio01(value: float, ref: float) -> float:
    return _clip01(math.log10(1 + max(0.0, value)) / math.log10(1 + ref))


def normalized_reach(views: int, age_h: float, alpha: float = 0.5) -> float:
    """Views ajustadas pela idade: permite comparar um vídeo de 3h com outro de 3 dias do mesmo canal."""
    return views / (max(age_h, 0.25) ** alpha)


def channel_baseline(samples: Sequence[tuple[int, float]], alpha: float = 0.5) -> float | None:
    """Mediana do alcance normalizado dos vídeos recentes do canal. samples = [(views, idade_h)]."""
    vals = [normalized_reach(v, a, alpha) for v, a in samples if a > 0 and v is not None]
    return median(vals) if len(vals) >= 3 else None


def video_format(duration_s: float | None) -> str:
    if duration_s is None:
        return "unknown"
    return "short" if duration_s <= SHORT_MAX_S else "long"


def velocities(snaps: Sequence[Snap]) -> list[tuple[datetime, float]]:
    """Views/hora entre snapshots consecutivos (ponto médio do intervalo)."""
    out = []
    for a, b in zip(snaps, snaps[1:]):
        dt = _hours(a.taken_at, b.taken_at)
        if dt <= 0:
            continue
        out.append((a.taken_at + (b.taken_at - a.taken_at) / 2, max(0.0, (b.views - a.views) / dt)))
    return out


def compute(snaps: Sequence[Snap], published_at: datetime, now: datetime, *, baseline: float | None = None,
            niche_relevance: float | None = None, reuse_potential: float | None = None,
            saturation: float = 0.0, similar_clips: int = 0, params: TrendParams | None = None) -> TrendResult:
    p = params or TrendParams()
    snaps = sorted((s for s in snaps if s.views is not None), key=lambda s: s.taken_at)
    if not snaps:
        return TrendResult(0.0, 0.0, {}, {})
    last = snaps[-1]
    age_h = max(_hours(published_at, last.taken_at), 0.25)
    comp: dict[str, float] = {}
    met: dict[str, float] = {"age_h": round(age_h, 2), "views": last.views}

    lifetime_vph = last.views / age_h
    met["lifetime_vph"] = round(lifetime_vph, 2)
    vel = velocities(snaps)
    if vel:
        cur_vph = vel[-1][1]
        met["current_vph"] = round(cur_vph, 2)
        comp["velocity"] = _log_ratio01(cur_vph, p.vph_ref)
        # crescimento: velocidade atual vs média da vida do vídeo (>1 = ganhando tração agora)
        ratio = cur_vph / lifetime_vph if lifetime_vph > 0 else 0.0
        met["growth_ratio"] = round(ratio, 3)
        comp["growth"] = _clip01(_sigmoid(2.0 * math.log2(ratio)) if ratio > 0 else 0.0)
    else:
        # um snapshot só: a média da vida inteira é a única velocidade conhecida
        comp["velocity"] = _log_ratio01(lifetime_vph, p.vph_ref) * 0.8
    if len(vel) >= 2:
        (t1, v1), (t2, v2) = vel[-2], vel[-1]
        dt = _hours(t1, t2)
        if dt > 0:
            rel_acc = (v2 - v1) / dt / max(v1, 1.0)  # aceleração relativa por hora
            met["rel_acceleration_per_h"] = round(rel_acc, 4)
            comp["acceleration"] = _clip01(_sigmoid(4.0 * rel_acc))
    if last.views > 0 and (last.likes is not None or last.comments is not None):
        eng = ((last.likes or 0) + 3 * (last.comments or 0)) / last.views
        met["engagement_rate"] = round(eng, 4)
        comp["engagement"] = _clip01(eng / p.engagement_ref)
    comp["freshness"] = _clip01(math.exp(-_hours(published_at, now) / p.age_tau_h))
    if baseline and baseline > 0:
        ratio = normalized_reach(last.views, age_h, p.alpha) / baseline
        met["outperformance_ratio"] = round(ratio, 3)
        comp["outperformance"] = _clip01(_sigmoid(1.5 * math.log2(max(ratio, 1e-6))))
    if niche_relevance is not None:
        comp["niche_relevance"] = _clip01(niche_relevance)
    if reuse_potential is not None:
        comp["reuse_potential"] = _clip01(reuse_potential)

    total_w = sum(p.weights.values())
    used_w = sum(p.weights[k] for k in comp if k in p.weights)
    base = sum(comp[k] * p.weights[k] for k in comp if k in p.weights) / used_w if used_w else 0.0
    sat = _clip01(max(saturation, 1 - math.exp(-similar_clips / 5.0)))
    comp["saturation"] = round(sat, 4)
    score = 100.0 * base * (1 - p.saturation_weight * sat)
    return TrendResult(round(score, 2), round(used_w / total_w, 3),
                       {k: round(v, 4) for k, v in comp.items()}, met)
