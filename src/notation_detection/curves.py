from pathlib import Path

import cv2
import numpy as np

from .storage import load, save


def lower_mask(mask, dots):
    lower = mask.copy()
    lower[:max(0, int(dots['digit_bottom']))] = 0
    for digit in dots['digits']:
        x, y, w, h = digit['bbox']
        lower[y:y+h, x:x+w] = 0
    return lower


def fragments(lower, unit):
    _, labels, stats, _ = cv2.connectedComponentsWithStats(lower, connectivity=8)
    pieces = []
    for label, (x, y, w, h, area) in enumerate(stats[1:].tolist(), 1):
        if w < max(2, .1*unit) or h > .8*unit:
            continue
        pixels = (labels[y:y+h, x:x+w] == label).astype(np.uint8)
        contours, hierarchy = cv2.findContours(pixels, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)
        # Tolak bentuk tertutup dengan lubang besar, bukan kurva terbuka.
        if any(info[3] >= 0 and cv2.contourArea(c) > .1*w*h
               for c, info in zip(contours, hierarchy[0])):
            continue
        yy, xx = np.nonzero(pixels)
        trace = y + .5 + np.bincount(xx, weights=yy) / np.bincount(xx)
        pieces.append(dict(box=[x, y, w, h], trace=trace))
    return sorted(pieces, key=lambda p: p['box'][0])

def bridge(left, right, gray, unit):
    x, _, w, _ = left['box']
    start, stop = x+w, right['box'][0]
    gap = stop-start
    if not 0 < gap <= .55*unit:
        return None
    a, b = left['trace'], right['trace']
    if abs(a[-1]-b[0]) > .15*unit:
        return None
    k = max(2, round(.18*unit))
    # Hindari menyambung dua lengkungan yang sudah memiliki ujung naik.
    if a[-1] < a[-min(k, len(a))]-.08*unit or b[0] < b[min(k, len(b))-1]-.08*unit:
        return None
    xs = np.arange(start, stop)
    ys = np.floor(np.linspace(a[-1], b[0], gap+2)[1:-1]).astype(int)
    radius = max(1, round(.07*unit))
    band = np.clip(ys + np.arange(-radius, radius+1)[:, None], 0, gray.shape[0]-1)
    darkest = gray[band, xs].min(axis=0)
    background = np.percentile(gray[max(0, ys.min()-round(unit)):ys.max()+round(unit)+1, start:stop], 90)
    support = float(np.mean(darkest <= background-32))
    if support >= .7:
        return dict(x_start=start, x_end_exclusive=stop, gray_support=round(support, 3))


def chains(pieces, gray, unit):
    current, gaps = [], []
    for piece in pieces:
        if current:
            link = bridge(current[-1], piece, gray, unit)
            if link is None:
                yield current, gaps
                current, gaps = [], []
            else:
                gaps.append(link)
        current.append(piece)
    if current:
        yield current, gaps

