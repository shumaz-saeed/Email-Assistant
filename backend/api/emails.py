"""
Email REST endpoints.

GET  /api/emails              — list emails with optional priority filter
GET  /api/emails/{id}         — get single email with its tasks
POST /api/emails/{id}/reply   — send AI reply draft (or custom body) via Gmail
"""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from backend.db.models import Email, Task, User
from backend.db.session import get_db

router = APIRouter(prefix="/api/emails", tags=["emails"])


# ─────────────────────────────────────────────────────────────────────────────
# Response schemas
# ─────────────────────────────────────────────────────────────────────────────


class TaskOut(BaseModel):
    id: str
    task_text: str
    deadline: str | None
    urgency_score: float | None
    status: str

    model_config = {"from_attributes": True}


class EmailOut(BaseModel):
    id: str
    gmail_message_id: str | None
    sender: str
    subject: str
    summary: str | None
    priority: str | None
    reply_draft: str | None
    received_at: str | None
    processed: bool
    tasks: list[TaskOut] = []

    model_config = {"from_attributes": True}


class ReplyRequest(BaseModel):
    body: str | None = None  # omit to use the stored AI draft


class ReplyResponse(BaseModel):
    sent_gmail_id: str
    body_used: str


# ─────────────────────────────────────────────────────────────────────────────
# GET /api/emails
# ─────────────────────────────────────────────────────────────────────────────


@router.get("", response_model=list[EmailOut])
async def list_emails(
    user_id: str = Query(..., description="Authenticated user ID"),
    priority: Literal["urgent", "high", "medium", "low"] | None = Query(
        None, description="Filter by priority level"
    ),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
) -> list[EmailOut]:
    """Return emails for *user_id*, newest first, with optional priority filter."""
    stmt = (
        select(Email)
        .where(Email.user_id == user_id)
        .options(selectinload(Email.tasks))
        .order_by(Email.received_at.desc())
        .offset(skip)
        .limit(limit)
    )
    if priority:
        stmt = stmt.where(Email.priority == priority)

    result = await db.execute(stmt)
    emails = result.scalars().all()
    return [_email_to_out(e) for e in emails]


# ─────────────────────────────────────────────────────────────────────────────
# GET /api/emails/{id}
# ─────────────────────────────────────────────────────────────────────────────


@router.get("/{email_id}", response_model=EmailOut)
async def get_email(
    email_id: str,
    user_id: str = Query(...),
    db: AsyncSession = Depends(get_db),
) -> EmailOut:
    """Fetch a single email by ID."""
    result = await db.execute(
        select(Email)
        .where(Email.id == email_id, Email.user_id == user_id)
        .options(selectinload(Email.tasks))
    )
    email = result.scalar_one_or_none()
    if email is None:
        raise HTTPException(status_code=404, detail="Email not found")
    return _email_to_out(email)


# ─────────────────────────────────────────────────────────────────────────────
# POST /api/emails/{id}/reply
# ─────────────────────────────────────────────────────────────────────────────


@router.post("/{email_id}/reply", response_model=ReplyResponse)
async def send_reply(
    email_id: str,
    payload: ReplyRequest,
    user_id: str = Query(...),
    db: AsyncSession = Depends(get_db),
) -> ReplyResponse:
    """
    Send a reply to *email_id* via the Gmail API.

    If *body* is omitted in the request, the stored AI-generated draft is used.
    """
    # ── Load email ───────────────────────────────────────────────────────────
    email_result = await db.execute(
        select(Email).where(Email.id == email_id, Email.user_id == user_id)
    )
    email_row = email_result.scalar_one_or_none()
    if email_row is None:
        raise HTTPException(status_code=404, detail="Email not found")

    body = payload.body or email_row.reply_draft
    if not body:
        raise HTTPException(
            status_code=422,
            detail="No reply body provided and no AI draft is stored for this email.",
        )

    if not email_row.gmail_thread_id:
        raise HTTPException(
            status_code=422,
            detail="Cannot send reply: no Gmail thread ID stored for this email.",
        )

    # ── Load user for credentials ─────────────────────────────────────────────
    user_result = await db.execute(select(User).where(User.id == user_id))
    user = user_result.scalar_one_or_none()
    if user is None or not user.refresh_token:
        raise HTTPException(
            status_code=401,
            detail="User not authenticated with Gmail.",
        )

    # ── Send via Gmail ────────────────────────────────────────────────────────
    from backend.tasks.email_worker import send_reply as _send

    try:
        sent_id = await _send(user=user, email_row=email_row, body=body)
    except Exception as exc:
        raise HTTPException(
            status_code=502, detail=f"Gmail send failed: {exc}"
        ) from exc

    return ReplyResponse(sent_gmail_id=sent_id, body_used=body)


# ─────────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────────


def _email_to_out(e: Email) -> EmailOut:
    return EmailOut(
        id=e.id,
        gmail_message_id=e.gmail_message_id,
        sender=e.sender,
        subject=e.subject,
        summary=e.summary,
        priority=e.priority,
        reply_draft=e.reply_draft,
        received_at=str(e.received_at) if e.received_at else None,
        processed=e.processed,
        tasks=[_task_to_out(t) for t in (e.tasks or [])],
    )


def _task_to_out(t: Task) -> TaskOut:
    return TaskOut(
        id=t.id,
        task_text=t.task_text,
        deadline=str(t.deadline) if t.deadline else None,
        urgency_score=t.urgency_score,
        status=t.status.value if hasattr(t.status, "value") else str(t.status),
    )
