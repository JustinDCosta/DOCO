"""One background thread does the slow work, a job at a time."""
import logging
import threading
import time

from . import db
from .api.scan import clear_abandoned
from .processing import pipeline

log = logging.getLogger("doco.worker")
_wake = threading.Event()
_stop = threading.Event()


def wake() -> None:
    _wake.set()


def next_document() -> int | None:
    row = db.one("SELECT id FROM documents WHERE status = 'queued' ORDER BY id LIMIT 1")
    return row["id"] if row else None


def run_once() -> bool:
    """Do one piece of work. Returns False when there was nothing to do."""
    doc_id = next_document()
    if doc_id is None:
        return False
    pipeline.process(doc_id)
    return True


def _loop() -> None:
    db.execute("UPDATE documents SET status = 'queued' WHERE status = 'processing'")
    last_tidy = 0.0
    while not _stop.is_set():
        try:
            if run_once():
                continue
            if time.time() - last_tidy > 3600:
                clear_abandoned()
                last_tidy = time.time()
        except Exception:
            log.exception("Background work failed")
        _wake.wait(3)
        _wake.clear()


def start() -> threading.Thread:
    _stop.clear()
    thread = threading.Thread(target=_loop, name="doco-worker", daemon=True)
    thread.start()
    return thread


def stop() -> None:
    _stop.set()
    _wake.set()
