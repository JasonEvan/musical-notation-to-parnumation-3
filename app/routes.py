from io import BytesIO
from pathlib import Path
import re

from flask import Blueprint, abort, current_app, g, render_template, request, send_file
from PIL import Image

from notation_detection.jobs import ConversionJob
from notation_detection.preprocessing import PreprocessConfig
from notation_detection.storage import load
from .uploads import Upload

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
    if request.method == 'POST' and request.endpoint != 'web.submit':
        request.max_content_length = MB


def _busy():
    return {'error': 'Kapasitas konversi penuh. Coba lagi nanti atau kurangi jumlah gambar.'}, 503, {'Retry-After': '15'}


@web.post('/api/jobs')
def submit():
    uploads = current_app.extensions['uploads']
    if current_app.config['PUBLIC_HOST']:
        address = request.remote_addr
        if address and address == current_app.config['PROXY_IP'] and request.access_route:
            # Traefik appends its immediate client; never trust a client-supplied prefix.
            address = request.access_route[-1]
        delay = uploads.retry_after(address)
        if delay:
            return {'error': f'Terlalu banyak unggahan. Coba lagi dalam {delay} detik.'}, 429, {'Retry-After': str(delay)}
    files = request.files.getlist('images')
    if 1 <= len(files) <= 10 and uploads.full(len(files)):
        return _busy()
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
    upload = Upload(current_app.config['UPLOAD_TEMP_DIR'])
    jobs = []
    for file in files:
        job = ConversionJob(upload.root, file.filename, 'mazmur', None)
        job.source.parent.mkdir()
        file.save(job.source)
        job.queue()
        upload.ids.append(job.folder.name)
        jobs.append(job)
    if not uploads.register(upload):
        return _busy()
    queued = [job.status.copy() for job in jobs]
    for index, job in enumerate(jobs):
        try:
            future = worker.submit(upload.run, pipeline, job, config)
        except RuntimeError:
            uploads.discard(upload.ids[0])
            uploads.release(len(jobs) - index)
            raise
        future.add_done_callback(lambda _: uploads.release())
    return {'jobs': queued}, 202


@web.post('/api/jobs/<job_id>/discard')
def discard(job_id):
    current_app.extensions['uploads'].discard(job_id)
    return '', 204


@web.after_app_request
def prevent_storage(response):
    if request.path.startswith(('/api/', '/jobs/')):
        response.cache_control.no_store = True
    return response


def status_file(job_id):
    upload = current_app.extensions['uploads'].acquire(job_id)
    if upload is None:
        abort(404)
    g.setdefault('uploads', set()).add(upload)
    return upload.root / job_id / 'status.json'


@web.get('/api/jobs')
def statuses():
    jobs = []
    ids = request.args.getlist('id')
    if len(ids) > current_app.config['MAX_ACTIVE_IMAGES']:
        return {'error': 'Terlalu banyak ID pekerjaan.'}, 400
    for job_id in ids:
        path = status_file(job_id)
        job = load(path)
        job['editable'] = job['state'] == 'completed' or (
            job['state'] == 'failed' and
            (path.parent / 'interpreted' / Path(job['image']).stem / 'notation.json').is_file())
        jobs.append(job)
    return {'jobs': jobs}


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
