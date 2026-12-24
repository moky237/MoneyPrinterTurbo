"""Fila de tarefas sobre o próprio banco (sem Redis nesta fase; ver docs/16-DECISIONS.md, ADR-003).

Garantias:
- Idempotência: enqueue com a mesma idempotency_key devolve a tarefa existente, não cria outra.
- Exclusão: claim é um UPDATE condicional (status/lease conferidos no WHERE); só um worker ganha.
  Funciona igual em SQLite e PostgreSQL sem SKIP LOCKED (bom para poucos workers; ver ADR-003).
- Recuperação: tarefa "running" cujo lease venceu (worker caiu) volta a ser reivindicável.
- Retentativa com backoff exponencial + jitter; esgotadas as tentativas, vira "dead" (revisão manual).
- Retomada: o handler grava checkpoint (JSON) e recebe o último checkpoint ao recomeçar.
- Capacidades: uma tarefa com requires=["gpu"] só vai para worker que declara "gpu".
"""
from __future__ import annotations

import random
from datetime import datetime, timedelta

from sqlalchemy import and_, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .clock import utcnow
from .models import Job

DEFAULT_LEASE = timedelta(minutes=5)


class LeaseLost(RuntimeError):
    """O worker perdeu o lease (outro pegou a tarefa). Deve parar sem gravar resultado."""


def enqueue(s: Session, kind: str, payload: dict | None = None, *, idempotency_key: str | None = None,
            priority: int = 100, requires: list[str] | None = None, channel_id: int | None = None,
            max_attempts: int = 5, run_after: datetime | None = None) -> Job:
    if idempotency_key:
        existing = s.scalar(select(Job).where(Job.idempotency_key == idempotency_key))
        if existing:
            return existing
    job = Job(kind=kind, payload=payload or {}, idempotency_key=idempotency_key, priority=priority,
              requires=requires or [], channel_id=channel_id, max_attempts=max_attempts,
              run_after=run_after or utcnow())
    try:
        with s.begin_nested():
            s.add(job)
            s.flush()
    except IntegrityError:  # corrida: outro processo criou a mesma chave entre o select e o insert
        existing = s.scalar(select(Job).where(Job.idempotency_key == idempotency_key))
        if existing is None:
            raise
        return existing
    return job


def _capable(job_requires: list, capabilities: set[str]) -> bool:
    return all(r in capabilities for r in (job_requires or []))


def claim(s: Session, worker_id: str, capabilities: list[str] | None = None, kinds: list[str] | None = None,
          lease: timedelta = DEFAULT_LEASE, now: datetime | None = None, scan: int = 50) -> Job | None:
    """Reivindica a próxima tarefa elegível. Faz commit (o lease precisa ficar visível aos outros)."""
    now = now or utcnow()
    caps = set(capabilities or [])
    claimable = or_(
        and_(Job.status.in_(("queued", "failed")), Job.run_after <= now),
        and_(Job.status == "running", Job.lease_expires_at < now),  # worker caiu
    )
    base_q = select(Job.id, Job.requires).where(claimable).order_by(Job.priority, Job.run_after, Job.id)
    if kinds:
        base_q = base_q.where(Job.kind.in_(kinds))
    s.rollback()  # encerra qualquer leitura anterior: o SELECT abaixo precisa ver o estado atual

    def _candidates():
        # pagina até achar uma tarefa compatível (sem isso, 50 tarefas de GPU no topo escondiam as de CPU)
        offset = 0
        while True:
            page = s.execute(base_q.limit(scan).offset(offset)).all()
            yield from page
            if len(page) < scan:
                return
            offset += scan

    for cand_id, cand_requires in list(_candidates()):
        if not _capable(cand_requires, caps):
            continue
        # O predicado é reavaliado DENTRO do UPDATE, contra a linha atual: se outro worker pegou a
        # tarefa entre o SELECT e aqui, o WHERE falha e rowcount = 0. Nada de comparar com valores
        # lidos antes (podiam vir velhos do mapa de identidade da sessão).
        res = s.execute(
            update(Job)
            .where(Job.id == cand_id, claimable)
            .values(status="running", lease_owner=worker_id, lease_expires_at=now + lease,
                    attempts=Job.attempts + 1, updated_at=now)
            .execution_options(synchronize_session=False)
        )
        if res.rowcount == 1:
            s.commit()
            s.expire_all()
            job = s.get(Job, cand_id, populate_existing=True)
            # lease vencido de tentativa anterior que já esgotou as tentativas: não roda de novo
            if job.attempts > job.max_attempts:
                job.status, job.last_error = "dead", (job.last_error or "") + "\nlease vencido após a última tentativa"
                job.finished_at = now
                s.commit()
                continue
            return job
        s.rollback()
    return None


