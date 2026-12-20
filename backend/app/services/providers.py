from langchain_core.language_models import BaseChatModel

from backend.app.core.config import get_settings


class ProviderNotConfigured(RuntimeError):
    pass


def get_chat_model() -> BaseChatModel:
    settings = get_settings()
    api_key = settings.effective_llm_api_key
    if not api_key:
        raise ProviderNotConfigured(
            "No LLM key is configured. Add GROQ_API_KEY or LLM_API_KEY to enable synthesis."
        )

    if settings.llm_provider == "groq":
        from langchain_groq import ChatGroq

        return ChatGroq(
            model=settings.llm_model,
            api_key=api_key,
            temperature=0,
            timeout=30,
            max_retries=2,
        )

    from langchain_openai import ChatOpenAI

    return ChatOpenAI(
        model=settings.llm_model,
        api_key=api_key,
        base_url=settings.llm_base_url,
        temperature=0,
        timeout=30,
        max_retries=2,
    )
