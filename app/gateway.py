import os
import time
import random
from typing import Callable

from dotenv import load_dotenv

from .providers.base import Provider, Request, Result, ProviderError
from .providers.mock import MockProvider
from .providers.openai_compat import OpenAICompatProvider

load_dotenv()

PROVIDER = os.getenv("LLM_PROVIDER", "openai")
FALLBACK = os.getenv("LLM_FALLBACK", "none")

TIMEOUT = float(os.getenv("LLM_TIMEOUT", "20"))
IDLE_TIMEOUT = float(os.getenv("LLM_IDLE_TIMEOUT", "8"))
TOTAL_TIMEOUT = float(os.getenv("LLM_TOTAL_TIMEOUT", "45"))
MAX_ATTEMPTS = int(os.getenv("LLM_MAX_ATTEMPTS", "3"))
BACKOFF_BASE = float(os.getenv("LLM_BACKOFF_BASE", "0.5"))
BACKOFF_MAX = float(os.getenv("LLM_BACKOFF_MAX", "8"))
MAX_CONCURRENT = int(os.getenv("LLM_MAX_CONCURRENT", "2"))


def settings() -> dict:
    return {
        "provider": PROVIDER,
        "fallback": FALLBACK,
        "model": os.getenv("LLM_MODEL"),
        "timeout": TIMEOUT,
        "idle_timeout": IDLE_TIMEOUT,
        "total_timeout": TOTAL_TIMEOUT,
        "max_attempts": MAX_ATTEMPTS,
        "max_concurrent": MAX_CONCURRENT,
    }


def make_provider(name: str) -> Provider:
    if name == "mock":
        return MockProvider()
    elif name == "openai":
        return OpenAICompatProvider()
    else:
        return OpenAICompatProvider()


def _backoff(attempt: int, retry_after: float | None = None) -> float:
    if retry_after is not None:
        return retry_after
    delay = min(BACKOFF_MAX, BACKOFF_BASE * (2 ** attempt))
    return delay * random.uniform(0.5, 1.5)


def generate(request: Request, on_delta: Callable[[str], None],
             on_status: Callable[[dict], None], is_cancelled: Callable[[], bool]) -> Result:
    
    start_time = time.time()
    primary = make_provider(PROVIDER)
    fallback_provider = make_provider(FALLBACK) if FALLBACK and FALLBACK != "none" else None

    providers = [(primary, False)]
    if fallback_provider:
        providers.append((fallback_provider, True))

    last_error = None

    for provider, is_fallback in providers:
        for attempt in range(MAX_ATTEMPTS):
            if is_cancelled():
                raise ProviderError(kind="cancelled", message="Скасовано", retryable=False)

            elapsed = time.time() - start_time
            if elapsed > TOTAL_TIMEOUT:
                raise ProviderError(kind="timeout", message="Перевищено загальний час", retryable=False)

            status = {
                "attempt": attempt + 1,
                "provider": provider.name,
                "fallback": is_fallback,
                "elapsed": round(elapsed, 1),
            }
            on_status(status)

            try:
                for chunk in provider.stream(request):
                    if is_cancelled():
                        raise ProviderError(kind="cancelled", message="Скасовано", retryable=False)
                    on_delta(chunk.text)

                return Result(
                    text="", 
                    model=provider.model,
                    provider=provider.name,
                    usage={},
                    finish_reason="stop"
                )

            except ProviderError as e:
                last_error = e
                if not e.retryable:
                    raise e

                if attempt < MAX_ATTEMPTS - 1:
                    delay = _backoff(attempt, e.retry_after)
                    if time.time() - start_time + delay > TOTAL_TIMEOUT:
                        raise ProviderError(kind="timeout", message="Бюджет часу вичерпано", retryable=False)
                    time.sleep(delay)
                else:
                    break

    if last_error:
        raise last_error
    raise ProviderError(kind="unknown", message="Невідома помилка", retryable=False)