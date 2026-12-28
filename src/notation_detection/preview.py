"""Raster preview of Mazmur layout in points, independent of PowerPoint."""

from PIL import Image, ImageChops, ImageDraw, ImageFont

from .fonts import font_paths


class SlidePreview:
    def __init__(self, assets, metrics):
        self.scale = metrics['dpi'] / 72
        size = round(metrics['size_pt'] * self.scale)
        self.faces = {}
        for role, path in font_paths(assets).items():
            face = ImageFont.truetype(str(path), size, layout_engine=ImageFont.Layout.BASIC)
            if face.getname()[0] != metrics['fonts'][role]['name']:
                raise ValueError(f'Font {role} tidak sama dengan Step 8A')
            self.faces[role] = face

    def render(self, layout, slide):
        """Draw at the measured baselines and flag overlaps between layers."""
        scale = self.scale
        size = tuple(round(layout[k] * scale) for k in ('width', 'height'))
        image = Image.new('RGB', size, layout['background'])
        occupied = Image.new('L', size)
        for row in slide['rows']:
            notes = ((row['x'] + j * layout['slot_pt'], s['code']) for j, s in enumerate(row['slots']))
            layers = [('notation', row['baseline'], notes)]
            for verse in row['lyrics']:
                layers.append(('lyrics', verse['baseline'], [(t['x'], t['text']) for t in verse['runs']]))
            for role, baseline, runs in layers:
                mask = Image.new('L', size)
                draw = ImageDraw.Draw(mask)
                font = self.faces[role]
                for x, text in runs:
                    xy = round(x * scale), round(baseline * scale)
                    left, top, right, bottom = draw.textbbox(xy, text, font=font, anchor='ls')
                    if left < 0 or right > image.width or top < 0 or bottom > image.height:
                        raise ValueError(f'Teks di luar batas slide: {text}')
                    draw.text(xy, text, font=font, anchor='ls', fill=255)
                collision = ImageChops.darker(occupied, mask).getbbox()
                if collision:
                    row.setdefault('ink_overlap_px', []).append(dict(role=role, bbox=collision))
                    layout['needs_review'] = True
                occupied = ImageChops.lighter(occupied, mask)
                image.paste(layout['styles'][role]['color'], (0, 0, *size), mask)
        return image
