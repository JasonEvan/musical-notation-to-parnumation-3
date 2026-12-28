"""Short-lived web uploads, separate from persistent CLI output."""

from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock, Timer
from time import monotonic
from weakref import finalize


IDLE_SECONDS = 30 * 60


class Upload:
    def __init__(self, parent):
        directory = TemporaryDirectory(prefix='notara-', dir=parent)
        self.root = Path(directory.name)
        # Requests and the OCR worker may still be reading a discarded upload.
        # Remove its files only when the last of those references goes away.
        finalize(self, directory.cleanup)
        self.ids = []
        self.expires = 0
        self.timer = None

    def run(self, pipeline, job, config):
        if self.expires:
            pipeline.run_job(job, config=config)


class Uploads:
    def __init__(self):
        self._lock = Lock()
        self._active = {}

    def register(self, upload):
        with self._lock:
            upload.expires = monotonic() + IDLE_SECONDS
            for key in upload.ids:
                self._active[key] = upload
            self._schedule(upload, IDLE_SECONDS)

    def acquire(self, key):
        with self._lock:
            upload = self._active.get(key)
            if upload:
                upload.expires = monotonic() + IDLE_SECONDS
            return upload

    def _schedule(self, upload, delay):
        timer = Timer(delay, self._expire, args=(upload.ids[0],))
        upload.timer = timer
        timer.daemon = True
        timer.start()

    def _expire(self, key):
        with self._lock:
            upload = self._active.get(key)
            if upload:
                remaining = upload.expires - monotonic()
                if remaining > 0:
                    self._schedule(upload, remaining)
                else:
                    self._remove(upload)

    def discard(self, key):
        with self._lock:
            upload = self._active.get(key)
            if upload:
                self._remove(upload)

    def _remove(self, upload):
        upload.expires = 0
        upload.timer.cancel()
        for key in upload.ids:
            del self._active[key]
