"""Intervalo adaptativo de monitoramento: vídeo novo e promissor é consultado mais vezes.

A cota da API é o recurso escasso. Regra: frequência alta só onde a informação muda rápido
(vídeo jovem) e onde ela importa (nota alta). Depois de `stop_after_days` o vídeo sai do radar.
"""
from __future__ import annotations

from datetime import datetime, timedelta

MIN_INTERVAL = timedelta(minutes=15)
MAX_INTERVAL = timedelta(hours=48)


def next_interval(age_h: float, score: float | None, *, stop_after_days: float = 14) -> timedelta | None:
    """None = parar de monitorar."""
    if age_h > stop_after_days * 24:
        return None
    if age_h < 6:
        base = timedelta(minutes=30)
    elif age_h < 24:
        base = timedelta(hours=1)
    elif age_h < 72:
        base = timedelta(hours=3)
    elif age_h < 24 * 7:
        base = timedelta(hours=12)
    else:
        base = timedelta(hours=24)
    if score is not None:
        if score >= 70:
            base /= 2
        elif score < 25:
            base *= 2
    return max(MIN_INTERVAL, min(MAX_INTERVAL, base))


def schedule(published_at: datetime | None, now: datetime, score: float | None) -> datetime | None:
    age_h = (now - published_at).total_seconds() / 3600 if published_at else 0.0
    iv = next_interval(age_h, score)
    return None if iv is None else now + iv
