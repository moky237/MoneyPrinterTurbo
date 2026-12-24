"""Controle de cota por "balde" diário, com reserva atômica ANTES da chamada.

O dia da cota segue o fuso que a API usa (YouTube Data API zera à meia-noite do Pacífico).
Custos e limites ficam em BUCKETS e podem ser sobrescritos por variável de ambiente
(CORTES_QUOTA_<BALDE>, ex.: CORTES_QUOTA_YOUTUBE_DATA_DEFAULT=10000) se o projeto ganhar extensão de cota.
Reservar antes evita que vários workers estourem a cota ao mesmo tempo.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .models import QuotaUsage


@dataclass(frozen=True)
class Bucket:
    name: str
    daily_limit: int
    tz: str = "America/Los_Angeles"
    reserve_pct: float = 0.1  # fatia guardada para operações manuais/urgentes


# Limites da YouTube Data API desde a "granular quota" de 2026-06 (revision history oficial, docs/research/R2):
# - balde geral: 10.000 unidades/dia;
# - search.list: balde próprio de 100 chamadas/dia (1 unidade cada);
# - videos.batchGetStats: balde próprio de 10.000 chamadas/dia.
# Conferido em 2026-12-24 com a chave real: batchGetStats existe e responde (docs/03). Os LIMITES dos baldes
# próprios não aparecem na resposta da API: conferir no console do Google Cloud (DISC-07).
BUCKETS: dict[str, Bucket] = {
    "youtube.data.default": Bucket("youtube.data.default", 10_000),
    "youtube.search": Bucket("youtube.search", 100),
    "youtube.stats": Bucket("youtube.stats", 10_000),
}


class QuotaExceeded(RuntimeError):
    pass


def _limit(b: Bucket) -> int:
    env = os.environ.get("CORTES_QUOTA_" + b.name.upper().replace(".", "_"))
    return int(env) if env else b.daily_limit


def quota_day(bucket: Bucket, now_utc: datetime | None = None) -> str:
    now_utc = (now_utc or datetime.now(timezone.utc).replace(tzinfo=None)).replace(tzinfo=timezone.utc)
    return now_utc.astimezone(ZoneInfo(bucket.tz)).strftime("%Y-%m-%d")


def reserve(caller: Session, bucket_name: str, units: int, *, urgent: bool = False,
            now_utc: datetime | None = None) -> int:
    # CONTRATO: quem chama não pode estar com transação de ESCRITA aberta. A reserva roda numa conexão própria
    # (para não comitar a sessão alheia) e o SQLite tem um escritor por vez: seria autobloqueio. Comitar antes
    # de chamar a API (o que também evita segurar lock durante chamada de rede). Achado no teste real de 2026-12-24.
    """Reserva `units`; devolve o total usado no dia. Levanta QuotaExceeded sem gastar nada se não couber.

    Usa sessão PRÓPRIA (mesma conexão de banco) e não comita o trabalho pendente de quem chamou.
    No SQLite, quem chama não deve estar com transação de escrita aberta (bloquearia até o busy_timeout).
    """
    with Session(bind=caller.get_bind()) as s:
        return _reserve(s, bucket_name, units, urgent, now_utc)


def _reserve(s: Session, bucket_name: str, units: int, urgent: bool, now_utc: datetime | None) -> int:
    b = BUCKETS[bucket_name]
    day = quota_day(b, now_utc)
    limit = _limit(b) if urgent else int(_limit(b) * (1 - b.reserve_pct))
    if s.scalar(select(QuotaUsage.id).where(QuotaUsage.bucket == b.name, QuotaUsage.day == day)) is None:
        try:
            with s.begin_nested():
                s.add(QuotaUsage(bucket=b.name, day=day, used=0))
                s.flush()
        except IntegrityError:
            pass
    res = s.execute(update(QuotaUsage)
                    .where(QuotaUsage.bucket == b.name, QuotaUsage.day == day, QuotaUsage.used + units <= limit)
                    .values(used=QuotaUsage.used + units).execution_options(synchronize_session=False))
    s.commit()
    if res.rowcount != 1:
        raise QuotaExceeded(f"cota {b.name} do dia {day} não comporta +{units} (limite efetivo {limit})")
    return s.scalar(select(QuotaUsage.used).where(QuotaUsage.bucket == b.name, QuotaUsage.day == day))


def used(s: Session, bucket_name: str, now_utc: datetime | None = None) -> int:
    b = BUCKETS[bucket_name]
    return s.scalar(select(QuotaUsage.used).where(QuotaUsage.bucket == b.name,
                                                  QuotaUsage.day == quota_day(b, now_utc))) or 0
