"""Step 10E: compensate for PowerPoint's advance quantization in editable text."""

from ctypes import c_double
from statistics import median


def measure_advance(path, profile, slot):
    """Measure adjacent PDF origins, excluding zero-width marks and collapsed spaces."""
    import pypdfium2 as pdf

    name = profile['rows'][0]['notation']['postscript']
    widths = []
    x, y = c_double(), c_double()
    with pdf.PdfDocument(path) as deck:
        for page in deck:
            text = page.get_textpage()
            try:
                baselines = {round(o.get_matrix().f, 2) for o in page.get_objects(filter=[pdf.raw.FPDF_PAGEOBJ_TEXT])
                             if o.get_font().get_base_name().split('+')[-1] == name}
                prev = None
                for i in range(text.count_chars()):
                    if not pdf.raw.FPDFText_GetCharOrigin(text.raw, i, x, y):
                        prev = None
                        continue
                    if prev and y.value == prev[1] and round(y.value, 2) in baselines:
                        delta = x.value - prev[0]
                        if 0.5*slot < delta < 1.5*slot:
                            widths.append(delta)
                    prev = x.value, y.value
            finally:
                text.close()
                page.close()
    if not widths:
        raise ValueError('No adjacent Parnumation slots found in the calibration PDF')
    return median(widths)


def tracking_runs(row, slot, native, glyphs):
    """Return (text, spacing in hundredths of a point), keeping the original code."""
    code = row['code']
    slots = row['slots']
    tracking = round(100 * (slot - native) * (len(slots)-1) / max(1, len(code)-1))
    if 'z' not in code:
        return [(code, tracking)]
    # The z arm ends short of a full slot. Borrow the overlap of x and c
    # by moving the interior left, restoring the advance before the end cap.
    units = glyphs['5']['advance_units']
    seam = units + glyphs['x']['bbox_units'][0] - glyphs['z']['bbox_units'][2]
    shift = round(100 * seam * slot / units)
    runs = []
    start = pos = 0
    for i, item in enumerate(slots):
        pos += len(item['code'])
        change = shift * (item['lower'].count('z') - (slots[i+1]['lower'].count('c') if i+1 < len(slots) else 0))
        if change:
            if pos-1 > start:
                runs.append((code[start:pos-1], tracking))
            runs.append((code[pos-1], tracking-change))
            start = pos
    if start < len(code):
        runs.append((code[start:], tracking))
    return runs
