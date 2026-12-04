import time
import random
from dataclasses import dataclass
from app.costs import Usage


@dataclass
class ProviderResult:
    text: str
    model_actual: str
    usage: Usage | None
    first_token_ms: float | None
    duration_ms: float
    status: str
    error_kind: str | None = None


class StubProvider:
    name = "stub"

    def __init__(self, fail_rate: float = 0.0, slow_ms: int = 0):
        self.fail_rate = fail_rate
        self.slow_ms = slow_ms

    def generate(self, messages, model, temperature, max_tokens, stream=False):
        t0 = time.time()
        if self.slow_ms:
            time.sleep(self.slow_ms / 1000)
        if random.random() < self.fail_rate:
            return ProviderResult(
                text="",
                model_actual=model,
                usage=None,
                first_token_ms=None,
                duration_ms=(time.time() - t0) * 1000,
                status="error",
                error_kind="provider_error",
            )
        text = (
            "Шановний клієнте, дякуємо за звернення. "
            + "Деталі: "
            + messages[-1]["content"][:80]
        )
        usage = Usage(
            prompt_tokens=sum(len(m["content"]) for m in messages) // 4,
            completion_tokens=len(text) // 4,
            cached_tokens=0,
            estimated=False,
        )
        return ProviderResult(
            text=text,
            model_actual=model,
            usage=usage,
            first_token_ms=50.0,
            duration_ms=(time.time() - t0) * 1000,
            status="ok",
        )