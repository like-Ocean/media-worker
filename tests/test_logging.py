import json
import logging
import unittest
from uuid import uuid4

from core.event_log import EventFormatter, event


class WorkerLogs(unittest.TestCase):
    def test_job_fields_are_limited_to_safe_metadata(self):
        identifier = uuid4()
        with self.assertLogs('lotos', 'WARNING') as logs:
            event('job.failed', level=logging.WARNING, job_id=identifier, attempt=2,
                  code='file_missing', payload='secret', error=ValueError('secret'))
        line = EventFormatter('media-worker').format(logs.records[0])
        self.assertNotIn('secret', line)
        data = json.loads(line)
        self.assertEqual(data['job_id'], str(identifier))
        self.assertEqual(data['attempt'], 2)
        self.assertEqual(data['code'], 'file_missing')
        self.assertEqual(data['error_type'], 'ValueError')
