import os
import time

import pytest

from cortes import storage


def test_require_free_space(tmp_path):
    free = storage.require_free_space(tmp_path, needed_gb=0, min_free_gb=0)
    assert free > 0
    with pytest.raises(storage.InsufficientDisk):
        storage.require_free_space(tmp_path, needed_gb=free + 1, min_free_gb=0)
    with pytest.raises(storage.InsufficientDisk):
        storage.require_free_space(tmp_path / "nao" / "existe", min_free_gb=free + 1)


def test_cleanup_only_old_dirs_inside_tmp(tmp_path):
    old = storage.job_tmp_dir(1, tmp_path)
    new = storage.job_tmp_dir(2, tmp_path)
    (old / "a.wav").write_bytes(b"x")
    (new / "b.wav").write_bytes(b"x")
    outside = tmp_path / "media"; outside.mkdir(); (outside / "keep.mp4").write_bytes(b"x")
    past = time.time() - 48 * 3600
    for p in (old / "a.wav", old):
        os.utime(p, (past, past))
    assert storage.cleanup_tmp(24, tmp_path) == 1
    assert not old.exists() and new.exists() and (outside / "keep.mp4").exists()


def test_migrations_match_models(tmp_path):
    """O baseline + migrações produzem exatamente o esquema dos modelos (nada esquecido numa migração)."""
    from alembic.autogenerate import compare_metadata
    from alembic.migration import MigrationContext
    from cortes.db import get_engine, init_db
    from cortes.models import Base
    url = f"sqlite:///{(tmp_path / 'm.db').as_posix()}"
    init_db(url)
    with get_engine(url).connect() as c:
        diff = compare_metadata(MigrationContext.configure(c), Base.metadata)
    assert diff == []


def test_legacy_db_gets_stamped(tmp_path):
    from sqlalchemy import inspect, text
    from cortes.db import get_engine, init_db
    from cortes.models import Base
    url = f"sqlite:///{(tmp_path / 'old.db').as_posix()}"
    eng = get_engine(url)
    Base.metadata.create_all(eng)              # banco criado do jeito antigo
    init_db(url)
    with eng.connect() as c:
        assert c.execute(text("select version_num from alembic_version")).scalar() == "0002"
    assert inspect(eng).has_table("publications")
