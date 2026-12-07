"""Verify Firebase identities for the hosted reviewer workspace."""

import os
from functools import lru_cache
from typing import Annotated

import firebase_admin
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from firebase_admin import auth, exceptions
from pydantic import BaseModel, Field

bearer = HTTPBearer(auto_error=False)


class FirebaseWebConfig(BaseModel):
    """Public Firebase web-app settings the browser needs to sign in (from ``FIREBASE_WEB_CONFIG``)."""

    apiKey: str = Field(min_length=1)
    authDomain: str = Field(min_length=1)
    projectId: str = Field(min_length=1)
    appId: str = Field(min_length=1)


class ReviewerAccess(BaseModel):
    """Sign-in settings when authentication is on.

    Attributes:
        firebase: Browser configuration for the Firebase project.
        emails: Allowed reviewer emails, lower-cased.
    """

    firebase: FirebaseWebConfig
    emails: frozenset[str]


def reviewer_access() -> ReviewerAccess | None:
    """Load the sign-in settings. Also a FastAPI dependency.

    Authentication is on when running on Cloud Run (``K_SERVICE`` is set) or when
    ``FZULG_REQUIRE_AUTH=1``. It then reads ``FIREBASE_WEB_CONFIG`` (JSON) and
    ``FZULG_ALLOWED_EMAILS`` (comma-separated).

    Returns:
        The settings, or None when authentication is off (local development).

    Raises:
        KeyError: If a required variable is unset.
        RuntimeError: If the email allowlist is empty.
        pydantic.ValidationError: If ``FIREBASE_WEB_CONFIG`` is not valid.
    """
    if not os.getenv("K_SERVICE") and os.getenv("FZULG_REQUIRE_AUTH") != "1":
        return None

    firebase = FirebaseWebConfig.model_validate_json(os.environ["FIREBASE_WEB_CONFIG"])
    emails = frozenset(email.strip().casefold() for email in os.environ["FZULG_ALLOWED_EMAILS"].split(",") if email.strip())
    if not emails:
        raise RuntimeError("Set FZULG_ALLOWED_EMAILS before starting the reviewer app.")
    return ReviewerAccess(firebase=firebase, emails=emails)


@lru_cache
def firebase_app(project_id: str) -> firebase_admin.App:
    """Return the Firebase Admin app for a project, created once and cached.

    Args:
        project_id: Firebase project ID whose ID tokens are verified.
    """
    return firebase_admin.initialize_app(options={"projectId": project_id}, name=project_id)


def require_reviewer(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    access: Annotated[ReviewerAccess | None, Depends(reviewer_access)],
) -> None:
    """FastAPI dependency that lets a request through only for an allowed, verified Firebase user.

    Does nothing when authentication is off.

    Args:
        credentials: Bearer token from the ``Authorization`` header, or None.
        access: Sign-in settings from ``reviewer_access``.

    Raises:
        HTTPException: 401 without a valid token, 403 if the email is unverified or not on the
            allowlist, 503 if Google's signing keys cannot be fetched.
    """
    if access is None:
        return
    if credentials is None:
        raise HTTPException(401, "Sign in to continue.", headers={"WWW-Authenticate": "Bearer"})

    try:
        claims = auth.verify_id_token(credentials.credentials, app=firebase_app(access.firebase.projectId))
    except auth.CertificateFetchError as exc:
        raise HTTPException(503, "Sign-in verification is temporarily unavailable.") from exc
    except (auth.InvalidIdTokenError, ValueError) as exc:
        raise HTTPException(401, "Sign in again to continue.", headers={"WWW-Authenticate": "Bearer"}) from exc
    except exceptions.FirebaseError as exc:
        raise HTTPException(503, "Sign-in verification is temporarily unavailable.") from exc

    email = claims.get("email")
    if claims.get("email_verified") is not True or not isinstance(email, str) or email.casefold() not in access.emails:
        raise HTTPException(403, "This email address does not have access.")
