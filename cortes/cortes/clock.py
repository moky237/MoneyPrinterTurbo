"""Relógio único (UTC naive). Os testes trocam `now` para controlar o tempo."""
from __future__ import annotations

from datetime import datetime, timezone


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)
