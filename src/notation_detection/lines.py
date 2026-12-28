from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from .storage import save


def components(mask):
    _, labels, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
    return labels, stats[1:].tolist()


def digit_zone(stats, row_height):
    # Abaikan garis pipih, batang tipis, dan titik; median menahan pengaruh oktaf.
    digits = [(y, h) for x, y, w, h, area in stats
              if h >= row_height * 0.26 and 0.30 * h <= w <= 0.95 * h]
    if not digits:
        raise ValueError('Tidak dapat mengestimasi badan angka pada baris ini.')
    top, height = map(float, np.median(digits, axis=0))
    return top, height


def opening(mask, length, vertical=False):
    # Kernel ganjil menjaga posisi; padding hitam mencegah pemanjangan di tepi crop.
    size = max(3, round(length) | 1)
    shape = (1, size) if vertical else (size, 1)
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, shape)
    return cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel,
                            borderType=cv2.BORDER_CONSTANT, borderValue=0)


def union(a, b):
    x, y, w, h = a
    u, v, s, t = b
    left, top = min(x, u), min(y, v)
    return [left, top, max(x + w, u + s) - left, max(y + h, v + t) - top]

def horizontal_strokes(horizontal, labels, stats, top, unit):
    pixels = np.zeros_like(horizontal)
    for label in np.unique(labels[horizontal > 0]):
        x, y, w, h, area = stats[label - 1]
        if (y + h <= top and h <= 0.38 * unit and w >= 3 * h and area >= 0.35 * w * h
                and (h <= 0.25 * unit or top - y - h <= 0.6 * unit)):
            region = np.s_[y:y + h, x:x + w]
            pixels[region][labels[region] == label] = 255
        elif h >= 0.55 * unit and y + h <= top:
            # Jangan hapus angka triplet yang menyentuh garis.
            region = np.s_[y:y + h, x:x + w]
            local = np.where(labels[region] == label, horizontal[region], 0)
            ids, parts = components(local)
            for i, (u, v, width, height, ink) in enumerate(parts, 1):
                if width >= unit and height <= 0.25 * unit and ink >= 0.4 * width * height:
                    pixels[region][ids == i] = 255
    return pixels

def beam_parts(strokes, unit):
    # Pada resolusi rendah dua tingkat bisa menyatu menjadi bentuk bertangga.
    # Cari penyusutan lebar yang bertahan selama beberapa baris piksel.
    ids, pieces = components(strokes)
    for i, (x, y, w, h, ink) in enumerate(pieces, 1):
        if h > 0.25 * unit and h >= 4:
            region = ids[y:y+h, x:x+w] == i
            widths = np.count_nonzero(region, axis=1)
            cut = int(np.argmax(widths[1:-2] - widths[2:-1])) + 2
            upper, lower = np.median(widths[:cut]), np.median(widths[cut:])
            if upper >= 0.75 * w and 0.5 * unit <= lower <= 0.72 * upper:
                # Tepi bawah induk kadang menonjol satu piksel. Jangan memperlebar
                # anak hingga mencakup angka lain hanya karena tonjolan tersebut.
                occupied = region[cut:].any(axis=0).astype(np.uint8)[None, :]
                cols = np.flatnonzero(opening(occupied, 0.5 * unit))
                if cols.size:
                    left, right = int(cols[0]), int(cols[-1]) + 1
                    fringe = region[cut, :left].any() or region[cut, right:].any()
                    yield [x, y, w, cut + int(fringe)]
                    yield [x + left, y + cut, right - left, h - cut]
                    continue
        if h <= 0.25 * unit:
            yield [x, y, w, h]


def _attached_beams(horizontal, labels, stats, top, unit, strokes):
    # A stroke connected to a digit may enclose other, independent digits in
    # its bounding box. Separate the flat part before extracting digit crops.
    for label, (x, y, w, h, _) in enumerate(stats, 1):
        if w < 1.2 * unit or y + h < top + .5 * unit or y >= top:
            continue
        region = np.s_[y:y+h, x:x+w]
        local = np.where(labels[region] == label, horizontal[region], 0)
        for u, v, width, height, ink in components(local)[1]:
            if (y + v + height <= top and width >= 1.2 * unit and width >= 4 * height
                    and height <= .32 * unit and ink >= .55 * width * height):
                region = np.s_[y+v:y+v+height, x+u:x+u+width]
                strokes[region][labels[region] == label] = 255
                yield [x + u, y + v, width, height]


