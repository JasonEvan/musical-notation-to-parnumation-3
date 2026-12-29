"""One in-memory upload registry and one serial OCR queue per container."""

import os
from ipaddress import ip_address
from pathlib import Path

bind = '0.0.0.0:8000'
workers = 1
worker_class = 'gthread'
threads = 2
worker_tmp_dir = '/dev/shm'
timeout = 120
graceful_timeout = 30

# Gunicorn sets wsgi.url_scheme only for requests from the configured proxy.
if proxy_ip := os.environ.get('NOTARA_PROXY_IP'):
    forwarded_allow_ips = str(ip_address(proxy_ip))
    secure_scheme_headers = {'X-FORWARDED-PROTO': 'https'}


def on_starting(server):
    model = Path(os.environ['NOTARA_MODEL_DIR'])
    formats = ('inference.onnx',) if os.getenv('NOTARA_OCR_BACKEND') == 'onnx' else ('inference.json', 'inference.pdiparams')
    files = [model / name for name in ('inference.yml', *formats)]
    files.append(Path(os.environ['ARIAL_TTF']))
    for path in files:
        if not path.is_file() or not os.access(path, os.R_OK):
            raise RuntimeError(f'Berkas produksi tidak dapat dibaca: {path}')
