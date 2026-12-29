import unittest
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier, Event
from unittest.mock import patch

from PIL import Image

from app import create_app


class PublicLimits(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.app = create_app(dict(TESTING=True, PUBLIC_HOST='notara.test', PROXY_IP='192.0.2.1',
                                   UPLOAD_TEMP_DIR=tmp.name, MAX_PENDING_IMAGES=2, MAX_ACTIVE_IMAGES=3))
        self.client = self.app.test_client()
        self.worker = self.app.extensions['executor']
        self.addCleanup(self.worker.shutdown)

    def upload(self, count=1):
        files = []
        for _ in range(count):
            data = BytesIO()
            Image.new('L', (64, 64), 255).save(data, 'PNG')
            data.seek(0)
            files.append((data, 'blank.png'))
        return self.app.test_client().post('/api/jobs', data={'images': files})

    def discard(self, response):
        key = response.json['jobs'][0]['id']
        self.client.post(f'/api/jobs/{key}/discard')

    def test_rate_window_and_trusted_last_hop(self):
        def attempt(peer, forwarded):
            return self.client.post('/api/jobs', environ_overrides={'REMOTE_ADDR': peer},
                                    headers={'X-Forwarded-For': forwarded})

        with patch('app.uploads.monotonic') as clock:
            clock.return_value = 100
            for i in range(4):
                self.assertEqual(attempt('192.0.2.1', f'192.0.2.{i}, 192.0.2.40').status_code, 400)
            clock.return_value = 159.5
            blocked = attempt('192.0.2.40', '192.0.2.99')
            self.assertEqual(blocked.status_code, 429)
            self.assertEqual(blocked.headers['Retry-After'], '1')
            self.assertEqual(attempt('192.0.2.1', '192.0.2.41').status_code, 400)
            self.assertEqual(self.client.get('/api/jobs').status_code, 200)
            clock.return_value = 160
            self.assertEqual(attempt('192.0.2.40', '192.0.2.99').status_code, 400)

    def test_batches_are_atomic_and_discard_does_not_bypass_queue(self):
        gate = Event()
        self.addCleanup(gate.set)
        self.worker.submit(gate.wait)
        start = Barrier(2)

        def submit():
            start.wait()
            return self.upload(2)

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = [pool.submit(submit) for _ in range(2)]
            accepted, rejected = sorted((r.result() for r in results), key=lambda r: r.status_code)
        self.assertEqual((accepted.status_code, rejected.status_code), (202, 503))
        self.assertEqual(len(accepted.json['jobs']), 2)
        self.assertEqual(len(list(self.root.iterdir())), 1)
        self.assertGreater(int(rejected.headers['Retry-After']), 0)
        self.discard(accepted)
        self.assertEqual(self.upload().status_code, 503)
        gate.set()
        self.worker.submit(lambda: None).result()
        retry = self.upload(2)
        self.assertEqual(retry.status_code, 202)
        self.discard(retry)

    def test_failed_jobs_release_queue_but_remain_until_discard(self):
        first = self.upload(2)
        self.worker.submit(lambda: None).result()
        key = first.json['jobs'][0]['id']
        self.assertEqual(self.client.get('/api/jobs?id=' + key).json['jobs'][0]['state'], 'failed')
        self.assertEqual(self.upload(2).status_code, 503)
        second = self.upload()
        self.assertEqual(second.status_code, 202)
        self.discard(first)
        self.worker.submit(lambda: None).result()
        third = self.upload(2)
        self.assertEqual(third.status_code, 202)
        self.discard(second)
        self.discard(third)

    def test_polling_cannot_extend_absolute_lifetime(self):
        with patch('app.uploads.monotonic') as clock:
            clock.return_value = 0
            response = self.upload()
            url = '/api/jobs?id=' + response.json['jobs'][0]['id']
            for minute in range(15, 120, 15):
                clock.return_value = minute * 60
                self.assertEqual(self.client.get(url).status_code, 200)
            clock.return_value = 7200
            self.assertEqual(self.client.get(url).status_code, 404)

    def test_large_json_rejected_before_export(self):
        response = self.client.post('/api/exports/pptx', json={'ids': ['x' * 1024**2, 'b']})
        self.assertEqual(response.status_code, 413)
        self.assertIn('1 MiB', response.json['error'])
