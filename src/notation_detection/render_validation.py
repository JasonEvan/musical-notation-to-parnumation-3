"""Compare Step 8C PNG ink with localized source symbols, not whole pages."""

from collections import defaultdict

import cv2
import numpy as np
from PIL import Image, ImageDraw


def _symbols(line):
    for kind, field in [('digit', 'digits'), ('bar', 'barlines'), ('beam', 'beams'),
                        ('curve', 'curves'), ('triplet', 'triplets')]:
        for item in line[field]:
            yield item['id'], (kind, item)
    for dot in line['dots']:
        if dot['type'] in ('octave_up', 'octave_down', 'duration'):
            yield dot['id'], (dot['type'], dot)
    for verse in line['lyrics']:
        for token in verse['tokens']:
            yield verse['lyrics'] + ':' + token['id'], (token['type'], token)


def _trim(mask):
    x, y, w, h = cv2.boundingRect(mask.astype(np.uint8))
    return mask[y:y+h, x:x+w], x, y


def _source_crop(gray, bbox):
    x, y, w, h = bbox
    crop = gray[round(y):round(y+h), round(x):round(x+w)]
    threshold, _ = cv2.threshold(crop, 0, 255, cv2.THRESH_BINARY_INV | cv2.THRESH_OTSU)
    return crop <= min(210, max(96, threshold))


def _similarity(source, actual):
    # Compare shapes after trimming and independent scaling, not absolute spacing.
    normalized = []
    for mask in (source, actual):
        ink, _, _ = _trim(mask)
        if not ink.size:
            return 0.0
        normalized.append(cv2.resize(ink.astype(np.uint8), (48, 48), interpolation=cv2.INTER_NEAREST))
    a, b = normalized
    covered = (a & cv2.dilate(b, None)).sum() + (b & cv2.dilate(a, None)).sum()
    return round(float(covered / (a.sum() + b.sum())), 4)


def _bands(mask):
    edges = np.flatnonzero(np.diff(np.r_[False, mask.any(axis=1), False]))
    return edges.reshape(-1, 2)


def _parts(line, row, faces, scale):
    """Rasterize layers separately so legitimate joins share a single owner."""
    slots = row['slots']
    positions = {s['id']: i for i, s in enumerate(slots) if s['id']}
    edges = defaultdict(dict)
    for beam in line['beams']:
        members = [i for i, s in enumerate(slots) if beam['id'] in s['beam_ids']]
        if members:
            for i in range(members[0], max(members[0]+1, members[-1])):
                edges[i][beam['level']] = beam['id']
    dots = {d['id']: d['type'] for d in line['dots']}
    curves = {c['id']: (positions[c['start_digit_id']], positions[c['end_digit_id']])
              for c in line['curves'] if c['start_digit_id'] in positions and c['end_digit_id'] in positions}
    slot_width = row['width'] / len(slots)

    def glyph(role, text, x, baseline):
        ink, (dx, dy) = faces[role].getmask2(text, mode='L', anchor='ls')
        mask = np.asarray(ink, dtype=np.uint8).reshape(ink.size[::-1]) >= 128
        return round(x*scale)+dx, round(baseline*scale)+dy, mask

    for i, slot in enumerate(slots):
        def note(text):
            return glyph('notation', text, row['x'] + i*slot_width, row['baseline'])

        if slot['id']:
            x, y, mask = note(slot['base'])
            bands = list(_bands(mask))
            for key in slot['octave_dot_ids']:
                if len(bands) <= 1:
                    break
                a, b = bands.pop(0 if dots[key] == 'octave_up' else -1)
                yield key, x, y+int(a), mask[a:b]
            if bands:
                a, b = bands[0][0], bands[-1][1]
                yield slot['id'], x, y+int(a), mask[a:b]
        if slot['beam']:
            x, y, mask = note(slot['beam'])
            for level, (a, b) in enumerate(_bands(mask), 1):
                if level in edges[i]:
                    yield edges[i][level], x, y+int(a), mask[a:b]
        if slot['upper']:
            yield slot['triplet_id'], *note(slot['upper'])
        active = [key for key in slot['curve_ids']
                  if curves[key][0] == i or curves[key][1] - curves[key][0] > 4]
        for key, char in zip(active, slot['lower'], strict=True):
            yield key, *note(char)
    for verse in row['lyrics']:
        for run in verse['runs']:
            yield (verse['lyrics'] + ':' + run['id'],
                   *glyph('lyrics', run['text'], run['x'], verse['baseline']))


