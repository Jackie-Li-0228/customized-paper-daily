from app.config import Settings


def test_zhipu_defaults_are_resolved_from_provider():
    settings = Settings.model_construct(
        llm_provider="zhipu",
        llm_api_key="",
        openai_api_key="",
        zhipu_api_key="zhipu-key",
        llm_model="",
        llm_base_url="",
    )
    assert settings.resolved_llm_api_key == "zhipu-key"
    assert settings.resolved_llm_base_url == "https://open.bigmodel.cn/api/paas/v4/"
    assert settings.resolved_llm_model == "glm-4.5"


def test_explicit_llm_settings_override_provider_defaults():
    settings = Settings.model_construct(
        llm_provider="openai",
        llm_api_key="custom-key",
        llm_base_url="https://example.com/v1",
        llm_model="custom-model",
        openai_api_key="",
        zhipu_api_key="",
    )
    assert settings.resolved_llm_api_key == "custom-key"
    assert settings.resolved_llm_base_url == "https://example.com/v1"
    assert settings.resolved_llm_model == "custom-model"
