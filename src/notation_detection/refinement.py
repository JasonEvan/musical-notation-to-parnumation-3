from pathlib import Path

from .alignment import align
from .storage import load, save


def curve_rules(notes, curves, confirmed):
    index = {n['id']: i for i, n in enumerate(notes)}
    rules = []
    eligible = {c['id'] for c in curves if c['interpretation']=='tie_candidate'}
    if not confirmed <= eligible:
        raise ValueError(f'Bukan kandidat tie pada baris ini: {confirmed-eligible}')
    for c in curves:
        ids = c['digit_ids']
        if not ids:
            continue
        start, end = index[ids[0]], index[ids[-1]]+1
        if [n['id'] for n in notes[start:end]] != ids:
            raise ValueError('Rentang kurva tidak cocok dengan digit tahap 6')
        if c['id'] in confirmed:
            rules.append((start, end, 'tie', 1.0))
        elif c['interpretation']=='slur_candidate' and not c['needs_review']:
            rules.append((start, end, 'slur', c['confidence']))
    return rules


def symbol_cost(start, end, rules):
    # Rentang [start, end) memakai indeks digit, bukan nilai nada.
    delta = 0
    for left, right, kind, weight in rules:
        if end <= left or start >= right:
            continue
        covers = start <= left and right <= end
        if kind == 'tie':
            if not covers:
                return None
        elif not covers:
            delta += .25*weight
        elif start == left and end == right:
            delta -= .30*weight
    return delta

def enrich(notes, curves, triplets, confirmed):
    by_id = {n['id']: dict(n, curve_ids=[], tie_from=None, triplet_id=None,
                            duration_multiplier=None) for n in notes}
    for curve in curves:
        for key in curve['digit_ids']:
            by_id[key]['curve_ids'].append(curve['id'])
        if curve['id'] in confirmed:
            first, last = curve['digit_ids']
            by_id[last]['tie_from'] = first
    for group in triplets:
        for key in group['digit_ids']:
            note = by_id[key]
            if note['triplet_id'] or not set(group['beam_ids']).issubset(note['beam_ids']):
                raise ValueError('Kelompok triplet tidak konsisten dengan beam tahap 6')
            note['triplet_id'] = group['id']
            note['duration_multiplier'] = group['duration_multiplier']
    return list(by_id.values())


def conflicts(row, curves):
    owner = {key: a['lyric_id'] for a in row['alignments'] for key in a['digit_ids']}
    issues = []
    for curve in curves:
        if curve['interpretation'] not in ('slur_candidate', 'tie_candidate'):
            continue
        owners = [owner.get(key) for key in curve['digit_ids']]
        if None in owners or len(set(owners)) > 1:
            issues.append(dict(curve_id=curve['id'], digit_ids=curve['digit_ids'],
                               lyric_ids=owners, reason='unmatched' if None in owners else 'split'))
    return issues


def assignments(row):
    return {a['lyric_id']: a['digit_ids'] for a in row['alignments']}


def refine(row, notes, bars, curves, rules):
    def adjust(start, end):
        return symbol_cost(start, end, rules)

    result = align(notes, bars, row, adjust if rules else None)
    before, after = assignments(row), assignments(result)
    result['changes'] = [dict(lyric_id=key, before=before.get(key, []), after=after.get(key, []))
                         for key in sorted(before.keys() | after.keys()) if before.get(key)!=after.get(key)]
    result['baseline_conflicts'] = conflicts(row, curves)
    result['conflicts'] = conflicts(result, curves)
    disputed = {issue['curve_id'] for issue in result['conflicts']}
    positions = {n['id']: i for i, n in enumerate(notes)}
    for link in result['alignments']:
        ids = link['digit_ids']
        start, end = positions[ids[0]], positions[ids[-1]]+1
        group = notes[start:end]
        link['curve_ids'] = sorted({key for n in group for key in n['curve_ids']})
        link['triplet_ids'] = sorted({n['triplet_id'] for n in group if n['triplet_id']})
        link['symbol_cost'] = round(adjust(start, end), 4)
        reasons = link['review_reasons']
        if disputed.intersection(link['curve_ids']):
            reasons.append('curve_conflict')
        if ids != before.get(link['lyric_id']):
            reasons.append('alignment_changed')
        if link['split_candidates'] and any(n['tie_from'] for n in group):
            # Pemenggalan per digit akan memberi suku kata baru pada kelanjutan tie.
            link['split_candidates'] = []
            reasons.remove('possible_split')
        link['needs_review'] = bool(reasons)
    result['needs_review'] = bool(result['unmatched_digit_ids'] or result['unmatched_lyric_ids']
                                  or result['ocr_review_reasons'] or result['changes'] or result['conflicts']
                                  or any(a['needs_review'] for a in result['alignments']))
    return result

