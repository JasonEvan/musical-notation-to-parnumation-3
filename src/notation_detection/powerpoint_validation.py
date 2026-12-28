"""Validate native PowerPoint PDF output against 8C or 10B slide grids."""

from ctypes import c_uint
from itertools import zip_longest
from math import hypot
from pathlib import Path
from shutil import copyfile
from subprocess import PIPE, run
from tempfile import TemporaryDirectory

import cv2
import numpy as np
import pypdfium2 as pdf
from PIL import Image, ImageDraw


_EXPORT = '''on run argv
    set src to POSIX file (item 1 of argv) as alias
    set docName to item 2 of argv
    set dest to POSIX file (item 3 of argv)
    tell application "Microsoft PowerPoint"
        activate
        open src
        -- PowerPoint can return from open before the presentation is registered.
        set deadline to (current date) + 15
        repeat until exists presentation docName
            if (current date) > deadline then error "Temporary presentation did not open"
            delay 0.2
        end repeat
        set tempDoc to presentation docName
        try
            with timeout of 150 seconds
                save tempDoc in dest as save as PDF
            end timeout
        on error msg number errNum
            close tempDoc saving no
            error msg number errNum
        end try
        close tempDoc saving no
        return version
    end tell
end run'''


def render_powerpoint(deck, destination):
    """Never save or close the user's original PowerPoint document."""
    with TemporaryDirectory() as directory:
        folder = Path(directory)
        source = folder / f'notation-{folder.name}.pptx'
        output = folder / 'native.pdf'
        copyfile(deck, source)
        result = run(['osascript', '-', source, source.name, output], input=_EXPORT,
                     text=True, stdout=PIPE, check=True, timeout=180)
        copyfile(output, destination)
        return result.stdout.strip()


def _expected(page):
    for row in page['rows']:
        yield 'notation', row['code'], row['x'], row['baseline']
        for verse in row['lyrics']:
            for token in verse['runs']:
                yield 'lyrics', token['text'], token['x'], verse['baseline']


def _fill(obj):
    channels = [c_uint() for _ in range(4)]
    if not pdf.raw.FPDFPageObj_GetFillColor(obj.raw, *channels):
        return None
    r, g, b, alpha = (c.value for c in channels)
    return f'#{r:02X}{g:02X}{b:02X}' if alpha == 255 else None


def _text_groups(objects, notation_font):
    """Reassemble notation split by tracking changes; never combine lyric tokens."""
    group = []
    for obj in objects:
        if notation_font and obj.get_font().get_base_name().split('+')[-1] == notation_font:
            if group and abs(group[0].get_matrix().f - obj.get_matrix().f) > 0.01:
                yield group
                group = []
            group.append(obj)
        else:
            if group:
                yield group
                group = []
            yield [obj]
    if group:
        yield group


def check_objects(page, layout, fragment, profile=None):
    """Match in drawing order. The PDF text layer is not a lossless PPTX string."""
    fonts = {'notation': 'Parnumation3', 'lyrics': 'ArialMT'}
    if profile:
        fonts = {role: pair['postscript'] for role, pair in profile['rows'][0].items()}
    objects = page.get_objects(filter=[pdf.raw.FPDF_PAGEOBJ_TEXT])
    records = []
    text_page = page.get_textpage()
    try:
        groups = _text_groups(objects, fonts['notation'] if 'native_slot_pt' in layout else None)
        for index, (expected, group) in enumerate(zip_longest(_expected(fragment), groups), 1):
            if expected is None or group is None:
                reason = 'extra_object' if expected is None else 'missing_object'
                records.append(dict(index=index, reasons=[reason]))
                continue
            role, text, x, baseline = expected
            obj = group[0]
            for part in group:
                part.textpage = text_page
            extracted = ''.join(part.extract() for part in group)
            font = obj.get_font().get_base_name().split('+')[-1]
            matrix = obj.get_matrix()
            size = obj.get_font_size()
            dx = matrix.e - x
            dy = layout['height'] - matrix.f - baseline
            sizes = [size * hypot(matrix.a, matrix.b), size * hypot(matrix.c, matrix.d)]
            for part in group[1:]:
                m = part.get_matrix()
                sizes.extend([part.get_font_size()*hypot(m.a, m.b), part.get_font_size()*hypot(m.c, m.d)])
            reasons = []
            if profile:
                color = _fill(obj)
                if color != profile['styles'][role]['color'] or any(_fill(p) != color for p in group[1:]):
                    reasons.append('text_color')
            if font != fonts[role]:
                reasons.append('font')
            if any(abs(s - layout['size_pt']) > 0.1 for s in sizes):
                reasons.append('size')
            if abs(dx) > 1 or abs(dy) > 1:
                reasons.append('position')
            # PDFium substitutes U+0002 for some end-of-line discretionary hyphens.
            soft = text == '-' and extracted.strip() == chr(2)
            # A spacing-only run may have no PDF object; the PPTX audit checks exact spaces.
            matches = (''.join(extracted.split()) == ''.join(text.split()) if len(group) > 1
                       else extracted.split() == text.split())
            if not soft and not matches:
                reasons.append('text')
            records.append(dict(index=index, role=role, font=font, size_pt=sizes, dx_pt=dx,
                                dy_pt=dy, pdf_hyphen=soft, reasons=reasons))
            if profile:
                records[-1]['color'] = color
            if len(group) > 1:
                records[-1]['pdf_parts'] = len(group)
    finally:
        text_page.close()
    return records


