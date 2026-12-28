"""Convert one score without notebook state, evaluation labels or PowerPoint."""

from dataclasses import dataclass, field
from functools import cached_property
from pathlib import Path
from tempfile import TemporaryDirectory

from . import curves, digits, dots, lines, lyric_alignment, lyrics, preprocessing, refinement, segmentation, triplets
from .fonts import font_paths, measure_fonts
from .ocr import get_model
from .parnumation import encode_score
from .pptx_audit import audit_pptx
from .pptx_export import export_pptx
from .preprocessing import PreprocessConfig
from .storage import load
from .template_layout import layout_template


@dataclass
class ConversionResult:
    """A score and the resources needed to lay it out after the workspace closes."""

    notation: dict
    _metrics: dict = field(repr=False)
    _profile: dict = field(repr=False)
    _native_slot_pt: float

    def encode(self):
        return encode_score(self.notation)

    def layout(self):
        layout = layout_template(self.notation, self.encode(), self._metrics, self._profile)
        layout['native_slot_pt'] = self._native_slot_pt
        return layout

    def export_pptx(self, destination):
        """Recompute from the current notation, then verify the editable slide objects."""
        layouts = [self.layout()]
        path = Path(destination)
        path.parent.mkdir(parents=True, exist_ok=True)
        export_pptx(layouts, self._metrics, path)
        audit_pptx(path, layouts, self._metrics)
        return path


class NotationPipeline:
    """Reuse one instance for sequential images. Each call has a private workspace."""

    def __init__(self, assets=None):
        self.assets = Path(assets) if assets is not None else Path(__file__).resolve().parents[2] / 'assets'
        self.bank = digits.load_bank(self.assets / 'recognition/digits.npz')

    @cached_property
    def metrics(self):
        return measure_fonts(font_paths(self.assets))

    def _template(self, name):
        if not name.isidentifier():
            raise ValueError(f'Nama template tidak valid: {name}')
        folder = self.assets / 'templates'
        profile = load(folder / f'{name}.json')
        calibration = load(folder / f'{name}.calibration.json')
        font = self.metrics['fonts']['notation']
        if (calibration['font'] != font['name'] or calibration['version'] != font['version']
                or calibration['size_pt'] != self.metrics['size_pt']
                or calibration['slot_pt'] != font['glyphs']['5']['advance_pt']):
            raise ValueError(f'Kalibrasi {name} tidak sesuai dengan font. Jalankan ulang 10E.')
        return profile, calibration['native_slot_pt']

    def process(self, image_path, template='mazmur', *, config: PreprocessConfig | None = None):
        path = Path(image_path)
        if path.stem in ('.', '..'):
            raise ValueError('Nama berkas gambar tidak valid.')
        source, crop = digits.reference_info(self.bank, path)
        if config is None:
            config = PreprocessConfig(crop_top_px=crop)
        profile, native = self._template(template)
        with TemporaryDirectory(prefix='notation-') as workspace:
            data = Path(workspace)
            transform = preprocessing.process(data, path, config)
            layout = segmentation.segment(data, transform)
            if not layout['lines']:
                raise ValueError(f'Tidak ada baris notasi pada {path.name}.')
            for line in layout['lines']:
                lines.detect_row(data, layout, line)
                dots.process_row(data, layout, line)
            model = get_model()
            digits.process(data, layout, model, self.bank, exclude_source=source)
            lyrics.process(data, layout, model)
            lyric_alignment.process(data, layout)
            curves.process(data, layout)
            triplets.process(data, layout, model)
            notation = refinement.process(data, layout)
        notation['image'] = path.name
        return ConversionResult(notation, self.metrics, profile, native)
