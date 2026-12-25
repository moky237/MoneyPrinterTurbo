"""Registro dos handlers de tarefas. Cada fase acrescenta os seus (transcribe, select, render, qa, publish...)."""
from __future__ import annotations

from sqlalchemy import select

from .config import get_settings
from .db import session_scope
from .models import Source
from .worker import JobContext


def discover_sources(ctx: JobContext) -> dict:
    """Checa uploads só das fontes VENCIDAS (frequência adaptativa por qualidade da fonte)."""
    from .clock import utcnow
    from .trends import discovery
    from .trends import sources as srcmod
    from .youtube import YouTubeClient
    with session_scope() as s:
        yt = YouTubeClient(s)
        now = utcnow()
        srcs = srcmod.due_sources(s, now)
        found = 0
        for i, src in enumerate(srcs):
            ctx.check()
            found += len(discovery.poll_source(s, yt, src, now=now))
            srcmod.schedule(src, now)
            s.commit()
            ctx.report(progress=(i + 1) / max(1, len(srcs)), msg=f"{i + 1}/{len(srcs)} fontes")
        return {"sources_due": len(srcs), "new_videos": found}


def discover_due(ctx: JobContext) -> dict:
    from .trends import discovery
    from .youtube import YouTubeClient
    with session_scope() as s:
        return discovery.poll_due(s, YouTubeClient(s))


def discover_purge(ctx: JobContext) -> dict:
    from .trends import discovery
    with session_scope() as s:
        return {"deleted": discovery.purge_third_party_metrics(s, get_settings().third_party_metrics_ttl_days)}


def discover_auto(ctx: JobContext) -> dict:
    """Roda todos os perfis de descoberta ativos (busca + chart + perfil de canais + promoção) e os assuntos."""
    from .models import DiscoveryProfile
    from .trends import autodiscover, topics
    from .youtube import YouTubeClient
    out = {}
    with session_scope() as s:
        yt = YouTubeClient(s)
        profs = s.scalars(select(DiscoveryProfile).where(DiscoveryProfile.active.is_(True))).all()
        for i, prof in enumerate(profs):
            ctx.check()
            out[prof.name] = autodiscover.run_profile(s, yt, prof)
            ctx.report(progress=(i + 1) / max(1, len(profs)) * 0.9, msg=f"perfil {prof.name}")
        out["topics"] = len(topics.update_topics(s))
    return out


def discover_topics(ctx: JobContext) -> dict:
    from .trends import topics
    with session_scope() as s:
        return {"topics": len(topics.update_topics(s))}


HANDLERS = {
    "discover.auto": discover_auto,
    "discover.topics": discover_topics,
    "discover.sources": discover_sources,
    "discover.due": discover_due,
    "discover.purge": discover_purge,
}


def _register_more() -> None:
    from .production import HANDLERS as prod
    HANDLERS.update(prod)
    try:
        from .publishing.queue import HANDLERS as pub
        HANDLERS.update(pub)
    except ImportError:
        pass
    try:
        from .maintenance import HANDLERS as maint
        HANDLERS.update(maint)
    except ImportError:
        pass
    try:
        from .partners import HANDLERS as part
        HANDLERS.update(part)
    except ImportError:
        pass


_register_more()
