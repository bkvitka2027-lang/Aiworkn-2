import time
from app.telemetry import log, request_id_var
from app.config import settings
from app.costs import compute_cost, estimate_usage
from app.cache import ExactCache
from app.budget import DailyBudget, BudgetExceeded
from app.providers import StubProvider
from app.prompts import PROMPT_VERSION, build_messages

cache = ExactCache(
    settings.cache_path, settings.cache_ttl_seconds, settings.cache_enabled
)
budget = DailyBudget(
    settings.budget_path, settings.budget_daily_usd, settings.budget_warn_fraction
)


def _provider():
    return StubProvider(fail_rate=0.15, slow_ms=200)


def generate_draft(*, draft_id: str, client_id: str, facts: list[str],
                   client_query: str, fresh: bool = False) -> dict:
    request_id = request_id_var.get()
    messages = build_messages(facts, client_query)
    key = ExactCache.make_key(
        provider=settings.llm_provider,
        model=settings.llm_model,
        prompt_version=PROMPT_VERSION,
        messages=messages,
        temperature=0.2,
        max_tokens=400,
    )

    if not fresh:
        cached = cache.get(key)
        if cached is not None:
            log.info("draft.cache_hit", extra={
                "request_id": request_id,
                "draft_id": draft_id,
                "client_id": client_id,
                "cache_key": key[:16],
                "cached": True,
            })
            return {
                "text": cached["text"],
                "cached": True,
                "cost": 0.0,
                "usage": {
                    "prompt_tokens": 0,
                    "completion_tokens": 0,
                    "cached_tokens": 0,
                    "estimated": False,
                },
                "request_id": request_id,
                "draft_id": draft_id,
                "model": cached.get("model"),
                "prompt_version": PROMPT_VERSION,
            }

    try:
        bstate = budget.check()
        if bstate["warn"]:
            log.warning("budget.warn", extra={
                "request_id": request_id,
                "draft_id": draft_id,
                "spent": bstate["spent"],
                "limit": bstate["limit"],
            })
    except BudgetExceeded as e:
        log.error("draft.budget_exceeded", extra={
            "request_id": request_id,
            "draft_id": draft_id,
            "spent": e.spent,
            "limit": e.limit,
            "reset_at": e.reset_at,
            "status": "error",
            "kind": "budget",
        })
        raise

    attempts = 0
    last_error = None
    for attempt in range(1, 4):
        attempts = attempt
        t0 = time.time()
        try:
            res = _provider().generate(messages, settings.llm_model, 0.2, 400)
        except Exception as ex:
            res = None
            last_error = str(ex)

        duration_ms = (time.time() - t0) * 1000

        if res and res.status == "ok":
            usage = res.usage or estimate_usage(
                sum(len(m["content"]) for m in messages), len(res.text)
            )
            cost = compute_cost(usage)
            log.info("llm.attempt", extra={
                "request_id": request_id,
                "draft_id": draft_id,
                "client_id": client_id,
                "attempt": attempt,
                "provider": settings.llm_provider,
                "model": res.model_actual,
                "prompt_version": PROMPT_VERSION,
                "first_token_ms": round(res.first_token_ms, 1) if res.first_token_ms else None,
                "duration_ms": round(duration_ms, 1),
                "status": "ok",
                "kind": None,
                "fallback": False,
                "cached": False,
                "tokens": {
                    "prompt": usage.prompt_tokens,
                    "completion": usage.completion_tokens,
                    "cached": usage.cached_tokens,
                    "estimated": usage.estimated,
                },
                "cost": cost,
            })
            bstate = budget.add(cost)
            if bstate["warn"]:
                log.warning("budget.warn", extra={
                    "request_id": request_id,
                    "draft_id": draft_id,
                    "spent": bstate["spent"],
                    "limit": bstate["limit"],
                })
            cache.put(key, {"text": res.text, "model": res.model_actual})
            return {
                "text": res.text,
                "cached": False,
                "cost": cost,
                "usage": {
                    "prompt_tokens": usage.prompt_tokens,
                    "completion_tokens": usage.completion_tokens,
                    "cached_tokens": usage.cached_tokens,
                    "estimated": usage.estimated,
                },
                "request_id": request_id,
                "draft_id": draft_id,
                "model": res.model_actual,
                "prompt_version": PROMPT_VERSION,
                "attempts": attempts,
            }

        kind = res.error_kind if res else "exception"
        log.warning("llm.attempt", extra={
            "request_id": request_id,
            "draft_id": draft_id,
            "client_id": client_id,
            "attempt": attempt,
            "provider": settings.llm_provider,
            "model": settings.llm_model,
            "prompt_version": PROMPT_VERSION,
            "first_token_ms": None,
            "duration_ms": round(duration_ms, 1),
            "status": "error",
            "kind": kind,
            "fallback": False,
            "cached": False,
            "tokens": {
                "prompt": 0,
                "completion": 0,
                "cached": 0,
                "estimated": True,
            },
            "cost": 0.0,
            "error": last_error,
        })

    log.error("draft.failed", extra={
        "request_id": request_id,
        "draft_id": draft_id,
        "client_id": client_id,
        "status": "error",
        "kind": "all_attempts_failed",
        "attempts": attempts,
    })
    raise RuntimeError("all attempts failed")