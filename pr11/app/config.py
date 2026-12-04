from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    llm_provider: str = "stub"
    llm_model: str = "gpt-4o-mini"
    llm_api_key: str = ""
    llm_base_url: str = ""
    llm_timeout: float = 30.0

    price_input_per_m: float = 0.15
    price_output_per_m: float = 0.60
    price_cached_input_per_m: float = 0.075

    cache_enabled: bool = True
    cache_ttl_seconds: int = 3600
    cache_path: str = "state/cache.json"

    budget_daily_usd: float = 5.0
    budget_warn_fraction: float = 0.8
    budget_path: str = "state/budget.json"

    prompt_version: str = "drafts-v3"
    rate_limit_per_minute: int = 120

    class Config:
        env_file = ".env"
        extra = "ignore"


settings = Settings()