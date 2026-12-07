"""FastAPI app: the ``/api`` routes, the sign-in config route and the built frontend.

All ``/api`` routes go through ``require_reviewer``. The LLM client is injected with ``get_llm`` so
tests can override it with ``FakeLLM``.
"""

from __future__ import annotations

import json
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Callable, Literal, TypeVar

from dotenv import load_dotenv
from fastapi import APIRouter, Depends, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import Response
from fastapi.staticfiles import StaticFiles
from pydantic import ValidationError

from . import intake, service
from .access import FirebaseWebConfig, ReviewerAccess, require_reviewer, reviewer_access
from .calc import calculate
from .llm import LLMClient, LLMError, SourceDocument, create_llm, llm_mode
from .models import (
    CompanyProfile,
    CostCalculation,
    Draft,
    DraftRequest,
    ExportMode,
    ExtractResponse,
    ProfileRequest,
)

load_dotenv()
log = logging.getLogger(__name__)

MAX_FILE_BYTES = 20 * 1024 * 1024
MAX_FILES = 10
MAX_TEXT_CHARS = 200_000
FRONTEND_DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"

@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Fail at startup, not on the first request, if the sign-in settings are incomplete."""
    reviewer_access()
    yield


app = FastAPI(title="FZulG Draft Assistant", lifespan=lifespan)
review_api = APIRouter(prefix="/api", dependencies=[Depends(require_reviewer)])


@app.get("/auth/config")
def auth_config(access: Annotated[ReviewerAccess | None, Depends(reviewer_access)]) -> dict[str, FirebaseWebConfig | None]:
    """Expose the Firebase browser configuration used on the sign-in page."""
    return {"firebase": access.firebase if access else None}


@lru_cache
def get_llm() -> LLMClient:
    """FastAPI dependency returning the shared LLM client (created on first use)."""
    return create_llm()


LLM = Annotated[LLMClient, Depends(get_llm)]


def _media_type(upload: UploadFile) -> str:
    """Classify an upload by extension or content type.

    Args:
        upload: Uploaded file.

    Returns:
        ``"application/pdf"`` or ``"text/plain"`` (``.txt`` and ``.md``).

    Raises:
        HTTPException: 415 for any other file type.
    """
    name = (upload.filename or "").lower()
    if name.endswith(".pdf") or upload.content_type == "application/pdf":
        return "application/pdf"
    if name.endswith((".txt", ".md")) or (upload.content_type or "").startswith("text/"):
        return "text/plain"
    raise HTTPException(415, f"Unsupported file type: {upload.filename}. Please upload PDF or TXT files.")


async def _read_documents(files: list[UploadFile]) -> list[SourceDocument]:
    """Read and check uploads: at most 10 files of up to 20 MB, non-empty, PDFs must start with ``%PDF``.

    Args:
        files: Uploaded files from the multipart form.

    Returns:
        The files as ``SourceDocument`` objects.

    Raises:
        HTTPException: 400, 413 or 415 when a check fails.
    """
    if len(files) > MAX_FILES:
        raise HTTPException(413, f"Too many files (max {MAX_FILES}).")
    docs = []
    for f in files:
        media_type = _media_type(f)
        data = await f.read(MAX_FILE_BYTES + 1)
        if len(data) > MAX_FILE_BYTES:
            raise HTTPException(413, f"{f.filename} is larger than 20 MB.")
        if not data:
            raise HTTPException(400, f"{f.filename} is empty.")
        if media_type == "application/pdf" and not data.startswith(b"%PDF"):
            raise HTTPException(400, f"{f.filename} is not a valid PDF file.")
        docs.append(SourceDocument(name=f.filename or "document", media_type=media_type, data=data))
    return docs


T = TypeVar("T")


def _llm_errors(fn: Callable[[], T]) -> T:
    """Call ``fn`` and turn an ``LLMError`` into an HTTP 503 with the error message."""
    try:
        return fn()
    except LLMError as e:
        raise HTTPException(503, str(e)) from e


@review_api.get("/health")
def health() -> dict[str, str]:
    """Report that the API is up and which LLM mode it runs in."""
    return {"status": "ok", "llm_mode": llm_mode()}


@review_api.post("/extract")
async def extract(
    llm: LLM,
    files: Annotated[list[UploadFile], File()] = [],  # noqa: B006 - FastAPI default
    text: Annotated[str | None, Form()] = None,
    profile: Annotated[str | None, Form()] = None,
) -> ExtractResponse:
    """Extract intake fields from uploads and/or pasted text (multipart form).

    Args:
        llm: Injected LLM client.
        files: PDF or text files.
        text: Pasted text.
        profile: JSON of the current ``CompanyProfile`` when filling gaps; only missing fields are filled.

    Returns:
        The merged intake and the fields this call filled.

    Raises:
        HTTPException: 400 without any input, 413/415 for bad uploads, 422 for an invalid profile,
            503 if the model call fails.
    """
    docs = await _read_documents(files)
    if text and len(text) > MAX_TEXT_CHARS:
        raise HTTPException(413, "Pasted text is too long.")
    if not docs and not (text and text.strip()):
        raise HTTPException(400, "Upload at least one file or paste some text.")
    known = None
    if profile:
        try:
            known = CompanyProfile.model_validate(json.loads(profile))
        except (json.JSONDecodeError, ValidationError) as e:
            raise HTTPException(422, f"Invalid profile: {e}") from e
    return await run_in_threadpool(_llm_errors, lambda: intake.extract(llm, docs, text, known))


@review_api.post("/estimate")
def estimate(req: ProfileRequest, llm: LLM) -> ExtractResponse:
    """Estimate missing fields; the results are marked as unconfirmed estimates."""
    return _llm_errors(lambda: intake.estimate(llm, req.profile))


@review_api.post("/calculate")
def calc(req: ProfileRequest) -> CostCalculation:
    """Recalculate costs and the tax credit (no model call; the form calls this on every change)."""
    return calculate(req.profile)


@review_api.post("/draft")
def draft(req: DraftRequest, llm: LLM) -> Draft:
    """Screen the project and generate a claim draft or an assessment memo.

    Raises:
        HTTPException: 422 if drafting is blocked (no description, claim year too old), 503 if a
            model call fails.
    """
    try:
        return _llm_errors(lambda: service.generate_draft(llm, req.profile, req.language))
    except service.DraftBlockedError as e:
        raise HTTPException(422, str(e)) from e


@review_api.post("/export/{fmt}")
def export(fmt: Literal["pdf", "docx"], draft: Draft, mode: ExportMode = "review") -> Response:
    """Export a (possibly consultant-edited) draft. Cost figures are recomputed from its inputs.

    Args:
        fmt: ``"pdf"`` or ``"docx"``.
        draft: The draft as currently shown in the browser.
        mode: ``"review"`` (margin notes and appendix) or ``"clean"`` (application text only).

    Returns:
        The file as an attachment download.

    Raises:
        HTTPException: 503 if PDF rendering fails (e.g. Chromium is not installed).
    """
    from . import render

    draft = service.refresh_calculation(draft)
    if fmt == "pdf":
        try:
            data = render.render_pdf(draft, mode)
        except render.PdfRenderError as e:
            log.exception("PDF rendering failed")
            raise HTTPException(503, str(e)) from e
        media = "application/pdf"
    else:
        data = render.render_docx(draft, mode)
        media = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    filename = render.export_filename(draft, fmt, mode)
    return Response(
        content=data,
        media_type=media,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


app.include_router(review_api)

if FRONTEND_DIST.is_dir():
    app.mount("/", StaticFiles(directory=FRONTEND_DIST, html=True), name="frontend")
