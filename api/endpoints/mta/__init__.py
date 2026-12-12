from fastapi import APIRouter
from .trains import router as trains_router
from .stations import router as stations_router
from .configs import router as configs_router
from .transit import router as transit_router

router = APIRouter(prefix="/mta")
router.include_router(trains_router)
router.include_router(stations_router)
router.include_router(configs_router)
router.include_router(transit_router)
