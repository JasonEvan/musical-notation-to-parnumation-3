from collections import Counter
from pathlib import Path

import cv2
import numpy as np

from .ocr import MODEL_NAME
from .storage import load, save


def location(box, notation, transform):
    x, y, w, h = box
    u, v = notation['bbox'][:2]
    sx, sy = transform['sx'], transform['sy']
    return dict(bbox=box, bbox_processed=[x+u, y+v, w, h],
                bbox_original=[(x+u)/sx, (y+v)/sy+transform['crop_top_px'], w/sx, h/sy])

def components(mask, top, unit):
    upper = mask[:max(0, int(top))]
    if not upper.size:
        return upper, None, [], []
    _, labels, stats, _ = cv2.connectedComponentsWithStats(upper, connectivity=8)
    markers, arms = [], []
    for label, (x, y, w, h, area) in enumerate(stats[1:].tolist(), 1):
        if y+h > top-.1*unit:
            continue
        if .4*unit <= h <= 1.1*unit and .2 <= w/h <= 1.05 and area >= .2*w*h:
            markers.append((label, [x, y, w, h]))
        elif w >= .55*unit and w >= 2.5*h and h <= .55*unit:
            pixels = labels[y:y+h, x:x+w] == label
            k = max(1, round(.15*w))
            left_y = np.median(np.nonzero(pixels[:, :k])[0])
            right_y = np.median(np.nonzero(pixels[:, -k:])[0])
            bend = float(left_y-right_y)
            if abs(bend) >= .045*unit:
                arms.append(dict(box=[x, y, w, h], side='left' if bend>0 else 'right'))
    return upper, labels, sorted(markers, key=lambda m: m[1][0]), arms

def bracket(marker, arms, unit):
    x, y, w, h = marker
    sides = {'left': [], 'right': []}
    for arm in arms:
        u, v, a, b = arm['box']
        side = arm['side']
        gap = x-(u+a) if side=='left' else u-(x+w)
        if 0 <= gap <= .65*unit and y-.1*unit <= v+b/2 <= y+h+.1*unit:
            sides[side].append((gap, arm['box']))
    pairs = [(gl+gr, l, r) for gl,l in sides['left'] for gr,r in sides['right']
             if abs(l[1]-r[1]) <= .2*unit and min(l[2],r[2]) >= .5*max(l[2],r[2])]
    if pairs:
        _, left, right = min(pairs)
        return left, right


def enclosing_box(boxes):
    x = min(b[0] for b in boxes)
    y = min(b[1] for b in boxes)
    return [x, y, max(b[0]+b[2] for b in boxes)-x, max(b[1]+b[3] for b in boxes)-y]

def crops(gray, labels, label, box):
    x, y, w, h = box
    ink = (labels[y:y+h, x:x+w] == label).astype(np.uint8)
    raw = np.where(cv2.dilate(ink, None)>0, gray[y:y+h, x:x+w], 255)
    binary = 255 - 255*ink
    margin = max(2, round(.15*h))
    factor = 38/max(w, h)
    nw, nh = max(1, round(w*factor)), max(1, round(h*factor))
    u, v = (48-nw)//2, (48-nh)//2
    normalized = np.full((48,48), 255, np.uint8)
    normalized[v:v+nh, u:u+nw] = cv2.resize(binary, (nw,nh), interpolation=cv2.INTER_LINEAR)
    return dict(grayscale=np.pad(raw, margin, constant_values=255),
                binary=np.pad(binary, margin, constant_values=255), normalized=normalized)


def consensus(predictions):
    votes = Counter()
    for p in predictions.values():
        value = p['text'].strip()
        if len(value)==1 and value in '0123456789' and p['confidence'] >= .8:
            votes[value] += 1
    return next((v for v, n in votes.items() if n>=2), None)


def recognize(images, model):
    batch = [cv2.cvtColor(im, cv2.COLOR_GRAY2BGR) for im in images.values()]
    results = model.predict(input=batch, batch_size=len(batch))
    predictions = {k: dict(text=p['rec_text'], confidence=float(p['rec_score']))
                   for k,p in zip(images, results, strict=True)}
    return consensus(predictions), predictions

def associate(box, marker_value, digits, lines, dots):
    x, _, w, _ = box
    members = [d for d in digits if x <= d['center'][0] < x+w]
    ids = [d['id'] for d in members]
    beams = [b['id'] for b in lines['beams'] if b['level']==1 and ids and
             [d['id'] for d in digits if b['id'] in d['beam_ids']] == ids]
    bars = [b['id'] for b in lines['barlines'] if x < b['bbox'][0]+b['bbox'][2]/2 < x+w]
    durations = [p['id'] for p in dots if p['type']=='duration' and x <= p['center'][0] < x+w]
    reasons = []
    if marker_value is None:
        reasons.append('uncertain_marker')
    elif marker_value != '3':
        reasons.append('other_marker')
    if len(ids)!=3:
        reasons.append('member_count')
    if len(beams)!=1:
        reasons.append('beam_mismatch')
    if any(d['needs_review'] or d['is_group'] or d['value'] is None for d in members):
        reasons.append('uncertain_digit')
    if durations or any(len(d['beam_ids'])!=1 for d in members):
        reasons.append('complex_rhythm')
    if bars:
        reasons.append('cross_barline')
    return dict(digit_ids=ids, beam_ids=beams, crossed_barline_ids=bars,
                duration_dot_ids=durations, review_reasons=reasons)


