from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from ticket_desk.api.config import Settings
from ticket_desk.api.database import create_engine, create_session_factory
from ticket_desk.api.tickets.router import router as ticket_router


def create_app(settings: Settings | None = None) -> FastAPI:
    """Factory for creating a FastAPI instance."""
    if settings is None:
        settings = Settings()  # pyright: ignore[reportCallIssue]

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
        engine = create_engine(settings)

        try:
            app.state.session_factory = create_session_factory(engine)
            yield

        finally:
            engine.dispose()

    app = FastAPI(
        title=settings.app_title,
        version=settings.app_version,
        lifespan=lifespan,
    )

    # register routes
    app.include_router(ticket_router)

    @app.get("/health")
    def get_health() -> dict[str, str]:
        return {
            "title": app.title,
            "version": app.version,
            "status": "OK",
            "environment": settings.app_environment,
            "runtime": settings.app_runtime,
        }

    return app
