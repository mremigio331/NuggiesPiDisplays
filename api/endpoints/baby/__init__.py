from fastapi import APIRouter
from .log import router as log_router

router = APIRouter(prefix="/baby", tags=["baby"])
router.include_router(log_router)
