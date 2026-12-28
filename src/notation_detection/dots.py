from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from . import digits as recognition
from .storage import load, save


def location(box, offset, transform):
    x, y, w, h = box
    u, v = x + offset[0], y + offset[1]
    sx, sy = transform['sx'], transform['sy']
    return {'bbox': box, 'center': [x + w / 2, y + h / 2],
            'bbox_processed': [u, v, w, h],
            'bbox_original': [u / sx, v / sy + transform['crop_top_px'], w / sx, h / sy]}


def beam_ids(cx, lines):
    return [beam['id'] for beam in lines['beams']
            if beam['bbox'][0] <= cx < beam['bbox'][0] + beam['bbox'][2]]


def tight_box(pixels, x, y):
    u, v, w, h = cv2.boundingRect(pixels)
    return [x + u, y + v, w, h]

def digit_candidates(mask, lines):
    _, labels, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
    unit = lines['digit_height']
    middle = lines['digit_center_y']
    objects = sorted(enumerate(stats[1:, :4].tolist(), 1), key=lambda p: p[1][0])
    digits, small = [], []
    for label, box in objects:
        x, y, w, h = box
        if y <= middle < y + h and h >= 0.58 * unit:
            digits.append((label, box))
        elif max(w, h) <= 0.40 * unit or (w < 0.25 * unit and h <= 0.55 * unit):
            small.append((label, box))
    regular = [box for _, box in digits if 0.8 * unit <= box[3] <= 1.12 * unit]
    top = lines['digit_top']
    if regular:
        unit = float(np.median([box[3] for box in regular]))
        top = float(np.median([box[1] for box in regular]))
    profile = np.count_nonzero(mask, axis=1)
    band = profile[max(0, round(top)):round(top + unit)]
    dense = np.flatnonzero(profile >= max(1, np.median(band) * 0.35))
    near = dense[np.abs(dense - top) <= 0.10 * unit]
    if near.size:
        top = float(np.median([top, lines['digit_top'], near[0]]))
    return labels, digits, small, regular, top, unit


def local_top(box, regular, top, unit):
    nearby = sorted(regular, key=lambda other: abs(other[0] - box[0]))[:4]
    return float(np.median([top] + [b[1] for b in nearby if abs(b[0] - box[0]) < 10 * unit]))

