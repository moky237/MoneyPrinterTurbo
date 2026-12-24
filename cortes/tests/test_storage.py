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
