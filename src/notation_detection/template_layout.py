"""Reflow paired notation and lyrics onto the measured Step 10A baselines."""

from itertools import accumulate

from .layout import _anchor, _line_parts, _place_words, _spacing, _wrap
from .parnumation import encode_line
from .pptx_export import RIGHT_ALLOWANCE


def _sections(source, compact, widths):
    # Reflow adjacent lines only within the same score and verse structure.
    section = []
    for line, row in zip(source['lines'], compact['lines'], strict=True):
        if line['line_id'] != row['line_id']:
            raise ValueError('Stale notation: re-run Step 8B')
        if section and len(line['lyrics']) != len(section[-1][0]['lyrics']):
            yield section
            section = []
        parts = _line_parts(line, row, widths)
        section.append((line, parts))
        if parts[0][-1]['base'] == '+':
            yield section
            section = []
    if section:
        yield section


def _reflow(section, slot, widths, available, min_spaces, final):
    events, minimum, cuts, bars = [], [], [0], set()
    verses = [[] for _ in section[0][0]['lyrics']]
    for line, (local, pads, lyrics, safe, boundaries) in section:
        offset = len(events)
        line_id = line['line_id']
        for event in local:
            # Triplet IDs restart on each source line.
            key = event['triplet_id']
            events.append(dict(event, triplet_id=(line_id, key) if key else None))
        minimum.extend(pads)
        cuts.extend(offset+i for i in safe[1:])
        bars.update(offset+i for i in boundaries)
        for verse, words, src in zip(verses, lyrics, line['lyrics'], strict=True):
            for word in words:
                word['first'] += offset
                word['last'] += offset
                word['source_line'] = line_id
                word['crop'] = src['lyrics']
                verse.append(word)

    # Count a single-beam support slot towards the minimum, not in addition to it.
    steps = [max(pad, min_spaces+1) for pad in minimum]
    steps[-1] = minimum[-1]
    blank = widths[' ']
    steps = _spacing(verses, steps, slot, blank, events)
    starts = list(accumulate(steps, initial=0))
    for verse in verses:
        for word in verse:
            word['center'] = _anchor(word, starts, slot)

    slots, reviews = [], {}
    offset = 0
    for line, (local, *_) in section:
        gaps = {e['id']: steps[offset+i]-1 for i, e in enumerate(local) if steps[offset+i] > 1}
        encoded = encode_line(line, gaps)
        reviews[line['line_id']] = encoded['encoding_review']
        expanded = encoded['slots']
        if [s['id'] for s in expanded if s['id']] != [e['id'] for e in local]:
            raise ValueError('Stale notation: re-run Step 8B')
        for s in expanded:
            s['source_line'] = line['line_id']
            if s['base'] == '+':
                s['base'] = final
                s['code'] = s['code'][:-1] + final
            slots.append(s)
        offset += len(local)

    for start, end, _, rows in _wrap(section[0][0], cuts, bars, verses, starts, minimum,
                                      slot, available, left_gap=blank):
        fragment = slots[starts[start]:starts[end-1]+minimum[end-1]]
        ids = list(dict.fromkeys(s['source_line'] for s in fragment))
        warnings = [dict(item, source_line=key) for key in ids for item in reviews[key]]
        # Each measured pair has room for one verse. Keep the notation for each.
        for verse_no, words in enumerate(rows or [[]], 1):
            runs = _place_words(words, -starts[start]*slot)
            cursor = 0
            for word in words:
                length = 1 + len(word['tail'])
                for run in runs[cursor:cursor+length]:
                    run.update(source_line=word['source_line'], crop=word['crop'])
                runs[cursor]['anchor_shift_pt'] = word['center'] - _anchor(word, starts, slot)
                cursor += length
            yield dict(source_lines=ids, verse=verse_no if rows else None, slots=fragment,
                       code=''.join(s['code'] for s in fragment), width=len(fragment)*slot,
                       runs=runs, encoding_review=warnings)


def layout_template(source, compact, metrics, profile):
    """Return a new layout without rewriting the compact codes or the Step 8C deck."""
    if source['image'] != compact['image']:
        raise ValueError('Mismatched source image')
    slide, frame, pairs = profile['slide'], profile['frame'], profile['rows']
    if not pairs or profile['paragraph']['align'] != 'left' or frame['vertical'] != 'top':
        raise ValueError('Expected measured left-aligned pairs in a top-aligned frame')
    fonts = metrics['fonts']
    for role, style in profile['styles'].items():
        if (style['font'] != fonts[role]['name'] or style['size_pt'] != metrics['size_pt']
                or style['bold'] or style['italic'] or any(p[role]['size_pt'] != style['size_pt'] for p in pairs)):
            raise ValueError(f'Unsupported {role} style: measure the matching regular font in 8A')
    position = pairs[0]['notation']['x_pt']
    if any(p[role]['x_pt'] != position for p in pairs for role in ('notation', 'lyrics')):
        raise ValueError('Expected a shared left origin for every pair')
    right = frame['x_pt'] + frame['width_pt'] - frame['margins_pt']['right']
    available = min(right - profile['paragraph']['margin_right_pt'], slide['width_pt'] - RIGHT_ALLOWANCE) - position
    observed = profile['observed']
    min_spaces = min(map(int, observed['notation_space_counts']), default=0)
    final = observed['last_notation_character']
    if final not in ('(', '+'):
        final = '+'  # A reference without a final bar does not redefine it.
    slot = fonts['notation']['glyphs']['5']['advance_pt']
    widths = {c: g['advance_pt'] for c, g in fonts['lyrics']['glyphs'].items()}
    pages = []
    for section in _sections(source, compact, widths):
        for row in _reflow(section, slot, widths, available, min_spaces, final):
            if not pages or len(pages[-1]['rows']) == len(pairs):
                pages.append(dict(rows=[]))
            rows = pages[-1]['rows']
            pair = pairs[len(rows)]
            for run in row['runs']:
                run['x'] += position
            runs = row.pop('runs')
            row.update(x=position, baseline=pair['notation']['baseline_pt'],
                       lyrics=[dict(baseline=pair['lyrics']['baseline_pt'], runs=runs)] if row['verse'] else [])
            rows.append(row)
    return dict(image=source['image'], width=slide['width_pt'], height=slide['height_pt'],
                background=slide['background'], styles=profile['styles'], size_pt=metrics['size_pt'],
                fonts={key: style['font'] for key, style in profile['styles'].items()},
                slot_pt=slot, min_spaces=min_spaces, slides=pages, unpaired_lyrics=source['unpaired_lyrics'],
                needs_review=source['needs_review'] or any(r['encoding_review'] for p in pages for r in p['rows']))
