"""Edit an interpreted score without changing the original OCR artifacts."""

from base64 import b64encode
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock

from flask import Blueprint, abort, current_app, render_template, request, send_file
from PIL import Image

from notation_detection.editing import apply_edits, editor_lines
from notation_detection.jobs import publish_status
from notation_detection.preview import SlidePreview
from notation_detection.storage import load, save
from .routes import status_file

editor = Blueprint('editor', __name__)
_publication = Lock()


def _score(job_id):
    path = status_file(job_id)
    job = load(path)
    folder = path.parent
    if job['state'] not in ('completed', 'failed'):
        abort(409)
    if job.get('revision'):
        score = (folder / job['output']).with_name('notation.json')
    else:
        score = folder / 'interpreted' / Path(job['image']).stem / 'notation.json'
    if not score.is_file():
        abort(404)
    return folder, job, score


@editor.get('/jobs/<job_id>/edit')
def edit_page(job_id):
    _score(job_id)
    return render_template('editor.html', job_id=job_id)


@editor.get('/api/jobs/<job_id>/source')
def source_image(job_id):
    folder, job, _ = _score(job_id)
    source = folder / 'input' / job['image']
    with Image.open(source) as image:
        if image.format in ('JPEG', 'PNG'):
            return send_file(source, mimetype=image.get_format_mimetype())
        # Jobs created by the CLI can use formats the browser cannot display.
        data = BytesIO()
        image.convert('RGB').save(data, 'PNG')
    data.seek(0)
    return send_file(data, mimetype='image/png')


@editor.get('/api/jobs/<job_id>/editor')
def get_editor(job_id):
    folder, job, path = _score(job_id)
    notation = load(path)
    lines = _model(folder, job, notation)
    return dict(image=job['image'], revision=job.get('revision', 0), lines=lines,
                downloadable=job['state'] == 'completed'), 200, {'Cache-Control': 'no-store'}


def _model(folder, job, notation):
    lines = editor_lines(notation)
    # Imported pitches backed only by template matching can be valid but merit a look.
    recognized = folder / 'recognized' / Path(job['image']).stem
    for line, model in zip(notation['lines'], lines, strict=True):
        raw = load(recognized / Path(line['notation']).stem / 'digits.json')
        weak = {d['id']: d['value'] for d in raw['digits'] if d['decision'] != 'agreement'}
        for event in model['events']:
            if event['id'] in weak and event['value'] == weak[event['id']]:
                event['review'] = True
    return lines


def _render(pipeline, result, output):
    compact, layout = result.compose(output=output)
    renderer = SlidePreview(pipeline.assets, pipeline.metrics)
    slides = []
    for page in layout['slides']:
        image = renderer.render(layout, page)
        data = BytesIO()
        image.save(data, 'PNG')
        slides.append('data:image/png;base64,' + b64encode(data.getbuffer()).decode('ascii'))
    if output is not None:
        save(output / 'notation.json', result.notation)
        result.publish(layout, output)
    return dict(slides=slides, codes=[line['code'] for line in compact['lines']],
                needs_review=layout['needs_review'])


def _revision(folder, job, version, pipeline, result):
    # Rendering and PPTX audit can run concurrently; only the compare-and-swap is serialized.
    with TemporaryDirectory(dir=folder) as tmp:
        output = Path(tmp) / 'output'
        response = _render(pipeline, result, output)
        response['lines'] = _model(folder, job, result.notation)
        destination = folder / 'revisions' / str(version + 1)
        with _publication:
            if load(folder / 'status.json').get('revision', 0) != version:
                return _conflict()
            destination.parent.mkdir(exist_ok=True)
            output.rename(destination)
            job.update(revision=version + 1, state='completed', stage='pptx', percent=100,
                       slides=len(response['slides']), needs_review=response['needs_review'],
                       error=None, output=f'revisions/{version + 1}/notation.pptx')
            try:
                publish_status(folder, job)
            except OSError:
                destination.rename(output)
                raise
    return dict(response, revision=version + 1)


def _conflict():
    return {'error': 'Ada revisi lebih baru. Muat ulang halaman sebelum menyunting lagi.'}, 409


@editor.post('/api/jobs/<job_id>/preview', defaults={'commit': False})
@editor.post('/api/jobs/<job_id>/editor', defaults={'commit': True})
def update(job_id, commit):
    folder, job, path = _score(job_id)
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or type(data.get('revision')) is not int or not isinstance(data.get('lines'), list):
        return {'error': 'Nomor revisi dan baris partitur diperlukan.'}, 400
    version = job.get('revision', 0)
    if data['revision'] != version:
        return _conflict()
    pipeline = current_app.extensions['pipeline']
    try:
        notation = apply_edits(load(path), data['lines'])
        glyphs = pipeline.metrics['fonts']['lyrics']['glyphs']
        for line in notation['lines']:
            for verse in line['lyrics']:
                for token in verse['tokens']:
                    for char in token['text']:
                        if char not in glyphs:
                            raise ValueError(f'Karakter {char!r} tidak tersedia di Arial.')
        result = pipeline.from_notation(notation, job['template'])
        if commit:
            return _revision(folder, job, version, pipeline, result)
        return dict(_render(pipeline, result, None), revision=version)
    except ValueError as error:
        return {'error': str(error)}, 422
    except AssertionError:
        return {'error': 'PPTX tidak lolos audit. Periksa kembali not dan lirik.'}, 422
