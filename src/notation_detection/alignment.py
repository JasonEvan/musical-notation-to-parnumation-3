"""Penyelarasan monoton dan evaluasi bersama untuk notebook 06 dan 07C."""

import re
from collections import defaultdict
from math import inf
from statistics import median


def center(box):
    x, y, w, h = box
    return x + w/2, y + h/2


def candidates(notes, word, scale):
    if not word['bbox_original']:
        return
    x, _, width, _ = word['bbox_original']
    middle = x + width/2
    for i, first in enumerate(notes):
        if first['value'] == '0':
            continue
        start = first['x']
        anchor = x + min(width, first['bbox_original'][2])/2
        onset = abs(start-anchor)/scale
        if start > x + width + scale:
            break
        if start < x - 1.5*scale:
            continue
        extra = 0
        for j in range(i, len(notes)):
            last = notes[j]
            if last['value'] == '0':
                break
            if j > i:
                beyond = max(0, last['x'] - (x+width))/scale
                if beyond > 3:
                    break
                extra += .22 + .14*beyond
            group_x = (start + last['x'])/2
            offset = abs(group_x-middle)/scale
            # Alternatif: lirik berpusat di bawah kelompok atau mulai di not pertama.
            centered = offset + .35*onset
            initial = onset + .15*offset
            cost = min(centered, initial) + extra
            yield i, j+1, cost, group_x if centered < initial else start


def solve(notes, words, adjust=None):
    """adjust(start, end) memberi biaya tambahan atau None untuk rentang terlarang."""
    n, m = len(notes), len(words)
    gaps = [b['x']-a['x'] for a, b in zip(notes, notes[1:])]
    height = median(d['bbox_original'][3] for d in notes) if notes else 1
    scale = max(height, median(gaps) if gaps else height)
    options = defaultdict(list)
    for j, word in enumerate(words):
        for start, end, cost, target in candidates(notes, word, scale):
            delta = adjust(start, end) if adjust else 0
            if delta is not None:
                options[start, j].append((end, j+1, cost+delta, target))

    def edges(i, j):
        if i < n:
            yield i+1, j, 0 if notes[i]['value'] == '0' else 1.15, None
        if j < m:
            yield i, j+1, 1.25, None
            yield from options.get((i, j), ())

    forward = [[inf]*(m+1) for _ in range(n+1)]
    backward = [[inf]*(m+1) for _ in range(n+1)]
    forward[0][0] = backward[n][m] = 0
    parent = {}
    for i in range(n+1):
        for j in range(m+1):
            for u, v, cost, target in edges(i, j):
                total = forward[i][j] + cost
                if total < forward[u][v]:
                    forward[u][v] = total
                    parent[u, v] = i, j, cost, target
    alternatives = [dict() for word in words]
    for i in range(n, -1, -1):
        for j in range(m, -1, -1):
            for u, v, cost, target in edges(i, j):
                tail = cost + backward[u][v]
                backward[i][j] = min(backward[i][j], tail)
                if v > j:
                    key = (i, u) if u > i else None
                    choices = alternatives[j]
                    choices[key] = min(choices.get(key, inf), forward[i][j] + tail)
    path = []
    u, v = n, m
    while u or v:
        i, j, cost, target = parent[u, v]
        if v > j and u > i:
            other = min(val for key, val in alternatives[j].items() if key != (i, u))
            path.append((words[j], notes[i:u], cost, target, max(0, other-forward[n][m])))
        u, v = i, j
    return path[::-1], forward[n][m]


def split_hint(word, group):
    text = word['text']
    xs = word['char_x_original']
    nuclei = list(re.finditer('[aiueo]+', text.lower()))
    if len(group) < 2 or len(nuclei) != len(group):
        return []
    cuts = [0]
    for k, (a, b) in enumerate(zip(nuclei, nuclei[1:])):
        mid = (group[k]['x']+group[k+1]['x'])/2
        choices = [i for i in range(a.end(), b.start()+1)
                   if text[i-1:i+1].lower() not in ('ng', 'ny', 'kh', 'sy')]
        # Untuk deret konsonan, prioritaskan sela antarkonsonan di luar digraf.
        internal = [i for i in choices if a.end() < i < b.start()]
        cuts.append(min(internal or choices, key=lambda i: abs((xs[i-1]+xs[i])/2-mid)))
    cuts.append(len(text))
    return [dict(text=text[a:b], digit_id=note['id'], target_x=note['x'],
                 char_range=[a, b], source_x=(xs[a]+xs[b-1])/2)
            for note, a, b in zip(group, cuts, cuts[1:])]


