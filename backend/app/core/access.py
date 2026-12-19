"""Explicit roles for the single-workspace pilot. Empty configuration never grants access."""

from __future__ import annotations

import secrets
from typing import Literal

from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from pydantic import BaseModel, ConfigDict, Field, SecretStr


class Account(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: Literal["viewer", "operator", "reviewer", "admin"]
    password: SecretStr = Field(min_length=16)


_basic = HTTPBasic(auto_error=False, realm="Invoice pilot")


def authorize(request: Request, credentials: HTTPBasicCredentials | None = Depends(_basic)) -> None:
    settings = request.app.state.settings
    if request.method != "GET":
        origin = request.headers.get("origin")
        if origin and origin not in settings.cors_origin_list:
            raise HTTPException(403, "Untrusted browser origin")
    if settings.invoice_users is None:
        request.state.actor = None
        request.state.role = "admin"
        return
    account = settings.invoice_users.get(credentials.username) if credentials else None
    if (
        not credentials
        or not account
        or not secrets.compare_digest(
            credentials.password.encode(), account.password.get_secret_value().encode()
        )
    ):
        raise HTTPException(
            401, "Sign in required", headers={"WWW-Authenticate": 'Basic realm="Invoice pilot"'}
        )
    request.state.actor = credentials.username
    request.state.role = account.role
    if request.method == "GET" or account.role == "admin":
        return
    roles = {
        "upload_documents": "operator",
        "submit_job": "operator",
        "process_sample": "operator",
        "reprocess_existing_document": "operator",
        "update_document_fields": "reviewer",
        "submit_review_decision": "reviewer",
        "stage_erp": "reviewer",
    }
    if roles.get(request.scope["endpoint"].__name__) != account.role:
        raise HTTPException(403, "Your role does not permit this action")
