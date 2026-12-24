import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from cortes.db import init_db, session_factory  # noqa: E402


@pytest.fixture
def db(tmp_path):
    url = f"sqlite:///{(tmp_path / 't.db').as_posix()}"
    init_db(url)
    return session_factory(url)


@pytest.fixture
def s(db):
    sess = db()
    yield sess
    sess.close()
