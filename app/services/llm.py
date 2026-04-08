import json
import re
from typing import Any, Dict, Optional

from openai import AsyncOpenAI

from app.config import get_settings


def build_async_llm_client() -> Optional[AsyncOpenAI]:
    settings = get_settings()
    api_key = settings.resolved_llm_api_key
    if not api_key:
        return None
    kwargs: Dict[str, Any] = {"api_key": api_key}
    if settings.resolved_llm_base_url:
        kwargs["base_url"] = settings.resolved_llm_base_url
    return AsyncOpenAI(**kwargs)


def extract_json_object(text: str) -> Dict[str, Any]:
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", text, flags=re.DOTALL)
        if not match:
            raise
        return json.loads(match.group(0))
