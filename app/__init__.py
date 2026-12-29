import os
from concurrent.futures import ThreadPoolExecutor

from flask import Flask

from notation_detection.pipeline import NotationPipeline
from .routes import web
from .editor import editor
from .uploads import Uploads


def create_app(config=None):
    app = Flask(__name__)
    app.config.from_mapping(
        UPLOAD_TEMP_DIR=None,
        TRUSTED_HOSTS=['localhost', '127.0.0.1'],
        MAX_CONTENT_LENGTH=51 * 1024 * 1024,
        MAX_FORM_PARTS=12,
    )
    if host := os.environ.get('NOTARA_HOST'):
        app.config['TRUSTED_HOSTS'].append(host)
    if config:
        app.config.update(config)
    app.extensions['uploads'] = Uploads()
    app.extensions['pipeline'] = NotationPipeline()
    app.extensions['executor'] = ThreadPoolExecutor(max_workers=1, thread_name_prefix='notation')
    app.register_blueprint(web)
    app.register_blueprint(editor)

    @app.errorhandler(413)
    def too_large(error):
        return {'error': 'Maksimal 10 gambar dan 50 MB per unggahan.'}, 413

    return app
