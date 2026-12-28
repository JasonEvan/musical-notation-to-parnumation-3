"""Convert interpreted notation to and from the correction editor."""

import re
from statistics import median

from .refinement import curve_rules, refine


def _center(box):
    return box[0] + box[2] / 2


def _events(line):
    dots = {d['id']: d for d in line['dots']}
    events = [(n['x'], dict(id=n['id'], kind='note', value=n['value'],
                            octave=_octave(n, dots), box=n['bbox_original'],
                            review=bool(n.get('needs_review') or n['value'] is None)))
              for n in line['digits']]
    events += [(_center(d['bbox_original']), dict(id=d['id'], kind='duration', box=d['bbox_original']))
               for d in line['dots'] if d['type'] == 'duration']
    events += [(_center(b['bbox_original']), dict(id=b['id'], kind='bar', value=b['type'], box=b['bbox_original']))
               for b in line['barlines']]
    return [event for _, event in sorted(events, key=lambda item: item[0])]


def _octave(note, by_id):
    return sum({'octave_up': 1, 'octave_down': -1}.get(by_id[key]['type'], 0)
               for key in note['octave_dot_ids'])


def _beam_ranges(line, events):
    members = {}
    for obj in line['digits'] + line['dots']:
        for beam_id in obj.get('beam_ids', []):
            members.setdefault(beam_id, set()).add(obj['id'])
    for beam in line['beams']:
        ids = members.get(beam['id'])
        if ids:
            ordered = [e['id'] for e in events if e['id'] in ids]
            if ordered:
                yield (ordered[0], ordered[-1], beam['level']), beam


def editor_lines(notation):
    result = []
    for line in notation['lines']:
        events = _events(line)
        beams = [dict(start=start, end=end, level=level, box=beam['bbox_original'])
                 for (start, end, level), beam in _beam_ranges(line, events)]
        verses = []
        for verse in line['lyrics']:
            uncertain = {a['lyric_id'] for a in verse['alignments'] if a.get('needs_review')}
            uncertain.update(verse.get('unmatched_lyric_ids', []))
            verses.append([dict(text=t['text'], kind=t['type'], box=t.get('bbox_original'),
                                review=bool(t.get('crop_confidence', 1) < .9 or t['id'] in uncertain))
                           for t in verse['tokens']])
        result.append(dict(line_id=line['line_id'], events=events, beams=beams, verses=verses,
                           triplets=[dict(digit_ids=list(t['digit_ids'])) for t in line['triplets']],
                           triplet_review_candidates=[dict(digit_ids=c['digit_ids'], reason=c['reason'])
                                                      for c in line['triplet_review_candidates']
                                                      if c.get('reason') == 'clipped_bracket']))
    return result


def _fail(message):
    raise ValueError(message)


