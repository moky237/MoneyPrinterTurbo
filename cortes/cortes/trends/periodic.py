"""Agendamento recorrente (DISC-08) sem serviço extra: `cortes tick` enfileira tarefas com chave idempotente
por janela de tempo. Chamar a cada 5-15 min pelo Agendador de Tarefas do Windows (ou cron na VPS); chamar
duas vezes na mesma janela não duplica nada.
"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy.orm import Session

from .. import jobs
from ..clock import utcnow

# tarefa -> (intervalo em minutos, prioridade)
PERIODIC = {
    "discover.due": (15, 50),       # snapshots vencidos (batchGetStats: balde próprio)
    "discover.sources": (60, 60),   # uploads novos das fontes monitoradas (1 unidade por fonte)
    "discover.auto": (360, 70),     # busca + chart + perfil de canais (balde de busca: ~100/dia)
    "discover.purge": (1440, 90),   # regra dos 30 dias
    "external.collect": (360, 65),  # indicador próprio (Wikipedia/Trends RSS/podcasts): fora da cota do YouTube
    "partners.refresh": (1440, 85),  # só dados já coletados: não gasta cota
    "publish.reconcile": (30, 30),  # confere envios incertos (só chama a rede com publicação real ligada)
    "maintenance.cleanup": (1440, 95),
}
# filas independentes por rede: uma tarefa por rede a cada 10 min (rede travada não segura as outras)
PER_PLATFORM = {"publish.platform": (10, 35)}
PLATFORMS = ("youtube", "tiktok", "instagram", "facebook")


def window_key(kind: str, minutes: int, now: datetime) -> str:
    slot = int(now.timestamp() // (minutes * 60))
    return f"periodic:{kind}:{minutes}:{slot}"


def enqueue_periodic(s: Session, now: datetime | None = None) -> dict:
    now = now or utcnow()
    out = {}
    from sqlalchemy import func, select
    from ..models import Job, Publication
    pending = dict(s.execute(select(Publication.platform, func.count(Publication.id)).where(
        Publication.status.in_(("scheduled", "failed")), Publication.scheduled_at <= now)
        .group_by(Publication.platform)).all())
    open_sends = s.scalar(select(func.count(Publication.id)).where(
        Publication.status.in_(("sending", "uncertain", "in_service")))) or 0
    for kind, (minutes, prio) in PERIODIC.items():
        if kind == "publish.reconcile" and not open_sends:
            continue   # nada a conferir: não enche a fila de tarefas vazias
        job = jobs.enqueue(s, kind, {}, idempotency_key=window_key(kind, minutes, now), priority=prio,
                           max_attempts=3)
        out[kind] = job.id
    for kind, (minutes, prio) in PER_PLATFORM.items():
        for pf in PLATFORMS:
            if not pending.get(pf):
                continue
            busy = s.scalar(select(func.count(Job.id)).where(
                Job.kind == kind, Job.status.in_(("queued", "running", "failed")),
                Job.payload["platform"].as_string() == pf)) or 0
            if busy:
                continue   # um lote desta rede ainda aberto: não empilha outro (ver publishing.queue)
            job = jobs.enqueue(s, kind, {"platform": pf}, idempotency_key=window_key(f"{kind}:{pf}", minutes, now),
                               priority=prio, max_attempts=3)
            out[f"{kind}:{pf}"] = job.id
    return out
