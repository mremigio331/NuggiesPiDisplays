from fastapi import APIRouter
from .routes import router as routes_router

# The /device-info prefix sits on routes_router: FastAPI rejects an empty path
# ("") when the prefix is on the outer router instead.
router = APIRouter(tags=["device-info"])
router.include_router(routes_router)
