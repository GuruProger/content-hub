from contextlib import asynccontextmanager

import uvicorn
from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from api import router as api_router
from api.auth import auth_router
from api.auth.auth_config import (
    get_current_auth_user,
    get_current_auth_user_optional,
    get_disabled_auth_user,
    get_token_payload,
    get_token_payload_optional,
    security,
    security_optional,
)
from api.feed import router as feed_router
from api.health import router as health_router
from api.sitemap import router as sitemap_router
from core.config import settings
from core.logging import (
    configure_logging,
    request_id_middleware,
    request_logging_middleware,
    unhandled_exception_handler,
)
from core.metrics import metrics_middleware
from core.metrics import router as metrics_router
from core.middleware import RequestBodySizeLimitMiddleware
from core.models import db_helper


async def request_validation_exception_handler(_request: Request, exc: Exception) -> JSONResponse:
    if not isinstance(exc, RequestValidationError):
        raise exc
    detail = []
    for error in exc.errors():
        if not isinstance(error, dict):
            continue
        detail.append(
            {
                "loc": list(error.get("loc", ())),
                "msg": error.get("msg", ""),
                "type": error.get("type", ""),
            }
        )
    return JSONResponse(status_code=422, content={"detail": detail})


@asynccontextmanager
async def lifespan(lifespan_app: FastAPI):
    # Code to run before the application starts
    yield
    # Code to run after the application has finished
    await db_helper.dispose()  # Closing all connections


def create_app() -> FastAPI:
    if settings.disable_auth and settings.app_env not in {"development", "test"}:
        raise RuntimeError("DISABLE_AUTH=true is only allowed when APP_ENV is development or test")

    configure_logging(settings.log_level, settings.log_format)
    app = FastAPI(lifespan=lifespan)
    app.add_exception_handler(Exception, unhandled_exception_handler)
    app.add_exception_handler(RequestValidationError, request_validation_exception_handler)
    app.add_middleware(RequestBodySizeLimitMiddleware)
    app.middleware("http")(request_logging_middleware)
    app.middleware("http")(metrics_middleware)
    app.middleware("http")(request_id_middleware)
    if settings.disable_auth:

        async def override_security():
            return None

        async def override_get_token_payload():
            return {
                "sub": "0",
                "iat": 1234567890,
                "type": "access",
            }

        async def override_get_current_auth_user(
            user=Depends(get_disabled_auth_user),
        ):
            return user

        async def override_get_token_payload_optional():
            return {
                "sub": "0",
                "iat": 1234567890,
                "type": "access",
            }

        async def override_get_current_auth_user_optional(
            user=Depends(get_disabled_auth_user),
        ):
            return user

        app.dependency_overrides[security] = override_security
        app.dependency_overrides[security_optional] = override_security
        app.dependency_overrides[get_token_payload] = override_get_token_payload
        app.dependency_overrides[get_current_auth_user] = override_get_current_auth_user
        app.dependency_overrides[get_token_payload_optional] = override_get_token_payload_optional
        app.dependency_overrides[get_current_auth_user_optional] = (
            override_get_current_auth_user_optional
        )
    app.include_router(api_router)
    app.include_router(auth_router)
    app.include_router(health_router)
    app.include_router(metrics_router)
    app.include_router(feed_router)
    app.include_router(sitemap_router)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    return app


app = create_app()


def reload_enabled() -> bool:
    return settings.app_env == "development"


if __name__ == "__main__":
    uvicorn.run(
        "main:app",
        host=settings.run.host,
        port=settings.run.port,
        reload=reload_enabled(),
    )