def _gap(kind, expected, actual, tolerance):
    # Allow movement perpendicular to the stroke, not along it: a gap must
    # not disappear under the same dilation used for the global comparison.
    axis = 1 if kind == 'bar' else 0
    a = expected.any(axis=axis)
    b = actual.any(axis=axis)
    if kind == 'triplet':
        # A shifted arm end is not a break. Only count new interior holes in
        # each projected part, leaving the two natural gaps around the 3 open.
        edges = np.flatnonzero(np.diff(np.r_[False, a, False])).reshape(-1, 2)
        gap = 0
        for start, end in edges:
            occupied = np.flatnonzero(b[start:end])
            if occupied.size:
                gap += int(occupied[-1] - occupied[0] + 1 - occupied.size)
            else:
                gap += int(end - start)
        return gap
    return int(np.count_nonzero((a & ~b)[tolerance:-tolerance]))


def compare_ink(reference, native, symbols, *, light_threshold=None):
    """Report local ink loss and unexpected ink without fitting away a shift."""
    if native.size != reference.size:
        raise ValueError(f'Raster size mismatch: {native.size} vs {reference.size}')
    def mask(image):
        gray = np.asarray(image.convert('L'))
        return gray < 144 if light_threshold is None else gray >= light_threshold

    a, b = mask(reference), mask(native)
    tolerance = 2  # 1 pt at 144 dpi
    kernel = np.ones((5, 5), np.uint8)
    lost = a & (cv2.dilate(b.astype(np.uint8), kernel) == 0)
    extra = b & (cv2.dilate(a.astype(np.uint8), kernel) == 0)
    checks = []
    for item in symbols:
        x, y, w, h = item['render_bbox']
        kind = item['kind']
        region = np.s_[y:y+h, x:x+w]
        count = int(a[region].sum())
        loss = float(lost[region].sum()) / count if count else 1.0
        reasons = []
        if loss > 0.05:
            reasons.append('ink_loss')
        gap = 0
        if kind in ('beam', 'curve', 'bar', 'triplet'):
            t = tolerance
            expanded = (np.s_[y:y+h, max(0,x-t):x+w+t] if kind == 'bar' else
                        np.s_[max(0,y-t):y+h+t, x:x+w])
            gap = _gap(kind, a[region], b[expanded], t)
            if gap:
                reasons.append('stroke_gap')
        checks.append(dict(line_id=item['line_id'], id=item['id'], kind=kind, loss=loss,
                           gap_px=gap, reasons=reasons))
    overlay = np.full((*a.shape, 3), 255, np.uint8)
    overlay[a | b] = (51, 65, 85)
    overlay[lost] = (207, 33, 58)
    overlay[extra] = (0, 122, 199)
    return dict(reference_px=int(a.sum()), native_px=int(b.sum()), missing_px=int(lost.sum()),
                extra_px=int(extra.sum()), symbols=checks), Image.fromarray(overlay)


def review_sheet(reference, native, checks, symbols, label='8C'):
    flagged = [(r, s) for r, s in zip(checks['records'], symbols, strict=True) if s['reasons']]
    if not flagged:
        return None
    sheet = Image.new('RGB', (1200, 44 + len(flagged)*160), '#e4edf3')
    draw = ImageDraw.Draw(sheet)
    draw.text((12, 10), label, fill='black', font_size=20)
    draw.text((612, 10), 'PowerPoint', fill='black', font_size=20)
    for i, (r, s) in enumerate(flagged):
        top = 44 + i*160
        caption = 'L{} / {} / {}'.format(r['line_id'], r['id'], ', '.join(s['reasons']))
        draw.text((12, top), caption, fill='black', font_size=18)
        x, y, w, h = r['render_bbox']
        for j, pic in enumerate((reference, native)):
            crop = pic.crop((x-8, y-8, x+w+8, y+h+8))
            crop.thumbnail((576, 125))
            sheet.paste(crop, (12 + j*600, top+26))
    return sheet
