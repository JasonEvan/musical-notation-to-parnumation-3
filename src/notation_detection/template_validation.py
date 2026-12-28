"""Map 10B source identities to the actual slide, then audit against 10A."""

from collections import Counter, defaultdict
from itertools import groupby
from operator import itemgetter

from PIL import ImageColor

from .powerpoint_validation import check_objects, compare_ink
from .render_validation import _merge, _parts, _symbols


def symbol_regions(lines, fragment, faces, scale):
    """Restore local IDs for 8D's glyph decomposition without reusing its coordinates."""
    records = []
    for number, row in enumerate(fragment['rows'], 1):
        offset = 0
        advance = row['width'] / len(row['slots'])
        for key, group in groupby(row['slots'], itemgetter('source_line')):
            slots = list(group)
            line = lines[key]
            kinds = dict(_symbols(line))
            lyrics = []
            for verse in row['lyrics']:
                runs = [t for t in verse['runs'] if t['source_line'] == key]
                if runs:
                    lyrics.append(dict(lyrics=runs[0]['crop'], runs=runs, baseline=verse['baseline']))
            local = dict(slots=slots, width=advance*len(slots), x=row['x'] + offset*advance,
                         baseline=row['baseline'], lyrics=lyrics)
            parts = defaultdict(list)
            for symbol, x, y, mask in _parts(line, local, faces, scale):
                parts[symbol].append((x, y, mask))
            for symbol, pieces in parts.items():
                x, y, ink = _merge(pieces)
                h, w = ink.shape
                records.append(dict(row=number, line_id=key, id=symbol, kind=kinds[symbol][0],
                                    render_bbox=[int(x), int(y), w, h]))
            offset += len(slots)
    return records


def _template_positions(fragment, objects, profile):
    """Compare actual PDF origins with the reference, independently of layout drift."""
    index = 0
    for row, pair in zip(fragment['rows'], profile['rows']):
        targets = [('notation', row['x'], row['baseline'])]
        targets.extend(('lyrics', t['x'], v['baseline']) for v in row['lyrics'] for t in v['runs'])
        for role, x, y in targets:
            obj = objects[index]
            index += 1
            if 'role' not in obj:
                continue
            ref = pair[role]
            dy = obj['dy_pt'] + y - ref['baseline_pt']
            dx = obj['dx_pt'] + x - ref['x_pt']
            obj['template_dy_pt'] = dy
            if role == 'notation':
                obj['template_dx_pt'] = dx
            # A lyric may legitimately start later, e.g. below a rest.
            if abs(dy) > 1 or (abs(dx) if role == 'notation' else -dx) > 1:
                obj['reasons'].append('template_position')
            if any(abs(size - ref['size_pt']) > 0.1 for size in obj['size_pt']):
                obj['reasons'].append('template_size')


def inspect_template(page, layout, fragment, profile, reference, symbols):
    slide = profile['slide']
    if any(abs(a-b) > 0.1 for a, b in zip(page.get_size(), (slide['width_pt'], slide['height_pt']))):
        raise ValueError('PDF page dimensions do not match the template')
    if not 0 < len(fragment['rows']) <= len(profile['rows']):
        raise ValueError('Row count outside template capacity')
    objects = check_objects(page, layout, fragment, profile)
    _template_positions(fragment, objects, profile)
    bitmap = page.render(scale=2)
    try:
        native = bitmap.to_pil().convert('RGB')
    finally:
        bitmap.close()
    bg = ImageColor.getcolor(slide['background'], 'L')
    fg = min(ImageColor.getcolor(s['color'], 'L') for s in profile['styles'].values())
    if fg <= bg:
        raise ValueError('Expected light ink over a dark background')
    ink, overlay = compare_ink(reference, native, symbols, light_threshold=(fg+bg)/2)
    for check, region in zip(ink['symbols'], symbols, strict=True):
        check.update(row=region['row'], render_bbox=region['render_bbox'])
    reasons = Counter(reason for item in objects + ink['symbols'] for reason in item['reasons'])
    background = ImageColor.getrgb(slide['background'])
    for label, image in [('reference', reference), ('native', native)]:
        # The reference normally contains only a single antialiased ink color.
        colors = image.getcolors(1024)
        if colors is None:
            colors = image.getcolors(image.width * image.height)
        dominant = max(colors)[1]
        ink[label+'_background'] = '#%02X%02X%02X' % dominant
        if dominant != background:
            reasons[label+'_background'] += 1
    for diff, total in [('missing', 'reference'), ('extra', 'native')]:
        if ink[diff+'_px'] > 0.01 * ink[total+'_px']:
            reasons[diff+'_ink'] += 1
    return dict(objects=objects, ink=ink, reasons=dict(reasons)), native, overlay