def _edge_fragment(box, groups, labels, unit):
    # A clipped arc can look like a short beam above a longer one. Keep
    # sloping edge ink for Step 7B, but never reject a flat edge stroke.
    x, y, w, h = box
    if y or h < 2 or not any(v >= h and a >= 2*w and u <= x and x+w <= u+a
                            and v <= unit for u, v, a, _ in groups):
        return False
    strip = labels[:h, x:x+w]
    k = max(1, round(.15*w))
    left = np.nonzero(strip[:, :k])[0]
    right = np.nonzero(strip[:, -k:])[0]
    return left.size and right.size and abs(np.median(left) - np.median(right)) >= .045 * unit


def detect_beams(horizontal, labels, stats, top, unit):
    strokes = horizontal_strokes(horizontal, labels, stats, top, unit)
    pieces = beam_parts(strokes, unit)
    groups = []
    for x, y, w, h in sorted(pieces, key=lambda p: p[0]):
        for box in reversed(groups):
            u, v, width, height = box
            if (0 <= x - (u + width) <= 0.20 * unit
                    and abs(y + h / 2 - v - height / 2) <= 0.09 * unit
                    and min(y + h, v + height) > max(y, v)):
                box[:] = union(box, [x, y, w, h])
                break
        else:
            groups.append([x, y, w, h])

    groups.extend(_attached_beams(horizontal, labels, stats, top, unit, strokes))
    # Proses dari atas ke bawah agar induk sudah tersedia saat menilai anak.
    accepted = np.zeros_like(horizontal)
    beams = []
    for box in sorted(groups, key=lambda box: (box[1], box[0])):
        x, y, w, h = box
        if w < 0.5 * unit or top - (y + h) > unit or _edge_fragment(box, groups, labels, unit):
            continue
        parent = None
        for other in reversed(beams):
            u, v, width, height = other['bbox']
            overlap = min(x + w, u + width) - max(x, u)
            if (0 < y - v <= 0.35 * unit and overlap >= 0.75 * min(w, width)
                    and y + h / 2 > v + height / 2):
                parent = other
                break
        index = len(beams) + 1
        # Pulihkan serpihan di sela garis hanya pada Y yang memiliki bukti beam.
        region = np.s_[y:y + h, x:x + w]
        active = np.any(strokes[region], axis=1, keepdims=True)
        ink = (labels[region] > 0) & active
        accepted[region][ink] = 255
        fill = np.count_nonzero(ink) / (w * h)
        beams.append({
            'id': f'beam_{index:03}', 'bbox': box,
            'level': parent['level'] + 1 if parent else 1,
            'parent_id': parent['id'] if parent else None,
            'group_id': parent['group_id'] if parent else f'group_{index:03}',
            'confidence': round(fill, 3),
        })
    return beams, accepted

