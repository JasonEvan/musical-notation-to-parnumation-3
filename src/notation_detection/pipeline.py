"""Convert one score without notebook state, evaluation labels or PowerPoint."""

from dataclasses import dataclass, field
from functools import cached_property
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory

from . import curves, digits, dots, lines, lyric_alignment, lyrics, preprocessing, refinement, segmentation, triplets
from .fonts import font_paths, measure_fonts
from .jobs import ConversionJob
from .ocr import get_model
from .parnumation import encode_score
from .pptx_audit import audit_pptx
from .pptx_export import export_pptx
from .preprocessing import PreprocessConfig
from .storage import load, save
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
        return self.compose()[1]

    def compose(self, *, output=None, stage=None):
        """Encode and reflow the current score once, optionally keeping intermediate codes."""
        compact = self.encode()
        if output is not None:
            save(output / 'parnumation.json', compact)
            (output / 'parnumation.txt').write_text(
                ''.join(line['code'] + '\n' for line in compact['lines']), encoding='utf-8')
        if stage:
            stage('layout')
        layout = layout_template(self.notation, compact, self._metrics, self._profile)
        layout['native_slot_pt'] = self._native_slot_pt
        return compact, layout

    def publish(self, layout, output):
        """Publish the layout and its audited deck, never a partial presentation."""
        save(output / 'layout.json', layout)
        with TemporaryDirectory(dir=output) as staging:
            deck = self._export(layout, Path(staging) / 'notation.pptx')
            deck.replace(output / deck.name)

    def export_pptx(self, destination):
        """Recompute from the current notation, then verify the editable slide objects."""
        return self._export(self.layout(), destination)

    def _export(self, layout, destination):
        layouts = [layout]
        path = Path(destination)
        path.parent.mkdir(parents=True, exist_ok=True)
        export_pptx(layouts, self._metrics, path)
        audit_pptx(path, layouts, self._metrics)
        return path


class NotationPipeline:
    """Reuse one instance for sequential images. Each call has a private workspace."""

    def __init__(self, assets=None):
        self.assets = Path(assets) if assets is not None else Path(__file__).resolve().parents[2] / 'assets'

    @cached_property
    def bank(self):
        return digits.load_bank(self.assets / 'recognition/digits.npz')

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

    def from_notation(self, notation, template='mazmur'):
        """Resume at Step 8B with the original coordinates, without loading OCR."""
        profile, native = self._template(template)
        return ConversionResult(notation, self.metrics, profile, native)

    def process(self, image_path, template='mazmur', *, config: PreprocessConfig | None = None):
        with TemporaryDirectory(prefix='notation-') as workspace:
            return self._process(Path(workspace), image_path, template, config)

    def convert(self, image_path, template='mazmur', *, config: PreprocessConfig | None = None,
                jobs_dir='data/jobs', on_progress=None) -> Path:
        """Persist one conversion and return its job folder. Failures are recorded and re-raised."""
        path = Path(image_path)
        job = ConversionJob(jobs_dir, path.name, template, on_progress)
        return self.run_job(job, config=config, original=path)

    def run_job(self, job: ConversionJob, *, config=None, original=None) -> Path:
        """Process an existing upload or copy a local source inside the tracked input stage."""
        with job:
            if original is not None:
                job.source.parent.mkdir()
                copyfile(original, job.source)
            result = self._process(job.folder, job.source, job.status['template'], config, stage=job.stage)
            job.status['needs_review'] = result.notation['needs_review']
            job.stage('encoding')
            output = job.folder / 'output'
            _, layout = result.compose(output=output, stage=job.stage)
            job.status.update(needs_review=layout['needs_review'], slides=len(layout['slides']))
            job.stage('pptx')
            result.publish(layout, output)
        return job.folder

    def _process(self, data, image_path, template, config, *, stage=None):
        path = Path(image_path)
        if path.stem in ('.', '..'):
            raise ValueError('Nama berkas gambar tidak valid.')
        source, crop = digits.reference_info(self.bank, path)
        if config is None:
            config = PreprocessConfig(crop_top_px=crop)
        profile, native = self._template(template)
        if stage:
            stage('preprocessing')
        transform = preprocessing.process(data, path, config)
        if stage:
            stage('detection')
        layout = segmentation.segment(data, transform, image_name=path.name)
        if not layout['lines']:
            raise ValueError(f'Tidak ada baris notasi pada {path.name}.')
        for line in layout['lines']:
            lines.detect_row(data, layout, line)
            dots.process_row(data, layout, line)
        if stage:
            stage('ocr')
        model = get_model()
        digits.process(data, layout, model, self.bank, exclude_source=source)
        lyrics.process(data, layout, model)
        if stage:
            stage('alignment')
        lyric_alignment.process(data, layout)
        if stage:
            stage('interpretation')
        curves.process(data, layout)
        triplets.process(data, layout, model)
        notation = refinement.process(data, layout)
        return ConversionResult(notation, self.metrics, profile, native)
