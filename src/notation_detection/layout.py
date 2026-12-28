"""Slide coordinates in points, with no dependency on a presentation renderer."""

from itertools import accumulate
from math import ceil

from .parnumation import encode_line

WIDTH, HEIGHT = 960, 540
MARGIN = 28
SIZE = 48
NOTE_ASCENT, NOTE_DESCENT = 76, 26
LYRIC_ASCENT, LYRIC_DESCENT = 46, 14
VERSE_HEIGHT = LYRIC_ASCENT + LYRIC_DESCENT + 6
ROW_GAP = 24


def _verse(row, positions, events, widths):
    """Keep punctuation with its word; a hyphen has its own movable center."""
    links = {a['lyric_id']: a for a in row['alignments']}
    words = []
    for token in row['tokens']:
        key, text = token['id'], token['text']
        if not text and token['type'] != 'syllable':
            continue  # A cleared separator remains editable but has no slide object.
        width = sum(widths[c] for c in text)
        if token['type'] != 'syllable':
            if not words:
                raise ValueError(f'Leading separator {key} has no anchor')
            words[-1]['tail'].append(dict(id=key, text=text, width=width, type=token['type']))
            continue
        if key not in links:
            raise ValueError(f'Unaligned lyric {key}: review Step 7C')
        link = links[key]
        ids = link['digit_ids']
        first, last = positions[ids[0]], positions[ids[-1]]
        left, right = events[first]['x'], events[last]['x']
        fraction = 0 if first == last else (link['target_x'] - left) / (right - left)
        words.append(dict(id=key, text=text, width=width, first=first, last=last,
                          fraction=fraction, digit_ids=ids, tail=[]))
    return words


def _anchor(word, starts, slot):
    a, b = starts[word['first']], starts[word['last']]
    return (a + (b - a) * word['fraction'] + 0.5) * slot


def _tail(word):
    return sum(t['width'] for t in word['tail'])


def _spacing(verses, minimum, slot, blank, events):
    # Insert before the next group, never inside the preceding one. An insertion
    # cannot decrease the distance between two ordered anchors in any verse.
    steps = minimum.copy()
    constraints = [(left, right) for verse in verses for left, right in zip(verse, verse[1:])]
    for left, right in sorted(constraints, key=lambda pair: pair[1]['first']):
        starts = list(accumulate(steps, initial=0))
        required = (left['width'] + right['width']) / 2 + _tail(left) + blank
        distance = _anchor(right, starts, slot) - _anchor(left, starts, slot)
        if required > distance:
            extra = ceil((required - distance) / slot)
            before = right['first'] - 1
            if events[before]['base'] in ('|', '_', '+') and before > left['last']:
                steps[before-1] += extra // 2
                extra -= extra // 2
            steps[before] += extra
    # Keep the numeral of an accepted, contiguous triplet over its midpoint.
    for i, event in enumerate(events[1:-1], 1):
        key = event['triplet_id']
        if key and events[i-1]['triplet_id'] == key == events[i+1]['triplet_id']:
            steps[i-1] = steps[i] = max(steps[i-1], steps[i])
    return steps


def _breaks(line, events, positions, verses):
    """Only cut between complete groups; prefer the boundary after a bar."""
    n = len(events)
    blocked, bars = set(), set()
    groups = {}
    for i, event in enumerate(events):
        for key in event['beam_ids']:
            groups.setdefault(key, []).append(i)
        if event['base'] in ('|', '_', '+'):
            bars.add(i + 1)
            blocked.add(i)
    for digit in line['digits']:
        groups[digit['id']] = [positions[k] for k in [digit['id'], *digit['duration_dot_ids']]]
    for item in line['curves'] + line['triplets']:
        groups[item['id']] = [positions[k] for k in item['digit_ids']]
    for indices in groups.values():
        if indices:
            blocked.update(range(min(indices) + 1, max(indices) + 1))
    for verse in verses:
        for word in verse:
            blocked.update(range(word['first'] + 1, word['last'] + 1))
    return [0, *(i for i in range(1, n) if i not in blocked), n], bars


def _wrap(line, cuts, bars, verses, starts, minimum, slot, available, *, left_gap=None):
    """DAG shortest path: row count, non-bar breaks, then squared slack."""
    best = {0: (0, 0, 0, 0)}
    previous = {}
    for j, end in enumerate(cuts[1:], 1):
        for start in reversed(cuts[:j]):
            width = (starts[end-1] + minimum[end-1] - starts[start]) * slot
            if width > available:
                break
            if start not in best:
                continue
            lo, hi = 0, width
            rows = []
            for verse in verses:
                words = [w for w in verse if start <= w['first'] < end]
                if left_gap is not None:
                    # A template fixes the note origin. Only shift lyric segments
                    # that would cross the left margin or the previous segment.
                    edge = starts[start] * slot
                    for i, word in enumerate(words):
                        center = max(word['center'], edge + word['width']/2)
                        if center != word['center']:
                            words[i] = dict(word, center=center)
                        edge = center + word['width']/2 + _tail(word) + left_gap
                rows.append(words)
                if words:
                    lo = min(lo, words[0]['center'] - starts[start]*slot - words[0]['width']/2)
                    last = words[-1]
                    hi = max(hi, last['center'] - starts[start]*slot + last['width']/2 + _tail(last))
            slack = available - (hi - lo)
            if slack < 0:
                continue
            count, split, penalty, ragged = best[start]
            hyphenated = left_gap is not None and end != cuts[-1] and any(
                words and words[-1]['tail'] and words[-1]['tail'][-1]['type'] == 'hyphen'
                for words in rows)
            score = (count + 1, split + int(hyphenated),
                     penalty + int(start != 0 and start not in bars), ragged + slack**2)
            if end not in best or score < best[end]:
                best[end] = score
                previous[end] = (start, slack/2 - lo if left_gap is None else 0, rows)
    end = cuts[-1]
    if end not in best:
        raise ValueError(f"Line {line['line_id']}: indivisible group exceeds {available} pt at 48 pt")
    fragments = []
    while end:
        start, offset, rows = previous[end]
        fragments.append((start, end, offset, rows))
        end = start
    return reversed(fragments)


