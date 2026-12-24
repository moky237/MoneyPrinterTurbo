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
}


def window_key(kind: str, minutes: int, now: datetime) -> str:
    slot = int(now.timestamp() // (minutes * 60))
    return f"periodic:{kind}:{minutes}:{slot}"


def enqueue_periodic(s: Session, now: datetime | None = None) -> dict:
    now = now or utcnow()
    out = {}
    for kind, (minutes, prio) in PERIODIC.items():
        job = jobs.enqueue(s, kind, {}, idempotency_key=window_key(kind, minutes, now), priority=prio,
                           max_attempts=3)
        out[kind] = job.id
    return out
