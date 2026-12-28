"""Round-trip checks for editable slide exports from 8C and 10B."""

from collections import Counter
from zipfile import ZipFile

from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE
from pptx.enum.text import MSO_AUTO_SIZE, MSO_ANCHOR, PP_ALIGN
from pptx.util import Pt

from .pptx_export import RIGHT_ALLOWANCE, _vertical_metrics
from .powerpoint_typography import tracking_runs


def audit_pptx(path, sources, metrics):
    with ZipFile(path) as archive:
        assert archive.testzip() is None
        assert not any(name.startswith(('ppt/media/', 'ppt/fonts/')) for name in archive.namelist())
    deck = Presentation(path)
    counts = Counter(slides=len(deck.slides))
    expected = [(layout, page) for layout in sources for page in layout['slides']]
    for slide, (layout, page) in zip(deck.slides, expected, strict=True):
        assert (deck.slide_width, deck.slide_height) == (Pt(layout['width']), Pt(layout['height']))
        assert len({shape.name for shape in slide.shapes}) == len(slide.shapes)
        assert str(slide.background.fill.fore_color.rgb) == layout.get('background', '#FFFFFF')[1:].upper()
        items = []
        rows = iter(page['rows'])
        for row in page['rows']:
            items.append(('notation', row['code'], row['x'], row['width'], row['baseline']))
            for verse in row['lyrics']:
                items.extend(('lyrics', t['text'], t['x'], t['width'], verse['baseline']) for t in verse['runs'])
        for shape, (role, text, x, width, baseline) in zip(slide.shapes, items, strict=True):
            assert shape.shape_type == MSO_SHAPE_TYPE.TEXT_BOX and shape.text == text, shape.name
            tf = shape.text_frame
            assert not tf.word_wrap and tf.auto_size == MSO_AUTO_SIZE.NONE
            assert tf.vertical_anchor == MSO_ANCHOR.TOP
            assert (tf.margin_left, tf.margin_right, tf.margin_top, tf.margin_bottom) == (0,0,0,0)
            paragraph, = tf.paragraphs
            runs = paragraph.runs
            if 'native_slot_pt' in layout and role == 'notation':
                expected_runs = tracking_runs(next(rows), layout['slot_pt'], layout['native_slot_pt'],
                                              metrics['fonts']['notation']['glyphs'])
                assert [(r.text, int(r._r.rPr.get('spc'))) for r in runs] == expected_runs
            else:
                run, = runs
                if 'native_slot_pt' in layout:
                    assert run._r.rPr.get('kern') == '400000'
            assert paragraph.alignment == PP_ALIGN.LEFT
            expected_color = layout.get('styles', {}).get(role, {}).get('color', '#17202A')
            for style in (paragraph.font, *(r.font for r in runs)):
                assert style.name == layout['fonts'][role] and style.size == Pt(layout['size_pt'])
                assert style.bold is False and style.italic is False
                assert str(style.color.rgb) == expected_color[1:].upper(), shape.name
            font = metrics['fonts'][role]
            unit = layout['size_pt'] / font['units_per_em']
            assert abs(shape.left - Pt(x)) <= 1 and abs(shape.width - Pt(width + RIGHT_ALLOWANCE)) <= 1
            offset, height, spacing = _vertical_metrics(text, font, layout['size_pt'])
            assert abs(shape.top + Pt(offset) - Pt(baseline)) <= 1
            assert abs(shape.height - Pt(height)) <= 1
            assert abs(paragraph.line_spacing.pt - spacing) < 0.01
            # Independently verify the actual ink, not just the nominal line box.
            for char in text:
                bounds = font['glyphs'][char]['bbox_units']
                if bounds:
                    assert shape.top.pt <= baseline - bounds[3]*unit + 1/12700, (shape.name, char)
                    assert (shape.top + shape.height)/12700 >= baseline - bounds[1]*unit - 1/12700, (shape.name, char)
            assert 0 <= shape.left < shape.left + shape.width <= deck.slide_width
            assert 0 <= shape.top < shape.top + shape.height <= deck.slide_height
            counts[role] += 1
    return dict(counts)