def shape_features(pixels, unit):
    h, w = pixels.shape
    area = cv2.countNonZero(pixels)
    contours, _ = cv2.findContours(pixels, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    contour = max(contours, key=cv2.contourArea)
    perimeter = cv2.arcLength(contour, True)
    circularity = 4 * np.pi * cv2.contourArea(contour) / perimeter**2 if perimeter else 0
    return {'area': area, 'aspect_ratio': round(w / h, 3), 'fill_ratio': round(area / (w*h), 3),
            'relative_width': round(w / unit, 3), 'relative_height': round(h / unit, 3),
            'relative_area': round(area / unit**2, 4), 'circularity': round(float(circularity), 3)}


def dot_shape(features):
    f = features
    return (0.42 <= f['aspect_ratio'] <= 2.0 and f['fill_ratio'] >= 0.35
            and 0.008 <= f['relative_area'] <= 0.105
            and max(f['relative_width'], f['relative_height']) <= 0.34)

def protrusion(pixels, top, unit):
    # top adalah posisi awal badan angka relatif terhadap komponen ini.
    h, w = pixels.shape
    if h < 1.13 * unit or w > 0.95 * unit:
        return None
    above = top > h - top - unit
    # Baca dari ujung tonjolan ke tengah untuk kedua arah oktaf.
    profile = np.count_nonzero(pixels if above else pixels[::-1], axis=1)
    expected = h - unit
    low = max(2, round(expected - 0.06 * unit))
    high = min(round(0.34 * unit), round(expected + 0.06 * unit))
    if low > high:
        return None
    cuts = np.arange(low, high + 1)
    # Penalti jarak mencegah pemotongan terlalu jauh ke dalam badan angka.
    costs = profile[cuts] + 0.55 * np.abs(cuts - expected)
    length = int(cuts[np.argmin(costs)])
    cut = length if above else h - length
    segment = pixels[:cut] if above else pixels[cut:]
    u, v, width, height = cv2.boundingRect(segment)
    tip = segment[v:v + height, u:u + width]
    features = shape_features(tip, unit)
    neck = min(profile[length - 1], profile[length])
    body_peak = max(profile[length:length + max(2, round(unit * 0.25))])
    centered = abs(u + width / 2 - w / 2) <= 0.20 * unit
    valid = (dot_shape(features) and centered and neck <= 0.8 * body_peak
             and 0.87 * unit <= h - length <= 1.12 * unit)
    kind = ('octave_up' if above else 'octave_down') if valid else 'unknown'
    return kind, [u, v if above else cut + v, width, height], features, cut

def classify_detached(center, features, digits, lines, top, unit):
    cx, cy = center
    aligned = []
    previous = None
    for digit in digits:
        x, y, w, h = digit['bbox']
        dx = abs(cx - digit['center'][0])
        if dx <= max(0.20 * unit, w / 2) and not digit['is_group']:
            aligned.append((dx, digit['id'], y, y + h))
        if x + w <= cx:
            previous = digit
    # Tanda mirip apostrof sebelum birama: pertahankan sebagai kandidat, bukan titik.
    if (not aligned and features['aspect_ratio'] < 0.5
            and 0.30 <= features['relative_height'] <= 0.55
            and abs(cy - top) <= 0.25 * unit
            and any(0 < bar['bbox'][0] - cx < unit for bar in lines['barlines'])):
        return 'breath_mark_candidate', None, None
    if not dot_shape(features):
        tiny = features['relative_area'] < 0.008
        return ('noise' if tiny and not aligned else 'unknown'), None, None
    if aligned:
        _, digit_id, upper, lower = min(aligned)
        if 0 < upper - cy <= 0.75 * unit:
            return 'octave_up', digit_id, None
        if 0 < cy - lower <= 0.75 * unit:
            return 'octave_down', digit_id, None
    if not aligned and 0.58 <= (cy - top) / unit <= 1.12:
        if previous and any(previous['center'][0] < bar['bbox'][0] < cx
                            for bar in lines['barlines']):
            previous = None
        return 'duration', None, previous['id'] if previous else None
    return 'unknown', None, None


def split_boxes(pixels, count, unit):
    """Partition one connected component at thin vertical necks; never erase ink."""
    height, width = pixels.shape
    pitch = width / count
    if not 0.25 * unit <= pitch <= 0.95 * unit:
        return None
    profile = np.count_nonzero(pixels, axis=0)
    # A cut lies between columns. Prefer the side with less ink across the seam.
    crossings = np.count_nonzero(pixels[:, :-1] & pixels[:, 1:], axis=0)
    cuts = [0]
    for i in range(1, count):
        target = i * pitch
        lo = max(1, int(np.ceil(target - 0.30 * pitch)))
        hi = min(width - 1, int(np.floor(target + 0.30 * pitch)))
        if lo > hi:
            return None
        def cost(x):
            neck = min(profile[x-1], profile[x])
            return neck + crossings[x-1] + 0.5 * abs(x - target)
        cut = min(range(lo, hi + 1), key=cost)
        if min(profile[cut-1], profile[cut]) > 0.30 * height:
            return None
        cuts.append(cut)
    cuts.append(width)
    boxes = []
    for left, right in zip(cuts, cuts[1:]):
        box = tight_box(pixels[:, left:right], left, 0)
        if not (0.20 * unit <= box[2] <= 0.95 * unit and box[3] >= 0.70 * unit):
            return None
        boxes.append(box)
    return boxes


def separate(bodies, labels, unit, read_group):
    for label, box in bodies:
        x, y, w, h = box
        if w > 0.95 * unit and read_group is not None:
            text = read_group(box)
            if text:
                pixels = labels[y:y+h, x:x+w] == label
                parts = split_boxes(pixels.astype(np.uint8), len(text), unit)
                if parts:
                    for i, (u, v, width, height) in enumerate(parts):
                        yield label, [x+u, y+v, width, height], dict(bbox=box, text=text, index=i)
                    continue
        yield label, box, None


def detect(mask, lines, offset, transform, *, read_group=None):
    labels, bodies, small, regular, top, unit = digit_candidates(mask, lines)
    digits, candidates = [], []
    for label, box, split in separate(bodies, labels, unit, read_group):
        x, y, w, h = box
        pixels = (labels[y:y+h, x:x+w] == label).astype(np.uint8)
        digit_id = f'digit_{len(digits) + 1:03}'
        estimate = local_top(box, regular, top, unit)
        part = protrusion(pixels, estimate - y, unit)
        if part:
            kind, (u, v, dw, dh), features, cut = part
            info = location([x + u, y + v, dw, dh], offset, transform)
            candidates.append((label, info, features, kind, digit_id, None, y + cut))
            if kind != 'unknown':
                pixels[v:v + dh, u:u + dw] = 0
        body = tight_box(pixels, x, y)
        info = location(body, offset, transform)
        digits.append({'id': digit_id, 'value': None, 'is_group': body[2] > 0.95 * unit,
                       'component_bbox': box, **info, 'octave_dot_ids': [],
                       'beam_ids': beam_ids(info['center'][0], lines)})
        if split:
            digits[-1]['split'] = split

    for label, box in small:
        x, y, w, h = box
        pixels = (labels[y:y+h, x:x+w] == label).astype(np.uint8)
        features = shape_features(pixels, unit)
        info = location(box, offset, transform)
        kind, digit_id, previous = classify_detached(info['center'], features, digits, lines, top, unit)
        candidates.append((label, info, features, kind, digit_id, previous, None))

    octave = np.zeros_like(mask)
    duration = np.zeros_like(mask)
    dots = []
    by_id = {digit['id']: digit for digit in digits}
    for label, info, features, kind, digit_id, previous, cut in sorted(
            candidates, key=lambda c: c[1]['center']):
        dot_id = f'dot_{len(dots) + 1:03}'
        if kind in ('octave_up', 'octave_down', 'duration'):
            target = duration if kind == 'duration' else octave
            x, y, w, h = info['bbox']
            region = np.s_[y:y+h, x:x+w]
            target[region][labels[region] == label] = 255
            if digit_id:
                by_id[digit_id]['octave_dot_ids'].append(dot_id)
        score = (features['fill_ratio'] + min(features['circularity'], 1)) / 2
        dots.append({'id': dot_id, 'type': kind, **info, 'attached': cut is not None,
                     'split_y': cut, 'digit_id': digit_id, 'previous_digit_id': previous,
                     'beam_ids': beam_ids(info['center'][0], lines), 'features': features,
                     'confidence': round(score, 3) if kind in ('octave_up', 'octave_down', 'duration') else None})
    combined = octave | duration
    remaining = cv2.subtract(mask, combined)
    assert not (octave & duration).any() and np.array_equal(remaining | combined, mask)
    result = {'image': lines['image'], 'line_id': lines['line_id'], 'notation': lines['notation'],
              'digit_top': top, 'digit_bottom': top + unit, 'digit_height': unit,
              'digits': digits, 'dots': dots}
    return result, {'octave_mask': octave, 'duration_mask': duration,
                    'dot_mask': combined, 'without_dots': remaining}


def process_row(data: Path, layout, line, *, preview=None):
    data = Path(data)
    name = Path(layout['image']).stem
    notation = line['notation']
    key = Path(notation['file']).stem
    folder = data / 'detected' / name / key
    lines = load(folder / 'lines.json')
    with Image.open(folder / 'without_lines.png') as image:
        mask = np.asarray(image.convert('L'))
    if not 0 < cv2.countNonZero(mask) < mask.size or np.any((mask != 0) & (mask != 255)):
        raise ValueError(f'Empty, full or nonbinary mask: {folder / "without_lines.png"}')
    if list(mask.shape[::-1]) != notation['bbox'][2:]:
        raise ValueError(f'Ukuran mask {name}/{key} berubah. Jalankan ulang tahap 3.')
    gray = None
    transform = layout['transform']

    def read_group(box):
        nonlocal gray
        if gray is None:
            gray = cv2.imread(str(data / 'processed' / f'{name}_gray.png'), cv2.IMREAD_GRAYSCALE)
        info = location(box, notation['bbox'], transform)
        crops = recognition.extract(info, mask, gray, transform['crop_top_px'])
        return recognition.group_consensus(crops)

    result, images = detect(mask, lines, notation['bbox'], transform, read_group=read_group)
    save(folder / 'dots.json', result)
    for kind, pixels in images.items():
        Image.fromarray(pixels).save(folder / f'{kind}.png')
    if preview is not None:
        preview(mask, result, images['without_dots'], key)
    return result
