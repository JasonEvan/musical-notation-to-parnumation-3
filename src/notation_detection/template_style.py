"""Read a paired notation/lyrics body placeholder and its PowerPoint rendering."""

from collections import Counter
from itertools import groupby
import re

from lxml.etree import XPath
from pptx import Presentation
from pptx.opc.constants import RELATIONSHIP_TYPE as RT
from pptx.oxml import parse_xml
from pptx.oxml.ns import qn
import pypdfium2 as pdf


def _first(nodes, path):
    select = XPath(path, namespaces={'a': 'http://schemas.openxmlformats.org/drawingml/2006/main',
                                     'p': 'http://schemas.openxmlformats.org/presentationml/2006/main'})
    for node in nodes:
        matches = select(node)
        if matches:
            return matches[0]
    raise ValueError(f'Missing template property: {path}')


def _pt(emu):
    return round(int(emu) / 12700, 4)


def _color(fill, theme, mapping):
    if len(fill) != 1 or len(fill[0]):
        raise ValueError('Expected solid color without transforms')
    color = fill[0]
    if color.tag.endswith('}schemeClr'):
        key = color.get('val')
        key = mapping.get(key, key)
        color = theme.find(qn('a:themeElements')).find(qn('a:clrScheme')).find(qn('a:' + key))[0]
    if color.tag.endswith('}srgbClr'):
        return '#' + color.get('val').upper()
    if color.tag.endswith('}sysClr') and color.get('lastClr'):
        return '#' + color.get('lastClr').upper()
    raise ValueError('Unsupported template color')


def _spacing(props, tag):
    value = _first(props, f'./a:{tag}/*')
    if value.tag.endswith('}spcPct'):
        return {'percent': int(value.get('val')) / 1000}
    return {'pt': int(value.get('val')) / 100}


def _paragraph(props):
    bullet = _first(props, './a:buNone | ./a:buChar | ./a:buAutoNum | ./a:buBlip')
    return dict(align={'l': 'left', 'ctr': 'center', 'r': 'right'}[_first(props, './@algn')],
                margin_left_pt=_pt(_first(props, './@marL')), margin_right_pt=_pt(_first(props, './@marR')),
                indent_pt=_pt(_first(props, './@indent')), bullets=not bullet.tag.endswith('}buNone'),
                line_spacing=_spacing(props, 'lnSpc'), before=_spacing(props, 'spcBef'), after=_spacing(props, 'spcAft'))


def _style(run, props, theme, mapping):
    chain = run.findall(qn('a:rPr')) + [r for p in props for r in p.findall(qn('a:defRPr'))]
    return dict(font=_first(chain, './a:latin/@typeface'), size_pt=int(_first(chain, './@sz')) / 100,
                bold=_first(chain, './@b') in ('true', '1'), italic=_first(chain, './@i') in ('true', '1'),
                color=_color(_first(chain, './a:solidFill'), theme, mapping))


def _frame(body):
    shapes = [s.element for s in body]
    props = [p for s in shapes for p in s.xpath('./p:txBody/a:bodyPr')]
    fit = _first(props, './a:normAutofit | ./a:noAutofit | ./a:spAutoFit')
    margins = {side: _pt(_first(props, f'./@{side[0]}Ins')) for side in ('left', 'top', 'right', 'bottom')}
    return dict(placeholder_index=body[0].placeholder_format.idx,
                x_pt=_pt(body[0].left), y_pt=_pt(body[0].top), width_pt=_pt(body[0].width), height_pt=_pt(body[0].height),
                margins_pt=margins, vertical={'t': 'top', 'ctr': 'center', 'b': 'bottom'}[_first(props, './@anchor')],
                wrap=_first(props, './@wrap'), autofit=fit.tag.split('}')[-1],
                font_scale_pct=int(fit.get('fontScale', '100000')) / 1000,
                line_reduction_pct=int(fit.get('lnSpcReduction', '0')) / 1000)


