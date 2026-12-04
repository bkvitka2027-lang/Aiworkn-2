import json
import os
import threading
from datetime import datetime, timezone, timedelta


class BudgetExceeded(Exception):
    def __init__(self, spent: float, limit: float, reset_at: str):
        self.spent = spent
        self.limit = limit
        self.reset_at = reset_at
        super().__init__(
            f"Daily budget exceeded: {spent:.4f}/{limit:.2f} USD, resets at {reset_at}"
        )


class DailyBudget:
    def __init__(self, path: str, limit: float, warn_fraction: float):
        self.path = path
        self.limit = limit
        self.warn_fraction = warn_fraction
        self._lock = threading.Lock()
        self._date, self._spent = self._load()
        self._warned = False

    def _today(self) -> str:
        return datetime.now(timezone.utc).strftime("%Y-%m-%d")

    def _load(self):
        if os.path.exists(self.path):
            try:
                with open(self.path, encoding="utf-8") as f:
                    d = json.load(f)
                return d.get("date", ""), float(d.get("spent", 0.0))
            except Exception:
                pass
        return "", 0.0

    def _save(self):
        os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"date": self._date, "spent": self._spent}, f)
        os.replace(tmp, self.path)

    def _rollover(self):
        today = self._today()
        if self._date != today:
            self._date = today
            self._spent = 0.0
            self._warned = False
            self._save()

    def check(self) -> dict:
        with self._lock:
            self._rollover()
            remaining = self.limit - self._spent
            if self._spent >= self.limit:
                reset_at = (
                    datetime.now(timezone.utc) + timedelta(days=1)
                ).strftime("%Y-%m-%dT00:00:00Z")
                raise BudgetExceeded(self._spent, self.limit, reset_at)
            return {
                "spent": round(self._spent, 6),
                "limit": self.limit,
                "remaining": round(remaining, 6),
                "warn": self._spent >= self.limit * self.warn_fraction,
            }

    def add(self, cost: float) -> dict:
        with self._lock:
            self._rollover()
            self._spent += cost
            self._save()
            warn_now = (
                self._spent >= self.limit * self.warn_fraction and not self._warned
            )
            if warn_now:
                self._warned = True
            return {
                "spent": round(self._spent, 6),
                "limit": self.limit,
                "remaining": round(self.limit - self._spent, 6),
                "warn": warn_now,
            }