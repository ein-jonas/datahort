from fastapi import APIRouter

from datahort.api.v1.apps import router as apps_router
from datahort.api.v1.collections import router as collections_router
from datahort.api.v1.files import router as files_router
from datahort.api.v1.records import router as records_router

router = APIRouter()
router.include_router(apps_router)
router.include_router(collections_router)
router.include_router(records_router)
router.include_router(files_router)


@router.get("/health", tags=["system"])
def health() -> dict[str, str]:
    return {"status": "ok"}