def read_style(path, slide_number=2):
    """Return reusable settings and transient text for matching to the native PDF."""
    deck = Presentation(path)
    if not 1 <= slide_number <= len(deck.slides):
        raise ValueError(f'Slide {slide_number} not found')
    slide = deck.slides[slide_number-1]
    layout = slide.slide_layout
    master = layout.slide_master
    theme = parse_xml(master.part.part_related_by(RT.THEME).blob)
    layers = [slide.element, layout.element, master.element]
    mapping = _first(layers, './p:clrMapOvr/a:overrideClrMapping | ./p:clrMap')
    bg = _first(layers, './p:cSld/p:bg')
    background = _color(_first([bg], './p:bgPr/a:solidFill'), theme, mapping)
    bodies = [s for s in slide.placeholders if s.element.xpath('./p:nvSpPr/p:nvPr/p:ph[@type="body"]')]
    if len(bodies) != 1:
        raise ValueError('Expected one body placeholder for paired notation and lyrics')
    shape = bodies[0]
    layout_body = next(s for s in layout.placeholders if s.placeholder_format.idx == shape.placeholder_format.idx)
    master_body = next(s for s in master.placeholders if s.placeholder_format.type == layout_body.placeholder_format.type)
    body = [shape, layout_body, master_body]
    frame = _frame(body)
    inherited = [s.element.xpath('./p:txBody/a:lstStyle') for s in body]
    styles = [s for layer in inherited for s in layer] + master.element.xpath('./p:txStyles/p:bodyStyle')
    styles += deck.element.xpath('./p:defaultTextStyle')
    roles, sequence, texts = {}, [], []
    paragraph = None
    for p in shape.text_frame.paragraphs:
        if not p.text.strip():
            sequence.append('blank')
            continue
        if p._p.xpath('./a:br | ./a:fld'):
            raise ValueError('Expected one logical line per paragraph')
        role = ('notation', 'lyrics')[len(texts) % 2]
        props = p._p.xpath('./a:pPr')
        for style in styles:
            props.extend(style.findall(qn(f'a:lvl{p.level+1}pPr')))
            props.extend(style.findall(qn('a:defPPr')))
        current = _paragraph(props)
        if paragraph is not None and current != paragraph:
            raise ValueError('Mixed paragraph formats in template')
        paragraph = current
        for run in p._p.xpath('./a:r'):
            style = _style(run, props, theme, mapping)
            if roles.setdefault(role, style) != style:
                raise ValueError(f'Mixed styles in {role} paragraphs')
        texts.append(p.text)
        sequence.append(role)
    if not texts or len(texts) % 2 or roles['notation']['font'] == roles['lyrics']['font']:
        raise ValueError('Expected alternating notation and lyric fonts in complete pairs')
    gaps = Counter(len(m.group()) for text in texts[::2] for m in re.finditer(' +', text.strip()))
    profile = dict(slide=dict(width_pt=_pt(deck.slide_width), height_pt=_pt(deck.slide_height), background=background),
                   frame=frame, paragraph=paragraph, styles=roles, sequence=sequence,
                   observed=dict(pairs=len(texts)//2, notation_space_counts={str(k): v for k, v in sorted(gaps.items())},
                                 last_notation_character=texts[-2].rstrip()[-1]))
    return profile, texts


def measure_rows(page, profile, texts):
    """Match each non-empty paragraph to a baseline in the selected native PDF page."""
    slide = profile['slide']
    if any(abs(a-b) > 0.1 for a, b in zip(page.get_size(), (slide['width_pt'], slide['height_pt']))):
        raise ValueError('PDF page and template dimensions differ')
    lines = []
    text_page = page.get_textpage()
    try:
        objects = page.get_objects(filter=[pdf.raw.FPDF_PAGEOBJ_TEXT])
        for y, group in groupby(objects, key=lambda obj: round(slide['height_pt'] - obj.get_matrix().f, 2)):
            chunks, origins, fonts, sizes = [], [], set(), set()
            for obj in group:
                obj.textpage = text_page
                chunks.append(obj.extract())
                origins.append(obj.get_matrix().e)
                fonts.add(obj.get_font().get_base_name().split('+')[-1])
                sizes.add(round(obj.get_font_size() * obj.get_matrix().d, 2))
            if len(fonts) != 1 or len(sizes) != 1:
                raise ValueError('Multiple rendered fonts or sizes on a baseline')
            lines.append((y, round(min(origins), 2), fonts.pop(), sizes.pop(), ''.join(chunks)))
    finally:
        text_page.close()
    rows = []
    for i, (expected, (y, x, font, size, text)) in enumerate(zip(texts, lines, strict=True)):
        if ''.join(text.split()) != ''.join(expected.split()):
            raise ValueError(f'PDF content differs at paragraph {i+1}')
        role = ('notation', 'lyrics')[i % 2]
        if not i % 2:
            rows.append({})
        rows[-1][role] = dict(x_pt=x, baseline_pt=y, postscript=font, size_pt=size)
    return rows