def _merge(parts):
    left = min(x for x, y, m in parts)
    top = min(y for x, y, m in parts)
    right = max(x+m.shape[1] for x, y, m in parts)
    bottom = max(y+m.shape[0] for x, y, m in parts)
    mask = np.zeros((bottom-top, right-left), bool)
    for x, y, ink in parts:
        dx, dy = x-left, y-top
        mask[dy:dy+ink.shape[0], dx:dx+ink.shape[1]] |= ink
    trimmed, dx, dy = _trim(mask)
    return left+dx, top+dy, trimmed


def _measure(kind, expected, observed, source):
    reasons = []
    missing = int(np.count_nonzero(expected & ~observed))
    if missing:
        reasons.append('missing_ink')
    gap = 0
    if kind in ('beam', 'curve', 'bar', 'triplet'):
        axis = 1 if kind == 'bar' else 0
        occupied = observed.any(axis=axis)
        required = expected.any(axis=axis) if kind == 'triplet' else np.ones_like(occupied)
        gap = int(np.count_nonzero(required & ~occupied))
        if gap:
            reasons.append('stroke_gap')
    score = _similarity(source, observed)
    if score < 0.75:
        reasons.append('shape_difference')
    return dict(missing_px=missing, gap_px=gap, shape_score=score, reasons=reasons)


def validate_slide(source, gray, layout, page, image, faces, scale):
    """Return symbol-level evidence and an overlay on the actual slide PNG."""
    lines = {line['line_id']: line for line in source['lines']}
    luminance = np.asarray(image.convert('L'))
    actual = luminance < 144
    if image.size != (round(layout['width']*scale), round(layout['height']*scale)):
        raise ValueError('Unexpected preview dimensions; regenerate 8C')
    owners = np.zeros(actual.shape, np.int32)
    records = []
    for row in page['rows']:
        line = lines[row['line_id']]
        symbols = dict(_symbols(line))
        grouped = defaultdict(list)
        for key, x, y, mask in _parts(line, row, faces, scale):
            grouped[key].append((x, y, mask))
        for key, parts in grouped.items():
            kind, item = symbols[key]
            x, y, mask = _merge(parts)
            h, w = mask.shape
            bbox = item['bbox_original']
            record = dict(line_id=row['line_id'], id=key, kind=kind, source_bbox=bbox,
                          render_bbox=[x, y, w, h], collisions=[])
            records.append(record)
            if not mask.size or x < 0 or y < 0 or x+w > image.width or y+h > image.height:
                record.update(reasons=['clipped'])
                continue
            region = owners[y:y+h, x:x+w]
            for other in np.unique(region[mask & (region != 0)]):
                old = records[other-1]
                old['collisions'].append([row['line_id'], key])
                record['collisions'].append([old['line_id'], old['id']])
            region[mask] = len(records)
            observed = actual[y:y+h, x:x+w] & mask
            record.update(_measure(kind, mask, observed, _source_crop(gray, bbox)))
    overlay = image.convert('RGB')
    draw = ImageDraw.Draw(overlay)
    for record in records:
        if record['collisions']:
            record['reasons'].append('collision')
        x, y, w, h = record['render_bbox']
        reasons = set(record['reasons'])
        color = '#cc283a' if reasons - {'shape_difference'} else '#df8500' if reasons else '#098365'
        draw.rectangle((x-2, y-2, x+w+1, y+h+1), outline=color, width=2)
    # Only count strong unexplained ink, not the antialiased edge of a glyph.
    extra = (luminance < 96) & (owners == 0)
    if extra.any():
        overlay.paste('#cc283a', mask=Image.fromarray(extra))
    return dict(records=records, extra_ink_px=int(extra.sum())), overlay


def missing_symbols(source, pages):
    found = {(r['line_id'], r['id']) for p in pages for r in p['records']}
    return [dict(line_id=line['line_id'], id=key, kind=kind, source_bbox=item['bbox_original'])
            for line in source['lines'] for key, (kind, item) in _symbols(line)
            if (line['line_id'], key) not in found]
