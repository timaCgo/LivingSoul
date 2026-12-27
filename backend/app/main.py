import logging

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .api import chat, life, memory, mood, news, preferences
from .config import ROOT_DIR, Settings, get_settings
from .container import build_chat_service
from .services.errors import ServiceError

logger = logging.getLogger(__name__)


def create_app(settings: Settings | None = None) -> FastAPI:
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    settings = settings or get_settings()
    app = FastAPI(title="LivingSoul")
    app.state.settings = settings
    app.state.chat = build_chat_service(settings)
    # The app has no accounts, so it only answers local host names.
    app.add_middleware(
        TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"]
    )

    @app.exception_handler(ServiceError)
    async def service_error(request: Request, error: ServiceError):
        return JSONResponse({"detail": error.message}, status_code=error.status_code)

    @app.exception_handler(Exception)
    async def unexpected_error(request: Request, error: Exception):
        logger.error("Unhandled error on %s", request.url.path, exc_info=error)
        return JSONResponse({"detail": "Внутренняя ошибка сервера."}, status_code=500)

    for module in (chat, life, memory, mood, news, preferences):
        app.include_router(module.router)
    app.mount("/", StaticFiles(directory=ROOT_DIR / "frontend", html=True))
    return app


app = create_app()
