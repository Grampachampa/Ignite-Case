"""FZulG Draft Assistant."""


def main() -> None:
    """Run the app with Uvicorn (``uv run fzulg``), serving the API and the built frontend.

    Reads ``HOST`` (default ``127.0.0.1``), ``PORT`` (default ``8000``) and ``RELOAD`` (``1`` enables
    auto-reload) from the environment.
    """
    import os

    import uvicorn

    uvicorn.run(
        "fzulg.api:app",
        host=os.getenv("HOST", "127.0.0.1"),
        port=int(os.getenv("PORT", "8000")),
        reload=os.getenv("RELOAD", "") == "1",
    )
