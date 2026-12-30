"""Model factory (provider-agnostic)."""

from __future__ import annotations

from langchain.chat_models import init_chat_model

from productivity_assistant.config import Settings


def get_llm(settings: Settings):
    if settings.demo_mode:
        from productivity_assistant.demo import DemoLLM

        return DemoLLM()
    return init_chat_model(
        settings.llm_model,
        model_provider=settings.llm_provider,
        temperature=settings.llm_temperature,
        max_retries=3,
        timeout=120,
    )
