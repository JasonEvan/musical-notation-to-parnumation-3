from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

import cv2
import numpy as np
from PIL import Image

from notation_detection.lines import detect_row
from notation_detection.preprocessing import PreprocessConfig, process
from notation_detection.segmentation import segment


class OverlappingRows(TestCase):
    def test_clipped_bracket_and_octave_belong_to_notation(self):
        source = Path(__file__).resolve().parents[1] / 'data/sample/sampel11.png'
        root = Path(self.enterContext(TemporaryDirectory()))
        transform = process(root, source, PreprocessConfig())
        layout = segment(root, transform)
        first, second = layout['lines']
        self.assertEqual([len(first['lyrics']), len(second['lyrics'])], [1, 1])
        with Image.open(root / 'processed' / transform['file']) as image:
            mask = np.asarray(image)
        rebuilt = np.zeros(mask.shape, dtype=np.uint16)
        owners = np.full(mask.shape, -1, dtype=np.int32)
        rows = [row for line in layout['lines'] for row in (line['notation'], *line['lyrics'])]
        for index, row in enumerate(rows):
            x, y, w, h = row['bbox']
            with Image.open(root / 'segmented/sampel11' / row['file']) as image:
                ink = np.asarray(image) != 0
            rebuilt[y:y+h, x:x+w] += ink
            owners[y:y+h, x:x+w][ink] = index
        np.testing.assert_array_equal(rebuilt, mask != 0)
        _, labels = cv2.connectedComponents(mask)
        for label in range(1, labels.max() + 1):
            self.assertEqual(np.unique(owners[labels == label]).size, 1)
        self.assertEqual(owners[50, 359], 0)
        detect_row(root, layout, first)
        with Image.open(root / 'detected/sampel11/notation_01/without_lines.png') as image:
            residual = np.asarray(image)
        # Both cropped arms survive; the long horizontal stroke below does not.
        np.testing.assert_array_equal(residual[:8, 708:821], mask[:8, 708:821])
        self.assertFalse(residual[9:15, 708:821].any())
