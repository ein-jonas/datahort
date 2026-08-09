from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from api.admin import router as admin_router
from api.auth import router as auth_router
from api.connect import router as connect_router
from api.v1.router import router as api_v1_router
from config import get_settings


def create_app() -> FastAPI:
    settings = get_settings()
    application = FastAPI(
        title="Datahort API",
        version="0.1.0",
        description="Generic records and files for small personal applications.",
    )
    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    application.include_router(api_v1_router, prefix="/api/v1")
    application.include_router(auth_router)
    application.include_router(admin_router)
    application.include_router(connect_router)
    return application


app = create_app()
