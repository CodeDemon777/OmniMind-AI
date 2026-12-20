from fastapi import APIRouter

from app.api.v1.engine import router as engine_router
from app.api.v1.health import router as health_router
from app.modules.agents.router import router as agents_router
from app.modules.auth.router import router as auth_router
from app.modules.chat.router import router as chat_router
from app.modules.datasets.router import router as datasets_router
from app.modules.evaluations.router import router as evaluations_router
from app.modules.knowledge.router import documents_router, knowledge_router
from app.modules.llm.router import router as models_router
from app.modules.monitoring.router import router as monitoring_router
from app.modules.multimodal.router import router as multimodal_router
from app.modules.organizations.router import router as org_router
from app.modules.prompts.router import router as prompts_router
from app.modules.rashy.router import router as rashy_router
from app.modules.training.router import router as training_router
from app.modules.workflows.router import router as workflows_router
from app.modules.workspaces.router import router as workspace_router

api_router = APIRouter()
api_router.include_router(health_router)
api_router.include_router(auth_router)
api_router.include_router(org_router)
api_router.include_router(workspace_router)
api_router.include_router(models_router)
api_router.include_router(chat_router)
api_router.include_router(documents_router)
api_router.include_router(knowledge_router)
api_router.include_router(prompts_router)
api_router.include_router(agents_router)
api_router.include_router(workflows_router)
api_router.include_router(datasets_router)
api_router.include_router(multimodal_router)
api_router.include_router(training_router)
api_router.include_router(evaluations_router)
api_router.include_router(monitoring_router)
api_router.include_router(engine_router)
api_router.include_router(rashy_router)
