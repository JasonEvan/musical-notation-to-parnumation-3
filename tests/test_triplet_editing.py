import unittest

from notation_detection.editing import apply_edits, editor_lines


def score():
    digits = [dict(id=f'n{i}', x=i * 20, value=str(i), bbox_original=[i * 20, 20, 10, 10],
                   octave_dot_ids=[], duration_dot_ids=[], beam_ids=['b1'], needs_review=False,
                   triplet_id=None, duration_multiplier=None) for i in range(1, 5)]
    verse = dict(tokens=[dict(id='l1', text='la', type='syllable')], text='la',
                 alignments=[dict(lyric_id='l1', digit_ids=['n1', 'n2'], triplet_ids=[])],
                 unmatched_lyric_ids=[], needs_review=False)
    line = dict(line_id=1, digits=digits, dots=[], barlines=[],
                beams=[dict(id='b1', level=1, bbox_original=[20, 10, 70, 3])],
                triplets=[], triplet_review_candidates=[], lyrics=[verse], curves=[],
                confirmed_tie_ids=[], pending_curve_ids=[], unpaired_markers=[],
                ambiguous_vertical=[], symbol_review=False, needs_review=False)
    return dict(lines=[line], unpaired_lyrics=[], needs_review=False)


class TripletEditing(unittest.TestCase):
    def test_manual_group_updates_lyrics_and_survives_pitch_edit(self):
        notation = score()
        line = notation['lines'][0]
        link = line['lyrics'][0]['alignments'][0]
        row, = editor_lines(notation)
        row['triplets'] = [dict(digit_ids=['n1', 'n2', 'n3'])]
        apply_edits(notation, [row])
        group, = line['triplets']
        self.assertEqual(group['beam_ids'], ['b1'])
        self.assertEqual(link['triplet_ids'], [group['id']])
        row, = editor_lines(notation)
        row['events'][0]['value'] = '7'
        apply_edits(notation, [row])
        self.assertEqual(line['triplets'][0]['id'], group['id'])
        row['triplets'] = []
        apply_edits(notation, [row])
        self.assertFalse(link['triplet_ids'])
        self.assertTrue(all(n['triplet_id'] is None and n['duration_multiplier'] is None for n in line['digits']))

    def test_invalid_groups(self):
        for groups in [[['n1', 'n2']], [['n1', 'n2', 'n4']], [['n1', 'n2', 'missing']],
                       [['n1', 'n2', 'n3'], ['n2', 'n3', 'n4']]]:
            with self.subTest(groups=groups):
                notation = score()
                row, = editor_lines(notation)
                row['triplets'] = [dict(digit_ids=ids) for ids in groups]
                with self.assertRaisesRegex(ValueError, 'Triplet'):
                    apply_edits(notation, [row])

    def test_intervening_symbols(self):
        for kind in ('bar', 'duration'):
            with self.subTest(kind=kind):
                notation = score()
                row, = editor_lines(notation)
                row['beams'] = []
                row['events'].insert(1, dict(id='new_1', kind=kind, value='single'))
                row['triplets'] = [dict(digit_ids=['n1', 'n2', 'n3'])]
                with self.assertRaisesRegex(ValueError, 'Triplet'):
                    apply_edits(notation, [row])