def _validate(source, submitted):
    if not isinstance(submitted, list) or len(submitted) != len(source):
        _fail('Jumlah baris tidak sesuai.')
    for old, row in zip(source, submitted):
        if not isinstance(row, dict) or row.get('line_id') != old['line_id']:
            _fail('Identitas atau urutan baris tidak sesuai.')
        events = row.get('events')
        if not isinstance(events, list):
            _fail('Daftar simbol tidak valid.')
        old_events = {e['id']: e for e in old['events']}
        seen = set()
        for event in events:
            if not isinstance(event, dict):
                _fail('Simbol tidak valid.')
            key, kind = event.get('id'), event.get('kind')
            if not isinstance(key, str) or key in seen or not isinstance(kind, str) or kind not in ('note', 'duration', 'bar'):
                _fail('Identitas atau jenis simbol tidak valid.')
            seen.add(key)
            if key in old_events:
                if old_events[key]['kind'] != kind:
                    _fail('Jenis simbol tidak boleh diubah.')
            elif kind == 'note' or not re.fullmatch(r'new_[0-9]{1,9}', key):
                _fail('Identitas simbol baru tidak valid.')
            if kind == 'note':
                value, octave = event.get('value'), event.get('octave')
                if (value not in ('0', '1', '2', '3', '4', '5', '6', '7', None)
                        or type(octave) is not int or not -2 <= octave <= 2 or (value == '0' and octave != 0)):
                    _fail('Nilai nada atau oktaf tidak valid.')
                if value is None:
                    _fail(f"Isi angka untuk {key} pada baris {row['line_id']}.")
            elif kind == 'bar' and event.get('value') not in ('single', 'double', 'final'):
                _fail('Jenis garis birama tidak valid.')
        old_notes = [e['id'] for e in old['events'] if e['kind'] == 'note']
        if [e['id'] for e in events if e['kind'] == 'note'] != old_notes:
            _fail('Nada tidak boleh ditambah, dihapus, atau diurutkan ulang.')
        retained = [e['id'] for e in events if e['id'] in old_events]
        if retained != [e['id'] for e in old['events'] if e['id'] in seen]:
            _fail('Urutan simbol asli tidak boleh diubah.')
        for i, event in enumerate(events):
            if (event['kind'] == 'duration' and event['id'] not in old_events
                    and (i == 0 or events[i-1]['kind'] == 'bar')):
                _fail('Letakkan titik durasi setelah not atau titik durasi lain.')
        index = {e['id']: i for i, e in enumerate(events)}
        beams = row.get('beams')
        if not isinstance(beams, list):
            _fail('Daftar beam tidak valid.')
        signatures = set()
        for beam in beams:
            if not isinstance(beam, dict):
                _fail('Beam tidak valid.')
            start, end, level = beam.get('start'), beam.get('end'), beam.get('level')
            if not isinstance(start, str) or not isinstance(end, str) or start not in index or end not in index or type(level) is not int or level not in (1, 2, 3):
                _fail('Rentang atau tingkat beam tidak valid.')
            a, b = index[start], index[end]
            if a > b or any(e['kind'] == 'bar' for e in events[a:b+1]):
                _fail('Beam tidak boleh melintasi garis birama.')
            signature = (start, end, level)
            if signature in signatures:
                _fail('Beam duplikat tidak valid.')
            signatures.add(signature)
        triplets = row.get('triplets')
        if not isinstance(triplets, list):
            _fail('Daftar triplet tidak valid.')
        used = set()
        for triplet in triplets:
            ids = triplet.get('digit_ids') if isinstance(triplet, dict) else None
            if (not isinstance(ids, list) or len(ids) != 3
                    or any(not isinstance(key, str) or key not in index for key in ids)):
                _fail('Triplet harus berisi tiga not.')
            start = index[ids[0]]
            if [e['id'] for e in events[start:start+3] if e['kind'] == 'note'] != ids:
                _fail('Triplet harus terdiri dari tiga not berurutan tanpa tanda di antaranya.')
            if used.intersection(ids):
                _fail('Triplet tidak boleh tumpang tindih.')
            used.update(ids)
        verses = row.get('verses')
        if not isinstance(verses, list) or len(verses) != len(old['verses']):
            _fail('Jumlah bait tidak sesuai.')
        for original, edited in zip(old['verses'], verses):
            if not isinstance(edited, list) or len(edited) != len(original):
                _fail('Jumlah token lirik tidak boleh diubah.')
            for before, token in zip(original, edited):
                if not isinstance(token, dict) or token.get('kind') != before['kind'] or not isinstance(token.get('text'), str):
                    _fail('Token lirik tidak valid.')
                if len(token['text']) > 128 or not token['text'].isprintable():
                    _fail('Gunakan teks lirik satu baris, maksimal 128 karakter per kotak.')
                if before['kind'] == 'syllable' and not token['text'].strip():
                    _fail('Suku kata tidak boleh kosong.')


def _semantic(row):
    return ([(e['id'], e['kind'], e.get('value'), e.get('octave')) for e in row['events']],
            [(b['start'], b['end'], b['level']) for b in row['beams']],
            [tuple(t['digit_ids']) for t in row['triplets']],
            [[(t['kind'], t['text']) for t in verse] for verse in row['verses']])


