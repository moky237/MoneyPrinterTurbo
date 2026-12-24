"""Registro dos handlers de tarefas. Cada fase acrescenta os seus (transcribe, select, render, qa, publish...)."""
from __future__ import annotations

from sqlalchemy import select

from .config import get_settings
from .db import session_scope
from .models import Source
from .worker import JobContext


def discover_sources(ctx: JobContext) -> dict:
    from .trends import discovery
    from .youtube import YouTubeClient
    with session_scope() as s:
        yt = YouTubeClient(s)
        srcs = s.scalars(select(Source).where(Source.monitored.is_(True))).all()
        found = 0
        for i, src in enumerate(srcs):
            ctx.check()
            found += len(discovery.poll_source(s, yt, src))
            ctx.report(progress=(i + 1) / max(1, len(srcs)), msg=f"{i + 1}/{len(srcs)} fontes")
        return {"sources": len(srcs), "new_videos": found}


def discover_due(ctx: JobContext) -> dict:
    from .trends import discovery
    from .youtube import YouTubeClient
    with session_scope() as s:
        return discovery.poll_due(s, YouTubeClient(s))


def discover_purge(ctx: JobContext) -> dict:
    from .trends import discovery
    with session_scope() as s:
        return {"deleted": discovery.purge_third_party_metrics(s, get_settings().third_party_metrics_ttl_days)}


HANDLERS = {
    "discover.sources": discover_sources,
    "discover.due": discover_due,
    "discover.purge": discover_purge,
}
