import os
import time
import threading
import uuid
from dataclasses import dataclass, field
from typing import Optional, Generator

from dotenv import load_dotenv

from . import gateway
from .providers.base import Request, ProviderError
from . import drafting

load_dotenv()

MAX_CONCURRENT = int(os.getenv("LLM_MAX_CONCURRENT", "2"))
_semaphore = threading.Semaphore(MAX_CONCURRENT)
_lock = threading.Lock()
_drafts: dict[str, "Draft"] = {}
_cancel_flags: dict[str, threading.Event] = {}


@dataclass
class Draft:
    draft_id: str
    client: str
    request_id: str
    text: str = ""
    status: str = "queued"
    error: Optional[str] = None
    error_kind: Optional[str] = None
    retryable: bool = False
    attempt: int = 0
    provider: Optional[str] = None
    fallback: bool = False
    first_delta_at: Optional[float] = None
    started_at: Optional[float] = None
    finished_at: Optional[float] = None
    usage: dict = field(default_factory=dict)
    events: list[dict] = field(default_factory=list)


def _emit_event(draft: Draft, event_type: str, data: dict | None = None):
    ev = {"type": event_type, "at": time.time()}
    if data:
        ev.update(data)
    draft.events.append(ev)


def start(sample: dict, client: str) -> Draft:
    draft_id = uuid.uuid4().hex[:12]
    request_id = sample["id"]
    
    draft = Draft(
        draft_id=draft_id,
        client=client,
        request_id=request_id,
    )
    
    with _lock:
        _drafts[draft_id] = draft
        _cancel_flags[draft_id] = threading.Event()
    
    _emit_event(draft, "queued", {"draft_id": draft_id})
    
    thread = threading.Thread(target=_run_job, args=(draft, sample), daemon=True)
    thread.start()
    
    return draft


def _run_job(draft: Draft, sample: dict):
    _semaphore.acquire()
    cancel_flag = _cancel_flags.get(draft.draft_id)
    
    try:
        if cancel_flag and cancel_flag.is_set():
            _finalize_cancelled(draft)
            return
        
        draft.status = "running"
        draft.started_at = time.time()
        _emit_event(draft, "started")
        
        req = drafting.build_request(sample)
        
        def on_delta(text: str):
            if draft.first_delta_at is None:
                draft.first_delta_at = time.time()
            draft.text += text
            _emit_event(draft, "delta", {"text": text})
        
        def on_status(status: dict):
            draft.attempt = status.get("attempt", 0)
            draft.provider = status.get("provider")
            draft.fallback = status.get("fallback", False)
            _emit_event(draft, "status", status)
        
        def is_cancelled() -> bool:
            return cancel_flag.is_set() if cancel_flag else False
        
        try:
            result = gateway.generate(req, on_delta, on_status, is_cancelled)
            draft.status = "done"
            draft.finished_at = time.time()
            draft.usage = result.usage
            
            warnings = drafting.check(draft.text, sample)
            
            _emit_event(draft, "done", {
                "text": draft.text,
                "warnings": warnings,
                "provider": result.provider,
                "model": result.model,
                "usage": result.usage,
                "attempts": draft.attempt,
            })
            
        except ProviderError as e:
            if e.kind == "cancelled":
                _finalize_cancelled(draft)
            else:
                draft.status = "error"
                draft.error = e.message
                draft.error_kind = e.kind
                draft.retryable = e.retryable
                draft.finished_at = time.time()
                _emit_event(draft, "error", {
                    "kind": e.kind,
                    "message": e.message,
                    "retryable": e.retryable,
                })
    
    except Exception as e:
        draft.status = "error"
        draft.error = str(e)
        draft.error_kind = "unknown"
        draft.finished_at = time.time()
        _emit_event(draft, "error", {"kind": "unknown", "message": str(e)})
    finally:
        _semaphore.release()


def _finalize_cancelled(draft: Draft):
    draft.status = "cancelled"
    draft.finished_at = time.time()
    _emit_event(draft, "cancelled")


def cancel(draft_id: str) -> bool:
    with _lock:
        draft = _drafts.get(draft_id)
        if not draft:
            return False
        if draft.status in ("done", "error", "cancelled"):
            return False
        
        flag = _cancel_flags.get(draft_id)
        if flag:
            flag.set()
        return True


def get(draft_id: str) -> Draft | None:
    with _lock:
        return _drafts.get(draft_id)


def list_drafts() -> list[Draft]:
    with _lock:
        return list(_drafts.values())


def subscribe(draft_id: str, since: int = 0) -> Generator[dict, None, None]:
    draft = get(draft_id)
    if not draft:
        return

    idx = since
    while True:
        draft = get(draft_id)
        if not draft:
            break

        events = draft.events
        while idx < len(events):
            ev = events[idx]
            yield {
                "id": str(idx),
                "event": ev.get("type", "message"),
                "data": ev,
            }
            idx += 1

        if draft.status in ("done", "error", "cancelled"):
            break

        time.sleep(0.1)