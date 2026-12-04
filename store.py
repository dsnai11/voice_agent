"""One writer for the data store, with a cache folder in front of it (owner's design, 2026-12-04).

However many calls finish at the same moment:
  1. each save is FIRST written as a small file in the cache folder (so nothing is lost, even if the program or the PC stops);
  2. ONE writer takes those files one by one, oldest first, and writes them into the data store;
  3. a file is removed only after its data is safely in the store.
If the Excel file is open (locked), the writer waits and tries again; the other saves stay in line behind it. Files left over from a stop or crash are
written at the next start. A save that fails for any other reason is retried, then set aside in cache/failed (never silently dropped) so it cannot block the line.

This covers ONE running Ria program. Several server programs writing the same store would need a real database.
"""
import itertools
import json
import os
import threading
import time
from concurrent.futures import Future

_handlers = {}                       # operation name -> the function that really writes
_waiting = {}                        # cache file path -> the Future of the caller who is waiting for it
_folders = []                        # cache folders in use
_wake = threading.Event()
_guard = threading.Lock()
_numbers = itertools.count()
_writer = None
RETRY_LOCKED_S = 1.0                 # the store file is open somewhere: try again after this long
MAX_FAILURES = 3


def register(name: str, function) -> None:
    _handlers[name] = function


def submit(folder: str, op: str, kwargs: dict) -> Future:
    """Put one save in line. The Future gives the writer's result once it is in the store."""
    os.makedirs(folder, exist_ok=True)
    name = f"{time.time_ns():020d}_{os.getpid()}_{next(_numbers):06d}.json"
    path = os.path.join(folder, name)
    with open(path + ".part", "w", encoding="utf-8") as f:
        json.dump({"op": op, "kwargs": kwargs}, f, ensure_ascii=False, default=str)
        f.flush()
        os.fsync(f.fileno())
    future = Future()
    with _guard:
        _waiting[path] = future
        if folder not in _folders:
            _folders.append(folder)
    os.replace(path + ".part", path)                      # appears in the line only when complete
    _start()
    _wake.set()
    return future


def recover(folder: str) -> int:
    """At start-up: put what an earlier run left in the cache back in line. Returns how many."""
    try:
        left = [n for n in os.listdir(folder) if n.endswith(".json")]
    except OSError:
        return 0
    if left:
        with _guard:
            if folder not in _folders:
                _folders.append(folder)
        _start()
        _wake.set()
    return len(left)


def pending(folder: str) -> int:
    try:
        return sum(n.endswith(".json") for n in os.listdir(folder))
    except OSError:
        return 0


def _start() -> None:
    global _writer
    with _guard:
        if _writer is None or not _writer.is_alive():
            _writer = threading.Thread(target=_run, name="store-writer", daemon=True)
            _writer.start()


def _next_job():
    with _guard:
        folders = list(_folders)
    jobs = []
    for folder in folders:
        try:
            jobs += [(n, os.path.join(folder, n)) for n in os.listdir(folder) if n.endswith(".json")]
        except OSError:
            continue
    return min(jobs)[1] if jobs else None                 # names start with the time: oldest first


def _finish(path: str, result=None, error=None) -> None:
    with _guard:
        future = _waiting.pop(path, None)
    if future is not None and not future.done():
        future.set_exception(error) if error is not None else future.set_result(result)


def _run() -> None:
    failures = {}
    told_locked = False
    while True:
        path = _next_job()
        if path is None:
            _wake.wait(5)
            _wake.clear()
            continue
        try:
            with open(path, encoding="utf-8") as f:
                job = json.load(f)
            result = _handlers[job["op"]](**job["kwargs"])
        except PermissionError:                           # the data file is open (Excel): wait, keep the order
            if not told_locked:
                print("data store is locked (is the Excel file open?); saves are waiting in the cache folder", flush=True)
                told_locked = True
            time.sleep(RETRY_LOCKED_S)
            continue
        except Exception as e:
            failures[path] = failures.get(path, 0) + 1
            if failures[path] < MAX_FAILURES:
                time.sleep(0.2)
                continue
            bad = os.path.join(os.path.dirname(path), "failed")
            os.makedirs(bad, exist_ok=True)
            try:
                os.replace(path, os.path.join(bad, os.path.basename(path)))
            except OSError:
                pass
            print(f"a save could not be written and is kept in {bad}: {type(e).__name__}: {e}", flush=True)
            _finish(path, error=e)
            continue
        told_locked = False
        failures.pop(path, None)
        for _ in range(50):                               # removed only after the data is in the store
            try:
                os.remove(path)
                break
            except FileNotFoundError:
                break
            except OSError:
                time.sleep(0.1)
        _finish(path, result=result)
