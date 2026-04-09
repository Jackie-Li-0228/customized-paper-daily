from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    llm_provider: Literal["openai", "zhipu"] = "openai"
    llm_api_key: str = ""
    llm_base_url: str = ""
    llm_model: str = ""
    openai_api_key: str = ""
    zhipu_api_key: str = ""
    database_url: str = "sqlite:///./data/app.db"
    openalex_email: str = ""
    paper_refresh_cron: str = "0 9 * * *"
    weekly_summary_cron: str = "0 18 * * 5"
    query_expansion_limit: int = 6
    rerank_candidate_limit: int = 18
    arxiv_limit_multiplier: float = 1.8
    arxiv_query_budget: int = 3
    arxiv_request_interval_seconds: float = 2.5
    arxiv_retry_count: int = 3
    arxiv_backoff_base_seconds: float = 2.0
    arxiv_cache_ttl_seconds: int = 1800
    semantic_scholar_api_key: str = ""
    semantic_scholar_request_interval_seconds: float = 1.5
    semantic_scholar_retry_count: int = 3
    semantic_scholar_backoff_base_seconds: float = 2.0

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    @property
    def resolved_llm_api_key(self) -> str:
        if self.llm_api_key:
            return self.llm_api_key
        if self.llm_provider == "zhipu":
            return self.zhipu_api_key
        return self.openai_api_key

    @property
    def resolved_llm_base_url(self) -> str:
        if self.llm_base_url:
            return self.llm_base_url
        if self.llm_provider == "zhipu":
            return "https://open.bigmodel.cn/api/paas/v4/"
        return ""

    @property
    def resolved_llm_model(self) -> str:
        if self.llm_model:
            return self.llm_model
        if self.llm_provider == "zhipu":
            return "glm-4.5"
        return "gpt-4o-mini"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
