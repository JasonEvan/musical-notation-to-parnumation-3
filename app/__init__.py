import os
from concurrent.futures import ThreadPoolExecutor

from flask import Flask, request

from notation_detection.pipeline import NotationPipeline
from .routes import web
from .editor import editor
from .uploads import Uploads


def create_app(config=None):
    app = Flask(__name__)
    app.config.from_mapping(
        UPLOAD_TEMP_DIR=None,
        PUBLIC_HOST=os.getenv('NOTARA_HOST'),
        PROXY_IP=os.getenv('NOTARA_PROXY_IP'),
        MAX_PENDING_IMAGES=16,
        MAX_ACTIVE_IMAGES=32,
        TRUSTED_HOSTS=['localhost', '127.0.0.1'],
        MAX_CONTENT_LENGTH=51 * 1024 * 1024,
        MAX_FORM_PARTS=12,
    )
    if config:
        app.config.update(config)
    if host := app.config['PUBLIC_HOST']:
        app.config['TRUSTED_HOSTS'].append(host)
    app.extensions['uploads'] = Uploads(app.config['MAX_PENDING_IMAGES'], app.config['MAX_ACTIVE_IMAGES'])
    app.extensions['pipeline'] = NotationPipeline()
    app.extensions['executor'] = ThreadPoolExecutor(max_workers=1, thread_name_prefix='notation')
    app.register_blueprint(web)
    app.register_blueprint(editor)

    @app.errorhandler(413)
    def too_large(error):
        if request.endpoint != 'web.submit':
            return {'error': 'Ukuran permintaan terlalu besar. Maksimal 1 MiB.'}, 413
        return {'error': 'Maksimal 10 gambar dan 50 MB per unggahan.'}, 413

    return app
