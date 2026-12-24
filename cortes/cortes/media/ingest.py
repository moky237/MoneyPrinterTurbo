"""Entrada de mídia AUTORIZADA (TRX-01). Sem baixador: o arquivo vem do criador/licenciante ou é gravação nossa.

Regras:
- toda mídia passa pela trava de direitos (rights.can_process) — inclusive gravações próprias, que exigem uma
  fonte com owned=True e licença "own" (cadastrada uma vez);
- identificada por SHA-256: a mesma mídia nunca entra duas vezes (idempotente);
- antes de copiar, confere o espaço livre (storage.require_free_space);
- por padrão COPIA para <data>/media/; com in_place=True só referencia o arquivo original (economiza disco,
  mas o arquivo não pode mudar de lugar).
"""
from __future__ import annotations

import hashlib
import shutil
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import audit
from ..models import MediaAsset, Source, Video
from ..rights import NotAuthorized, can_process
from ..storage import require_free_space
from .probe import probe

ALLOWED_EXT = {".mp4", ".mov", ".mkv", ".webm", ".m4v", ".avi", ".wav", ".mp3", ".m4a", ".flac", ".ogg", ".ogv"}


def sha256_file(path: Path, chunk: int = 4 << 20) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while b := f.read(chunk):
            h.update(b)
    return h.hexdigest()


def ingest_file(s: Session, path: str | Path, *, source_id: int, video_external_id: str = "", title: str = "",
                language: str = "", in_place: bool = False, actor: str = "system") -> MediaAsset:
    path = Path(path).resolve()
    if not path.is_file():
        raise FileNotFoundError(path)
    if path.suffix.lower() not in ALLOWED_EXT:
        raise ValueError(f"extensão não suportada: {path.suffix}")
    src = s.get(Source, source_id)
    if src is None:
        raise ValueError(f"fonte {source_id} não existe")
    digest = sha256_file(path)
    existing = s.scalar(select(MediaAsset).where(MediaAsset.sha256 == digest))
    if existing:
        return existing

    # o vídeo (registro) ao qual a licença se aplica: id externo informado, ou um id derivado do arquivo
    ext_id = video_external_id or f"file:{digest[:16]}"
    video = s.scalar(select(Video).where(Video.platform == src.platform, Video.external_id == ext_id))
    if video is None:
        video = Video(platform=src.platform, external_id=ext_id, source_id=src.id, title=title or path.stem,
                      discovered_via="file", status="discovered")
        s.add(video)
        s.flush()
    decision = can_process(s, video)
    if not decision.allowed:
        s.rollback()
        audit(s, "ingest.denied", actor=actor, entity_type="source", entity_id=str(source_id),
              file=path.name, reasons=decision.reasons)
        s.commit()
        raise NotAuthorized("; ".join(decision.reasons))

    info = probe(path)
    origin = "own" if src.owned else "license"
    if in_place:
        dest = path
    else:
        size_gb = path.stat().st_size / 1024 ** 3
        data = get_settings().data_dir
        require_free_space(data, needed_gb=size_gb * 1.05)
        dest = data / "media" / digest[:2] / f"{digest}{path.suffix.lower()}"
        dest.parent.mkdir(parents=True, exist_ok=True)
        if not dest.exists():
            tmp = dest.with_suffix(dest.suffix + ".part")
            shutil.copyfile(path, tmp)
            tmp.replace(dest)
    asset = MediaAsset(sha256=digest, path=str(dest), original_name=path.name, origin=origin, source_id=src.id,
                       license_id=decision.license_id, video_id=video.id, title=title or path.stem,
                       language=language or src.language, duration_s=info.duration_s, width=info.width,
                       height=info.height, fps=info.fps, has_audio=info.has_audio,
                       size_bytes=path.stat().st_size, info={**info.as_dict(), "in_place": in_place,
                                                            "attribution": decision.attribution})
    s.add(asset)
    video.status, video.media_path, video.media_sha256 = "acquired", str(dest), digest
    s.flush()
    audit(s, "ingest.ok", actor=actor, entity_type="media", entity_id=str(asset.id), sha256=digest,
          license_id=decision.license_id, origin=origin, file=path.name)
    s.commit()
    return asset
