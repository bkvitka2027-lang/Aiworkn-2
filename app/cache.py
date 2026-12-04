import hashlib
import json
import os
import time
import threading


class ExactCache:
    def __init__(self, path: str, ttl: int, enabled: bool = True):
        self.path = path
        self.ttl = ttl
        self.enabled = enabled
        self._lock = threading.Lock()
        self._data: dict[str, dict] = {}
        self._load()

    def _load(self):
        if os.path.exists(self.path):
            try:
                with open(self.path, encoding="utf-8") as f:
                    self._data = json.load(f)
            except Exception:
                self._data = {}

    def _save(self):
        os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self._data, f, ensure_ascii=False)
        os.replace(tmp, self.path)

    @staticmethod
    def make_key(*, provider, model, prompt_version, messages, temperature, max_tokens) -> str:
        payload = {
            "provider": provider,
            "model": model,
            "prompt_version": prompt_version,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        canonical = json.dumps(payload, sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    def get(self, key: str):
        if not self.enabled:
            return None
        with self._lock:
            rec = self._data.get(key)
            if not rec:
                return None
            if time.time() > rec["expires_at"]:
                del self._data[key]
                self._save()
                return None
            return rec["value"]

    def put(self, key: str, value: dict):
        if not self.enabled:
            return
        with self._lock:
            self._data[key] = {
                "value": value,
                "expires_at": time.time() + self.ttl,
                "created_at": time.time(),
            }
            self._save()