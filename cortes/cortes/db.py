"""Conexão com o banco. SQLite em modo WAL no desenvolvimento; PostgreSQL na VPS (mesmo código)."""
from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from .config import get_settings
from .models import AuditEvent, Base

_engines: dict[str, Engine] = {}


def get_engine(url: str | None = None) -> Engine:
    url = url or get_settings().db_url
    if url not in _engines:
        kwargs = {"future": True}
        if url.startswith("sqlite"):
            kwargs["connect_args"] = {"timeout": 30, "check_same_thread": False}
        eng = create_engine(url, **kwargs)
        if url.startswith("sqlite"):
            @event.listens_for(eng, "connect")
            def _pragmas(dbapi_conn, _):  # noqa: ANN001
                cur = dbapi_conn.cursor()
                cur.execute("PRAGMA foreign_keys=ON")
                if ":memory:" not in url:
                    cur.execute("PRAGMA journal_mode=WAL")
                cur.execute("PRAGMA busy_timeout=30000")
                cur.close()
        _engines[url] = eng
    return _engines[url]


ALEMBIC_INI = Path(__file__).resolve().parent.parent / "alembic.ini"


def _alembic_cfg(url: str):
    from alembic.config import Config
    cfg = Config(str(ALEMBIC_INI))
    cfg.set_main_option("script_location", str(ALEMBIC_INI.parent / "migrations"))
    cfg.attributes["url"] = url
    return cfg


def init_db(url: str | None = None) -> Engine:
    """Esquema pelas migrações do Alembic (FND-08).

    - banco novo: `upgrade head`;
    - banco de antes do Alembic (tem tabelas, não tem alembic_version): migração aditiva antiga + `stamp head`
      (o esquema dele já é igual ao baseline; ver docs/16 ADR-024);
    - sem Alembic instalado: cai para create_all + colunas aditivas (modo antigo).
    """
    from sqlalchemy import inspect
    url = url or get_settings().db_url
    eng = get_engine(url)
    try:
        from alembic import command
    except ImportError:
        Base.metadata.create_all(eng)
        add_missing_columns(eng)
        return eng
    insp = inspect(eng)
    cfg = _alembic_cfg(url)
    if insp.has_table("jobs") and not insp.has_table("alembic_version"):
        Base.metadata.create_all(eng)
        add_missing_columns(eng)
        with eng.begin() as conn:
            cfg.attributes["connection"] = conn
            command.stamp(cfg, "head")
        return eng
    with eng.begin() as conn:
        cfg.attributes["connection"] = conn
        command.upgrade(cfg, "head")
    return eng


def add_missing_columns(eng: Engine) -> list[str]:
    """Migração ADITIVA mínima: cria colunas novas (anuláveis ou com padrão) em tabelas que já existem.

    Não renomeia, não remove, não muda tipo: para isso, Alembic (FND-08, pendente). Serve para o banco de
    desenvolvimento acompanhar o esquema sem perder dados.
    """
    from sqlalchemy import inspect, text
    insp = inspect(eng)
    added = []
    with eng.begin() as conn:
        for table in Base.metadata.sorted_tables:
            if not insp.has_table(table.name):
                continue
            have = {c["name"] for c in insp.get_columns(table.name)}
            for col in table.columns:
                if col.name in have:
                    continue
                ddl = col.type.compile(dialect=eng.dialect)
                default = ""
                if col.default is not None and getattr(col.default, "is_scalar", False):
                    v = col.default.arg
                    default = f" DEFAULT {int(v) if isinstance(v, bool) else repr(v) if isinstance(v, str) else v}"
                elif col.default is not None and getattr(col.default, "is_callable", False):
                    default = ""  # padrão calculado em Python (ex.: dict/list/utcnow): fica NULL nas linhas antigas
                conn.execute(text(f'ALTER TABLE {table.name} ADD COLUMN {col.name} {ddl}{default}'))
                added.append(f"{table.name}.{col.name}")
    return added


def session_factory(url: str | None = None) -> sessionmaker[Session]:
    return sessionmaker(bind=get_engine(url), expire_on_commit=False, future=True)


@contextmanager
def session_scope(url: str | None = None) -> Iterator[Session]:
    s = session_factory(url)()
    try:
        yield s
        s.commit()
    except Exception:
        s.rollback()
        raise
    finally:
        s.close()


def audit(s: Session, action: str, entity_type: str = "", entity_id: object = "", actor: str = "system",
          **details) -> None:
    s.add(AuditEvent(action=action, entity_type=entity_type, entity_id=str(entity_id), actor=actor,
                     details=details))
