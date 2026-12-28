import logging
import os
from functools import lru_cache

from langsmith.wrappers import wrap_openai
from openai import OpenAI

from app.config import get_settings

logger = logging.getLogger(__name__)


def init_tracing() -> None:
    s = get_settings()
    if s.LANGSMITH_TRACING and s.LANGSMITH_API_KEY:
        os.environ["LANGSMITH_TRACING"] = "true"
        os.environ["LANGSMITH_API_KEY"] = s.LANGSMITH_API_KEY
        os.environ["LANGSMITH_PROJECT"] = s.LANGSMITH_PROJECT
        logger.info("LangSmith tracing enabled (project=%s)", s.LANGSMITH_PROJECT)
    else:
        logger.info("LangSmith tracing disabled")


def _maybe_wrap(client: OpenAI) -> OpenAI:
    s = get_settings()
    if s.LANGSMITH_TRACING and s.LANGSMITH_API_KEY:
        return wrap_openai(client)
    return client


@lru_cache
def get_openai_client() -> OpenAI:
    s = get_settings()
    return _maybe_wrap(OpenAI(api_key=s.OPENAI_API_KEY))


@lru_cache
def get_openrouter_client() -> OpenAI:
    s = get_settings()
    return _maybe_wrap(
        OpenAI(api_key=s.OPENROUTER_API_KEY, base_url=s.OPENROUTER_BASE_URL)
    )


@lru_cache
def get_local_client() -> OpenAI:
    s = get_settings()
    return _maybe_wrap(OpenAI(api_key=s.LOCAL_API_KEY, base_url=s.LOCAL_BASE_URL))
