"""Run with python -m unittest discover -s tests in the worker image."""
import importlib.util
from pathlib import Path
import sys
import tempfile
import unittest

from contracts.media_jobs import DocumentPayload
from helpers.documents.document_helper import DocumentDraft, cached_text
from worker.handlers import HANDLERS
from worker.handlers.document_extract import parse, persist
from core.config import settings


class StandaloneTests(unittest.IsolatedAsyncioTestCase):
    def test_boundary(self):
        for package in ('routers', 'schemas', 'service', 'models.courses', 'models.users', 'AI'):
            self.assertIsNone(importlib.util.find_spec(package))
        self.assertNotIn('fastapi', sys.modules)
        self.assertEqual(set(HANDLERS), {'file.inspect', 'presentation.pdf', 'audio.transcribe',
                                         'lecture.summary', 'storage.cleanup', 'document.extract'})

    async def test_extract_and_read_cache(self):
        with tempfile.TemporaryDirectory(dir=settings.PRESENTATION_WORK_DIR) as temp:
            work = Path(temp)
            source = work / 'input.txt'
            source.write_text('Текст лекции\x00')
            result = await parse(work, source, settings)
            self.assertEqual(result, 'Текст лекции')
            payload = DocumentPayload(file_id=1, expected_hash='a' * 64, expected_size=source.stat().st_size)
            draft = DocumentDraft(payload, result)
            persist(work, draft)
            self.assertEqual(cached_text(work, payload, draft.metadata()), result)


if __name__ == '__main__':
    unittest.main()
