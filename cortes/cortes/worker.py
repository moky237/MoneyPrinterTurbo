"""Worker genérico: reivindica tarefas, mantém o lease vivo, reporta progresso e trata falhas.

Uso:  python -m cortes.cli worker --caps gpu --kinds transcribe
Cada worker declara capacidades (ex.: "gpu", "gpu:8gb", "vps"); tarefas pedem capacidades em `requires`.
GPUs independentes = um worker por GPU (CUDA_VISIBLE_DEVICES diferente). VRAM não se soma entre placas.
"""
from __future__ import annotations

import logging
import os
import platform
import socket
import threading
import time
import traceback
import uuid
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Callable

from sqlalchemy.orm import Session, sessionmaker

from . import jobs
from .clock import utcnow
from .db import session_factory
from .models import Job, Worker

log = logging.getLogger("cortes.worker")


class PermanentError(Exception):
    """Erro que não adianta tentar de novo (entrada inválida, sem licença...)."""


@dataclass
class JobContext:
    job_id: int
    kind: str
    payload: dict
    checkpoint: dict
    attempt: int
    worker_id: str
    _factory: sessionmaker
    _lease: timedelta
    lost: threading.Event = field(default_factory=threading.Event)
    _pending: dict = field(default_factory=dict)
    _lock: threading.Lock = field(default_factory=threading.Lock)

    def report(self, progress: float | None = None, msg: str | None = None, checkpoint: dict | None = None) -> None:
        """Guarda progresso/checkpoint; o batimento seguinte grava no banco. Checkpoint grava na hora."""
        with self._lock:
            if progress is not None:
                self._pending["progress"] = progress
            if msg is not None:
                self._pending["msg"] = msg
            if checkpoint is not None:
                self.checkpoint = checkpoint
                self._pending["checkpoint"] = checkpoint
        if checkpoint is not None:
            self.beat()

    def beat(self) -> None:
        with self._lock:
            pend, self._pending = self._pending, {}
        s = self._factory()
        try:
            job = s.get(Job, self.job_id)
            jobs.heartbeat(s, job, self.worker_id, progress=pend.get("progress"), msg=pend.get("msg"),
                           checkpoint=pend.get("checkpoint"), lease=self._lease)
        except jobs.LeaseLost:
            self.lost.set()
        finally:
            s.close()

    def check(self) -> None:
        """Handlers longos chamam entre etapas: interrompe se o lease foi perdido."""
        if self.lost.is_set():
            raise jobs.LeaseLost(f"tarefa {self.job_id}: lease perdido")


Handler = Callable[[JobContext], dict | None]


class WorkerRunner:
    def __init__(self, handlers: dict[str, Handler], capabilities: list[str] | None = None,
                 worker_id: str | None = None, factory: sessionmaker[Session] | None = None,
                 lease: timedelta = jobs.DEFAULT_LEASE, idle_sleep: float = 5.0):
        self.handlers = handlers
        self.capabilities = capabilities or []
        self.worker_id = worker_id or f"{socket.gethostname()}-{os.getpid()}-{uuid.uuid4().hex[:6]}"
        self.factory = factory or session_factory()
        self.lease = lease
        self.idle_sleep = idle_sleep
        self._stop = threading.Event()

    def stop(self) -> None:
        self._stop.set()

    def _register(self) -> None:
        s = self.factory()
        try:
            w = s.get(Worker, self.worker_id) or Worker(id=self.worker_id)
            w.capabilities, w.host, w.last_seen_at = self.capabilities, socket.gethostname(), utcnow()
            w.info = {"python": platform.python_version(), "kinds": sorted(self.handlers)}
            s.merge(w)
            s.commit()
        finally:
            s.close()

    def run_once(self) -> bool:
        """Processa no máximo uma tarefa. Devolve True se processou alguma."""
        s = self.factory()
        try:
            job = jobs.claim(s, self.worker_id, self.capabilities, kinds=sorted(self.handlers), lease=self.lease)
            if job is None:
                return False
            ctx = JobContext(job.id, job.kind, dict(job.payload or {}), dict(job.checkpoint or {}), job.attempts,
                             self.worker_id, self.factory, self.lease)
            beater_stop = threading.Event()

            def _beater() -> None:
                while not beater_stop.wait(self.lease.total_seconds() / 3):
                    try:
                        ctx.beat()
                    except Exception as e:  # noqa: BLE001 - erro transitório do banco: tenta no próximo ciclo
                        log.warning("tarefa %s: batimento falhou (%s); tentando de novo", ctx.job_id, e)
                        continue
                    if ctx.lost.is_set():
                        return

            t = threading.Thread(target=_beater, daemon=True)
            t.start()
            try:
                result = self.handlers[job.kind](ctx)
                beater_stop.set(); t.join()
                ctx.check()
                jobs.complete(s, job, self.worker_id, result or {})  # LeaseLost cai no except abaixo
                log.info("tarefa %s (%s) concluída", job.id, job.kind)
            except jobs.LeaseLost:
                beater_stop.set(); t.join()
                log.warning("tarefa %s: lease perdido, abandonando sem gravar", job.id)
            except PermanentError as e:
                beater_stop.set(); t.join()
                try:
                    jobs.fail(s, job, self.worker_id, f"{type(e).__name__}: {e}", retryable=False)
                except jobs.LeaseLost:
                    log.warning("tarefa %s: lease perdido antes de registrar a falha permanente", job.id)
            except Exception as e:  # noqa: BLE001 - qualquer outra falha é tentada de novo
                beater_stop.set(); t.join()
                tb = traceback.format_exc()
                log.error("tarefa %s falhou: %s", job.id, e)
                try:
                    jobs.fail(s, job, self.worker_id, tb, retryable=True)
                except jobs.LeaseLost:
                    pass
            return True
        finally:
            s.close()

    def run_forever(self) -> None:
        self._register()
        last_reg = time.monotonic()
        while not self._stop.is_set():
            worked = self.run_once()
            if time.monotonic() - last_reg > 60:
                self._register(); last_reg = time.monotonic()
            if not worked:
                self._stop.wait(self.idle_sleep)
