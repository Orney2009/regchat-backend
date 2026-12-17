from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.responses import JSONResponse

from app.api.llm_errors import register_llm_error_handlers
from app.core.config import settings
from app.core.request_size import MaxBodySizeMiddleware

def create_app() -> FastAPI:
    app = FastAPI(
        title=settings.APP_NAME,
        version=settings.APP_VERSION,
        openapi_url=f"{settings.API_V1_STR}/openapi.json",
        docs_url=f"{settings.API_V1_STR}/docs",
        redoc_url=f"{settings.API_V1_STR}/redoc",
    )

    app.add_middleware(
        MaxBodySizeMiddleware,
        path_prefix=f"{settings.API_V1_STR}/admin",
        max_bytes=settings.MAX_ADMIN_REQUEST_BYTES,
    )

    # Set all CORS enabled origins
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],  # In production, specify domains
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    register_llm_error_handlers(app)

    @app.get("/health", tags=["System"])
    async def health_check():
        return JSONResponse(content={"status": "ok", "app": settings.APP_NAME, "version": settings.APP_VERSION})

    from app.api.v1.router import api_router
    app.include_router(api_router, prefix=settings.API_V1_STR)

    return app

app = create_app()
