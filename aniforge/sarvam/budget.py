"""The spending guard. Every paid request reserves its cost here before it is sent.

One line of JSON per event in local/ledger.jsonl. 1 credit is 1 rupee on Sarvam's price page.
We found no documented way to read the real balance, so compare this log with the dashboard each day.
"""

import json
import os
import threading
import time
import uuid
from contextlib import contextmanager

from .. import config

LIMIT = 700.0  # of 1,000 credits. The other 300 are kept for final retakes.
FILM_RESERVE = 100.0  # kept back for the film's own lines until they are made


class BudgetError(RuntimeError):
    pass


class Ledger:
    def __init__(self, path=None, limit=LIMIT, film_reserve=FILM_RESERVE):
        self.path, self.limit, self.film_reserve = path or config.LEDGER_FILE, limit, film_reserve
        self._thread_lock = threading.Lock()

    @contextmanager
    def _locked(self):
        """The app and the voice test may run at the same time, so the lock is a file."""
        lock = self.path.with_suffix(".lock")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._thread_lock:
            for _ in range(100):
                try:
                    os.close(os.open(lock, os.O_CREAT | os.O_EXCL))
                    break
                except PermissionError:
                    # Windows briefly denies access while another process is deleting the lock.
                    if os.name != "nt":
                        raise
                    time.sleep(.05)
                except FileExistsError:
                    try:
                        if time.time() - lock.stat().st_mtime > 10:  # left behind by a crash
                            lock.unlink(missing_ok=True)
                    except FileNotFoundError:
                        pass
                    time.sleep(0.05)
            else:
                raise BudgetError("The spending log is busy. Try again.")
            try:
                yield
            finally:
                lock.unlink(missing_ok=True)

    def _append(self, **event):
        with open(self.path, "a", encoding="utf-8") as log:
            log.write(json.dumps({"time": round(time.time(), 3), **event}, ensure_ascii=False) + "\n")

    def entries(self):
        """One dict per request: {id, what, purpose, credits, state}."""
        requests = {}
        if self.path.exists():
            for raw in self.path.read_text(encoding="utf-8").splitlines():
                event = json.loads(raw)
                requests.setdefault(event["id"], {}).update(event)
        return list(requests.values())

    def summary(self):
        entries = self.entries()
        count = sum(e.get("unpriced_characters", 0) for e in entries if e["state"] != "released")
        rate = None
        if count:
            try:
                price = json.loads(config.PREVIEW_FILE.read_text(encoding="utf-8")).get("credits_per_1000_characters")
                if type(price) in (int, float) and 0 < price < 1e9:
                    rate = price
            except (OSError, ValueError, AttributeError):
                pass

        def cost(entry):
            if entry["credits"] is None:
                return entry["unpriced_characters"] * rate / 1000 if rate else 0
            return entry["credits"]

        spent = sum(cost(e) for e in entries if e["state"] in ("spent", "unknown"))
        waiting = sum(cost(e) for e in entries if e["state"] == "reserved")
        film = sum(cost(e) for e in entries if e["purpose"] == "film" and e["state"] != "released")
        reserve = max(0.0, self.film_reserve - film)
        return {"unpriced_characters": count if not rate else 0, "limit": self.limit, "spent": spent, "in_progress": waiting, "film_reserve": reserve,
                "requests": sum(e["state"] != "released" for e in entries),
                "available": self.limit - spent - waiting - reserve,
                "available_for_film": self.limit - spent - waiting}

    @contextmanager
    def request(self, what, credits, purpose="app", *, unpriced_characters=0):
        """Reserve, run, settle. Yields a function that records the real cost once it is known."""
        entry = uuid.uuid4().hex[:12]
        with self._locked():
            state = self.summary()
            available = state["available_for_film" if purpose == "film" else "available"]
            if credits is None:
                if type(unpriced_characters) is not int or not 1 <= unpriced_characters <= 500 or available <= 0:
                    raise BudgetError("No available budget or invalid preview character count.")
            elif credits > available:
                raise BudgetError(f"Stopped before spending. {what} needs {credits:.2f} credits and {available:.2f} are free to use.")
            self._append(id=entry, what=what, purpose=purpose, credits=credits, state="reserved", unpriced_characters=unpriced_characters)
        cost = [credits]
        try:
            yield lambda real: cost.__setitem__(0, real)
        except Exception as error:
            # A refused request (4xx) is not billed. After a timeout or a server error we cannot know, so it counts.
            status = getattr(error, "status_code", None)
            refused = status is not None and 400 <= status < 500
            with self._locked():
                self._append(id=entry, state="released" if refused else "unknown", error=type(error).__name__, status=status)
            raise
        with self._locked():
            self._append(id=entry, credits=cost[0], state="spent")
