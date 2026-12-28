import hashlib
from collections import Counter
from pathlib import Path

import cv2
import numpy as np

from .ocr import MODEL_NAME, get_model
from .storage import load, save

classes = '01234567'
variants = ('grayscale', 'binary', 'normalized')


def padded(ink):
    margin = max(2, round(ink.shape[0] * 0.15))
    return np.pad(ink, margin, constant_values=255)


def normalize(ink):
    h, w = ink.shape
    factor = 38 / max(h, w)
    new_w, new_h = max(1, round(w * factor)), max(1, round(h * factor))
    left, top = (48 - new_w) // 2, (48 - new_h) // 2
    canvas = np.full((48, 48), 255, np.uint8)
    canvas[top:top+new_h, left:left+new_w] = cv2.resize(
        ink, (new_w, new_h), interpolation=cv2.INTER_AREA if factor < 1 else cv2.INTER_LINEAR)
    return canvas


def extract(digit, mask, gray, crop_top):
    x, y, w, h = digit['bbox']
    shape = mask[y:y+h, x:x+w]
    u, v, width, height = digit['bbox_original']
    v -= crop_top
    raw = gray[int(np.floor(v)):int(np.ceil(v+height)), int(np.floor(u)):int(np.ceil(u+width))]
    if raw.shape != shape.shape:
        shape_gray = cv2.resize(shape, raw.shape[::-1], interpolation=cv2.INTER_NEAREST)
    else:
        shape_gray = shape
    gray_roi = np.where(cv2.dilate(shape_gray, None) > 0, raw, 255)
    binary = 255 - shape
    return {'grayscale': padded(gray_roi), 'binary': padded(binary), 'normalized': normalize(binary)}


def prepare(data, layout):
    data = Path(data)
    sample = Path(layout['image']).stem
    gray = cv2.imread(str(data / 'processed' / f'{sample}_gray.png'), cv2.IMREAD_GRAYSCALE)
    rows = {}
    for line in layout['lines']:
        name = Path(line['notation']['file']).stem
        folder = data / 'detected' / sample / name
        detected = load(folder / 'dots.json')
        mask = cv2.imread(str(folder / 'without_dots.png'), cv2.IMREAD_GRAYSCALE)
        rows[name] = [{'sample': sample, 'row': name, 'line_id': line['id'],
                       'digit': digit, 'crops': extract(digit, mask, gray, layout['transform']['crop_top_px']),
                       'ocr': {}} for digit in detected['digits']]
    return rows


def _vectors(records):
    vectors = np.asarray([r['crops']['normalized'].ravel() for r in records], dtype=np.float32)
    vectors -= vectors.mean(axis=1, keepdims=True)
    vectors /= np.maximum(np.linalg.norm(vectors, axis=1, keepdims=True), 1e-8)
    return vectors


def build_bank(records, path, data):
    eligible = [r for r in records if r['expected'] is not None and not r['digit']['is_group']]
    if not eligible:
        raise ValueError('Tidak ada digit tunggal berlabel untuk bank referensi.')
    vectors = _vectors(eligible)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = Path(data)
    sources = sorted({r['sample'] for r in eligible})
    hashes, crop_tops = [], []
    for source in sources:
        with (data / 'sample' / f'{source}.png').open('rb') as f:
            hashes.append(hashlib.file_digest(f, 'sha256').hexdigest())
        layout = load(data / 'segmented' / source / 'layout.json')
        crop_tops.append(layout['transform']['crop_top_px'])
    np.savez_compressed(path, source_names=np.asarray(sources), source_sha256=np.asarray(hashes),
                        source_crop_top_px=np.asarray(crop_tops, dtype=np.int64),
                        vectors=vectors, labels=np.asarray([r['expected'] for r in eligible]),
                        sources=np.asarray([r['sample'] for r in eligible]),
                        rows=np.asarray([r['row'] for r in eligible]),
                        ids=np.asarray([r['digit']['id'] for r in eligible]))


def load_bank(path):
    with np.load(path, allow_pickle=False) as bank:
        return {key: bank[key] for key in bank.files}


