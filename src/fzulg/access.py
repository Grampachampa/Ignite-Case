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
    apiKey: str = Field(min_length=1)
    authDomain: str = Field(min_length=1)
    projectId: str = Field(min_length=1)
    appId: str = Field(min_length=1)


class ReviewerAccess(BaseModel):
    firebase: FirebaseWebConfig
    emails: frozenset[str]


def reviewer_access() -> ReviewerAccess | None:
    """Load hosted access settings. Cloud Run always requires reviewer authentication."""
    if not os.getenv("K_SERVICE") and os.getenv("FZULG_REQUIRE_AUTH") != "1":
        return None

    firebase = FirebaseWebConfig.model_validate_json(os.environ["FIREBASE_WEB_CONFIG"])
    emails = frozenset(email.strip().casefold() for email in os.environ["FZULG_ALLOWED_EMAILS"].split(",") if email.strip())
    if not emails:
        raise RuntimeError("Set FZULG_ALLOWED_EMAILS before starting the reviewer app.")
    return ReviewerAccess(firebase=firebase, emails=emails)


@lru_cache
def firebase_app(project_id: str) -> firebase_admin.App:
    return firebase_admin.initialize_app(options={"projectId": project_id}, name=project_id)


def require_reviewer(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    access: Annotated[ReviewerAccess | None, Depends(reviewer_access)],
) -> None:
    """Allow a verified Firebase identity whose email appears on the server allowlist."""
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