def _finish(s: Session, job: Job, worker_id: str, **values) -> None:
    """Grava o fim da tarefa SÓ se o worker ainda for o dono (UPDATE condicional, sem check-then-write)."""
    res = s.execute(update(Job).where(Job.id == job.id, Job.status == "running", Job.lease_owner == worker_id)
                    .values(**values).execution_options(synchronize_session=False))
    if res.rowcount != 1:
        s.rollback()
        raise LeaseLost(f"tarefa {job.id} não pertence mais a {worker_id}")
    s.commit()
    s.refresh(job)


def heartbeat(s: Session, job: Job, worker_id: str, *, progress: float | None = None, msg: str | None = None,
              checkpoint: dict | None = None, lease: timedelta = DEFAULT_LEASE, now: datetime | None = None) -> None:
    now = now or utcnow()
    values: dict = {"lease_expires_at": now + lease, "updated_at": now}
    if progress is not None:
        values["progress"] = max(0.0, min(1.0, float(progress)))
    if msg is not None:
        values["progress_msg"] = msg
    if checkpoint is not None:
        values["checkpoint"] = checkpoint
    res = s.execute(update(Job).where(Job.id == job.id, Job.status == "running", Job.lease_owner == worker_id)
                    .values(**values).execution_options(synchronize_session=False))
    if res.rowcount != 1:
        s.rollback()
        raise LeaseLost(f"tarefa {job.id} não pertence mais a {worker_id}")
    s.commit()


def complete(s: Session, job: Job, worker_id: str, result: dict | None = None, now: datetime | None = None) -> None:
    now = now or utcnow()
    _finish(s, job, worker_id, status="done", result=result or {}, progress=1.0, finished_at=now,
            lease_expires_at=None, updated_at=now)


def backoff_delay(attempts: int, base_s: float = 30.0, cap_s: float = 3600.0, rng: random.Random | None = None) -> float:
    """30s, 60s, 120s... até 1h, com jitter de ±20% (evita todos tentarem ao mesmo tempo)."""
    d = min(cap_s, base_s * (2 ** max(0, attempts - 1)))
    return d * (rng or random).uniform(0.8, 1.2)


def fail(s: Session, job: Job, worker_id: str, error: str, *, retryable: bool = True,
         now: datetime | None = None, rng: random.Random | None = None) -> None:
    now = now or utcnow()
    s.refresh(job)
    values: dict = {"last_error": error[-4000:], "lease_expires_at": None, "updated_at": now}
    if retryable and job.attempts < job.max_attempts:
        values.update(status="failed", run_after=now + timedelta(seconds=backoff_delay(job.attempts, rng=rng)))
    else:
        values.update(status="dead", finished_at=now)
    _finish(s, job, worker_id, **values)


def cancel(s: Session, job_id: int) -> bool:
    res = s.execute(update(Job).where(Job.id == job_id, Job.status.in_(("queued", "failed")))
                    .values(status="cancelled", updated_at=utcnow()).execution_options(synchronize_session=False))
    s.commit()
    return res.rowcount == 1


def requeue_dead(s: Session, job_id: int) -> bool:
    """Revisão manual decidiu tentar de novo: zera tentativas."""
    res = s.execute(update(Job).where(Job.id == job_id, Job.status == "dead")
                    .values(status="queued", attempts=0, run_after=utcnow(), finished_at=None)
                    .execution_options(synchronize_session=False))
    s.commit()
    return res.rowcount == 1
