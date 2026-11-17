from fastapi import FastAPI

from ticket_desk.config import Settings


def create_app(settings: Settings | None = None) -> FastAPI:
    """Factory for creating a FastAPI instance."""
    if settings is None:
        settings = Settings()

    app = FastAPI(
        title=settings.app_title,
        version=settings.app_version,
    )

    @app.get("/health")
    def get_health() -> dict[str, str]:
        return {
            "title": app.title,
            "version": app.version,
            "status": "OK",
        }

    return app
