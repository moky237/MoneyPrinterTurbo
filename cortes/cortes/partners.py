"""Possíveis parceiros comerciais (criadores com vídeos longos frequentes, podcasts, canais em crescimento).

Conformidade (R6, item h): sem a emenda de métricas derivadas, NÃO se atribui nota/ranking a canal. O módulo só
junta FATOS brutos já obtidos pelo radar (inscritos, nº de vídeos, uploads e vídeos longos dos últimos 30 dias,
contagens simples) e marca critérios atendidos (filtros). A ordenação é por um fato bruto escolhido no painel.
Com CORTES_YT_DERIVED_METRICS=1 (emenda aprovada), dá para acrescentar nota — não implementado de propósito.

Fatos vêm da YouTube API sem OAuth: expiram em 30 dias como o resto (purge limpa `facts`). Status, notas e a
decisão de contato são NOSSOS e ficam. Nenhum contato é feito pelo sistema: "contatado" é marcado à mão.
Também usa o top de podcasts da Apple (fonte externa) só para MARCAR que o nome aparece lá — sem misturar números.
"""
from __future__ import annotations

import re
import statistics
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .clock import utcnow
from .db import session_scope
from .models import ExternalSignal, PartnerLead, Source, Video
from .trends.signals import normalize

LONG_S = 20 * 60
PODCAST = re.compile(r"\b(podcast|podcasts|cast|ep\.?\s?\d+|epis[oó]dio|entrevista|papo|conversa|flow|mesa)\b", re.I)
CRITERIA = {
    "longos_frequentes": "publica vídeos longos (≥ 20 min) com frequência (≥ 4 nos últimos 30 dias)",
    "podcast": "formato podcast/entrevista (pelo nome do canal ou títulos)",
    "pequeno_medio": "canal pequeno ou médio (5 mil a 500 mil inscritos)",
    "ativo": "publicou nos últimos 14 dias",
    "sem_cortes": "nenhum canal de cortes desse criador encontrado no nosso radar",
    "podcast_em_alta": "aparece no top de podcasts da Apple Brasil (fonte externa)",
    "engajamento": "comentários e curtidas registrados nos vídeos recentes (números brutos no detalhe)",
}
CLIP_CHANNEL = re.compile(r"\bcortes?\b|\bclips?\b|\bmelhores momentos\b", re.I)
SORTABLE = {"long_30d", "uploads_30d", "subscribers", "views_recent_total", "comments_recent_total"}


def _facts(s: Session, src: Source, now: datetime) -> dict:
    since = now - timedelta(days=30)
    vids = s.scalars(select(Video).where(Video.source_id == src.id, Video.published_at.is_not(None),
                                         Video.published_at >= since, Video.status != "off_language")).all()
    longs = [v for v in vids if (v.duration_s or 0) >= LONG_S]
    last_pub = s.scalar(select(func.max(Video.published_at)).where(Video.source_id == src.id))
    views = comments = likes = 0
    for v in vids:
        snap = v.snapshots[-1] if v.snapshots else None
        if snap:
            views += snap.views or 0
            comments += snap.comments or 0
            likes += snap.likes or 0
    prof = src.profile or {}
    durs = [v.duration_s for v in vids if v.duration_s]
    up = prof.get("uploads_recent") or {}   # lista de uploads do próprio canal (partners.enrich), mais fiel
    if up.get("at") and datetime.fromisoformat(up["at"]) >= now - timedelta(days=7):
        items = [x for x in up.get("items", []) if x.get("p") and datetime.fromisoformat(x["p"]) >= since]
        longs_n = sum(1 for x in items if (x.get("d") or 0) >= LONG_S)
        idurs = [x["d"] for x in items if x.get("d")]
        return {**_base_facts(prof, src, now, vids, views, likes, comments, last_pub),
                "uploads_30d": len(items), "long_30d": longs_n, "uploads_source": "lista de uploads do canal",
                "median_duration_min": round(statistics.median(idurs) / 60, 1) if idurs else None}
    return {**_base_facts(prof, src, now, vids, views, likes, comments, last_pub),
            "uploads_30d": len(vids), "long_30d": len(longs), "uploads_source": "vídeos vistos pelo radar (parcial)",
            "median_duration_min": round(statistics.median(durs) / 60, 1) if durs else None}