def _new_boxes(events, originals, line):
    # Fixed symbols retain their source coordinates. New symbols share the available interval.
    boxes = {e['id']: originals[e['id']]['box'] for e in events if e['id'] in originals}
    notes = line['digits']
    height = median(n['bbox_original'][3] for n in notes) if notes else 20
    baseline = median(n['bbox_original'][1] for n in notes) if notes else 0
    i = 0
    while i < len(events):
        if events[i]['id'] in boxes:
            i += 1
            continue
        j = i
        while j < len(events) and events[j]['id'] not in boxes:
            j += 1
        left = _center(boxes[events[i-1]['id']]) if i else None
        right = _center(boxes[events[j]['id']]) if j < len(events) else None
        step = max(height, 1)
        if left is None:
            left = (right if right is not None else step) - step * (j-i+1)
        if right is None:
            right = left + step * (j-i+1)
        for k in range(i, j):
            x = left + (right-left)*(k-i+1)/(j-i+1)
            is_bar = events[k]['kind'] == 'bar'
            w, h = (max(2, height*.12), height) if is_bar else (max(2, height*.18), max(2, height*.18))
            boxes[events[k]['id']] = [x-w/2, baseline if is_bar else baseline+height*.75, w, h]
        i = j
    return boxes


def _replace_lyrics(verse, edited):
    tokens = verse['tokens']
    text, cursor, pieces = verse['text'], 0, []
    for token, update in zip(tokens, edited):
        old = token['text']
        pos = text.find(old, cursor) if old else cursor
        if pos < 0:
            pos = cursor
        pieces.extend((text[cursor:pos], update['text']))
        cursor = pos + len(old)
        if old != update['text']:
            token['text'] = update['text']
            if token['type'] == 'syllable':
                box = token.get('bbox_original')
                if box:
                    token['char_x_original'] = [box[0] + box[2]*(i+.5)/len(token['text']) for i in range(len(token['text']))]
                for link in verse['alignments']:
                    if link['lyric_id'] == token['id']:
                        link['lyric'] = token['text']
                        link['split_candidates'] = []
    pieces.append(text[cursor:])
    verse['text'] = ''.join(pieces)


def _edit_line(line, old, row):
    old_events = {e['id']: e for e in old['events']}
    events = row['events']
    boxes = _new_boxes(events, old_events, line)
    notes = {n['id']: n for n in line['digits']}
    dots = {d['id']: d for d in line['dots']}
    bars = {b['id']: b for b in line['barlines']}
    original_beams = dict(_beam_ranges(line, old['events']))
    bars_changed = [(e['id'], e['value']) for e in events if e['kind'] == 'bar'] != [
        (b['id'], b['type']) for b in line['barlines']]
    rest_changed = False
    for event in events:
        if event['kind'] != 'note':
            continue
        note = notes[event['id']]
        rest_changed |= (note['value'] == '0') != (event['value'] == '0')
        if note['value'] != event['value']:
            note['value'] = event['value']
            note['needs_review'] = False
        if _octave(note, dots) != event['octave']:
            for key in note['octave_dot_ids']:
                dots.pop(key, None)
            note['octave_dot_ids'] = []
            x, y, w, h = note['bbox_original']
            for i in range(abs(event['octave'])):
                number = 1
                while f'edit_octave_{number}' in dots:
                    number += 1
                key = f'edit_octave_{number}'
                size = max(2, h*.18)
                box = [x+w/2-size/2, y-size*(i+1) if event['octave'] > 0 else y+h+size*i, size, size]
                dots[key] = dict(id=key, type='octave_up' if event['octave'] > 0 else 'octave_down', bbox_original=box, digit_id=note['id'], previous_digit_id=None, beam_ids=[])
                note['octave_dot_ids'].append(key)
    keep = {e['id'] for e in events}
    dots = {key: d for key, d in dots.items() if d['type'] != 'duration' or key in keep}
    for note in notes.values():
        note['duration_dot_ids'] = []
        note['beam_ids'] = []
    previous = None
    for event in events:
        key, kind = event['id'], event['kind']
        if kind == 'note':
            previous = key
        elif kind == 'duration':
            dot = dots.setdefault(key, dict(id=key, type='duration', bbox_original=boxes[key], digit_id=None))
            dot['previous_digit_id'] = previous
            dot['beam_ids'] = []
            if previous is not None:
                notes[previous]['duration_dot_ids'].append(key)
        else:
            previous = None
            bars.setdefault(key, dict(id=key, bbox_original=boxes[key]))['type'] = event['value']
    line['barlines'] = [bars[e['id']] for e in events if e['kind'] == 'bar']
    objects = {**notes, **dots}
    indexes = {e['id']: i for i, e in enumerate(events)}
    used_ids = {b['id'] for b in line['beams']}
    new_beams = []
    for beam in row['beams']:
        signature = (beam['start'], beam['end'], beam['level'])
        obj = original_beams.get(signature)
        if obj is None:
            number = 1
            while f'edit_beam_{number}' in used_ids:
                number += 1
            key = f'edit_beam_{number}'
            used_ids.add(key)
            first, last = boxes[beam['start']], boxes[beam['end']]
            obj = dict(id=key, level=beam['level'], bbox_original=[first[0], min(first[1], last[1])-4*beam['level'], max(first[2], last[0]+last[2]-first[0]), 3])
        new_beams.append(obj)
        for event in events[indexes[beam['start']]:indexes[beam['end']]+1]:
            objects[event['id']].setdefault('beam_ids', []).append(obj['id'])
    for beam in new_beams:
        if beam.get('parent_id') and not any(b['id'] == beam['parent_id'] for b in new_beams):
            beam['parent_id'] = None
    line['dots'] = list(dots.values())
    line['beams'] = new_beams
    return rest_changed or bars_changed


