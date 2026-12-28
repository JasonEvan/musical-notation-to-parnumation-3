import re
from collections import Counter
from pathlib import Path

import cv2
import numpy as np

from .ocr import MODEL_NAME
from .storage import save


def gray_row(gray, row, transform):
    x, y, w, h = row['bbox_original']
    y -= transform['crop_top_px']
    crop = gray[round(y):round(y+h), round(x):round(x+w)]
    width, height = row['bbox'][2:]
    if crop.shape != (height, width):
        crop = cv2.resize(crop, (width, height))
    return crop


def spans(mask):
    h = mask.shape[0]
    stats = cv2.connectedComponentsWithStats(mask)[2][1:]
    active = np.zeros(mask.shape[1], dtype=bool)
    for x, y, w, height, area in stats:
        if height >= .32*h or y + height >= .45*h:
            active[x:x+w] = True
    columns = np.flatnonzero(active)
    if not columns.size:
        return []
    groups = np.split(columns, np.flatnonzero(np.diff(columns) > .8*h + 1) + 1)
    return [(int(g[0]), int(g[-1])+1) for g in groups]


def recognize(model, image, left, right, stretch=1):
    margin = max(2, round(.16 * image.shape[0]))
    crop = np.pad(image[:, left:right], margin, constant_values=255)
    original_width = crop.shape[1]
    if stretch != 1:
        crop = cv2.resize(crop, None, fx=stretch, fy=1, interpolation=cv2.INTER_CUBIC)
    result = model.predict(input=cv2.cvtColor(crop, cv2.COLOR_GRAY2BGR), return_word_box=True)[0]
    text, (steps, _, columns, _) = result['rec_text']
    xs = [left - margin + (col + .5) * original_width / steps for word in columns for col in word]
    return dict(raw_text=text, confidence=float(result['rec_score']), char_x=xs, span=[left, right])


def normalize(text):
    text = re.sub(r'\s*-\s*', '-', text.strip())
    return re.sub(r'\s*([.,!?;:])\s*', r'\1 ', ' '.join(text.split())).strip()


def combine(parts):
    raw = ' '.join(p['raw_text'] for p in parts)
    weights = [max(1, len(p['raw_text'].strip())) for p in parts]
    score = sum(p['confidence'] * w for p, w in zip(parts, weights)) / sum(weights)
    return dict(text=normalize(raw), raw_text=raw, confidence=score, parts=parts)


def predict(model, mask, gray):
    groups = spans(mask)
    candidates = {}
    if not groups:
        return candidates, None
    for kind, image in [('gray', gray), ('binary', 255-mask)]:
        full = recognize(model, image, groups[0][0], groups[-1][1])
        candidates['line_'+kind] = combine([full])
        if len(groups) > 1:
            candidates['groups_'+kind] = combine([recognize(model, image, a, b) for a, b in groups])
    # Huruf sempit dapat hilang dalam deret CTC meskipun bagian lain terbaca.
    if max(c['confidence'] for c in candidates.values()) < .9:
        for kind, image in [('gray', gray), ('binary', 255-mask)]:
            wide = recognize(model, image, groups[0][0], groups[-1][1], stretch=1.5)
            candidates['wide_'+kind] = combine([wide])
    votes = Counter(c['text'] for c in candidates.values() if c['text'])
    def rank(key):
        c = candidates[key]
        return (votes[c['text']], c['confidence'])
    return candidates, max(candidates, key=rank)

pattern = re.compile(r'[^\W\d_]+|[^\s]')


def dash_spans(mask):
    # Cari goresan tengah, termasuk tanda hubung yang bersentuhan dengan huruf.
    h = mask.shape[0]
    top, bottom = round(.3*h), round(.72*h)
    middle = mask[top:bottom].any(axis=0)
    isolated = middle & ~mask[:top].any(axis=0) & ~mask[bottom:].any(axis=0)
    edges = np.flatnonzero(np.diff(np.r_[False, isolated, False]))
    return [(int(a), int(b)) for a, b in edges.reshape(-1, 2) if .12*h <= b-a <= .55*h]


