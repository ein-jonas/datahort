from fastapi import APIRouter

from api.operation_ids import use_route_name_as_operation_id
from api.v1.apps import router as apps_router
from api.v1.collections import router as collections_router
from api.v1.files import router as files_router
from api.v1.records import router as records_router

router = APIRouter(generate_unique_id_function=use_route_name_as_operation_id)
router.include_router(apps_router)
router.include_router(collections_router)
router.include_router(records_router)
router.include_router(files_router)


@router.get("/health", tags=["system"])
def health() -> dict[str, str]:
    return {"status": "ok"}
