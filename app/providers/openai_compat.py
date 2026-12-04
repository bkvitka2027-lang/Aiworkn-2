import os
import time
from typing import Iterator

from dotenv import load_dotenv
from openai import OpenAI, APIError, APITimeoutError, RateLimitError, APIConnectionError

from .base import Chunk, ProviderError, Request, Result

load_dotenv()

API_KEY = os.getenv("LLM_API_KEY")
BASE_URL = os.getenv("LLM_BASE_URL")
MODEL = os.getenv("LLM_MODEL", "gemini-2.5-flash")


class OpenAICompatProvider:
    name = "openai"
    model = MODEL

    def __init__(self):
        self.client = OpenAI(api_key=API_KEY, base_url=BASE_URL)

    def _map_error(self, e: Exception) -> ProviderError:
        if isinstance(e, APITimeoutError):
            return ProviderError(kind="timeout", message="Час очікування вичерпано", retryable=True)
        if isinstance(e, RateLimitError):
            retry_after = None
            if hasattr(e, "response") and e.response is not None:
                ra = e.response.headers.get("Retry-After")
                if ra:
                    retry_after = float(ra)
            return ProviderError(kind="rate_limit", message="Перевищено ліміт запитів", retryable=True, retry_after=retry_after)
        if isinstance(e, APIConnectionError):
            return ProviderError(kind="connection", message="Помилка з'єднання", retryable=True)
        if isinstance(e, APIError):
            status = getattr(e, "status_code", 500)
            if status == 401:
                return ProviderError(kind="auth", message="Помилка автентифікації", retryable=False)
            if status == 400:
                return ProviderError(kind="bad_request", message="Невірний запит", retryable=False)
            if status >= 500:
                return ProviderError(kind="unavailable", message="Сервіс недоступний", retryable=True)
        return ProviderError(kind="unknown", message=str(e), retryable=False)

    def complete(self, request: Request) -> Result:
        try:
            resp = self.client.chat.completions.create(
                model=MODEL,
                messages=request.messages,
                temperature=request.temperature,
                max_tokens=request.max_tokens,
            )
            text = resp.choices[0].message.content or ""
            return Result(
                text=text,
                model=MODEL,
                provider=self.name,
                usage={"prompt_tokens": resp.usage.prompt_tokens, "completion_tokens": resp.usage.completion_tokens},
                finish_reason=resp.choices[0].finish_reason or "stop",
            )
        except Exception as e:
            raise self._map_error(e)

    def stream(self, request: Request) -> Iterator[Chunk]:
        try:
            stream = self.client.chat.completions.create(
                model=MODEL,
                messages=request.messages,
                temperature=request.temperature,
                max_tokens=request.max_tokens,
                stream=True,
            )
            idx = 0
            for event in stream:
                if event.choices and event.choices[0].delta.content:
                    text = event.choices[0].delta.content
                    yield Chunk(text=text, index=idx)
                    idx += 1
        except Exception as e:
            raise self._map_error(e)