def fit_curve(parts, gaps, unit):
    boxes = [p['box'] for p in parts]
    x = boxes[0][0]
    y = min(b[1] for b in boxes)
    w = boxes[-1][0]+boxes[-1][2]-x
    h = max(b[1]+b[3] for b in boxes)-y
    if w < max(5, .5*unit) or w < 1.7*h or h > .8*unit:
        return None
    xs = np.concatenate([np.arange(u, u+width) for u, _, width, _ in boxes]) + .5
    ys = np.concatenate([p['trace'] for p in parts])
    coverage = len(xs)/w
    t = 2*(xs-xs[0])/(w-1)-1
    center = ys[np.abs(t) <= .4]
    if coverage < .65 or not center.size:
        return None
    depth = (np.median(center)-max(ys[0], ys[-1]))/unit
    k = min(max(2, round(.2*unit)), len(ys)//2)
    left = (ys[k]-ys[0])/(xs[k]-xs[0])
    right = (ys[-1]-ys[-1-k])/(xs[-1]-xs[-1-k])
    if depth < .065 or left < .08 or right > -.08:
        return None
    coefficients = np.polyfit(t, ys, 2)
    error = np.sqrt(np.mean((np.polyval(coefficients, t)-ys)**2))/unit
    if coefficients[0] >= 0 or error > .11:
        return None
    confidence = (coverage + min(1, depth/.18) + (1-error/.11))/3
    return dict(bbox=[x, y, w, h], fragment_boxes=boxes, gaps=gaps,
                curve_points=np.column_stack((xs, ys)).round(3).tolist(),
                fit=dict(coefficients=coefficients.round(5).tolist(), rmse_relative=round(float(error), 5)),
                depth_relative=round(float(depth), 4), coverage=round(coverage, 4),
                slopes=[round(float(left), 4), round(float(right), 4)],
                confidence=round(float(confidence), 3))


def detect(lower, gray, unit):
    found = []
    for parts, gaps in chains(fragments(lower, unit), gray, unit):
        candidate = fit_curve(parts, gaps, unit)
        if candidate:
            found.append(candidate)
        elif gaps:
            # Jangan hilangkan bentuk valid jika penggabungan gagal uji geometri.
            for part in parts:
                single = fit_curve([part], [], unit)
                if single:
                    found.append(single)
    return found

def associate(curve, digits, dots, bars):
    unit = dots['digit_height']
    reasons = []
    if curve['confidence'] < .7:
        reasons.append('weak_shape')
    if curve['gaps']:
        reasons.append('fragmented')

    def nearest(x):
        distances = sorted((abs(x-d['center'][0]), i) for i, d in enumerate(digits))
        if not distances or distances[0][0] > .55*unit:
            return None
        if len(distances)>1 and distances[1][0]-distances[0][0] < .12*unit:
            reasons.append('ambiguous_endpoint')
        return distances[0][1]

    start = curve['curve_points'][0][0]
    end = curve['curve_points'][-1][0]
    i, j = nearest(start), nearest(end)
    group = []
    if i is None or j is None or i >= j:
        reasons.append('unresolved_endpoints')
    else:
        group = digits[i:j+1]
    crossed = [b['id'] for b in bars if start < b['bbox'][0]+b['bbox'][2]/2 < end]
    octaves = {d['id']: d['type'] for d in dots['dots']}
    pitches = []
    for d in group:
        if d['value'] == '0':
            reasons.append('rest_in_span')
        elif d['needs_review'] or d['value'] is None:
            reasons.append('uncertain_digit')
        else:
            shift = sum(1 if octaves[key]=='octave_up' else -1 for key in d['octave_dot_ids'])
            pitches.append((d['value'], shift))
    kind = 'unknown'
    if group and len(pitches)==len(group) and 'ambiguous_endpoint' not in reasons:
        if len(set(pitches)) > 1:
            kind = 'slur_candidate'
        elif len(group) == 2:
            kind = 'tie_candidate'
            reasons.append('confirm_tie')
        else:
            reasons.append('repeated_pitch')
    curve.update(start_digit_id=digits[i]['id'] if group else None,
                 end_digit_id=digits[j]['id'] if group else None,
                 digit_ids=[d['id'] for d in group], crossed_barline_ids=crossed,
                 interpretation=kind, needs_review=bool(reasons), review_reasons=sorted(set(reasons)))


def map_curve(curve, notation, transform):
    u, v = notation['bbox'][:2]
    sx, sy = transform['sx'], transform['sy']
    top = transform['crop_top_px']
    x, y, w, h = curve['bbox']
    curve['bbox_processed'] = [x+u, y+v, w, h]
    curve['bbox_original'] = [(x+u)/sx, (y+v)/sy+top, w/sx, h/sy]
    curve['curve_points_original'] = [[(a+u)/sx, (b+v)/sy+top] for a,b in curve['curve_points']]

def process(data, layout, *, debug=False):
    sample = Path(layout['image']).stem
    folder = data / 'debug/interpretation/curves' / sample
    if debug:
        folder.mkdir(parents=True, exist_ok=True)
    transform = layout['transform']
    gray = cv2.imread(str(data / 'processed' / f'{sample}_gray.png'), cv2.IMREAD_GRAYSCALE)
    if (transform['sx'], transform['sy']) != (1, 1):
        gray = cv2.resize(gray, None, fx=transform['sx'], fy=transform['sy'], interpolation=cv2.INTER_CUBIC)
    rows = []
    for line in layout['lines']:
        notation = line['notation']
        key = Path(notation['file']).stem
        detected = data / 'detected' / sample / key
        dots = load(detected / 'dots.json')
        bars = load(detected / 'lines.json')['barlines']
        digits = load(data / 'recognized' / sample / key / 'digits.json')['digits']
        if [(d['id'], d['bbox_original']) for d in digits] != [(d['id'], d['bbox_original']) for d in dots['digits']]:
            raise ValueError(f'Kandidat berubah, jalankan ulang 5A: {sample}/{key}')
        mask = cv2.imread(str(detected / 'without_dots.png'), cv2.IMREAD_GRAYSCALE)
        lower = lower_mask(mask, dots)
        if debug:
            cv2.imwrite(str(folder / f'{key}_residual.png'), lower)
        x,y,w,h = notation['bbox']
        curves = detect(lower, gray[y:y+h, x:x+w], dots['digit_height'])
        for i, curve in enumerate(curves, 1):
            curve['id'] = f'curve_{i:03d}'
            associate(curve, digits, dots, bars)
            map_curve(curve, notation, transform)
        rows.append(dict(line_id=line['id'], notation=notation['file'], curves=curves))
    result = dict(image=layout['image'], transform=transform, lines=rows)
    save(data / 'interpreted' / sample / 'curves.json', result)
    return result