def detect_barlines(vertical, labels, stats, top, unit):
    candidates, uncertain = [], []
    accepted = np.zeros(len(stats) + 1, dtype=np.uint8)
    for label in np.unique(labels[vertical > 0]):
        x, y, w, h, area = stats[label - 1]
        fill = area / (w * h)
        if w > 0.32 * unit or y > top + 0.15 * unit or y + h < top + 0.85 * unit:
            continue
        stroke = {'bbox': [x, y, w, h], 'thickness': round(area / h, 2)}
        extends = y < top - 0.07 * unit or y + h > top + 1.07 * unit
        # Batang satu piksel dapat bergeser satu kolom pada hasil scan.
        thin_bar = h >= 1.35 * unit and w <= 0.22 * unit and area >= h
        if h >= 1.14 * unit and extends and (fill >= 0.60 or thin_bar):
            stroke['confidence'] = round(fill, 3)
            candidates.append(stroke)
            accepted[label] = 255
        elif h >= 0.95 * unit and fill >= 0.5:
            stroke['confidence'] = round(fill * 0.5, 3)
            uncertain.append(stroke)

    candidates.sort(key=lambda item: item['bbox'][0])
    last_x = max(x + w for x, y, w, h, area in stats if h >= 0.5 * unit)
    bars = []
    for i, stroke in enumerate(candidates, 1):
        stroke['id'] = f'stroke_{i:03}'
        x, y, w, h = stroke['bbox']
        if bars and bars[-1]['type'] == 'single':
            previous = bars[-1]
            u, v, width, height = previous['bbox']
            if (0 <= x - u - width <= 0.35 * unit and abs(y - v) <= 0.15 * unit
                    and abs(h - height) <= 0.2 * unit):
                first = previous['strokes'][0]
                thicker = stroke['thickness'] >= 1.18 * first['thickness']
                at_end = last_x - (x + w) <= 0.25 * unit
                previous['type'] = 'final' if thicker and at_end else 'double'
                previous['bbox'] = union(previous['bbox'], stroke['bbox'])
                previous['strokes'].append(stroke)
                previous['confidence'] = min(first['confidence'], stroke['confidence'])
                continue
        bars.append({'id': f'barline_{len(bars) + 1:03}', 'type': 'single',
                     'bbox': stroke['bbox'], 'strokes': [stroke],
                     'confidence': stroke['confidence']})
    return bars, uncertain, accepted[labels]

def coordinates(item, offset, transform):
    x, y, w, h = item['bbox']
    x += offset[0]
    y += offset[1]
    item['bbox_processed'] = [x, y, w, h]
    sx, sy = transform['sx'], transform['sy']
    item['bbox_original'] = [x / sx, y / sy + transform['crop_top_px'], w / sx, h / sy]


def detect_row(data: Path, layout, line, *, preview=None):
    data = Path(data)
    source = data / 'segmented' / Path(layout['image']).stem
    notation = line['notation']
    key = Path(notation['file']).stem
    with Image.open(source / notation['file']) as image:
        mask = np.asarray(image.convert('L'))
    if not 0 < cv2.countNonZero(mask) < mask.size or np.any((mask != 0) & (mask != 255)):
        raise ValueError(f'Empty, full or nonbinary mask: {source / notation["file"]}')
    if list(mask.shape[::-1]) != notation['bbox'][2:]:
        raise ValueError(f'Invalid mask dimensions: {source / notation["file"]}')
    labels, stats = components(mask)
    top, unit = digit_zone(stats, mask.shape[0])
    horizontal = opening(mask, 0.5 * unit)
    vertical = opening(mask, 0.8 * unit, vertical=True)
    beams, beam_mask = detect_beams(horizontal, labels, stats, top, unit)
    bars, uncertain, bar_mask = detect_barlines(vertical, labels, stats, top, unit)
    combined = cv2.bitwise_or(beam_mask, bar_mask)
    remaining = cv2.subtract(mask, combined)
    assert not np.any(beam_mask & bar_mask)
    assert np.array_equal(remaining | combined, mask)

    for item in beams + bars + uncertain:
        coordinates(item, notation['bbox'], layout['transform'])
        for stroke in item.get('strokes', []):
            coordinates(stroke, notation['bbox'], layout['transform'])
    result = {
        'image': layout['image'], 'line_id': line['id'], 'notation': notation['file'],
        'digit_top': top, 'digit_height': unit, 'digit_bottom': top + unit,
        'digit_center_y': top + unit / 2, 'beams': beams, 'barlines': bars,
        'ambiguous_vertical': uncertain,
    }
    folder = data / 'detected' / source.name / key
    folder.mkdir(parents=True, exist_ok=True)
    save(folder / 'lines.json', result)
    for name, pixels in [('beam_mask', beam_mask), ('barline_mask', bar_mask),
                         ('combined_mask', combined), ('without_lines', remaining)]:
        Image.fromarray(pixels).save(folder / f'{name}.png')
    if preview is not None:
        preview(mask, horizontal, vertical, result)
    return result
