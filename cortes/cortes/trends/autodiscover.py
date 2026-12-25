"""Descoberta automática de oportunidades (DISC-04/05): encontra vídeos e canais sem lista manual.

Uma execução de um DiscoveryProfile:
1. busca vídeos recentes por palavra-chave, em rodízio (balde youtube.search, o mais escasso: ~100/dia);
2. lê o chart mostPopular das categorias configuradas (balde geral, 1 unidade cada; sinal auxiliar);
3. registra vídeos e canais novos (canal entra como Source NÃO monitorada, discovered_via=search|trending);
4. lê metadados + métricas dos vídeos novos (videos.list, 1 unidade por 50);
5. perfila canais novos (channels.list, 1 unidade por 50) e mede o HISTÓRICO recente dos mais promissores
   (playlistItems 1 unidade + batchGetStats no balde próprio), separando Shorts de vídeos longos;
6. calcula saturação (vídeos parecidos de outros canais na janela) e o Trend Score de cada vídeo novo;
7. promove a monitorados os canais com melhor nota de candidato, até o teto do perfil.

Descobrir não autoriza nada: nenhuma mídia é baixada, e produção/publicação continuam atrás da trava de
direitos (rights.py). Tudo o que vem da API (títulos, descrições) é dado não confiável.
"""
from __future__ import annotations

import logging
import math
from datetime import datetime, timedelta
from statistics import median

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..clock import utcnow
from ..db import audit
from ..models import DiscoveryProfile, Source, Video, VideoSnapshot
from ..quota import QuotaExceeded
from . import language, scheduler, signals
from . import sources as srcmod
from .discovery import derived_enabled, score_video
from .score import normalized_reach, video_format

log = logging.getLogger("cortes.autodiscover")

HISTORY_UPLOADS = 30          # vídeos recentes lidos para a linha de base do canal
PROMOTE_MIN_SCORE = 45.0      # nota mínima de candidato para virar fonte monitorada


def _upsert_source(s: Session, channel_id: str, title: str, via: str, profile: DiscoveryProfile) -> Source:
    src = s.scalar(select(Source).where(Source.platform == "youtube", Source.external_id == channel_id))
    if src is None:
        src = Source(platform="youtube", external_id=channel_id, name=title[:300], monitored=False,
                     discovered_via=via, niche=profile.niche, language=profile.language,
                     url=f"https://www.youtube.com/channel/{channel_id}", discovery_profile_id=profile.id)
        s.add(src)
        s.flush()
    elif src.discovery_profile_id is None:
        src.discovery_profile_id = profile.id
    return src


def _upsert_video(s: Session, item: dict, src: Source, via: str, now: datetime) -> tuple[Video, bool]:
    v = s.scalar(select(Video).where(Video.platform == "youtube", Video.external_id == item["video_id"]))
    if v is not None:
        return v, False
    v = Video(platform="youtube", external_id=item["video_id"], source_id=src.id, discovered_via=via,
              published_at=item.get("published_at"), discovered_at=now, next_poll_at=now)
    s.add(v)
    s.flush()
    return v, True


def _apply_metadata(v: Video, item: dict, ok: set[str] | None = None, now: datetime | None = None) -> bool:
    """Grava metadados e decide o idioma. Devolve False se o vídeo ficou fora do idioma do radar."""
    if item.get("duration_s") is not None:
        v.duration_s = item["duration_s"]
    v.published_at = v.published_at or item.get("published_at")
    if item.get("title") is not None:
        v.title = item["title"]
        v.tags = item.get("tags") or []
        v.category_id = item.get("category_id") or ""
        return language.apply(v, item.get("language") or "", ok or set(), now)
    return True


def channel_history_baseline(uploads: list[dict], now: datetime, alpha: float = 0.5) -> dict:
    """Linha de base a partir de métricas de uploads recentes: mediana do alcance normalizado por formato."""
    by_fmt: dict[str, list[float]] = {"short": [], "long": []}
    for it in uploads:
        if it.get("views") is None or not it.get("published_at"):
            continue
        age_h = (now - it["published_at"]).total_seconds() / 3600
        if age_h < 6:  # muito novo: ainda não estabilizou, distorce a base
            continue
        fmt = video_format(it.get("duration_s"))
        if fmt in by_fmt:
            by_fmt[fmt].append(normalized_reach(it["views"], age_h, alpha))
    out: dict = {"history_n": sum(len(x) for x in by_fmt.values())}
    for fmt, vals in by_fmt.items():
        out[f"n_{fmt}"] = len(vals)
        out[f"baseline_{fmt}"] = round(median(vals), 3) if len(vals) >= 3 else None
    n = out["n_short"] + out["n_long"]
    out["long_share"] = round(out["n_long"] / n, 3) if n else None
    return out


