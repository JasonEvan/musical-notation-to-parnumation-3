"""Exercise the local app with real OCR, an isolated queue and no notebook imports."""

import json
import os
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier
from time import perf_counter
from zipfile import ZipFile

from PIL import Image, ImageDraw, ImageFont

from app import create_app
from notation_detection.digits import reference_info
from notation_detection.fonts import font_paths
from notation_detection.storage import load

ROOT = Path(__file__).resolve().parents[1]
SAMPLES = ROOT / 'data/sample'
REFERENCE = ROOT / 'data/output'


def exercise():
    # A new image, not a crop or re-encoding of one of the reference sheets.
    image = Image.new('L', (620, 155), 255)
    draw = ImageDraw.Draw(image)
    paths = font_paths(ROOT / 'assets')
    notes = ImageFont.truetype(str(paths['notation']), 48)
    lyrics = ImageFont.truetype(str(paths['lyrics']), 32)
    for index, (digit, word) in enumerate(zip('1234567', 'do re mi fa sol la si'.split(), strict=True)):
        x = 55 + 85 * index
        for y, text, font in [(45, digit, notes), (110, word, lyrics)]:
            l, t, r, b = font.getbbox(text)
            draw.text((x - (l + r) // 2, y - (t + b) // 2), text, font=font, fill=0)
    return image


def png(image):
    stream = BytesIO()
    image.save(stream, 'PNG')
    stream.seek(0)
    return stream


def slides(source):
    with ZipFile(source) as deck:
        pages = [p for p in deck.namelist() if p.startswith('ppt/slides/slide') and p.endswith('.xml')]
        return [deck.read(f'ppt/slides/slide{i + 1}.xml') for i in range(len(pages))]


class UploadValidation(unittest.TestCase):
    def test_invalid_batch_never_enters_history(self):
        with TemporaryDirectory() as tmp:
            app = create_app({'TESTING': True, 'JOBS_DIR': Path(tmp)})
            self.addCleanup(app.extensions['executor'].shutdown)
            client = app.test_client()
            image = Image.new('L', (10, 10), 255)
            for name, data in [
                ('missing', {}),
                ('empty', {'images': (BytesIO(), 'empty.png')}),
                ('broken batch', {'images': [(png(image), 'valid.png'), (BytesIO(b'bad'), 'bad.png')]}),
                ('wrong extension', {'images': (png(image), 'wrong.jpg')}),
                ('crop', {'images': (png(image), 'crop.png'), 'crop_top': '10'}),
                ('too many', {'images': [(png(image), f'{i}.png') for i in range(11)]}),
            ]:
                with self.subTest(name=name):
                    response = client.post('/api/jobs', data=data)
                    self.assertEqual(response.status_code, 400)
                    self.assertTrue(response.json['error'])
                    self.assertEqual(client.get('/api/jobs').json['jobs'], [])


class ConversionFlow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = Path(cls.enterClassContext(TemporaryDirectory()))
        cls.app = create_app({'TESTING': True, 'JOBS_DIR': cls.root})
        cls.client = cls.app.test_client()
        worker = cls.app.extensions['executor']
        # Concurrent requests use separate clients. The real OCR worker remains serial.
        batches = [[(SAMPLES / f'sampel{i}.png', f'sampel{i}.png') for i in group]
                   for group in (range(1, 6), range(6, 11))]
        batches.append([(png(Image.new('L', (300, 120), 255)), 'baru.png'),
                        (png(exercise()), 'baru.png')])
        start = Barrier(len(batches))

        def upload(files):
            client = cls.app.test_client()
            with ExitStack() as stack:
                streams = [(stack.enter_context(src.open('rb') if isinstance(src, Path) else src), name)
                           for src, name in files]
                start.wait(timeout=10)
                response = client.post('/api/jobs', data={'images': streams})
            if response.status_code != 202:
                raise AssertionError(response.get_data(as_text=True))
            return [job['id'] for job in response.json['jobs']]

        before = perf_counter()
        with worker, ThreadPoolExecutor(max_workers=len(batches)) as clients:
            first, second, extra = clients.map(upload, batches)
        cls.elapsed = perf_counter() - before
        cls.samples = first + second
        cls.blank, cls.new = extra
        cls.history = {job['id']: job for job in cls.client.get('/api/jobs').json['jobs']}
        print(f'Upload + queue: {cls.elapsed:.2f} s; completed slides: '
              f'{sum(job.get("slides", 0) for job in cls.history.values())}; '
              f'review: {sum(bool(job["needs_review"]) for job in cls.history.values())}', flush=True)
        if sys.platform in ('darwin', 'linux'):
            import resource
            peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
            print(f'Peak RSS through queue: {peak / (2**20 if sys.platform == "darwin" else 1024):.1f} MiB')

    def download(self, key, kind):
        with self.client.get(f'/api/jobs/{key}/{kind}') as response:
            self.assertEqual(response.status_code, 200, self.history[key])
            self.assertIn('attachment', response.headers['Content-Disposition'])
            return response.data

    def test_concurrent_batches_and_blank_image(self):
        keys = self.samples + [self.new, self.blank]
        self.assertEqual(len(set(keys)), 12)
        self.assertCountEqual(self.history, keys)
        self.assertEqual(self.history[self.blank]['state'], 'failed')
        self.assertTrue(self.history[self.blank]['error']['message'])
        self.assertEqual(self.client.get(f'/api/jobs/{self.blank}/pptx').status_code, 409)
        for i, key in enumerate(self.samples, 1):
            with self.subTest(sample=i):
                job = self.history[key]
                self.assertEqual(job['image'], f'sampel{i}.png')
                self.assertEqual(job['state'], 'completed', job['error'])
                self.assertEqual(job['percent'], 100)
                self.assertGreater(job['slides'], 0)
                self.assertEqual(len(slides(BytesIO(self.download(key, 'pptx')))), job['slides'])
                with self.client.get(f'/api/jobs/{key}/source') as source:
                    self.assertEqual(source.data, (SAMPLES / job['image']).read_bytes())
        self.assertIn(b'k5j65', self.download(self.samples[-1], 'txt'))
        score = json.loads(self.download(self.samples[-1], 'score'))
        self.assertEqual(''.join(d['value'] for d in score['lines'][0]['digits']), '612332355655321211')

    def test_generated_score_and_revision(self):
        key = self.new
        base = f'/api/jobs/{key}'
        source = self.root / key / 'input/baru.png'
        self.assertEqual(reference_info(self.app.extensions['pipeline'].bank, source), (None, 0))
        self.assertEqual(self.download(key, 'txt').decode().strip(), '1234567')
        model = self.client.get(base + '/editor').json
        line, = model['lines']
        self.assertTrue(line['verses'])
        line['events'][0]['value'] = '2'
        change = {'revision': model['revision'], 'lines': model['lines']}
        preview = self.client.post(base + '/preview', json=change)
        self.assertEqual(preview.json['codes'], ['2234567'])
        self.assertEqual(self.download(key, 'txt').decode().strip(), '1234567')
        saved = self.client.post(base + '/editor', json=change)
        self.assertEqual(saved.status_code, 200)
        self.assertEqual(self.client.post(base + '/editor', json=change).status_code, 409)
        self.assertEqual(self.download(key, 'txt').decode().strip(), '2234567')
        self.assertEqual(json.loads(self.download(key, 'json'))['lines'][0]['code'], '2234567')
        self.assertEqual(json.loads(self.download(key, 'score'))['lines'][0]['digits'][0]['value'], '2')
        ids = [key, self.samples[2]]
        combined = self.client.post('/api/exports/pptx', json={'ids': ids})
        self.assertEqual(combined.status_code, 200)
        expected = [page for job in ids for page in slides(BytesIO(self.download(job, 'pptx')))]
        self.assertEqual(slides(BytesIO(combined.data)), expected)

    @unittest.skipUnless(os.getenv('CHECK_NOTEBOOKS') == '1', 'Set CHECK_NOTEBOOKS=1 with notebook artifacts')
    def test_notebook_parity(self):
        calibrated = REFERENCE / 'templates/mazmur/calibrated'
        for i, key in enumerate(self.samples[:9], 1):
            with self.subTest(sample=i):
                name = f'sampel{i}'
                reference = load(REFERENCE / name / 'parnumation.json')
                actual = json.loads(self.download(key, 'json'))
                self.assertEqual([line['code'] for line in actual['lines']],
                                 [line['code'] for line in reference['lines']])
                self.assertEqual(slides(BytesIO(self.download(key, 'pptx'))),
                                 slides(calibrated / name / f'{name}.pptx'))
        deck = self.client.post('/api/exports/pptx', json={'ids': self.samples})
        self.assertEqual(deck.status_code, 200)
        expected = slides(calibrated / 'notation.pptx') + slides(BytesIO(self.download(self.samples[-1], 'pptx')))
        self.assertEqual(slides(BytesIO(deck.data)), expected)
