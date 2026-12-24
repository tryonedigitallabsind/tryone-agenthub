"""Background worker threads. The database is the queue, so queued tasks survive a restart."""
import logging
import threading

from sqlalchemy import select, update

from . import engine
from .db import Session
from .models import Task

log = logging.getLogger("agenthub.worker")
_stop = threading.Event()
_wake = threading.Event()
_threads: list[threading.Thread] = []


def claim(db) -> Task | None:
    task_id = db.scalar(select(Task.id).where(Task.status == "queued").order_by(Task.id).limit(1))
    if task_id is None:
        return None
    # Only one worker can move a task from queued to running.
    claimed = db.execute(update(Task).where(Task.id == task_id, Task.status == "queued").values(status="running"))
    db.commit()
    return db.get(Task, task_id, populate_existing=True) if claimed.rowcount == 1 else None


def run_once() -> bool:
    with Session() as db:
        task = claim(db)
        if task is None:
            return False
        engine.execute(db, task)
        return True


def _loop() -> None:
    while not _stop.is_set():
        try:
            if run_once():
                continue
        except Exception:
            log.exception("Worker error")
        _wake.wait(0.5)
        _wake.clear()


def wake() -> None:
    _wake.set()


def start(count: int) -> None:
    _stop.clear()
    with Session() as db:  # tasks interrupted by a restart go back in the queue
        db.execute(update(Task).where(Task.status == "running").values(status="queued"))
        db.commit()
    for number in range(count):
        thread = threading.Thread(target=_loop, daemon=True, name=f"agenthub-worker-{number}")
        thread.start()
        _threads.append(thread)


def stop() -> None:
    _stop.set()
    _wake.set()
    for thread in _threads:
        thread.join(timeout=5)
    _threads.clear()
