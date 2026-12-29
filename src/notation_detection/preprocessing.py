from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np
from PIL import Image


@dataclass(frozen=True)
class PreprocessConfig:
    crop_top_px: int = 0
    scale: float = 1.0
    method: str = 'otsu'
    remove_specks: bool = False
    adaptive_offset: int = 9


def grayscale(path, top=0):
    with Image.open(path) as image:
        if not 0 <= top < image.height:
            raise ValueError(f'Batas crop tidak valid untuk {path.name}: {top}')
        if not image.has_transparency_data and image.mode in ('L', 'RGB'):
            return np.asarray(image.convert('L'))[top:]
        # Bound temporary RGBA buffers even for a 12 MP transparent screenshot.
        gray = np.empty((image.height - top, image.width), dtype=np.uint8)
        for start in range(top, image.height, 256):
            end = min(start + 256, image.height)
            strip = image.crop((0, start, image.width, end))
            rgba = strip if strip.mode == 'RGBA' else strip.convert('RGBA')
            white = Image.new('RGBA', rgba.size, 'white')
            gray[start-top:end-top] = np.asarray(Image.alpha_composite(white, rgba).convert('L'))
        return gray


def resize(gray, factor):
    if factor == 1:
        return gray
    interpolation = cv2.INTER_CUBIC if factor > 1 else cv2.INTER_AREA
    return cv2.resize(gray, None, fx=factor, fy=factor, interpolation=interpolation)


def binarize(gray, adaptive_offset=9, *, compare=True):
    threshold, otsu = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV | cv2.THRESH_OTSU)
    if not compare:
        return {'otsu': otsu}, int(threshold), None
    _, _, stats, _ = cv2.connectedComponentsWithStats(otsu)
    widths, heights = stats[1:, 2:4].T
    letters = heights[(heights >= 5) & (widths >= 0.2 * heights) & (widths <= 1.6 * heights)]
    height = int(np.median(letters)) if letters.size else max(1, gray.shape[0] // 10)
    block = 2 * height + 1
    adaptive = cv2.adaptiveThreshold(
        gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY_INV,
        block, adaptive_offset,
    )
    return {'otsu': otsu, 'adaptive': adaptive}, int(threshold), block


def clean(mask, remove_specks=False):
    if not remove_specks:
        return mask
    _, labels, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
    cleaned = mask.copy()
    cleaned[stats[:, cv2.CC_STAT_AREA][labels] == 1] = 0
    return cleaned


def process(data: Path, path: Path, config: PreprocessConfig, *, preview=None):
    data, path = Path(data), Path(path)
    if (not isinstance(config.crop_top_px, int) or config.crop_top_px < 0
            or not np.isfinite(config.scale) or config.scale <= 0
            or config.method not in ('otsu', 'adaptive')):
        raise ValueError('Invalid preprocessing crop, scale or method')
    cropped = grayscale(path, config.crop_top_px)
    processed = data / 'processed'
    processed.mkdir(parents=True, exist_ok=True)
    Image.fromarray(cropped).save(processed / f'{path.stem}_gray.png')
    gray = resize(cropped, config.scale)
    sy, sx = np.divide(gray.shape, cropped.shape)
    masks, threshold, block = binarize(gray, config.adaptive_offset,
                                       compare=preview is not None or config.method == 'adaptive')
    mask = clean(masks[config.method], config.remove_specks)
    if not 0 < cv2.countNonZero(mask) < mask.size:
        raise ValueError(f'Empty or full mask: {path.name}')
    output = processed / f'{path.stem}_binary.png'
    if not cv2.imwrite(str(output), mask):
        raise OSError(f'Cannot save {output}')
    if preview is not None:
        preview(gray, masks, threshold, block, mask)
    return {'file': output.name, 'method': config.method, 'crop_top_px': config.crop_top_px,
            'sx': float(sx), 'sy': float(sy)}