def _base_facts(prof, src, now, vids, views, likes, comments, last_pub) -> dict:
    return {"subscribers": prof.get("subscribers"), "video_count": prof.get("video_count"),
            "country": prof.get("country"),
            "last_published_at": last_pub.isoformat() + "Z" if last_pub else None,
            "views_recent_total": views, "likes_recent_total": likes, "comments_recent_total": comments,
            "titles": [v.title[:120] for v in sorted(vids, key=lambda x: x.published_at, reverse=True)[:5]],
            "collected_at": now.isoformat() + "Z", "profiled_at": src.profiled_at.isoformat() + "Z"
            if src.profiled_at else None}


def _flags(s: Session, src: Source, f: dict, now: datetime, clip_titles: list[str], podcasts: set[str]) -> list[str]:
    out = []
    if f["long_30d"] >= 4:
        out.append("longos_frequentes")
    if PODCAST.search(src.name or "") or sum(bool(PODCAST.search(t)) for t in f["titles"]) >= 2:
        out.append("podcast")
    if f["subscribers"] is not None and 5_000 <= f["subscribers"] <= 500_000:
        out.append("pequeno_medio")
    if f["last_published_at"] and datetime.fromisoformat(f["last_published_at"][:-1]) >= now - timedelta(days=14):
        out.append("ativo")
    name = normalize(src.name or "")
    if name and len(name) >= 4 and not any(name in t for t in clip_titles):
        out.append("sem_cortes")
    if name and name in podcasts:
        out.append("podcast_em_alta")
    if f["comments_recent_total"] or f["likes_recent_total"]:
        out.append("engajamento")
    return out


def _reasons(f: dict, flags: list[str]) -> list[str]:
    r = []
    if "longos_frequentes" in flags:
        r.append(f"{f['long_30d']} vídeos longos nos últimos 30 dias (mediana {f['median_duration_min']} min): "
                 "material farto para cortes")
    if "podcast" in flags:
        r.append("formato de conversa/entrevista, que costuma render trechos curtos autossuficientes")
    if "pequeno_medio" in flags:
        r.append(f"{f['subscribers']:,} inscritos: porte em que uma operação de cortes faz diferença".replace(",", "."))
    if "sem_cortes" in flags:
        r.append("não achamos canal de cortes dele no radar (verificar manualmente antes de propor)")
    if "podcast_em_alta" in flags:
        r.append("está no top de podcasts da Apple Brasil (fonte externa, não é do YouTube)")
    if "ativo" not in flags:
        r.append("atenção: sem publicação nos últimos 14 dias")
    return r


def refresh(s: Session, now: datetime | None = None, min_long: int = 2) -> dict:
    """Recalcula fatos e critérios de todos os canais com perfil (só dados já coletados: não gasta cota)."""
    now = now or utcnow()
    clip_titles = [normalize(t) for (t,) in s.execute(select(Video.title).where(
        Video.title.ilike("%corte%"), Video.discovered_at >= now - timedelta(days=30)))]
    # nomes de canais de cortes vistos no radar ("Cortes Podcast 3 Irmãos" -> existe operação de cortes do criador)
    clip_titles += [normalize(n) for (n,) in s.execute(select(Source.name)) if n and CLIP_CHANNEL.search(n)]
    pod_since = now - timedelta(days=3)
    podcasts = {k for (k,) in s.execute(select(ExternalSignal.key).where(
        ExternalSignal.source == "apple_podcasts", ExternalSignal.taken_at >= pod_since))}
    from .trends.language import base as lang_base, radar_languages
    ok = radar_languages(s)
    n_new = n_upd = 0
    srcs = s.scalars(select(Source).where(Source.owned.is_(False), Source.profiled_at.is_not(None))).all()
    for src in srcs:
        if CLIP_CHANNEL.search(src.name or ""):
            continue   # já é uma operação de cortes (de terceiros): não é o criador original
        langs = {lang_base(l) for (l,) in s.execute(select(Video.language).where(Video.source_id == src.id))}
        if ok and not (langs & ok):
            continue   # nenhum vídeo no idioma do radar
        f = _facts(s, src, now)
        flags = _flags(s, src, f, now, [t for t in clip_titles if src.name and normalize(src.name) in t], podcasts)
        lead = s.scalar(select(PartnerLead).where(PartnerLead.source_id == src.id))
        relevant = f["long_30d"] >= min_long or "podcast" in flags
        if lead is None and not relevant:
            continue
        if lead is None:
            lead = PartnerLead(source_id=src.id)
            s.add(lead)
            n_new += 1
        else:
            n_upd += 1
        lead.facts, lead.flags, lead.reasons = f, flags, _reasons(f, flags)
    s.flush()
    return {"new": n_new, "updated": n_upd, "sources_checked": len(srcs)}


