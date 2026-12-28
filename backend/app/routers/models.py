from fastapi import APIRouter, Depends
from openai import OpenAI
from pydantic import BaseModel

from app.deps import get_current_user, get_local_dep
from app.models.chat import CurrentUser
from app.services import model_service

router = APIRouter(prefix="/api/models", tags=["models"])


class ModelOut(BaseModel):
    id: str
    label: str
    local: bool
    available: bool


@router.get("")
def list_models(
    _: CurrentUser = Depends(get_current_user),
    local_client: OpenAI = Depends(get_local_dep),
) -> list[ModelOut]:
    """Models for the chat's model menu. The first one is the default."""
    models = model_service.list_models()
    installed = (
        model_service.installed_local_models(local_client)
        if any(m.local for m in models)
        else set()
    )
    return [
        ModelOut(**m.model_dump(), available=not m.local or m.id in installed) for m in models
    ]
