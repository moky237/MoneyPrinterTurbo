"""Tarefas de produção na fila (o painel enfileira; o worker executa): transcrever, analisar, renderizar.

Cada etapa confere a trava de direitos de novo (dentro das funções chamadas). Licença revogada vira falha
PERMANENTE (não adianta tentar de novo). Chaves idempotentes evitam tarefa duplicada por clique repetido.
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import jobs
from .db import audit, session_scope
from .models import Clip, Job, MediaAsset, Transcript
from .rights import NotAuthorized
from .worker import JobContext, PermanentError

OPEN = ("queued", "running", "failed")


def _open_job(s: Session, kind: str, key: str) -> Job | None:
    return s.scalar(select(Job).where(Job.kind == kind, Job.status.in_(OPEN),
                                      Job.payload["key"].as_string() == key))


def request(s: Session, kind: str, key: str, payload: dict, actor: str, priority: int = 40) -> tuple[Job, bool]:
    """Enfileira se não houver tarefa aberta igual. Devolve (tarefa, criada_agora)."""
    j = _open_job(s, kind, key)
    if j is not None:
        return j, False
    j = jobs.enqueue(s, kind, {**payload, "key": key, "actor": actor}, priority=priority, max_attempts=3)
    audit(s, f"{kind}.requested", entity_type=kind.split(".")[0], entity_id=key, actor=actor, job_id=j.id)
    return j, True


def media_transcribe(ctx: JobContext) -> dict:
    from .transcribe.whisper import WhisperConfig, transcribe_asset
    with session_scope() as s:
        m = s.get(MediaAsset, int(ctx.payload["media_id"]))
        if m is None:
            raise PermanentError("mídia não existe")
        try:
            tr = transcribe_asset(s, m, WhisperConfig(size=ctx.payload.get("model", "small")),
                                  progress=lambda p, msg: ctx.report(progress=p * 0.99, msg=msg))
        except NotAuthorized as e:
            raise PermanentError(str(e)) from e
        return {"transcript_id": tr.id, "words": tr.words, "rtf": tr.rtf, "seconds": tr.seconds}


def media_analyze(ctx: JobContext) -> dict:
    from .llm import get_router
    from .selection.pipeline import SelectionConfig, select_clips
    with session_scope() as s:
        m = s.get(MediaAsset, int(ctx.payload["media_id"]))
        if m is None:
            raise PermanentError("mídia não existe")
        tr = s.scalar(select(Transcript).where(Transcript.media_id == m.id).order_by(Transcript.id))
        if tr is None:
            raise PermanentError("transcreva antes de analisar")
        cfg = SelectionConfig(min_s=float(ctx.payload.get("min_s", 30)), max_s=float(ctx.payload.get("max_s", 75)))
        try:
            an = select_clips(s, m, tr, get_router(s), cfg,
                              progress=lambda p, msg: ctx.report(progress=p * 0.99, msg=msg))
        except NotAuthorized as e:
            raise PermanentError(str(e)) from e
        n = len(s.scalars(select(Clip.id).where(Clip.analysis_id == an.id, Clip.status == "selected")).all())
        return {"analysis_id": an.id, "selected": n, "stats": {k: v for k, v in (an.stats or {}).items()
                                                                if k in ("calls", "seconds", "tokens_in", "tokens_out")}}


def clip_render(ctx: JobContext) -> dict:
    from .edit.produce import produce_clip
    with session_scope() as s:
        c = s.get(Clip, int(ctx.payload["clip_id"]))
        if c is None:
            raise PermanentError("corte não existe")
        try:
            c = produce_clip(s, c, refine_model=ctx.payload.get("refine", "medium"),
                             layout_mode=ctx.payload.get("layout", "auto"),
                             progress=lambda p, msg: ctx.report(progress=min(0.99, p), msg=msg))
        except NotAuthorized as e:
            raise PermanentError(str(e)) from e
        except ValueError as e:   # status que não permite render
            raise PermanentError(str(e)) from e
        return {"clip_id": c.id, "quality": c.quality_score, "total_s": (c.render_info or {}).get("total_s"),
                "encoder": (c.render_info or {}).get("encoder")}


HANDLERS = {"media.transcribe": media_transcribe, "media.analyze": media_analyze, "clip.render": clip_render}