def saturation_for(s: Session, video: Video, now: datetime, window_h: int) -> tuple[float, int]:
    """Quantos vídeos de OUTROS canais na janela tratam do mesmo assunto (títulos parecidos)."""
    if not video.title:
        return 0.0, 0
    since = now - timedelta(hours=window_h)
    rows = s.execute(select(Video.title, Video.source_id).where(
        Video.id != video.id, Video.published_at.is_not(None), Video.published_at >= since,
        Video.title != "")).all()
    similar = {src for title, src in rows
               if src != video.source_id and signals.same_subject(video.title, title)}
    n = len(similar)
    return round(1 - math.exp(-n / 4.0), 3), n


def candidate_score(s: Session, src: Source, profile: DiscoveryProfile | None = None) -> tuple[float, str]:
    """Nota 0-100 de um canal como fonte a monitorar: melhor oportunidade recente x formato x nicho."""
    best = s.scalar(select(func.max(Video.last_trend_score)).where(Video.source_id == src.id)) or 0.0
    prof = src.profile or {}
    long_share = prof.get("long_share")
    parts = [(best / 100.0, 0.6)]
    if long_share is not None:
        parts.append((long_share, 0.25))
    vids = s.scalars(select(Video).where(Video.source_id == src.id, Video.title != "")).all()
    if vids:
        kws = list(profile.keywords) if profile else []
        neg = list(profile.negative_keywords) if profile else []
        rel = [signals.niche_relevance(v.title, v.tags, kws, neg) for v in vids]  # sem palavras -> None
        rel = [r for r in rel if r is not None]
        if rel:
            parts.append((max(rel), 0.15))
    if src.quality is not None and (src.quality_n or 0) >= 2:
        parts.append((src.quality / 100.0, 0.3))  # histórico aprendido da fonte
    score = 100 * sum(p * w for p, w in parts) / sum(w for _, w in parts)
    reason = f"melhor trend {best:.0f}" + (f", {long_share:.0%} vídeos longos" if long_share is not None else "")
    # canal pequeno viralizando: bônus (oportunidade cedo, antes de virar canal grande/saturado)
    from ..models import TrendScore
    small = any((ts.components or {}).get("_metrics", {}).get("small_channel_viral")
                for ts in s.scalars(select(TrendScore).join(Video, Video.id == TrendScore.video_id)
                                    .where(Video.source_id == src.id)))
    if small:
        score = min(100.0, score + 10)
        reason += ", canal pequeno viralizando"
    return round(score, 1), reason