def purge_facts(s: Session, ttl_days: int = 30, now: datetime | None = None) -> int:
    """Fatos da API expiram com o TTL; status/notas (nossos) ficam."""
    now = now or utcnow()
    n = 0
    for lead in s.scalars(select(PartnerLead)):
        at = (lead.facts or {}).get("collected_at")
        if at and datetime.fromisoformat(at[:-1]) < now - timedelta(days=ttl_days):
            lead.facts, lead.reasons = {}, ["fatos expirados (regra dos 30 dias); aguardando nova coleta"]
            n += 1
    return n


def listing(s: Session, *, flags: list[str] | None = None, status: str = "", sort: str = "long_30d",
            limit: int = 200) -> list[dict]:
    sort = sort if sort in SORTABLE else "long_30d"
    rows = s.execute(select(PartnerLead, Source).join(Source, Source.id == PartnerLead.source_id)).all()
    out = []
    for lead, src in rows:
        if status and lead.status != status:
            continue
        if flags and not set(flags) <= set(lead.flags or []):
            continue
        f = lead.facts or {}
        out.append({"id": lead.id, "status": lead.status, "notes": lead.notes, "flags": lead.flags or [],
                    "reasons": lead.reasons or [], "facts": f, "source_id": src.id, "name": src.name,
                    "niche": src.niche, "url": src.url or (f"https://www.youtube.com/channel/{src.external_id}"
                                                           if src.platform == "youtube" else ""),
                    "has_license": any(l.revoked_at is None for l in src.licenses)})
    out.sort(key=lambda r: -((r["facts"] or {}).get(sort) or 0))
    return out[:limit]


def enrich(s: Session, yt, limit: int = 20, now: datetime | None = None) -> dict:
    """Busca a lista de uploads recentes (playlistItems, 1 unidade) e as durações (videos.list, 1 unidade por 50)
    dos possíveis parceiros sem lista fresca. Dado bruto do próprio canal; expira com o perfil (30 dias)."""
    now = now or utcnow()
    out = {"enriched": 0, "units": 0}
    leads = s.execute(select(PartnerLead, Source).join(Source, Source.id == PartnerLead.source_id)
                      .where(PartnerLead.status.in_(("new", "shortlisted")))).all()
    for lead, src in leads[:limit * 3]:
        if out["enriched"] >= limit:
            break
        up = (src.profile or {}).get("uploads_recent") or {}
        if up.get("at") and datetime.fromisoformat(up["at"]) >= now - timedelta(days=3):
            continue
        pl = src.uploads_playlist_id or yt.uploads_playlist(src.external_id)
        if not pl:
            continue
        src.uploads_playlist_id = pl
        items = yt.recent_uploads(pl, 25)
        durs = {v["video_id"]: v.get("duration_s") for v in yt.videos([i["video_id"] for i in items])} if items else {}
        out["units"] += 2
        src.profile = {**(src.profile or {}), "uploads_recent": {
            "at": now.isoformat(), "items": [{"p": i["published_at"].isoformat() if i["published_at"] else None,
                                              "d": durs.get(i["video_id"])} for i in items]}}
        out["enriched"] += 1
        s.commit()
    refresh(s, now)
    return out


def partners_enrich(ctx) -> dict:
    from .youtube import YouTubeClient
    with session_scope() as s:
        return enrich(s, YouTubeClient(s), int(ctx.payload.get("limit", 20)))


def partners_refresh(ctx) -> dict:
    with session_scope() as s:
        return refresh(s)


HANDLERS = {"partners.refresh": partners_refresh, "partners.enrich": partners_enrich}