def _clipped_brackets(arms, lines, digits, dots, notation, transform):
    # A missing numeral is not an OCR vote. Only suggest a range if the two
    # edge fragments flank a single beam containing three separate notes.
    if notation['bbox'][1] != 0:
        return
    edge = [arm for arm in arms if arm['box'][1] == 0]
    if len(edge) < 2:
        return
    tolerance = .6 * lines['digit_height']
    for beam in lines['beams']:
        x, y, w, _ = beam['bbox']
        if beam['level'] != 1 or y == 0:
            continue
        left, right = [], []
        for arm in edge:
            u, _, width, height = arm['box']
            if height > y:
                continue
            if arm['side'] == 'left' and abs(u-x) <= tolerance and u+width < x+w/2:
                left.append(arm['box'])
            if arm['side'] == 'right' and abs(u+width-x-w) <= tolerance and u > x+w/2:
                right.append(arm['box'])
        if len(left) != 1 or len(right) != 1:
            continue
        relation = associate(beam['bbox'], None, digits, lines, dots)
        if relation['review_reasons'] != ['uncertain_marker']:
            continue
        relation['review_reasons'] = ['clipped_bracket']
        pair = left + right
        yield dict(reason='clipped_bracket', marker=None,
                   arms=[location(b, notation, transform) for b in pair],
                   **location(enclosing_box(pair), notation, transform), **relation)


def decide(groups):
    # Jangan memilih salah satu rentang tumpang tindih berdasarkan urutan iterasi.
    usage = Counter(key for g in groups for key in g['digit_ids'])
    for g in groups:
        if any(usage[key]>1 for key in g['digit_ids']):
            g['review_reasons'].append('overlap')
        g['needs_review'] = bool(g['review_reasons'])
        g['duration_multiplier'] = None if g['needs_review'] else dict(numerator=2, denominator=3)

def process(data, layout, model, *, debug=False):
    sample = Path(layout['image']).stem
    transform = layout['transform']
    folder = data / 'debug/interpretation/triplets' / sample
    if debug:
        folder.mkdir(parents=True, exist_ok=True)
    rows = []
    gray = None
    for line in layout['lines']:
        notation = line['notation']
        key = Path(notation['file']).stem
        detected = data / 'detected' / sample / key
        lines = load(detected / 'lines.json')
        dots = load(detected / 'dots.json')
        digits = load(data / 'recognized' / sample / key / 'digits.json')['digits']
        if [(d['id'],d['bbox_original']) for d in digits] != [(d['id'],d['bbox_original']) for d in dots['digits']]:
            raise ValueError(f'Kandidat berubah, jalankan ulang 5A: {sample}/{key}')
        mask = cv2.imread(str(detected / 'without_dots.png'), cv2.IMREAD_GRAYSCALE)
        unit = dots['digit_height']
        upper, labels, markers, arms = components(mask, dots['digit_top'], unit)
        if debug and upper.size:
            cv2.imwrite(str(folder / f'{key}_upper.png'), upper)
        groups, unpaired = [], []
        for label, box in markers:
            pair = bracket(box, arms, unit)
            marker = location(box, notation, transform)
            if not pair:
                unpaired.append(marker)
                continue
            if gray is None:
                gray = cv2.imread(str(data / 'processed' / f'{sample}_gray.png'), cv2.IMREAD_GRAYSCALE)
                if (transform['sx'],transform['sy']) != (1,1):
                    gray = cv2.resize(gray, None, fx=transform['sx'], fy=transform['sy'], interpolation=cv2.INTER_CUBIC)
            x,y,w,h = notation['bbox']
            images = crops(gray[y:y+h,x:x+w], labels, label, box)
            value, predictions = recognize(images, model)
            marker.update(value=value, predictions=predictions)
            group_id = f'triplet_{len(groups)+1:03d}'
            if debug:
                for variant, im in images.items():
                    cv2.imwrite(str(folder / f'{key}_{group_id}_{variant}.png'), im)
            bounds = enclosing_box([box, *pair])
            groups.append(dict(id=group_id, marker=marker,
                               arms=[location(b, notation, transform) for b in pair],
                               **location(bounds, notation, transform),
                               **associate(bounds, value, digits, lines, dots['dots'])))
        for candidate in _clipped_brackets(arms, lines, digits, dots['dots'], notation, transform):
            if any(g['digit_ids'] == candidate['digit_ids'] for g in groups):
                continue
            candidate['id'] = f'triplet_{len(groups)+1:03d}'
            groups.append(candidate)
        decide(groups)
        rows.append(dict(line_id=line['id'], notation=notation['file'],
                         triplets=[g for g in groups if not g['needs_review']],
                         review_candidates=[g for g in groups if g['needs_review']], unpaired_markers=unpaired))
    result = dict(image=layout['image'], transform=transform, model=MODEL_NAME, lines=rows)
    save(data / 'interpreted' / sample / 'triplets.json', result)
    return result
