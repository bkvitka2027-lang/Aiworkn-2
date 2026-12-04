from dataclasses import dataclass
from app.config import settings


@dataclass
class Usage:
    prompt_tokens: int = 0
    completion_tokens: int = 0
    cached_tokens: int = 0
    estimated: bool = False


def compute_cost(usage: Usage) -> float:
    non_cached = max(usage.prompt_tokens - usage.cached_tokens, 0)
    cost = (
        non_cached / 1_000_000 * settings.price_input_per_m
        + usage.cached_tokens / 1_000_000 * settings.price_cached_input_per_m
        + usage.completion_tokens / 1_000_000 * settings.price_output_per_m
    )
    return round(cost, 8)


def estimate_usage(prompt_chars: int, completion_chars: int) -> Usage:
    return Usage(
        prompt_tokens=prompt_chars // 4,
        completion_tokens=completion_chars // 4,
        estimated=True,
    )