def align(notes, bars, row, adjust=None):
    """Gunakan token dengan posisi karakter asli, tanpa mengubah pasangan sumber."""
    words = [t for t in row['tokens'] if t['type'] == 'syllable']
    path, total = solve(notes, words, adjust)
    links = []
    for number, (word, group, cost, target, margin) in enumerate(path, 1):
        reasons = []
        hints = split_hint(word, group)
        crossed = [b['id'] for b in bars if group[0]['x'] < center(b['bbox_original'])[0] < group[-1]['x']]
        if crossed:
            reasons.append('cross_barline')
        if hints:
            reasons.append('possible_split')
        if margin < .25:
            reasons.append('ambiguous')
        if cost > .85:
            reasons.append('high_cost')
        if any(d['needs_review'] or d['value'] is None for d in group):
            reasons.append('digit_uncertain')
        if word['crop_confidence'] < .9:
            reasons.append('weak_ocr')
        links.append(dict(id=f'alignment_{number:03d}', lyric_id=word['id'], lyric=word['text'],
                          digit_ids=[d['id'] for d in group], crossed_barline_ids=crossed,
                          type='many_to_one' if len(group)>1 else 'one_to_one',
                          source_x=center(word['bbox_original'])[0], target_x=target,
                          cost=round(cost, 4), margin=round(margin, 4), split_candidates=hints,
                          needs_review=bool(reasons), review_reasons=reasons))
    used = {d for link in links for d in link['digit_ids']}
    paired = {link['lyric_id'] for link in links}
    rests = [n['id'] for n in notes if n['value'] == '0']
    missing = [n['id'] for n in notes if n['id'] not in used and n['value'] != '0']
    orphan = [w['id'] for w in words if w['id'] not in paired]
    return dict(lyrics=row['lyrics'], text=row['text'], tokens=row['tokens'],
                alignments=links, cost=round(total, 4), rest_ids=rests,
                unmatched_digit_ids=missing, unmatched_lyric_ids=orphan,
                ocr_review_reasons=row['ocr_review_reasons'],
                needs_review=bool(missing or orphan or row['ocr_review_reasons'] or any(a['needs_review'] for a in links)))


def draw_row(draw, notes, row):
    def box(item, color):
        x, y, w, h = item['bbox_original']
        draw.rectangle((x-1, y-1, x+w, y+h), outline=color)

    digits = {n['id']: n for n in notes}
    tokens = {t['id']: t for t in row['tokens'] if t['bbox_original']}
    for item in row['alignments']:
        color = '#e77900' if item['needs_review'] else ('#8743dc' if item['type']=='many_to_one' else '#00865b')
        token = tokens[item['lyric_id']]
        box(token, color)
        for digit_id in item['digit_ids']:
            note = digits[digit_id]
            box(note, color)
            _, y, _, h = note['bbox_original']
            draw.line((note['x'], y+h, item['source_x'], token['bbox_original'][1]-1), fill=color, width=2)
    for key in row['rest_ids']:
        box(digits[key], '#888888')
    for key in row['unmatched_digit_ids']:
        box(digits[key], '#d02030')
    for key in row['unmatched_lyric_ids']:
        if key in tokens:
            box(tokens[key], '#d02030')


def score(row, ref):
    positions = {t['id']: i for i, t in enumerate(
        (t for t in row['tokens'] if t['type']=='syllable'), 1)}
    def number(key):
        return int(key.removeprefix('digit_'))
    actual = {positions[a['lyric_id']]: [number(d) for d in a['digit_ids']] for a in row['alignments']}
    expected = dict(enumerate(ref['groups'], 1))
    def edges(groups):
        return {(i, d) for i, group in groups.items() for d in group}
    truth, found = edges(expected), edges(actual)
    rests = set(ref['rests'])
    groups = {i for i, group in expected.items() if len(group)>1}
    melisma = groups.difference(ref.get('compound', []))
    correct = {i for i, g in expected.items() if actual.get(i)==g}
    counts = dict(expected_links=len(truth), predicted_links=len(found), correct_links=len(truth & found),
                  segments=len(expected), correct_segments=len(correct), groups=len(groups),
                  correct_groups=len(correct & groups), melismas=len(melisma),
                  correct_melismas=len(correct & melisma), rests=len(rests),
                  excluded_rests=len(rests.intersection(map(number, row['rest_ids'])) - {d for _, d in found}),
                  false_rests=len(set(map(number, row['rest_ids'])) - rests))
    return dict(counts=counts, missing_links=sorted(truth-found), extra_links=sorted(found-truth))