def _update_triplets(line, submitted, realign):
    notes = {n['id']: n for n in line['digits']}
    previous = {tuple(t['digit_ids']): t for t in line['triplets']}
    used = {t['id'] for t in line['triplets']}
    for note in notes.values():
        note['triplet_id'] = None
        note['duration_multiplier'] = None
    line['triplets'] = []
    number = 1
    confirmed = set()
    for entry in submitted:
        ids = tuple(entry['digit_ids'])
        triplet = previous.get(ids)
        if triplet is None:
            while f'edit_triplet_{number}' in used:
                number += 1
            triplet = dict(id=f'edit_triplet_{number}', digit_ids=list(ids), marker=dict(value='3'),
                           manual=True, needs_review=False, duration_multiplier=dict(numerator=2, denominator=3))
            number += 1
            confirmed.add(ids)
        triplet['beam_ids'] = [b['id'] for b in line['beams']
                               if all(b['id'] in notes[key]['beam_ids'] for key in ids)]
        triplet['duration_dot_ids'] = [dot for key in ids for dot in notes[key]['duration_dot_ids']]
        line['triplets'].append(triplet)
        for key in ids:
            notes[key]['triplet_id'] = triplet['id']
            notes[key]['duration_multiplier'] = triplet['duration_multiplier']
    line['triplet_review_candidates'] = [c for c in line['triplet_review_candidates']
                                         if tuple(c['digit_ids']) not in confirmed]
    if realign:
        rules = curve_rules(line['digits'], line['curves'], set(line['confirmed_tie_ids']))
        line['lyrics'] = [refine(verse, line['digits'], line['barlines'], line['curves'], rules) for verse in line['lyrics']]
    else:
        for verse in line['lyrics']:
            for link in verse['alignments']:
                link['triplet_ids'] = sorted({notes[key]['triplet_id'] for key in link['digit_ids']
                                              if notes[key]['triplet_id']})
    line['symbol_review'] = bool(line['pending_curve_ids'] or line['triplet_review_candidates']
                                 or line['unpaired_markers'] or line['ambiguous_vertical']
                                 or any(n['needs_review'] for n in line['digits']))
    line['needs_review'] = line['symbol_review'] or any(v['needs_review'] for v in line['lyrics'])


def apply_edits(notation, lines):
    """Apply edits to a freshly loaded, request-local score without invoking OCR."""
    original = editor_lines(notation)
    _validate(original, lines)
    changed = False
    for line, old, row in zip(notation['lines'], original, lines):
        before, after = _semantic(old), _semantic(row)
        if before == after:
            continue
        changed = True
        if before[3] != after[3]:
            for verse, edited in zip(line['lyrics'], row['verses']):
                _replace_lyrics(verse, edited)
        if before[:3] != after[:3]:
            realign = before[:2] != after[:2] and _edit_line(line, old, row)
            _update_triplets(line, row['triplets'], realign)
    if changed:
        notation['needs_review'] = bool(notation['unpaired_lyrics'] or any(line['needs_review'] for line in notation['lines']))
    return notation
