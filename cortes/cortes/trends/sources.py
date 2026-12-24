"""Manutenção automática da lista de fontes do radar (DISC-09/10/11).

- Aprendizado por fonte: `quality` = média móvel exponencial (EMA) das oportunidades daquela fonte (0-100).
  Entradas: Trend Score dos vídeos novos (só com métricas derivadas liberadas) e revisão humana de cortes
  (aprovado = sinal forte positivo, rejeitado = leve negativo; dado NOSSO, permitido sem a emenda da API).
- Frequência adaptativa: fonte boa é checada a cada 1 h, média a cada 6 h, fraca a cada 24 h.
- Rebaixamento: fonte promovida automaticamente que segue fraca (≥ 5 amostras e quality < 25) deixa de ser
  monitorada. Fontes cadastradas à mão nunca são rebaixadas sozinhas (o cadastro manual é escolha do operador).
- Canal pequeno viralizando: < 50 mil inscritos e vídeo ≥ 3x acima da linha de base do próprio canal.
- Expansão: canais em destaque (channelSections) das melhores fontes entram como candidatos (discovered_via=related).
"""
from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Source

EMA_ALPHA = 0.25
SMALL_CHANNEL_SUBS = 50_000
SMALL_VIRAL_RATIO = 3.0
DEMOTE_BELOW = 25.0
DEMOTE_MIN_SAMPLES = 5


def update_quality(src: Source, value: float, weight: float = 1.0) -> float:
    a = min(1.0, EMA_ALPHA * weight)
    src.quality = value if src.quality is None else (1 - a) * src.quality + a * value
    src.quality = round(src.quality, 2)
    src.quality_n = (src.quality_n or 0) + 1
    return src.quality


def check_interval(src: Source) -> timedelta:
    q = src.quality
    if q is None:
        return timedelta(hours=3)
    if q >= 60:
        return timedelta(hours=1)
    if q >= 35:
        return timedelta(hours=6)
    return timedelta(hours=24)


def schedule(src: Source, now: datetime) -> None:
    src.next_check_at = now + check_interval(src)


def due_sources(s: Session, now: datetime, limit: int = 500) -> list[Source]:
    return list(s.scalars(select(Source).where(
        Source.monitored.is_(True), (Source.next_check_at.is_(None)) | (Source.next_check_at <= now))
        .order_by(Source.next_check_at.is_not(None), Source.next_check_at).limit(limit)))


def is_small_viral(src: Source | None, outperformance_ratio: float | None) -> bool:
    subs = ((src.profile or {}).get("subscribers") if src else None)
    return bool(subs is not None and subs < SMALL_CHANNEL_SUBS and outperformance_ratio is not None
                and outperformance_ratio >= SMALL_VIRAL_RATIO)


def review_sources(s: Session, profile_id: int | None = None) -> list[int]:
    """Rebaixa fontes promovidas automaticamente que seguem fracas. Devolve ids rebaixados."""
    q = select(Source).where(Source.monitored.is_(True), Source.discovered_via != "manual",
                             Source.monitor_reason.like("promovido%"))
    if profile_id is not None:
        q = q.where(Source.discovery_profile_id == profile_id)
    out = []
    for src in s.scalars(q):
        if (src.quality_n or 0) >= DEMOTE_MIN_SAMPLES and src.quality is not None and src.quality < DEMOTE_BELOW:
            src.monitored = False
            src.monitor_reason = f"rebaixado automaticamente: qualidade média {src.quality:.0f} em {src.quality_n} amostras"
            out.append(src.id)
    return out


def on_clip_reviewed(s: Session, source_id: int | None, approved: bool) -> None:
    """Revisão humana alimenta o aprendizado da fonte (aprovar pesa 2x um Trend Score)."""
    if source_id is None:
        return
    src = s.get(Source, source_id)
    if src is not None:
        update_quality(src, 100.0 if approved else 20.0, weight=2.0 if approved else 1.0)


def expand_related(s: Session, yt, profile, now: datetime, max_sources: int = 3) -> int:
    """Lê os canais em destaque das melhores fontes monitoradas (1 unidade cada) e cria candidatos."""
    state = dict(profile.state or {})
    done = set(state.get("related_checked", []))
    srcs = s.scalars(select(Source).where(Source.discovery_profile_id == profile.id, Source.monitored.is_(True),
                                          Source.platform == "youtube")
                     .order_by(Source.quality.desc().nulls_last())).all()
    new = 0
    checked = 0
    for src in srcs:
        if checked >= max_sources:
            break
        if src.external_id in done:
            continue
        checked += 1
        done.add(src.external_id)
        try:
            featured = yt.featured_channels(src.external_id)
        except Exception as e:  # erro de um canal (removido, sem seções) não derruba a descoberta
            from ..quota import QuotaExceeded
            if isinstance(e, QuotaExceeded):
                raise
            featured = []
        for ch_id in featured:
            if s.scalar(select(Source.id).where(Source.platform == "youtube", Source.external_id == ch_id)):
                continue
            s.add(Source(platform="youtube", external_id=ch_id, monitored=False, discovered_via="related",
                         niche=profile.niche, language=profile.language, discovery_profile_id=profile.id,
                         url=f"https://www.youtube.com/channel/{ch_id}",
                         monitor_reason=f"em destaque no canal {src.name or src.external_id}"))
            new += 1
        s.commit()
    state["related_checked"] = sorted(done)[-500:]
    profile.state = state
    return new
