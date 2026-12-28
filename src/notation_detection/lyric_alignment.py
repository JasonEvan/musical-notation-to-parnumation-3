import re
from collections import defaultdict
from pathlib import Path

from .alignment import align, center
from .storage import load, save


def read_notes(data, sample, line):
    row = Path(line['notation']['file']).stem
    folder = data / 'detected' / sample / row
    lines = load(folder / 'lines.json')
    durations = defaultdict(list)
    for dot in load(folder / 'dots.json')['dots']:
        if dot['type'] == 'duration':
            durations[dot['previous_digit_id']].append(dot['id'])
    notes = []
    for digit in load(data / 'recognized' / sample / row / 'digits.json')['digits']:
        note = {k: digit[k] for k in ('id', 'value', 'bbox_original', 'beam_ids', 'octave_dot_ids', 'needs_review')}
        note['x'] = center(note['bbox_original'])[0]
        note['duration_dot_ids'] = durations[digit['id']]
        notes.append(note)
    return sorted(notes, key=lambda n: n['x']), lines['barlines']


def add_character_positions(lyrics, sx):
    # Urutan token dan bagian OCR mengikuti pola pemisahan huruf tahap 5B.
    selected = lyrics['candidates'].get(lyrics['selected'], {})
    origin = lyrics['row']['bbox_original'][0]
    runs = [(m.group(), [origin + x/sx for x in part['char_x'][m.start():m.end()]])
            for part in selected.get('parts', [])
            for m in re.finditer(r'[^\W\d_]+', part['raw_text'])]
    words = [t for t in lyrics['tokens'] if t['type'] == 'syllable']
    for word, (text, xs) in zip(words, runs, strict=True):
        if text != word['text']:
            raise ValueError('Token dan karakter OCR tidak konsisten: ' + word['id'])
        word['char_x_original'] = xs

def process(data, layout):
    sample = Path(layout['image']).stem
    output = dict(image=layout['image'], lines=[], unpaired_lyrics=[])

    def verse(row, line_id, notes, bars):
        key = Path(row['file']).stem
        lyrics = load(data / 'recognized' / sample / key / 'lyrics.json')
        if lyrics['line_id'] != line_id or lyrics['row'] != row:
            raise ValueError(f'Jalankan ulang 5B: {sample}/{key}')
        add_character_positions(lyrics, layout['transform']['sx'])
        result = align(notes, bars, dict(lyrics=row['file'], text=lyrics['text'],
                                        tokens=lyrics['tokens'], ocr_review_reasons=lyrics['review_reasons']))
        return result

    for line in layout['lines']:
        notes, bars = read_notes(data, sample, line)
        verses = [verse(row, line['id'], notes, bars) for row in line['lyrics']]
        output['lines'].append(dict(line_id=line['id'], notation=line['notation']['file'],
                                    digits=notes, lyrics=verses))
    for row in layout['unpaired_lyrics']:
        output['unpaired_lyrics'].append(verse(row, None, [], []))
    save(data / 'aligned' / sample / 'alignment.json', output)
    return output
