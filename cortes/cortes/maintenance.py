"""Manutenção (FND-10/INF): retenção de mídia gerada, limpeza de temporários, limite de disco, coleta externa.

O que pode ser apagado AUTOMATICAMENTE (só arquivos que o sistema criou, sempre dentro de CORTES_DATA_DIR):
- tmp/ sem uso há mais de 24 h;
- render de corte REJEITADO há mais de CORTES_RETAIN_REJECTED_DAYS (padrão 7);
- render de versão antiga (clip-<id>-v<n>.mp4 que não é o atual) — sobra quando o player estava com ele aberto;
- caches de visão/refino de mídia que não existe mais no banco.
NUNCA: mídia de origem referenciada no lugar (é do usuário), mídia copiada para media/ (fica até alguém apagar a
mídia pelo painel), renders de cortes aprovados/publicados, o banco, os logs, qualquer coisa fora do data_dir.
Limite: CORTES_DATA_MAX_GB (0 = sem limite). Acima dele, gera alerta e as tarefas de mídia recusam começar.
"""
from __future__ import annotations

import logging
import os
import time
from datetime import timedelta
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from .clock import utcnow
from .config import get_settings
from .db import audit, session_scope
from .models import Alert, Clip, MediaAsset
from .storage import cleanup_tmp

log = logging.getLogger("cortes.maintenance")


def dir_size_gb(root: Path) -> float:
    total = 0
    for p in root.rglob("*"):
        try:
            if p.is_file():
                total += p.stat().st_size
        except OSError:
            pass
    return total / 1024 ** 3


def usage(data: Path | None = None) -> dict:
    data = Path(data or get_settings().data_dir)
    parts = {}
    for name in ("media", "renders", "tmp", "transcripts", "vision"):
        d = data / name
        parts[name] = round(dir_size_gb(d), 3) if d.exists() else 0.0
    limit = float(os.environ.get("CORTES_DATA_MAX_GB", "0") or 0)
    used = round(sum(parts.values()), 3)
    return {"parts_gb": parts, "used_gb": used, "limit_gb": limit or None,
            "over_limit": bool(limit and used > limit)}


def over_limit() -> bool:
    return usage()["over_limit"]


def _inside(p: Path, root: Path) -> bool:
    try:
        return p.resolve().is_relative_to(root.resolve())
    except OSError:
        return False


def cleanup(s: Session, dry_run: bool = False, now=None) -> dict:
    data = get_settings().data_dir
    now = now or utcnow()
    days = int(os.environ.get("CORTES_RETAIN_REJECTED_DAYS", "7"))
    out = {"tmp_dirs": 0, "rejected_renders": 0, "orphan_renders": 0, "freed_mb": 0.0, "dry_run": dry_run,
           "files": []}

    def rm(p: Path, kind: str) -> None:
        if not _inside(p, data) or not p.is_file():
            return
        size = p.stat().st_size
        out["files"].append(str(p))
        if not dry_run:
            try:
                p.unlink()
            except OSError:
                return   # aberto por outro processo: fica para a próxima
        out[kind] += 1
        out["freed_mb"] += size / 2 ** 20

    if not dry_run:
        out["tmp_dirs"] = cleanup_tmp(24, data)
    old = now - timedelta(days=days)
    for c in s.scalars(select(Clip).where(Clip.status == "rejected", Clip.reviewed_at.is_not(None),
                                          Clip.reviewed_at < old, Clip.render_path != "")):
        for f in (c.render_path, c.thumb_path):
            if f:
                rm(Path(f), "rejected_renders")
        if not dry_run:
            c.render_path, c.thumb_path = "", ""
    current = {str(Path(p).resolve()) for (p,) in s.execute(select(Clip.render_path).where(Clip.render_path != ""))}
    current |= {str(Path(p).resolve()) for (p,) in s.execute(select(Clip.thumb_path).where(Clip.thumb_path != ""))}
    renders = data / "renders"
    if renders.exists():
        for f in renders.rglob("clip-*"):
            if f.suffix in (".mp4", ".jpg") and str(f.resolve()) not in current and \
                    time.time() - f.stat().st_mtime > 3600:
                rm(f, "orphan_renders")
    out["freed_mb"] = round(out["freed_mb"], 1)
    out["files"] = out["files"][:50]
    if not dry_run:
        audit(s, "maintenance.cleanup", entity_type="storage", **{k: v for k, v in out.items() if k != "files"})
    u = usage(data)
    out["usage"] = u
    if u["over_limit"] and not s.scalar(select(Alert).where(Alert.kind == "disk", Alert.resolved_at.is_(None))):
        from .publishing.queue import raise_alert
        raise_alert(s, "disk", "warn", f"Pasta de dados com {u['used_gb']} GB, acima do limite de {u['limit_gb']} GB")
    return out


def delete_media(s: Session, media: MediaAsset, actor: str) -> dict:
    """Apaga, a pedido do operador, a cópia da mídia em media/ e os renders dos cortes dela. Referência externa
    (in_place) nunca é apagada: só o registro deixa de apontar para ela."""
    data = get_settings().data_dir
    removed = []
    if not (media.info or {}).get("in_place") and _inside(Path(media.path), data / "media"):
        try:
            Path(media.path).unlink(missing_ok=True)
            removed.append(media.path)
        except OSError as e:
            raise RuntimeError(f"não consegui apagar a mídia (arquivo em uso?): {e}") from e
    for c in s.scalars(select(Clip).where(Clip.media_id == media.id)):
        if c.status in ("approved",):
            continue
        for f in (c.render_path, c.thumb_path):
            if f and _inside(Path(f), data):
                try:
                    Path(f).unlink(missing_ok=True)
                    removed.append(f)
                except OSError:
                    pass
    media.status = "deleted"
    audit(s, "media.files_deleted", entity_type="media", entity_id=media.id, actor=actor, files=len(removed))
    return {"removed": len(removed)}


# --------------------------------------------------------------------------- tarefas
def maintenance_cleanup(ctx) -> dict:
    with session_scope() as s:
        from .api.auth import purge_expired
        out = cleanup(s)
        out["sessions_purged"] = purge_expired(s)
        return {k: v for k, v in out.items() if k != "files"}


def external_collect(ctx) -> dict:
    from .trends import external
    with session_scope() as s:
        return external.collect(s)


HANDLERS = {"maintenance.cleanup": maintenance_cleanup, "external.collect": external_collect}
