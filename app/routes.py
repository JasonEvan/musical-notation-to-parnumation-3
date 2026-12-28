from io import BytesIO
from pathlib import Path
import re

from flask import Blueprint, abort, current_app, render_template, request, send_file
from PIL import Image

from notation_detection.jobs import ConversionJob
from notation_detection.preprocessing import PreprocessConfig
from notation_detection.storage import load

web = Blueprint('web', __name__)
FORMATS = {'.png': 'PNG', '.jpg': 'JPEG', '.jpeg': 'JPEG'}
MB = 1024 * 1024


def validate(files, crop):
    if not 1 <= len(files) <= 10:
        raise ValueError('Pilih 1–10 gambar.')
    total = 0
    for file in files:
        name = file.filename or ''
        path = Path(name)
        expected = FORMATS.get(path.suffix.lower())
        if (not expected or path.name != name or path.stem in ('.', '..') or '\\' in name
                or not name.isprintable() or len(name.encode()) > 220):
            raise ValueError('Gunakan nama berkas PNG atau JPG yang valid tanpa jalur folder.')
        size = file.stream.seek(0, 2)
        file.stream.seek(0)
        if not 0 < size <= 10 * MB:
            raise ValueError(f'{name}: berkas kosong atau melebihi 10 MB.')
        total += size
        if total > 50 * MB:
            raise ValueError('Ukuran total melebihi 50 MB.')
        try:
            with Image.open(file.stream, formats=[expected]) as image:
                if image.width * image.height > 12_000_000 or getattr(image, 'is_animated', False):
                    raise ValueError(f'{name}: gunakan gambar statis maksimal 12 megapiksel.')
                if crop is not None and crop >= image.height:
                    raise ValueError(f'{name}: potongan atas harus kurang dari {image.height} px.')
                image.load()
        except (OSError, SyntaxError, Image.DecompressionBombError) as exc:
            raise ValueError(f'{name}: gambar rusak atau format tidak sesuai ekstensi.') from exc
        file.stream.seek(0)


@web.get('/')
def index():
    return render_template('index.html')


@web.before_app_request
def local_origin():
    origin = request.headers.get('Origin')
    if request.method == 'POST' and origin and origin != request.host_url.rstrip('/'):
        abort(403)


@web.post('/api/jobs')
def submit():
    files = request.files.getlist('images')
    raw = request.form.get('crop_top', '')
    if raw and not re.fullmatch(r'[0-9]{1,8}', raw):
        return {'error': 'Masukkan potongan atas dalam piksel bulat.'}, 400
    crop = int(raw) if raw else None
    try:
        validate(files, crop)
    except ValueError as error:
        return {'error': str(error)}, 400
    config = PreprocessConfig(crop_top_px=crop) if crop is not None else None
    pipeline = current_app.extensions['pipeline']
    worker = current_app.extensions['executor']
    jobs = []
    for file in files:
        job = ConversionJob(current_app.config['JOBS_DIR'], file.filename, 'mazmur', None)
        job.source.parent.mkdir()
        file.save(job.source)
        job.queue()
        jobs.append(job.status.copy())
        worker.submit(pipeline.run_job, job, config=config)
    return {'jobs': jobs}, 202


def status_file(job_id):
    if not re.fullmatch('[a-f0-9]{32}', job_id):
        abort(404)
    path = current_app.config['JOBS_DIR'] / job_id / 'status.json'
    if not path.is_file():
        abort(404)
    return path


@web.get('/api/jobs')
def history():
    ids = request.args.getlist('id')
    paths = (map(status_file, ids) if ids else current_app.config['JOBS_DIR'].glob('*/status.json'))
    jobs = []
    for path in paths:
        job = load(path)
        job['editable'] = job['state'] == 'completed' or (
            job['state'] == 'failed' and
            (path.parent / 'interpreted' / Path(job['image']).stem / 'notation.json').is_file())
        jobs.append(job)
    jobs.sort(key=lambda job: job['started_at'], reverse=True)
    return {'jobs': jobs}, 200, {'Cache-Control': 'no-store'}


def score_path(folder, job):
    if job.get('revision'):
        return (folder / job['output']).with_name('notation.json')
    return folder / 'interpreted' / Path(job['image']).stem / 'notation.json'


def _completed(job_id):
    path = status_file(job_id)
    job = load(path)
    if job['state'] != 'completed':
        abort(409)
    # Resolve the revision once. An editor save may publish another one during export.
    return path.parent, job


@web.get('/api/jobs/<job_id>/<any(pptx,txt,json,score):kind>')
def download(job_id, kind):
    folder, job = _completed(job_id)
    stem = Path(job['image']).stem
    deck = folder / job['output']
    if kind == 'score':
        path, name = score_path(folder, job), f'{stem}.notation.json'
    elif kind == 'pptx':
        path, name = deck, f'{stem}.pptx'
    else:
        path = deck.with_name(f'parnumation.{kind}')
        name = f'{stem}.parnumation.{kind}'
    if not path.is_file():
        abort(404)
    return send_file(path, as_attachment=True, download_name=name, max_age=0)


@web.post('/api/exports/pptx')
def combine_pptx():
    data = request.get_json(silent=True)
    ids = data.get('ids') if isinstance(data, dict) else None
    if (not isinstance(ids, list) or not 2 <= len(ids) <= 10
            or not all(isinstance(key, str) for key in ids) or len(set(ids)) != len(ids)):
        return {'error': 'Pilih 2–10 pekerjaan berbeda untuk digabungkan.'}, 400

    layouts = []
    for key in ids:
        folder, job = _completed(key)
        if job['template'] != 'mazmur':
            return {'error': 'Semua pekerjaan harus memakai template Mazmur.'}, 422
        path = (folder / job['output']).with_name('layout.json')
        if not path.is_file():
            return {'error': f"Tata letak {job['image']} tidak ditemukan."}, 404
        layouts.append(load(path))

    deck = BytesIO()
    try:
        current_app.extensions['pipeline'].export_combined(layouts, deck)
    except ValueError as error:
        return {'error': str(error)}, 422
    except AssertionError:
        return {'error': 'PPTX gabungan tidak lolos audit slide.'}, 422
    deck.seek(0)
    return send_file(deck, as_attachment=True, download_name='Mazmur-gabungan.pptx')
