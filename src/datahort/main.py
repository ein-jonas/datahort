from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from datahort.api.v1.router import router as api_v1_router
from datahort.config import get_settings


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
    return application


app = create_app()