def reference_info(bank, path: Path) -> tuple[str | None, int]:
    with Path(path).open('rb') as f:
        digest = hashlib.file_digest(f, 'sha256').hexdigest()
    matches = np.flatnonzero(bank['source_sha256'] == digest)
    if not matches.size:
        return None, 0
    index = matches[0]
    return str(bank['source_names'][index]), int(bank['source_crop_top_px'][index])


def match_templates(records, bank, exclude_source=None):
    if not records:
        return
    templates = bank['vectors']
    if exclude_source is None:
        train = range(len(templates))
    else:
        train = np.flatnonzero(bank['sources'] != exclude_source)
        templates = templates[train]
    if not len(train):
        raise ValueError('Perlu contoh berlabel dari gambar lain untuk template matching.')
    scores = _vectors(records) @ templates.T
    for record, matches in zip(records, scores):
        best = {}
        for j, score in zip(train, matches):
            label = str(bank['labels'][j])
            if label not in best or score > best[label][0]:
                best[label] = (float(score), j)
        ranked = sorted(best, key=lambda key: best[key][0], reverse=True)
        winner = ranked[0]
        similarity, j = best[winner]
        margin = similarity - best[ranked[1]][0] if len(ranked) > 1 else 0.0
        record['template'] = {'value': winner, 'similarity': round(similarity, 5),
            'margin': round(margin, 5), 'reference': [str(bank['sources'][j]), str(bank['rows'][j]), str(bank['ids'][j])],
            'scores': {k: round(best[k][0], 5) for k in ranked}}


def recognize(model, records, batch_size=32):
    for variant in variants:
        for start in range(0, len(records), batch_size):
            batch = records[start:start + batch_size]
            images = [cv2.cvtColor(r['crops'][variant], cv2.COLOR_GRAY2BGR) for r in batch]
            outputs = model.predict(input=images, batch_size=len(batch))
            for record, prediction in zip(batch, outputs, strict=True):
                text = prediction['rec_text']
                stripped = text.strip()
                value = stripped if len(stripped) == 1 and stripped in classes else None
                record['ocr'][variant] = {'text': text, 'value': value,
                                          'confidence': float(prediction['rec_score'])}


def group_consensus(crops):
    """Read the whole component for segmentation only, not as a pitch."""
    record = {'ocr': {}, 'crops': crops}
    recognize(get_model(), [record])
    votes = Counter()
    for prediction in record['ocr'].values():
        text = prediction['text'].strip()
        if (prediction['confidence'] >= 0.80 and len(text) >= 2
                and all(c in classes for c in text)):
            votes[text] += 1
    return next((text for text, count in votes.items() if count >= 2), None)


def decide(record):
    if record['digit']['is_group']:
        return None, 'group'
    match = record['template']
    label = match['value']
    votes = Counter(p['value'] for p in record['ocr'].values()
                    if p['value'] is not None and p['confidence'] >= 0.80)
    consensus = next((v for v, count in votes.items() if count >= 2), None)
    split = record['digit'].get('split')
    if split and consensus != split['text'][split['index']]:
        return None, 'split_unconfirmed'
    strong = match['similarity'] >= 0.78 and match['margin'] >= 0.10
    if consensus is not None and consensus != label:
        if strong or match['margin'] >= 0.06:
            return None, 'conflict'
        return consensus, 'ocr_consensus'
    if votes[label] and match['similarity'] >= 0.55:
        return label, 'agreement'
    if strong:
        return label, 'template_margin'
    return None, 'insufficient_evidence'


def process(data, layout, model, bank, *, exclude_source=None):
    data = Path(data)
    sample = Path(layout['image']).stem
    rows = prepare(data, layout)
    records = [r for group in rows.values() for r in group]
    match_templates(records, bank, exclude_source)
    recognize(model, records)
    for r in records:
        r['value'], r['reason'] = decide(r)
    for line in layout['lines']:
        name = Path(line['notation']['file']).stem
        digits = [{**r['digit'], 'value': r['value'], 'needs_review': r['value'] is None,
                   'decision': r['reason'], 'predictions': {'paddleocr': r['ocr'],
                   'template_matching': r['template']}} for r in rows[name]]
        save(data / 'recognized' / sample / name / 'digits.json',
             {'image': layout['image'], 'line_id': line['id'], 'notation': f'{name}.png',
              'model': MODEL_NAME, 'digits': digits})
    return rows
