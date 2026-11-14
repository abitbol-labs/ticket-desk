from fastapi import FastAPI


def create_app(
    title: str = "Ticket Desk Service",
    version: str = "0.1.0",
) -> FastAPI:
    """Factory for creating a FastAPI instance."""

    # FUTURE: title and version will come from
    # settings and environment
    app = FastAPI(
        title=title,
        version=version,
    )

    @app.get("/health")
    def get_health() -> dict[str, str]:
        return {
            "title": app.title,
            "version": app.version,
            "status": "OK",
        }

    return app


app = create_app()
