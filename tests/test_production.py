import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image

from notation_detection.ocr import _decode
from notation_detection.preprocessing import grayscale


class ProductionTests(unittest.TestCase):
    def test_ctc_repeated_digits_and_padding(self):
        scores = np.eye(3, dtype=np.float32)[[1, 1, 0, 1, 2, 0, 0, 0, 0, 0]]
        scores[3, 1] = .7
        result = _decode(scores, ['', '5', ' '], .5, True)
        self.assertEqual(result.text, '55 ')
        self.assertAlmostEqual(result.confidence, .9)
        self.assertEqual(result.centers, (.1, .7, .9))

    def test_ctc_all_blank(self):
        result = _decode(np.array([[1., 0.], [1., 0.]]), ['', '5'], 1., True)
        self.assertEqual((result.text, result.confidence, result.centers), ('', 0., ()))

    def test_crop_and_alpha_across_strip_boundary(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / 'image.png'
            pixels = np.random.default_rng(42).integers(0, 256, (530, 24, 4), dtype=np.uint8)
            for mode in ('RGBA', 'RGB', 'L', 'LA', 'P'):
                with self.subTest(mode=mode):
                    image = Image.fromarray(pixels).convert(mode)
                    image.save(path)
                    with Image.open(path) as source:
                        rgba = source.convert('RGBA')
                        expected = Image.alpha_composite(Image.new('RGBA', rgba.size, 'white'), rgba)
                        np.testing.assert_array_equal(grayscale(path, 9), np.asarray(expected.convert('L'))[9:])
