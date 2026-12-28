"""Design metrics shared by Step 8A and standalone PowerPoint conversion."""

import os
from pathlib import Path

from fontTools.ttLib import TTFont


def font_paths(assets):
    arial = Path(os.environ.get('ARIAL_TTF', '/System/Library/Fonts/Supplemental/Arial.ttf')).expanduser()
    if not arial.is_file():
        raise FileNotFoundError('Atur ARIAL_TTF ke file Arial.ttf reguler.')
    return {'notation': assets / 'fonts/Parnumation3.0.ttf', 'lyrics': arial}


def inspect_font(path, expected, pt):
    with TTFont(path) as font:
        name = font['name'].getDebugName(4)
        if name != expected:
            raise ValueError(f'{path.name}: perlu {expected}, ditemukan {name}')
        em = font['head'].unitsPerEm
        glyphs = {}
        for cp, key in font.getBestCmap().items():
            advance, bearing = font['hmtx'][key]
            g = font['glyf'][key]
            box = [g.xMin, g.yMin, g.xMax, g.yMax] if g.numberOfContours else None
            glyphs[chr(cp)] = dict(code=f'U+{cp:04X}', glyph=key, advance_units=advance,
                                   advance_pt=advance * pt / em, lsb_units=bearing, bbox_units=box)
        return dict(name=name, version=font['name'].getDebugName(5), units_per_em=em,
                    ascent_units=font['hhea'].ascent, descent_units=font['hhea'].descent,
                    fs_type=font['OS/2'].fsType, glyphs=glyphs)


def measure_fonts(paths, pt=48, dpi=144):
    fonts = {'notation': inspect_font(paths['notation'], 'Parnumation 3', pt),
             'lyrics': inspect_font(paths['lyrics'], 'Arial', pt)}
    return dict(size_pt=pt, dpi=dpi, fonts=fonts)
