"""Serviço de descoberta: fontes monitoradas -> vídeos -> snapshots -> Trend Score -> próximo horário.

Funções puras de banco + um cliente com a interface de cortes.youtube.YouTubeClient (injetável).
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta

from sqlalchemy import delete, desc, select
from sqlalchemy.orm import Session

from ..clock import utcnow
from ..db import audit
from ..models import Source, TrendScore, Video, VideoSnapshot
from . import scheduler
from .score import Snap, TrendParams, channel_baseline, compute

log = logging.getLogger("cortes.discovery")


def poll_source(s: Session, yt, source: Source, now: datetime | None = None, max_results: int = 15) -> list[Video]:
    """Descobre uploads novos de uma fonte monitorada. Custa 1 unidade (+1 na 1ª vez)."""
    now = now or utcnow()
    if not source.uploads_playlist_id:
        source.uploads_playlist_id = yt.uploads_playlist(source.external_id) or ""
        s.commit()
        if not source.uploads_playlist_id:
            log.warning("fonte %s sem playlist de uploads", source.external_id)
            return []
    new = []
    for it in yt.recent_uploads(source.uploads_playlist_id, max_results):
        exists = s.scalar(select(Video.id).where(Video.platform == source.platform,
                                                 Video.external_id == it["video_id"]))
        if exists:
            continue
        v = Video(platform=source.platform, external_id=it["video_id"], source_id=source.id,
                  published_at=it["published_at"], next_poll_at=now, discovered_at=now)
        s.add(v)
        new.append(v)
    s.commit()
    return new


def _baseline_for(s: Session, source_id: int | None, exclude_video: int, alpha: float) -> float | None:
    if source_id is None:
        return None
    samples = []
    vids = s.scalars(select(Video).where(Video.source_id == source_id, Video.id != exclude_video,
                                         Video.published_at.is_not(None))
                     .order_by(desc(Video.published_at)).limit(30)).all()
    for v in vids:
        snap = s.scalar(select(VideoSnapshot).where(VideoSnapshot.video_id == v.id)
                        .order_by(desc(VideoSnapshot.taken_at)).limit(1))
        if snap:
            samples.append((snap.views, (snap.taken_at - v.published_at).total_seconds() / 3600))
    return channel_baseline(samples, alpha)


def score_video(s: Session, video: Video, now: datetime, params: TrendParams | None = None,
                niche_relevance: float | None = None, reuse_potential: float | None = None,
                saturation: float = 0.0, similar_clips: int = 0) -> TrendScore | None:
    params = params or TrendParams()
    if video.published_at is None:
        return None
    snaps = [Snap(x.taken_at, x.views, x.likes, x.comments) for x in video.snapshots]
    res = compute(snaps, video.published_at, now, baseline=_baseline_for(s, video.source_id, video.id, params.alpha),
                  niche_relevance=niche_relevance, reuse_potential=reuse_potential, saturation=saturation,
                  similar_clips=similar_clips, params=params)
    ts = TrendScore(video_id=video.id, computed_at=now, score=res.score, version=res.version,
                    components={**res.components, "_confidence": res.confidence, "_metrics": res.metrics})
    s.add(ts)
    video.last_trend_score = res.score
    return ts


def poll_due(s: Session, yt, now: datetime | None = None, max_videos: int = 500) -> dict:
    """Atualiza métricas dos vídeos vencidos, em lotes de 50 (1 unidade por lote)."""
    now = now or utcnow()
    due = s.scalars(select(Video).where(Video.next_poll_at.is_not(None), Video.next_poll_at <= now)
                    .order_by(Video.next_poll_at, desc(Video.last_trend_score)).limit(max_videos)).all()
    stats = {"due": len(due), "updated": 0, "missing": 0, "retired": 0}
    for i in range(0, len(due), 50):
        batch = due[i:i + 50]
        by_id = {v.external_id: v for v in batch}
        for item in yt.videos(list(by_id)):
            v = by_id.pop(item["video_id"], None)
            if v is None:
                continue
            if item["views"] is None:  # contagem oculta/indisponível: tenta mais tarde, sem snapshot
                v.next_poll_at = scheduler.schedule(v.published_at or item["published_at"], now, v.last_trend_score)
                stats["no_views"] = stats.get("no_views", 0) + 1
                continue
            v.title = item["title"]
            v.published_at = v.published_at or item["published_at"]
            v.duration_s, v.tags = item["duration_s"], item["tags"]
            v.language = v.language or item["language"]
            s.add(VideoSnapshot(video_id=v.id, taken_at=now, views=item["views"], likes=item["likes"],
                                comments=item["comments"]))
            s.flush()
            s.refresh(v)
            score_video(s, v, now)
            v.next_poll_at = scheduler.schedule(v.published_at, now, v.last_trend_score)
            stats["updated"] += 1
            if v.next_poll_at is None:
                stats["retired"] += 1
        for v in by_id.values():  # removido/privado: para de consultar
            v.next_poll_at = None
            v.status = "unavailable"
            stats["missing"] += 1
        s.commit()
    return stats


def purge_third_party_metrics(s: Session, ttl_days: int, now: datetime | None = None) -> int:
    """Apaga snapshots e notas de vídeos de terceiros mais velhos que o TTL (regra dos 30 dias da API)."""
    now = now or utcnow()
    cutoff = now - timedelta(days=ttl_days)
    third = select(Video.id).join(Source, Source.id == Video.source_id, isouter=True).where(
        (Source.owned.is_(False)) | (Source.id.is_(None)))
    n = s.execute(delete(VideoSnapshot).where(VideoSnapshot.taken_at < cutoff, VideoSnapshot.video_id.in_(third))
                  .execution_options(synchronize_session=False)).rowcount
    n += s.execute(delete(TrendScore).where(TrendScore.computed_at < cutoff, TrendScore.video_id.in_(third))
                   .execution_options(synchronize_session=False)).rowcount
    audit(s, "purge_third_party_metrics", cutoff=cutoff.isoformat(), rows=n)
    s.commit()
    return n
