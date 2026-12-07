"""FZulG Draft Assistant."""


def main() -> None:
    """Run the app: ``uv run fzulg`` (serves the built frontend from frontend/dist)."""
    import os

    import uvicorn

    uvicorn.run(
        "fzulg.api:app",
        host=os.getenv("HOST", "127.0.0.1"),
        port=int(os.getenv("PORT", "8000")),
        reload=os.getenv("RELOAD", "") == "1",
    )
