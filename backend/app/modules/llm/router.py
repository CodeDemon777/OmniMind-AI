from dataclasses import asdict
from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.modules.auth.dependencies import get_current_user
from app.modules.auth.models import User
from app.modules.llm import service

router = APIRouter(prefix="/models", tags=["Models"])


class ModelInfoResponse(BaseModel):
    id: str
    name: str
    provider: str
    description: str = ""
    is_local: bool = False


class ProviderStatusResponse(BaseModel):
    id: str
    name: str
    available: bool
    configured: bool
    is_local: bool
    is_simulator: bool = False
    detail: str = ""
    models: list[ModelInfoResponse] = []


@router.get("/providers", response_model=list[ProviderStatusResponse])
async def list_providers(
    _: User = Depends(get_current_user),
) -> list[ProviderStatusResponse]:
    statuses = await service.get_all_provider_statuses()
    return [ProviderStatusResponse(**asdict(s)) for s in statuses]


@router.get("", response_model=list[ModelInfoResponse])
async def list_models(
    _: User = Depends(get_current_user),
) -> list[ModelInfoResponse]:
    models = await service.list_all_models()
    return [ModelInfoResponse(**asdict(m)) for m in models]
