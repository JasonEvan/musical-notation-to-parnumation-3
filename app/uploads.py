"""Short-lived web uploads, separate from persistent CLI output."""

from collections import OrderedDict, deque
from math import ceil
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock, Timer
from time import monotonic
from weakref import finalize


IDLE_SECONDS = 30 * 60
LIFETIME_SECONDS = 2 * 60 * 60
UPLOADS_PER_MINUTE = 4


class Upload:
    def __init__(self, parent):
        directory = TemporaryDirectory(prefix='notara-', dir=parent)
        self.root = Path(directory.name)
        # Requests and the OCR worker may still be reading a discarded upload.
        # Remove its files only when the last of those references goes away.
        finalize(self, directory.cleanup)
        self.ids = []
        self.deadline = monotonic() + LIFETIME_SECONDS
        self.expires = 0
        self.timer = None

    def run(self, pipeline, job, config):
        if self.expires:
            pipeline.run_job(job, config=config)


class Uploads:
    def __init__(self, max_pending, max_active):
        self._lock = Lock()
        self._active = {}
        self._pending = 0
        self._max_pending = max_pending
        self._max_active = max_active
        self._attempts = OrderedDict()

    def retry_after(self, address):
        with self._lock:
            now = monotonic()
            while self._attempts and next(iter(self._attempts.values()))[-1] <= now - 60:
                self._attempts.popitem(last=False)
            attempts = self._attempts.get(address)
            if attempts is None:
                if len(self._attempts) >= 1024:
                    return 60
                attempts = self._attempts[address] = deque()
            while attempts and attempts[0] <= now - 60:
                attempts.popleft()
            if len(attempts) >= UPLOADS_PER_MINUTE:
                return ceil(attempts[0] + 60 - now)
            attempts.append(now)
            self._attempts.move_to_end(address)
            return 0

    def _full(self, count):
        return self._pending + count > self._max_pending or len(self._active) + count > self._max_active

    def full(self, count):
        with self._lock:
            return self._full(count)

    def register(self, upload):
        with self._lock:
            count = len(upload.ids)
            # Other requests may have taken the remaining slots during validation.
            if self._full(count):
                return False
            self._pending += count
            upload.expires = monotonic() + IDLE_SECONDS
            for key in upload.ids:
                self._active[key] = upload
            self._schedule(upload, IDLE_SECONDS)
            return True

    def release(self, count=1):
        with self._lock:
            self._pending -= count

    def acquire(self, key):
        with self._lock:
            upload = self._active.get(key)
            if upload:
                now = monotonic()
                if now >= upload.expires:
                    self._remove(upload)
                    return None
                upload.expires = min(now + IDLE_SECONDS, upload.deadline)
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
