import os
import time
import random
from typing import Iterator

from dotenv import load_dotenv

from .base import Chunk, ProviderError, Request, Result
from app.samples import get

load_dotenv()

FIRST_DELAY_MS = int(os.getenv("MOCK_FIRST_DELAY_MS", "600"))
DELAY_MS = int(os.getenv("MOCK_DELAY_MS", "40"))
FAILURE_RATE = float(os.getenv("MOCK_FAILURE_RATE", "0"))
FAILURE_KIND = os.getenv("MOCK_FAILURE_KIND", "unavailable")


class MockProvider:
    name = "mock"
    model = "mock-1"

    def _should_fail(self) -> str | None:
        if FAILURE_RATE > 0 and random.random() < FAILURE_RATE:
            return FAILURE_KIND
        return None

    def _get_text(self, request: Request) -> str:
        req_id = request.metadata.get("request_id") if request.metadata else None
        if req_id:
            sample = get(req_id)
            if sample and "reply_example" in sample:
                return sample["reply_example"]
        
        msgs = request.messages or []
        if msgs:
            last_content = msgs[-1].get("content", "")
            if last_content:
                return f"Дякуємо за звернення! Ми опрацювали ваш запит: {last_content[:100]}..."
        return "Дякуємо за звернення! Наш оператор зв'яжеться з вами найближчим часом."

    def complete(self, request: Request) -> Result:
        time.sleep(FIRST_DELAY_MS / 1000)
        
        fail = self._should_fail()
        if fail:
            raise ProviderError(kind=fail, message=f"Mock failure: {fail}", retryable=True)

        text = self._get_text(request)
        return Result(
            text=text,
            model=self.model,
            provider=self.name,
            usage={"prompt_tokens": len(request.messages) * 10, "completion_tokens": len(text) // 4},
            finish_reason="stop",
        )

    def stream(self, request: Request) -> Iterator[Chunk]:
        time.sleep(FIRST_DELAY_MS / 1000)
        
        fail = self._should_fail()
        if fail:
            raise ProviderError(kind=fail, message=f"Mock failure: {fail}", retryable=True)

        text = self._get_text(request)
        
        words = text.split()
        chunks = []
        i = 0
        while i < len(words):
            chunk_size = random.randint(3, 6)
            chunks.append(" ".join(words[i:i+chunk_size]))
            i += chunk_size

        for idx, chunk_text in enumerate(chunks):
            time.sleep(DELAY_MS / 1000)
            
            if idx == len(chunks) // 2 and random.random() < 0.1:
                raise ProviderError(kind="mid_stream", message="Mock stream failure", retryable=False)

            yield Chunk(text=chunk_text + " ")