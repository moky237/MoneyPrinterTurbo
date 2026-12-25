"""Serviço de descoberta: fontes monitoradas -> vídeos -> snapshots -> Trend Score -> próximo horário.

Funções puras de banco + um cliente com a interface de cortes.youtube.YouTubeClient (injetável).
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta

from sqlalchemy import update, delete, desc, select
from sqlalchemy.orm import Session

from ..clock import utcnow
from ..db import audit
from ..models import Source, TrendScore, Video, VideoSnapshot
from . import scheduler
from . import signals
from .score import Snap, TrendParams, channel_baseline, compute, video_format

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


def _baseline_for(s: Session, video: Video, alpha: float) -> tuple[float | None, str]:
    """Linha de base do canal no MESMO formato do vídeo (Short x longo).

    1º: vídeos do canal que já estão no radar (snapshots próprios); 2º: perfil do canal medido pela
    descoberta automática (histórico recente via playlistItems + batchGetStats). Devolve (base, origem).
    """
    if video.source_id is None:
        return None, ""
    fmt = video_format(video.duration_s)
    samples = []
    vids = s.scalars(select(Video).where(Video.source_id == video.source_id, Video.id != video.id,
                                         Video.published_at.is_not(None))
                     .order_by(desc(Video.published_at)).limit(40)).all()
    for v in vids:
        if fmt != "unknown" and video_format(v.duration_s) != fmt:
            continue
        snap = s.scalar(select(VideoSnapshot).where(VideoSnapshot.video_id == v.id)
                        .order_by(desc(VideoSnapshot.taken_at)).limit(1))
        if snap:
            samples.append((snap.views, (snap.taken_at - v.published_at).total_seconds() / 3600))
    base = channel_baseline(samples, alpha)
    if base:
        return base, "radar"
    prof = (video.source.profile or {}) if video.source else {}
    pb = prof.get(f"baseline_{fmt}") if fmt != "unknown" else None
    return (float(pb), "channel_history") if pb else (None, "")


def video_signals(video: Video, profile=None) -> tuple[float | None, float | None]:
    """(relevância de nicho, potencial de reaproveitamento) do vídeo, se houver dados."""
    src = video.source
    keywords = list(profile.keywords) if profile else []
    negative = list(profile.negative_keywords) if profile else []
    niche = signals.niche_relevance(video.title, video.tags, keywords, negative) if keywords else None
    long_share = ((src.profile or {}).get("long_share") if src else None)
    reuse = signals.reuse_potential(video.duration_s, video.category_id, video.title, long_share)
    return niche, reuse


def score_video(s: Session, video: Video, now: datetime, params: TrendParams | None = None,
                niche_relevance: float | None = None, reuse_potential: float | None = None,
                saturation: float = 0.0, similar_clips: int = 0, profile=None) -> TrendScore | None:
    params = params or TrendParams()
    if video.published_at is None:
        return None
    if profile is None and video.source is not None and video.source.discovery_profile_id:
        from ..models import DiscoveryProfile
        profile = s.get(DiscoveryProfile, video.source.discovery_profile_id)
    n2, r2 = video_signals(video, profile)
    niche_relevance = niche_relevance if niche_relevance is not None else n2
    reuse_potential = reuse_potential if reuse_potential is not None else r2
    snaps = [Snap(x.taken_at, x.views, x.likes, x.comments) for x in video.snapshots]
    base, base_src = _baseline_for(s, video, params.alpha)
    res = compute(snaps, video.published_at, now, baseline=base,
                  niche_relevance=niche_relevance, reuse_potential=reuse_potential, saturation=saturation,
                  similar_clips=similar_clips, params=params)
    res.metrics["baseline_source"] = base_src
    res.metrics["format"] = video_format(video.duration_s)
    ts = TrendScore(video_id=video.id, computed_at=now, score=res.score, version=res.version,
                    components={**res.components, "_confidence": res.confidence, "_metrics": res.metrics})
    s.add(ts)
    video.last_trend_score = res.score
    return ts


def derived_enabled(derived: bool | None = None) -> bool:
    if derived is not None:
        return derived
    from ..config import get_settings
    return get_settings().yt_derived_metrics


def simple_metrics(video: Video, now: datetime) -> dict:
    """Cálculos simples sobre dados da API, aceitos pelo guia oficial sem a emenda ("simple mathematical
    calculations": soma, subtração, média, divisão): views ganhas desde o snapshot anterior e média de views/hora
    desde a publicação. Não é nota nem comparação entre canais."""
    snaps = video.snapshots
    if not snaps:
        return {}
    last = snaps[-1]
    out = {"views": last.views, "likes": last.likes, "comments": last.comments, "taken_at": last.taken_at}
    if len(snaps) >= 2:
        prev = snaps[-2]
        out["views_gained"] = last.views - prev.views
        out["interval_h"] = round((last.taken_at - prev.taken_at).total_seconds() / 3600, 2)
        # views ganhas por hora no último intervalo (subtração e divisão: "increase in views" do guia oficial)
        if out["interval_h"] >= 0.25:
            out["recent_views_per_hour"] = round(out["views_gained"] / out["interval_h"], 1)
    if video.published_at:
        age_h = max((last.taken_at - video.published_at).total_seconds() / 3600, 0.25)
        out["avg_views_per_hour"] = round(last.views / age_h, 1)
    return out


def poll_due(s: Session, yt, now: datetime | None = None, max_videos: int = 500, derived: bool | None = None) -> dict:
    """Atualiza métricas dos vídeos vencidos, em lotes de 50.

    Vídeo que já tem título usa videos.batchGetStats (balde próprio youtube.stats, sem gastar o geral);
    só o primeiro contato usa videos.list (título, tags, categoria). Se o cliente não tiver batch_stats
    (versões antigas/dublês), cai para videos.list.
    """
    now = now or utcnow()
    due = s.scalars(select(Video).where(Video.next_poll_at.is_not(None), Video.next_poll_at <= now)
                    .order_by(Video.next_poll_at, desc(Video.last_trend_score)).limit(max_videos)).all()
    stats = {"due": len(due), "updated": 0, "missing": 0, "retired": 0, "off_language": 0}
    from .language import apply as apply_language, radar_languages
    ok = radar_languages(s)
    for i in range(0, len(due), 50):
        batch = due[i:i + 50]
        by_id = {v.external_id: v for v in batch}
        need_meta = [x for x, v in by_id.items() if not v.title]
        have_meta = [x for x, v in by_id.items() if v.title]
        items = yt.videos(need_meta) if need_meta else []
        if have_meta:
            items += yt.batch_stats(have_meta) if hasattr(yt, "batch_stats") else yt.videos(have_meta)
        for item in items:
            v = by_id.pop(item["video_id"], None)
            if v is None:
                continue
            if item["views"] is None:  # contagem oculta/indisponível: tenta mais tarde, sem snapshot
                v.next_poll_at = scheduler.schedule(v.published_at or item["published_at"], now, v.last_trend_score)
                stats["no_views"] = stats.get("no_views", 0) + 1
                continue
            if item.get("title") is not None:  # videos.list traz metadados; batchGetStats não
                v.title = item["title"]
                v.tags = item.get("tags") or []
                v.category_id = item.get("category_id") or v.category_id
                if not apply_language(v, item.get("language") or "", ok, now):
                    stats["off_language"] += 1   # 1º contato (ex.: upload de fonte monitorada) fora do idioma
                    continue
            v.published_at = v.published_at or item["published_at"]
            v.duration_s = item["duration_s"] if item.get("duration_s") is not None else v.duration_s
            s.add(VideoSnapshot(video_id=v.id, taken_at=now, views=item["views"], likes=item["likes"],
                                comments=item["comments"],
                                api="youtube.videos.list" if item.get("title") is not None else "youtube.batchGetStats"))
            s.flush()
            s.refresh(v)
            if derived_enabled(derived):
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
    from ..models import TopicSnapshot
    n += s.execute(delete(TopicSnapshot).where(TopicSnapshot.taken_at < cutoff)
                   .execution_options(synchronize_session=False)).rowcount
    for src in s.scalars(select(Source).where(Source.owned.is_(False), Source.profiled_at.is_not(None),
                                              Source.profiled_at < cutoff)).all():
        src.profile, src.profiled_at = {}, None
        src.candidate_score = None   # derivada do perfil apagado: não sobrevive a ele
        n += 1
    # cópias desnormalizadas das notas também expiram: vídeo de terceiro sem nenhuma TrendScore restante
    n += s.execute(update(Video).where(Video.id.in_(third), Video.last_trend_score.is_not(None),
                                       ~Video.id.in_(select(TrendScore.video_id)))
                   .values(last_trend_score=None).execution_options(synchronize_session=False)).rowcount
    audit(s, "purge_third_party_metrics", cutoff=cutoff.isoformat(), rows=n)
    s.commit()
    return n


def reclassify_languages(s: Session, now: datetime | None = None) -> dict:
    """Refaz a decisão de idioma de todos os vídeos guardados (sem API): para mudar o idioma do perfil ou após
    ajustar o detector. Vídeo que volta ao escopo volta a ser medido."""
    from collections import Counter

    from .language import apply as apply_language, radar_languages
    ok = radar_languages(s)
    out: Counter = Counter()
    for v in s.scalars(select(Video).where(Video.title != "")):
        before = v.status
        apply_language(v, None if v.declared_language else v.language, ok, now)
        out[v.language or "?"] += 1
        if before != v.status:
            out["->" + v.status] += 1
    s.commit()
    return {"accepted": sorted(ok), "by_language": dict(out.most_common())}
