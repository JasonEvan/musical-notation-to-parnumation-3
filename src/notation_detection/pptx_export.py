"""Export 8C and 10B point coordinates as editable PowerPoint text boxes."""

from copy import deepcopy
from math import ceil
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE, PP_ALIGN
from pptx.util import Pt

from .powerpoint_typography import tracking_runs

# Quick Look can wrap a text box at its exact design advance despite wrap=none.
# Leave room on the right only; left alignment keeps the original anchor.
RIGHT_ALLOWANCE = 16

def _boxes(page):
    for index, row in enumerate(page['rows'], 1):
        lines = ','.join(map(str, row['source_lines'])) if 'source_lines' in row else str(row['line_id'])
        prefix = f"L{lines} R{index}"
        yield prefix + ' Not', 'notation', row['code'], row['x'], row['baseline'], row['width']
        for verse_no, verse in enumerate(row['lyrics'], 1):
            for item in verse['runs']:
                source = f"L{item['source_line']} R{index}" if 'source_line' in item else prefix
                name = f"{source} B{row.get('verse', verse_no)} {item['id']}"
                yield name, 'lyrics', item['text'], item['x'], verse['baseline'], item['width']


def _vertical_metrics(text, font, size):
    """Reserve space for ink outside the font's nominal ascent and descent."""
    ascent, descent = font['ascent_units'], font['descent_units']
    high, low = ascent, descent
    for char in text:
        bounds = font['glyphs'][char]['bbox_units']
        if bounds:
            high = max(high, bounds[3])
            low = min(low, bounds[1])
    factor = size / font['units_per_em']
    # Leave two points beyond overhanging glyphs for rounding and the editor border.
    above = ceil((high - ascent) * factor + 2) if high > ascent else 0
    below = ceil((descent - low) * factor + 2) if low < descent else 0
    baseline_offset = ascent * factor + above
    # With exact spacing PowerPoint places the baseline at the ascent fraction
    # of the line. Extra room below the line must not move it.
    spacing = baseline_offset * (ascent - descent) / ascent
    height = max(spacing, baseline_offset - descent * factor + below)
    return baseline_offset, height, spacing


def _add_text(slide, name, text, x, baseline, width, font, size, color):
    offset, height, spacing = _vertical_metrics(text, font, size)
    top = baseline - offset
    box = slide.shapes.add_textbox(Pt(x), Pt(top), Pt(width + RIGHT_ALLOWANCE), Pt(height))
    box.name = name
    frame = box.text_frame
    frame.auto_size = MSO_AUTO_SIZE.NONE
    frame.word_wrap = False
    frame.vertical_anchor = MSO_ANCHOR.TOP
    frame.margin_left = frame.margin_right = frame.margin_top = frame.margin_bottom = 0
    paragraph = frame.paragraphs[0]
    paragraph.alignment = PP_ALIGN.LEFT
    paragraph.space_before = paragraph.space_after = Pt(0)
    paragraph.line_spacing = Pt(spacing)
    run = paragraph.add_run()
    run.text = text
    for style in (paragraph.font, run.font):
        style.name = font['name']
        style.size = Pt(size)
        style.bold = style.italic = False
        style.color.rgb = color
    return paragraph


def _calibrate(paragraph, row, layout, metrics):
    run = paragraph.runs[0]
    if row is None:
        # 10B sums unkerned Arial advances. Set the kerning threshold above 48 pt.
        run._r.get_or_add_rPr().set('kern', '400000')
        return
    runs = tracking_runs(row, layout['slot_pt'], layout['native_slot_pt'],
                         metrics['fonts']['notation']['glyphs'])
    for i, (text, spacing) in enumerate(runs):
        if i:
            template = run._r.get_or_add_rPr()
            run = paragraph.add_run()
            run._r.insert(0, deepcopy(template))
        run.text = text
        run._r.get_or_add_rPr().set('spc', str(spacing))

def export_pptx(layouts, metrics, destination):
    """Write the supplied layouts in order, with a fresh slide for each page."""
    deck = Presentation()
    first = layouts[0]
    deck.slide_width, deck.slide_height = Pt(first['width']), Pt(first['height'])
    fonts = metrics['fonts']
    names = {role: font['name'] for role, font in fonts.items()}
    blank = deck.slide_layouts.get_by_name('Blank')
    for layout in layouts:
        if layout['size_pt'] != metrics['size_pt'] or layout['fonts'] != names:
            raise ValueError(f"Font metrics do not match {layout['image']}")
        if (layout['width'], layout['height']) != (first['width'], first['height']):
            raise ValueError('All pages in one PPTX must share the same dimensions')
        if 'styles' in layout:
            styles = layout['styles']
            background = RGBColor.from_string(layout['background'].removeprefix('#'))
            colors = {}
            for role, name in names.items():
                style = styles[role]
                if (style['font'] != name or style['size_pt'] != layout['size_pt']
                        or style['bold'] or style['italic']):
                    raise ValueError(f"Incompatible {role} style in {layout['image']}")
                colors[role] = RGBColor.from_string(style['color'].removeprefix('#'))
        else:
            background = RGBColor(255, 255, 255)
            colors = dict.fromkeys(names, RGBColor(23, 32, 42))
        for number, page in enumerate(layout['slides'], 1):
            slide = deck.slides.add_slide(blank)
            slide.name = f"{Path(layout['image']).stem} - {number}"
            fill = slide.background.fill
            fill.solid()
            fill.fore_color.rgb = background
            rows = iter(page['rows'])
            for name, role, text, x, baseline, width in _boxes(page):
                paragraph = _add_text(slide, name, text, x, baseline, width, fonts[role], layout['size_pt'], colors[role])
                if 'native_slot_pt' in layout:
                    _calibrate(paragraph, next(rows) if role == 'notation' else None, layout, metrics)
    if not deck.slides:
        raise ValueError('No slides to export')
    deck.save(destination)
