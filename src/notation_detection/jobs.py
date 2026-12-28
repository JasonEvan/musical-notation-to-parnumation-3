"""Filesystem jobs: one writer per UUID, atomic status snapshots for readers."""

from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from .storage import save


STAGES = ('input', 'preprocessing', 'detection', 'ocr', 'alignment', 'interpretation',
          'encoding', 'layout', 'pptx')


class ConversionJob:
    def __init__(self, root, image, template, on_progress):
        self.folder = Path(root) / uuid4().hex
        self.folder.mkdir(parents=True)
        self.on_progress = on_progress
        self.source = self.folder / 'input' / image
        self.status = dict(id=self.folder.name, image=image, template=template,
                           started_at=datetime.now(timezone.utc).isoformat(),
                           state='running', needs_review=None, error=None)

    def _publish(self):
        self.status['updated_at'] = datetime.now(timezone.utc).isoformat()
        pending = self.folder / '.status.tmp'
        save(pending, self.status)
        pending.replace(self.folder / 'status.json')
        if self.on_progress:
            self.on_progress(self.status.copy())

    def queue(self):
        self.status.update(state='queued', stage='input', percent=0)
        self._publish()

    def stage(self, name):
        self.status.update(stage=name, percent=100 * STAGES.index(name) // len(STAGES))
        self._publish()

    def __enter__(self):
        self.status['state'] = 'running'
        self.stage('input')
        return self

    def __exit__(self, exc_type, error, traceback):
        if error is None:
            self.status.update(state='completed', percent=100, output='output/notation.pptx')
        else:
            self.status.update(state='failed', error=dict(type=exc_type.__name__,
                                                         message=str(error) or exc_type.__name__))
        self._publish()