def _place_words(words, origin):
    runs = []
    for i, word in enumerate(words):
        x = origin + word['center'] - word['width']/2
        runs.append(dict(id=word['id'], text=word['text'], x=x, width=word['width'],
                         type='syllable', digit_ids=word['digit_ids']))
        x += word['width']
        for t in word['tail']:
            if t['type'] == 'hyphen' and i+1 < len(words):
                following = words[i+1]
                stop = origin + following['center'] - following['width']/2
                x = (x + stop - t['width']) / 2
            runs.append(dict(**t, x=x))
            x += t['width']
    return runs


def _line_parts(line, compact, widths):
    events, minimum = [], []
    for s in compact['slots']:
        if s['id'] is None:
            minimum[-1] += 1
        else:
            events.append(s)
            minimum.append(1)
    if not events:
        raise ValueError(f"Line {line['line_id']}: no notation slots")
    positions = {s['id']: i for i, s in enumerate(events)}
    verses = [_verse(r, positions, events, widths) for r in line['lyrics']]
    cuts, bars = _breaks(line, events, positions, verses)
    return events, minimum, verses, cuts, bars


def _layout_line(line, compact, slot, widths, available):
    events, minimum, verses, cuts, bars = _line_parts(line, compact, widths)
    steps = _spacing(verses, minimum, slot, widths[' '], events)
    starts = list(accumulate(steps, initial=0))
    for verse in verses:
        for word in verse:
            word['center'] = _anchor(word, starts, slot)
    gaps = {e['id']: step-1 for e, step in zip(events, steps) if step > 1}
    encoded = encode_line(line, gaps)
    for start, end, offset, rows in _wrap(line, cuts, bars, verses, starts, minimum, slot, available):
        x = MARGIN + offset
        slots = encoded['slots'][starts[start]:starts[end-1]+minimum[end-1]]
        lyrics = [dict(lyrics=r['lyrics'], runs=_place_words(words, x - starts[start]*slot))
                  for r, words in zip(line['lyrics'], rows)]
        yield dict(line_id=line['line_id'], x=x, width=len(slots)*slot,
                   code=''.join(s['code'] for s in slots), slots=slots, lyrics=lyrics,
                   height=NOTE_ASCENT + NOTE_DESCENT + len(rows)*VERSE_HEIGHT,
                   needs_review=encoded['needs_review'], encoding_review=encoded['encoding_review'])


def layout_score(source, compact, metrics, width=WIDTH, height=HEIGHT):
    """Place a single image on one or more slides. No text resizing."""
    fonts = metrics['fonts']
    if metrics['size_pt'] != SIZE:
        raise ValueError('Re-run Step 8A at 48 pt')
    slot = fonts['notation']['glyphs']['5']['advance_pt']
    widths = {ch: g['advance_pt'] for ch, g in fonts['lyrics']['glyphs'].items()}
    slides = []
    rows = []
    used = 0
    for line, encoded in zip(source['lines'], compact['lines'], strict=True):
        if line['line_id'] != encoded['line_id'] or encode_line(line)['slots'] != encoded['slots']:
            raise ValueError('Stale notation: re-run Step 8B')
        for row in _layout_line(line, encoded, slot, widths, width - 2*MARGIN):
            if row['height'] > height - 2*MARGIN:
                raise ValueError(f"Line {line['line_id']}: verses exceed slide height at 48 pt")
            if rows and used + ROW_GAP + row['height'] > height - 2*MARGIN:
                slides.append(dict(rows=rows, height=used))
                rows, used = [], 0
            used += row['height'] + (ROW_GAP if rows else 0)
            rows.append(row)
    if rows:
        slides.append(dict(rows=rows, height=used))
    for slide in slides:
        top = (height - slide['height']) / 2
        for row in slide['rows']:
            row['baseline'] = top + NOTE_ASCENT
            for i, verse in enumerate(row['lyrics']):
                verse['baseline'] = row['baseline'] + NOTE_DESCENT + (i+1)*VERSE_HEIGHT - LYRIC_DESCENT
            top += row['height'] + ROW_GAP
    return dict(image=source['image'], width=width, height=height, size_pt=SIZE, slot_pt=slot,
                fonts={role: f['name'] for role, f in fonts.items()}, slides=slides,
                unpaired_lyrics=source['unpaired_lyrics'],
                needs_review=source['needs_review'] or any(r['needs_review'] for s in slides for r in s['rows']))