def run_profile(s: Session, yt, profile: DiscoveryProfile, now: datetime | None = None,
                derived: bool | None = None) -> dict:
    """derived=False (padrão sem a emenda de métricas derivadas do YouTube): coleta só dados brutos (vídeos,
    canais, métricas); não mede histórico, não calcula Trend Score/saturação, não promove canais sozinho."""
    now = now or utcnow()
    derived = derived_enabled(derived)
    st = {"searches": 0, "trending_calls": 0, "found": 0, "new_videos": 0, "new_channels": 0,
          "profiled": 0, "history": 0, "scored": 0, "promoted": 0, "quota_stop": "", "off_language": 0}
    ok = language.radar_languages(s)
    state = dict(profile.state or {})
    found: dict[str, tuple[dict, str]] = {}  # video_id -> (item, via)

    # 1) buscas em rodízio
    kws = [k for k in (profile.keywords or []) if k.strip()]
    idx = int(state.get("kw_idx", 0))
    try:
        for i in range(min(profile.searches_per_run, len(kws))):
            kw = kws[(idx + i) % len(kws)]
            for it in yt.search_videos(kw, now - timedelta(hours=profile.search_window_h),
                                       region=profile.region, language=profile.language):
                found.setdefault(it["video_id"], (it, "search"))
            st["searches"] += 1
        # 1b) assuntos em alta do indicador EXTERNO como palavra de busca (o YouTube ordena; nada é misturado).
        # Liga por perfil: state["external_searches"] = N (padrão 0). Gasta do mesmo balde de busca.
        n_ext = int(state.get("external_searches", 0) or 0)
        if n_ext > 0:
            from . import external
            done = set(state.get("external_done", [])[-50:])
            for term in [t for t in external.search_terms(s, n_ext * 2, now) if t not in done][:n_ext]:
                for it in yt.search_videos(term, now - timedelta(hours=profile.search_window_h),
                                           region=profile.region, language=profile.language):
                    found.setdefault(it["video_id"], (it, "external"))
                done.add(term)
                st["external_searches"] = st.get("external_searches", 0) + 1
            state["external_done"] = list(done)[-50:]
        # 2) chart mostPopular por categoria (sinal auxiliar)
        for cat in profile.trending_categories or []:
            for it in yt.most_popular(profile.region, str(cat)):
                found.setdefault(it["video_id"], (it, "trending"))
            st["trending_calls"] += 1
    except QuotaExceeded as e:
        st["quota_stop"] = str(e)
    # avança o rodízio pelas buscas feitas, mesmo se a cota acabou no meio (senão repetiria sempre as primeiras)
    state["kw_idx"] = (idx + st["searches"]) % max(1, len(kws))
    st["found"] = len(found)

    # 3) registra canais e vídeos novos
    new_videos: list[Video] = []
    for vid, (it, via) in found.items():
        if not it.get("channel_id"):
            continue
        before = s.scalar(select(Source.id).where(Source.platform == "youtube", Source.external_id == it["channel_id"]))
        src = _upsert_source(s, it["channel_id"], it.get("channel_title", ""), via, profile)
        st["new_channels"] += before is None
        v, created = _upsert_video(s, it, src, via, now)
        if created:
            new_videos.append(v)
            if it.get("title") is not None and it.get("views") is not None:  # mostPopular já traz tudo
                if not _apply_metadata(v, it, ok, now):
                    st["off_language"] += 1
                    continue                                   # fora do idioma: nem 1º snapshot
                s.add(VideoSnapshot(video_id=v.id, taken_at=now, views=it["views"], likes=it.get("likes"),
                                    comments=it.get("comments"), api="youtube.videos.list"))
    # IMPORTANTE: comitar antes de cada chamada à API. A reserva de cota usa conexão própria e o SQLite tem um
    # escritor por vez: transação de escrita aberta durante chamada de rede = autobloqueio ("database is locked").
    s.commit()
    st["new_videos"] = len(new_videos)

    # 4) metadados + 1º snapshot dos vídeos novos vindos da busca
    need = [v for v in new_videos if not v.snapshots]
    try:
        for i in range(0, len(need), 50):
            batch = {v.external_id: v for v in need[i:i + 50]}
            for it in yt.videos(list(batch)):
                v = batch.get(it["video_id"])
                if v is None:
                    continue
                if not _apply_metadata(v, it, ok, now):
                    st["off_language"] += 1
                    continue
                if it.get("views") is not None:
                    s.add(VideoSnapshot(video_id=v.id, taken_at=now, views=it["views"], likes=it.get("likes"),
                                        comments=it.get("comments"), api="youtube.videos.list"))
            s.commit()

        # 5) perfil dos canais (1 unidade por 50) e histórico dos mais promissores
        stale = now - timedelta(days=7)
        # canal que só trouxe vídeos de outro idioma não é perfilado (não gasta cota); canal sem vídeo (manual), sim
        has_in = select(Video.id).where(Video.source_id == Source.id, Video.status != "off_language").exists()
        has_any = select(Video.id).where(Video.source_id == Source.id).exists()
        to_profile = s.scalars(select(Source).where(
            Source.discovery_profile_id == profile.id, Source.owned.is_(False),
            (Source.profiled_at.is_(None)) | (Source.profiled_at < stale), has_in | ~has_any)).all()
        for i in range(0, len(to_profile), 50):
            batch = {x.external_id: x for x in to_profile[i:i + 50]}
            for ch in yt.channels(list(batch)):
                src = batch.get(ch["channel_id"])
                if src is None:
                    continue
                src.name = ch["title"][:300] or src.name
                src.uploads_playlist_id = src.uploads_playlist_id or ch["uploads_playlist"]
                src.profile = {**(src.profile or {}), "subscribers": ch["subscribers"], "views": ch["views"],
                               "video_count": ch["video_count"], "country": ch["country"]}
                src.profiled_at = now
                st["profiled"] += 1
            s.commit()

        # canais dos vídeos novos com mais tração bruta primeiro; só os que ainda não têm histórico
        def raw_vph(v: Video) -> float:
            if not v.snapshots or not v.published_at:
                return 0.0
            return v.snapshots[-1].views / max((now - v.published_at).total_seconds() / 3600, 0.25)
        seen: set[int] = set()
        if derived:
            for v in new_videos:  # snapshots criados por video_id não aparecem na coleção já carregada
                s.expire(v, ["snapshots"])
        for v in sorted((x for x in new_videos if x.status != "off_language"), key=raw_vph,
                        reverse=True) if derived else []:
            if st["history"] >= profile.profile_channels_per_run:
                break
            src = v.source
            if src is None or src.id in seen or (src.profile or {}).get("history_n") is not None:
                continue
            seen.add(src.id)
            if not src.uploads_playlist_id:
                continue
            ups = yt.recent_uploads(src.uploads_playlist_id, HISTORY_UPLOADS)
            ids = [u["video_id"] for u in ups if u["video_id"] != v.external_id][:50]
            stats = yt.batch_stats(ids) if ids else []
            src.profile = {**(src.profile or {}), **channel_history_baseline(stats, now)}
            st["history"] += 1
            s.commit()
    except QuotaExceeded as e:
        st["quota_stop"] = st["quota_stop"] or str(e)
    s.flush()

    # 6) saturação + Trend Score dos vídeos novos (só com métricas derivadas liberadas)
    for v in new_videos:
        s.refresh(v)
        if not v.snapshots:
            continue
        if not derived:
            v.next_poll_at = scheduler.schedule(v.published_at, now, None)
            continue
        sat, n_similar = saturation_for(s, v, now, profile.search_window_h)
        ts = score_video(s, v, now, saturation=sat, profile=profile)
        if ts is not None:
            comp = dict(ts.components)  # reatribui: mutação in-place em coluna JSON não é persistida
            small = srcmod.is_small_viral(v.source, comp.get("_metrics", {}).get("outperformance_ratio"))
            comp["_metrics"] = {**comp.get("_metrics", {}), "similar_channels": n_similar, "small_channel_viral": small}
            ts.components = comp
            if v.source is not None:
                srcmod.update_quality(v.source, v.last_trend_score or 0.0)
            v.next_poll_at = scheduler.schedule(v.published_at, now, v.last_trend_score)
            st["scored"] += 1
    s.flush()

    # 7) promoção de canais a monitorados (até o teto do perfil)
    monitored = s.scalar(select(func.count(Source.id)).where(Source.discovery_profile_id == profile.id,
                                                            Source.monitored.is_(True))) or 0
    cands = s.scalars(select(Source).where(Source.discovery_profile_id == profile.id,
                                           Source.monitored.is_(False))).all()
    scored = []
    if derived:
        for src in cands:
            sc, why = candidate_score(s, src, profile)
            src.candidate_score = sc
            src.monitor_reason = why
            scored.append((sc, src))
    else:  # nem calcula: nota de canal a partir de dados da API é métrica derivada (ADR-011)
        for src in cands:
            src.candidate_score = None
            src.monitor_reason = "aguardando revisão: métricas derivadas desativadas (CORTES_YT_DERIVED_METRICS=0)"
    st["derived_metrics"] = derived
    for sc, src in sorted(scored, key=lambda x: -x[0]):
        if monitored >= profile.max_monitored_sources or sc < PROMOTE_MIN_SCORE:
            break
        src.monitored = True
        src.monitor_reason = f"promovido automaticamente: {src.monitor_reason}"
        monitored += 1
        st["promoted"] += 1

    # 8) manutenção: rebaixa fontes fracas e expande pelos canais em destaque das melhores
    if derived:
        st["demoted"] = len(srcmod.review_sources(s, profile.id))
    try:
        profile.state = {**(profile.state or {}), **state}
        s.commit()
        st["related_new"] = srcmod.expand_related(s, yt, profile, now) if hasattr(yt, "featured_channels") else 0
        state = dict(profile.state or {})
    except QuotaExceeded as e:
        st["quota_stop"] = st["quota_stop"] or str(e)
    state["last_run_at"] = now.isoformat()
    state["last_stats"] = st
    profile.state = state
    audit(s, "discover.auto", entity_type="discovery_profile", entity_id=str(profile.id), **st)
    s.commit()
    return st
