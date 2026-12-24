"""Gestão de disco (FND-10). O disco C: desta máquina está 99% cheio: toda tarefa de mídia chama
require_free_space antes de escrever, e a limpeza remove temporários antigos.

Layout em CORTES_DATA_DIR: media/ (mídia autorizada), tmp/<job>/ (temporários por tarefa),
transcripts/, renders/.
"""
from __future__ import annotations

import shutil
import time
from pathlib import Path

from .config import get_settings

DEFAULT_MIN_FREE_GB = 5.0


class InsufficientDisk(RuntimeError):
    pass


def free_gb(path: Path) -> float:
    p = Path(path)
    while not p.exists():
        p = p.parent
    return shutil.disk_usage(p).free / 1024 ** 3


def require_free_space(path: Path | None = None, needed_gb: float = 0.0, min_free_gb: float = DEFAULT_MIN_FREE_GB) -> float:
    """Garante que sobra `min_free_gb` DEPOIS de gravar `needed_gb`. Devolve o espaço livre atual."""
    path = Path(path or get_settings().data_dir)
    free = free_gb(path)
    if free - needed_gb < min_free_gb:
        raise InsufficientDisk(f"{path}: {free:.1f} GB livres; a tarefa precisa de {needed_gb:.1f} GB "
                               f"e o mínimo de folga é {min_free_gb:.1f} GB")
    return free


def job_tmp_dir(job_id: int, base: Path | None = None) -> Path:
    d = Path(base or get_settings().data_dir) / "tmp" / f"job-{int(job_id)}"
    d.mkdir(parents=True, exist_ok=True)
    return d


def cleanup_tmp(older_than_hours: float = 24, base: Path | None = None, now: float | None = None) -> int:
    """Apaga pastas de tmp/ sem modificação há mais de N horas. Só mexe dentro de <data_dir>/tmp."""
    root = (Path(base or get_settings().data_dir) / "tmp").resolve()
    if not root.exists():
        return 0
    now = now or time.time()
    removed = 0
    for d in root.iterdir():
        if not d.is_dir() or d.resolve().parent != root:
            continue
        newest = max([f.stat().st_mtime for f in d.rglob("*")] + [d.stat().st_mtime])
        if now - newest > older_than_hours * 3600:
            shutil.rmtree(d)
            removed += 1
    return removed
