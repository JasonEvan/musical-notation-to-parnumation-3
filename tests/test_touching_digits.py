import unittest
from pathlib import Path

import numpy as np

from notation_detection.digits import decide
from notation_detection.dots import split_boxes
from notation_detection.pipeline import NotationPipeline


class TouchingDigitTests(unittest.TestCase):
    def test_two_notes_under_a_shared_secondary_beam(self):
        source = Path(__file__).resolve().parents[1] / 'data/sample/sampel10.png'
        result = NotationPipeline().process(source)
        line, = result.notation['lines']
        notes = line['digits']
        self.assertEqual(''.join(note['value'] for note in notes), '612332355655321211')
        left, right, following = notes[8:11]
        self.assertLessEqual(left['bbox_original'][0] + left['bbox_original'][2], right['bbox_original'][0])
        self.assertEqual(len(left['beam_ids']), 2)
        self.assertEqual(right['beam_ids'], left['beam_ids'])
        self.assertEqual(following['beam_ids'], left['beam_ids'][:1])
        self.assertEqual([dot['previous_digit_id'] for dot in line['dots'] if dot['type'] == 'duration'],
                         [notes[i]['id'] for i in (4, 11, 17)])
        self.assertIn('k5j65', result.encode()['lines'][0]['code'])

    def test_dense_block_has_no_valid_seam(self):
        self.assertIsNone(split_boxes(np.ones((28, 32), np.uint8), 2, 28))

    def test_child_disagreement_blocks_encoding_even_with_strong_template(self):
        record = {'digit': {'is_group': False, 'split': {'text': '56', 'index': 1}},
                  'ocr': {kind: {'value': '5', 'confidence': 0.99} for kind in ('binary', 'grayscale')},
                  'template': {'value': '5', 'similarity': 0.95, 'margin': 0.30}}
        self.assertEqual(decide(record), (None, 'split_unconfirmed'))
