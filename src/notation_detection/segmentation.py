from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from .storage import save


def measure(mask):
    profile = np.count_nonzero(mask, axis=1)
    _, _, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
    boxes = stats[1:]
    w, h = boxes[:, 2:4].T
    heights = h[(h >= 5) & (w >= 0.2 * h) & (w <= 1.6 * h)]
    if not heights.size:
        raise ValueError('Tidak ada karakter yang cukup jelas untuk mengukur tinggi baris.')
    unit = float(np.median(heights))
    # Dua pita boleh bersentuhan di Y tanpa ada piksel yang terhubung.
    # Potong hanya jika tidak satu pun kotak melintasi batas tersebut.
    boxes = boxes[boxes[:, 1].argsort()]
    ends = np.maximum.accumulate(boxes[:, 1] + boxes[:, 3])
    cuts = np.flatnonzero(boxes[1:, 1] >= ends[:-1]) + 1
    bands = [(int(part[0, 1]), int(np.max(part[:, 1] + part[:, 3])), part)
             for part in np.split(boxes, cuts)]
    return profile, boxes, unit, bands

def main_band(band, unit):
    _, _, boxes = band
    w, h = boxes[:, 2:4].T
    upright = (h >= 0.55 * unit) & (w < 2.2 * h)
    spans = (w >= unit) & (w >= 3 * h)
    return np.count_nonzero(upright) > np.count_nonzero(spans)


def split_cost(band, above, below, unit):
    # Biaya jika pita diberikan ke baris atas atau bawah, dalam satuan tinggi huruf.
    start, end, boxes = band
    up = (start - above[1]) / unit
    down = (below[0] - end) / unit
    w, h = boxes[:, 2:4].T
    wide = (w > 0.6 * unit) & (w >= 3 * h)
    if wide.any():
        # Slur tipis juga bisa pendek, tetapi kotaknya lebih berongga dari beam.
        density = boxes[wide, 4] / (w[wide] * h[wide])
        if np.median(h[wide]) < 0.26 * unit and np.median(density) >= 0.45:
            up += 0.5  # Garis ketukan di atas angka.
        else:
            down += 0.5  # Kurva di bawah angka.
    return up, down


def group_bands(bands, unit):
    anchors = [i for i, band in enumerate(bands) if main_band(band, unit)]
    if not anchors:
        raise ValueError('Tidak ada baris utama yang dapat dipisahkan.')
    cuts = [0]
    for left, right in zip(anchors, anchors[1:]):
        # Mulai dengan semua pita di bawah. Geser batas satu pita per langkah.
        deltas = [0.0]
        for band in bands[left + 1:right]:
            up, down = split_cost(band, bands[left], bands[right], unit)
            deltas.append(up - down)
        cuts.append(left + 1 + int(np.argmin(np.cumsum(deltas))))
    cuts.append(len(bands))
    for anchor, start, end in zip(anchors, cuts, cuts[1:]):
        yield bands[start][0], bands[end - 1][1], bands[anchor], bands[start:anchor]

def classify(above, anchor, unit):
    top, _, boxes = anchor
    x, y, w, h = boxes[:, :4].T
    tall = h >= 0.55 * unit
    bars = (h >= 1.2 * unit) & (w <= 0.27 * unit)
    dots = (w <= 0.32 * unit) & (h <= 0.32 * unit)
    beams = (w >= 0.65 * unit) & (w >= 3 * h) & (y < top + 0.3 * unit)
    # Tetap hitung batang ramping: huruf l pada "la" bisa menyerupai birama.
    # Tanda hubung juga mengisi ruang di antara suku kata.
    hyphens = (w > 0.32 * unit) & (w >= 1.5 * h) & ~beams
    chars = boxes[tall | hyphens]
    chars = chars[chars[:, 0].argsort()]
    gaps = chars[1:, 0] - (chars[:-1, 0] + chars[:-1, 2])
    # Lirik dapat renggang antar suku kata, tetapi rapat di dalam suku kata.
    spaced = (gaps.size > 0 and np.median(gaps) > 0.32 * unit
              and np.mean(gaps <= 0.15 * unit) < 0.35)
    score = -2.0
    # Titik huruf i/j juga membentuk pita di atas teks, tetapi bukan beam.
    has_beam = any(np.any((part[:, 2] >= 0.65 * unit) & (part[:, 2] >= 3 * part[:, 3]))
                   for _, _, part in above)
    if has_beam or beams.any():
        score += 2.5
    if bars.any():
        score += 1.5
    if spaced:
        score += 2.5
    if dots.any():
        score += 0.25
    return ('notation' if score > 0 else 'lyrics'), score

def original_box(box, transform):
    x, y, w, h = box
    sx, sy = transform['sx'], transform['sy']
    return [x / sx, y / sy + transform['crop_top_px'], w / sx, h / sy]


def build_layout(name, width, bands, unit, transform):
    lines, unpaired, rows = [], [], []
    counts = {'notation': 0, 'lyrics': 0}
    for start, end, anchor, above in group_bands(bands, unit):
        kind, score = classify(above, anchor, unit)
        counts[kind] += 1
        box = [0, start, width, end - start]
        row = {
            'type': kind,
            'file': f'{kind}_{counts[kind]:02d}.png',
            'bbox': box,
            'bbox_original': original_box(box, transform),
            'notation_score': score,
        }
        rows.append(row)
        if kind == 'notation':
            lines.append({'id': len(lines) + 1, 'notation': row, 'lyrics': []})
        elif lines:
            lines[-1]['lyrics'].append(row)
        else:
            unpaired.append(row)
    layout = {'image': f'{name}.png', 'transform': transform, 'lines': lines,
              'unpaired_lyrics': unpaired}
    return layout, rows


def export(data, name, mask, layout, rows):
    folder = data / 'segmented' / name
    folder.mkdir(parents=True, exist_ok=True)
    for row in rows:
        _, y, _, height = row['bbox']
        Image.fromarray(mask[y:y + height]).save(folder / row['file'])
    save(folder / 'layout.json', layout)


def segment(data: Path, transform, *, preview=None, image_name=None):
    data = Path(data)
    if not transform['file'].endswith('_binary.png'):
        raise ValueError("Expected a preprocessing binary filename")
    name = transform['file'].removesuffix('_binary.png')
    with Image.open(data / 'processed' / transform['file']) as image:
        mask = np.asarray(image.convert('L'))
    if not 0 < cv2.countNonZero(mask) < mask.size or np.any((mask != 0) & (mask != 255)):
        raise ValueError(f'Empty, full or nonbinary mask: {name}')
    profile, boxes, unit, bands = measure(mask)
    layout, rows = build_layout(name, mask.shape[1], bands, unit, transform)
    if image_name is not None:
        layout['image'] = image_name
    coverage = np.zeros(len(profile), dtype=int)
    for row in rows:
        _, y, _, h = row['bbox']
        coverage[y:y + h] += 1
    assert np.all(coverage <= 1) and np.all(coverage[profile > 0] == 1)
    export(data, name, mask, layout, rows)
    if preview is not None:
        preview(name, mask, profile, boxes, rows)
    return layout