def locate(mask, part):
    matches = list(pattern.finditer(part['raw_text']))
    left, right = part['span']
    xs = part['char_x']
    ink = np.count_nonzero(mask, axis=0)
    dashes = dash_spans(mask[:, left:right])
    anchors = {}
    for match in matches:
        if match.group() == '-' and dashes:
            target = xs[match.start()] - left
            a, b = min(dashes, key=lambda pair: abs(sum(pair)/2-target))
            if abs((a+b)/2-target) < .4*mask.shape[0]:
                anchors[match] = (left+a, left+b)
    cuts = [left]
    for a, b in zip(matches, matches[1:]):
        if b in anchors or a in anchors:
            cut = anchors[b][0] if b in anchors else anchors[a][1]
            cuts.append(max(cuts[-1], cut))
            continue
        x1, x2 = xs[a.end()-1], xs[b.start()]
        mid = (x1+x2)/2
        options = range(max(cuts[-1]+1, int(x1)), min(right, int(x2)+2))
        def cost(x):
            return abs(x-mid) + 2*min(ink[x-1], ink[x])
        cuts.append(min(options, key=cost, default=cuts[-1]))
    for match, start, end in zip(matches, cuts, cuts[1:]+[right]):
        text = match.group()
        kind = 'syllable' if text.isalpha() else 'hyphen' if text == '-' else 'punctuation'
        box = None
        if end > start:
            x, y, w, h = cv2.boundingRect(mask[:, start:end])
            if w:
                box = [start+x, y, w, h]
        yield dict(type=kind, text=text, bbox=box, crop_confidence=part['confidence'])


def coordinates(box, row, transform):
    if not box:
        return dict(bbox_processed=None, bbox_original=None, center_x=None)
    x, y, w, h = box
    u, v = row['bbox'][:2]
    sx, sy = transform['sx'], transform['sy']
    return dict(bbox_processed=[x+u, y+v, w, h], center_x=x+w/2,
                bbox_original=[(x+u)/sx, (y+v)/sy+transform['crop_top_px'], w/sx, h/sy])


def analyze(model, mask, gray, row, layout, line_id):
    candidates, best = predict(model, mask, gray)
    chosen = candidates.get(best, {'text': '', 'parts': []})
    tokens = []
    reasons = []
    if not chosen['text']:
        reasons.append('empty')
    if len({c['text'] for c in candidates.values()}) > 1:
        reasons.append('ocr_disagreement')
    for part in chosen['parts']:
        if not part['raw_text'].strip() or part['confidence'] < .9:
            reasons.append('weak_crop')
        for token in locate(mask, part):
            token.update(coordinates(token['bbox'], row, layout['transform']))
            token['id'] = f'token_{len(tokens)+1:03d}'
            if not token['bbox']:
                reasons.append('missing_ink')
            elif token['type'] != 'syllable' and token['bbox'][3] > .45*mask.shape[0]:
                reasons.append('check_symbol')
            tokens.append(token)
    return dict(image=layout['image'], line_id=line_id, row=row, model=MODEL_NAME,
                text=chosen['text'], selected=best, candidates=candidates, tokens=tokens,
                needs_review=bool(reasons), review_reasons=sorted(set(reasons)))


def rows(layout):
    for line in layout['lines']:
        for row in line['lyrics']:
            yield line['id'], row
    for row in layout['unpaired_lyrics']:
        yield None, row


def process(data, layout, model, *, preview=None):
    data = Path(data)
    sample = Path(layout['image']).stem
    gray = cv2.imread(str(data / 'processed' / f'{sample}_gray.png'), 0)
    binary = None
    results = {}
    for line_id, row in rows(layout):
        name = Path(row['file']).stem
        mask = cv2.imread(str(data / 'segmented' / sample / row['file']), 0)
        crop = gray_row(gray, row, layout['transform'])
        if row.get('component_masked'):
            if binary is None:
                binary = cv2.imread(str(data / 'processed' / layout['transform']['file']), 0)
            x, y, w, h = row['bbox']
            other_ink = (binary[y:y+h, x:x+w] != 0) & (mask == 0)
            if other_ink.any():
                crop = np.where(other_ink, 255, crop)
        result = analyze(model, mask, crop, row, layout, line_id)
        results[name] = result
        save(data / 'recognized' / sample / name / 'lyrics.json', result)
        if preview is not None:
            preview(name, crop, result)
    return results
