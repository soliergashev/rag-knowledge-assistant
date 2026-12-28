"""The chat models a user can choose from, and how to reach each one."""

import logging
from dataclasses import dataclass

from openai import OpenAI, OpenAIError

from app.config import ChatModel, get_settings

logger = logging.getLogger(__name__)

_CHECK_TIMEOUT_SECONDS = 2


@dataclass(frozen=True)
class ModelConnection:
    client: OpenAI
    model: str
    local: bool = False

    @property
    def reasoning_effort(self) -> str | None:
        """Open models often think by default, which is slow on ordinary hardware
        and can use up a small output limit."""
        return "none" if self.local else None


def list_models() -> list[ChatModel]:
    """The models users may choose, the default first."""
    settings = get_settings()
    if settings.LOCAL_ONLY:
        local = [m for m in settings.CHAT_MODELS if m.local]
        return sorted(local, key=lambda m: m.id != settings.CHAT_MODEL)
    models = {m.id: m for m in settings.CHAT_MODELS}
    default = models.pop(settings.CHAT_MODEL, None) or ChatModel(
        id=settings.CHAT_MODEL, label=settings.CHAT_MODEL.split("/")[-1]
    )
    return [default, *models.values()]


def find_model(model_id: str | None) -> ChatModel | None:
    """The requested model, or the default. None if it is not configured."""
    models = list_models()
    if model_id is None:
        return models[0]
    return next((m for m in models if m.id == model_id), None)


def installed_local_models(local_client: OpenAI) -> set[str]:
    """Models the local server offers; empty when it is not running."""
    try:
        listed = local_client.with_options(
            timeout=_CHECK_TIMEOUT_SECONDS, max_retries=0
        ).models.list()
    except OpenAIError as e:
        logger.info("local model server not available: %s", e)
        return set()
    # Ollama adds ":latest" to names without a tag.
    return {m.id.removesuffix(":latest") for m in listed.data}
