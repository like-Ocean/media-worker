import asyncio
import os
import sys
import tempfile
from pathlib import Path
from threading import Event
from uuid import uuid4

from pydantic import ValidationError

from contracts.media_jobs import DocumentPayload
from helpers.documents.document_helper import DocumentDraft, EXTENSIONS, MAX_CHARS, cache_path
from worker.helpers.files.integrity_helper import copy_verified_source
from helpers.jobs.job_helper import TaskError
from worker.helpers.jobs.process_helper import start_process, stop_process
from helpers.jobs.thread_helper import run_blocking
from models import File


async def parse(work, source, config):
    script = Path(__file__).resolve().parents[1] / 'document_processor.py'
    command = [sys.executable, '-I', str(script), source.name, str(MAX_CHARS)]
    uid = config.PRESENTATION_SANDBOX_UID
    if uid is not None:
        os.chown(work, uid, uid)
        os.chown(source, uid, uid)
        command = ['setpriv', f'--reuid={uid}', f'--regid={uid}', '--clear-groups', '--no-new-privs', *command]
    if sys.platform == 'linux':
        command = ['prlimit', '--as=805306368', '--fsize=8388608', '--nofile=128',
                   f'--cpu={config.WORKER_JOB_TIMEOUT}', *command]
    process = await start_process(*command, cwd=work, start_new_session=True,
        env={'PATH': '/usr/local/bin:/usr/bin:/bin', 'LANG': 'C.UTF-8', 'HOME': str(work),
             'TMPDIR': str(work), 'OMP_THREAD_LIMIT': '1'},
        stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL)
    try:
        code = await process.wait()
    finally:
        await stop_process(process)
    if code == 2:
        raise TaskError('document_limit', permanent=True)
    if code == 3:
        raise TaskError('converter_unavailable')
    output = work / 'output.txt'
    if code or output.is_symlink() or not output.is_file() or output.stat().st_size > 4 * MAX_CHARS:
        raise TaskError('invalid_document', permanent=True)
    body = (await run_blocking(output.read_text, 'utf-8')).strip()
    if not body:
        raise TaskError('document_empty', permanent=True)
    return body


def persist(root, draft):
    target = cache_path(root, draft.payload)
    target.parent.mkdir(exist_ok=True, parents=True)
    temporary = target.with_suffix(f'.{uuid4()}.tmp')
    try:
        temporary.write_text(draft.text, encoding='utf-8')
        temporary.replace(target)
    finally:
        temporary.unlink(missing_ok=True)


async def extract_document(data, session_factory, config):
    try:
        payload = DocumentPayload.model_validate(data)
    except ValidationError:
        raise TaskError('invalid_payload', permanent=True) from None
    async with session_factory() as db:
        file = await db.get(File, payload.file_id)
        if file is None:
            raise TaskError('file_missing', permanent=True)
        if (file.file_hash, file.file_size) != (payload.expected_hash, payload.expected_size):
            raise TaskError('file_changed', permanent=True)
        source = Path(file.file_path).resolve()
        extension = Path(file.original_filename).suffix.lower()
    if extension not in EXTENSIONS:
        raise TaskError('invalid_document', permanent=True)
    if not source.is_relative_to(Path(config.UPLOAD_DIR).resolve()) or not source.is_file():
        raise TaskError('invalid_file_path', permanent=True)
    parent = Path(config.PRESENTATION_WORK_DIR).resolve()
    parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=parent) as directory:
        work = Path(directory)
        local = work / ('input' + extension)
        await run_blocking(copy_verified_source, source, local, payload, Event())
        draft = DocumentDraft(payload, await parse(work, local, config))
        await run_blocking(persist, config.PROCESSED_DIR, draft)
        return draft