def refine_line(data, sample, line, curve_row, rhythm_row, confirmed):
    for row in (curve_row, rhythm_row):
        if (row['line_id'], row['notation']) != (line['line_id'], line['notation']):
            raise ValueError(f'Baris simbol berubah: {sample}, periksa tahap 6–7B')
    folder = data / 'detected' / sample / Path(line['notation']).stem
    structure = load(folder / 'lines.json')
    dots = load(folder / 'dots.json')
    notes = line['digits']
    if [(n['id'], n['bbox_original']) for n in notes] != [(n['id'], n['bbox_original']) for n in dots['digits']]:
        raise ValueError(f'Posisi digit berubah: {sample}, jalankan ulang tahap 5A–7B')
    curves = curve_row['curves']
    triplets = rhythm_row['triplets']
    rules = curve_rules(notes, curves, confirmed)
    enriched = enrich(notes, curves, triplets, confirmed)
    verses = [refine(row, enriched, structure['barlines'], curves, rules) for row in line['lyrics']]
    pending = [c['id'] for c in curves if any(reason!='confirm_tie' or c['id'] not in confirmed
                                               for reason in c['review_reasons'])]
    symbol_review = bool(pending or rhythm_row['review_candidates'] or rhythm_row['unpaired_markers']
                         or structure['ambiguous_vertical'] or any(d['needs_review'] for d in notes))
    return dict(line_id=line['line_id'], notation=line['notation'], digits=enriched,
                beams=structure['beams'], barlines=structure['barlines'], dots=dots['dots'],
                ambiguous_vertical=structure['ambiguous_vertical'], curves=curves,
                confirmed_tie_ids=sorted(confirmed), pending_curve_ids=pending,
                triplets=triplets, triplet_review_candidates=rhythm_row['review_candidates'],
                unpaired_markers=rhythm_row['unpaired_markers'], lyrics=verses,
                symbol_review=symbol_review, needs_review=symbol_review or any(v['needs_review'] for v in verses))

def process(data, layout, *, confirmed_ties=frozenset()):
    sample = Path(layout['image']).stem
    base = load(data / 'aligned' / sample / 'alignment.json')
    curves = load(data / 'interpreted' / sample / 'curves.json')
    rhythm = load(data / 'interpreted' / sample / 'triplets.json')
    if (any(s['image']!=layout['image'] for s in (base,curves,rhythm)) or
            any(s['transform']!=layout['transform'] for s in (curves,rhythm))):
        raise ValueError(f'Sumber atau transformasi tidak sama: {sample}')
    lines = []
    for line, c, r in zip(base['lines'], curves['lines'], rhythm['lines'], strict=True):
        confirmed = {key for name, number, key in confirmed_ties if (name, number)==(sample,line['line_id'])}
        lines.append(refine_line(data, sample, line, c, r, confirmed))
    result = dict(image=base['image'], transform=layout['transform'], lines=lines,
                  unpaired_lyrics=base['unpaired_lyrics'],
                  needs_review=bool(base['unpaired_lyrics'] or any(l['needs_review'] for l in lines)))
    save(data / 'interpreted' / sample / 'notation.json', result)
    return result

