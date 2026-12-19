from contextlib import asynccontextmanager
import fcntl
import os
from pathlib import Path


class UploadStorageError(Exception):
    def __init__(self, code):
        self.code = code


def session_directory(session_id, config):
    return Path(config.UPLOAD_STAGING_DIR).resolve() / str(session_id)


def final_path(session, config):
    root = Path(config.UPLOAD_DIR).resolve()
    path = root / session.target_filename
    if path.parent != root or Path(session.target_filename).name != session.target_filename:
        raise UploadStorageError('invalid_storage_path')
    return path


def sync_directory(directory):
    descriptor = os.open(directory, os.O_RDONLY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


@asynccontextmanager
async def upload_lock(session_id, config):
    directory = session_directory(session_id, config)
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    descriptor = os.open(directory / 'lock', os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        try:
            fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            yield None
            return
        yield directory
    finally:
        os.close(descriptor)


def discard(directory, session, config, kept_path=None):
    target = final_path(session, config)
    paths = [directory / 'data.part', *directory.glob('.patch-*'),
             target.parent / f'.upload-{session.id}.tmp']
    if kept_path is None or target != Path(kept_path).resolve():
        paths.append(target)
    removed, size = 0, 0
    for path in paths:
        try:
            info = path.lstat()
            path.unlink()
            removed += 1
            size += info.st_size
        except FileNotFoundError:
            pass
    for parent in {directory, target.parent}:
        if parent.exists():
            sync_directory(parent)
    return removed, size
