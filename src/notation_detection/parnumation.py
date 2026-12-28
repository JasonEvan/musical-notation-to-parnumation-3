"""Encode one Step 7C line without inferring timing or lyric spacing."""

OCTAVES = {0: '1234567', 1: '!@#$%^&', -1: 'qwertyu'}
BARS = {'single': '|', 'final': '+', 'double': '_'}


def _digit_code(digit, dots):
    value = digit['value']
    marks = [dots[key]['type'] for key in digit['octave_dot_ids']]
    if value == '0' and not marks:
        return value
    if value is None:
        raise ValueError(f"Digit {digit['id']} belum terbaca. Periksa hasil OCR sebelum ekspor.")
    if value not in ('1', '2', '3', '4', '5', '6', '7') or len(set(marks)) > 1 or len(marks) > 2:
        raise ValueError(f"Invalid pitch: {digit['id']} {value} {marks}")
    octave = sum({'octave_up': 1, 'octave_down': -1}[mark] for mark in marks)
    if abs(octave) == 2:
        return ('9' if octave > 0 else '8') + value
    return OCTAVES[octave][int(value) - 1]


def _center(item):
    x, _, width, _ = item['bbox_original']
    return x + width / 2


def encode_score(source):
    """Keep the complete score-level review state alongside compact codes."""
    lines = [encode_line(line) for line in source['lines']]
    return dict(image=source['image'], lines=lines, unpaired_lyrics=source['unpaired_lyrics'],
                needs_review=source['needs_review'] or any(r['needs_review'] for r in lines))


def encode_line(line, gaps=None):
    """gaps maps a source ID to the number of blank slots immediately after it."""
    dots = {dot['id']: dot for dot in line['dots']}
    events = [(d['x'], d, _digit_code(d, dots)) for d in line['digits']]
    events.extend((_center(d), d, '.') for d in dots.values() if d['type'] == 'duration')
    events.extend((_center(b), b, BARS[b['type']]) for b in line['barlines'])
    events.sort(key=lambda event: event[0])
    gaps = dict(gaps or {})
    members = {b['id']: [] for b in line['beams']}
    for _, event, _ in events:
        for key in event.get('beam_ids', []):
            members[key].append(event['id'])

    review = [{'reason': 'breath_mark_candidate', 'id': d['id']} for d in dots.values()
              if d['type'] == 'breath_mark_candidate']
    for key, ids in members.items():
        if not ids:
            review.append({'reason': 'empty_beam', 'id': key})
        elif len(ids) == 1:
            review.append({'reason': 'single_slot_beam', 'id': key})

    slots, positions = [], {}
    for x, event, base in events:
        key = event['id']
        positions[key] = len(slots)
        slots.append(dict(id=key, x=x, base=base, beam_ids=event.get('beam_ids', []),
                          octave_dot_ids=event.get('octave_dot_ids', [])))
        count = gaps.pop(key, 0)
        if type(count) is not int or count < 0:
            raise ValueError(f'Invalid gap after {key}: {count}')
        isolated = any(len(members[b]) == 1 for b in event.get('beam_ids', []))
        for _ in range(max(count, int(isolated))):
            slots.append(dict(id=None, x=None, base=' ', beam_ids=[], octave_dot_ids=[]))
    if gaps:
        raise ValueError(f'Unknown gap anchors: {list(gaps)}')

    # A beam glyph covers two consecutive slots. Encode the shared edge only once.
    levels = [0] * len(slots)
    for beam in line['beams']:
        ids = members[beam['id']]
        if not ids:
            continue
        start, end = positions[ids[0]], positions[ids[-1]]
        if [s['id'] for s in slots[start:end+1] if s['id']] != ids:
            raise ValueError(f"Non-contiguous beam: {beam['id']}")
        for i in range(start, max(start + 1, end)):
            levels[i] = max(levels[i], beam['level'])

    for s in slots:
        s.update(upper='', lower='', curve_ids=[], triplet_id=None)
    for group in line['triplets']:
        indices = [positions[key] for key in group['digit_ids']]
        if len(indices) != 3 or group['marker']['value'] != '3' or group['needs_review']:
            review.append({'reason': 'unsupported_triplet', 'id': group['id']})
            continue
        start, middle, end = indices
        if [s['id'] for s in slots[start:end+1] if s['id']] != group['digit_ids']:
            review.append({'reason': 'non_contiguous_triplet', 'id': group['id']})
            continue
        if end - start > 2:
            review.append({'reason': 'extended_triplet', 'id': group['id']})
        signs = {start: 'v', middle: 'Â', end: 'm'}
        for i in range(start, end + 1):
            slots[i]['triplet_id'] = group['id']
            slots[i]['upper'] = signs.get(i, 'b')

    for curve in line['curves']:
        first, last = curve['start_digit_id'], curve['end_digit_id']
        if first not in positions or last not in positions or positions[first] >= positions[last]:
            review.append({'reason': 'missing_curve_span', 'id': curve['id']})
            continue
        start, end = positions[first], positions[last]
        for i in range(start, end + 1):
            slots[i]['curve_ids'].append(curve['id'])
            if end - start <= 4:
                if i == start:
                    slots[i]['lower'] += 'fghi'[end - start - 1]
            else:
                slots[i]['lower'] += 'z' if i == start else 'c' if i == end else 'x'

    for slot, level in zip(slots, levels):
        slot['beam'] = ('', 'j', 'k', 'l')[level]
        slot['code'] = slot['upper'] + slot['beam'] + slot['lower'] + slot['base']
    return dict(line_id=line['line_id'], code=''.join(s['code'] for s in slots), slots=slots,
                source_needs_review=line['needs_review'],
                lyrics=[dict(lyrics=r['lyrics'], text=r['text'], alignments=r['alignments'])
                        for r in line['lyrics']],
                pending_curve_ids=line['pending_curve_ids'], confirmed_tie_ids=line['confirmed_tie_ids'],
                encoding_review=review, needs_review=bool(review or line['needs_review']))
