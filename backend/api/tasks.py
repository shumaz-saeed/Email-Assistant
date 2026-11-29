"""
Task REST endpoints.

GET  /api/tasks                  — list all extracted tasks (filterable by status)
GET  /api/tasks/{id}             — get a single task
POST /api/tasks/{id}/complete    — mark a task as completed
"""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from backend.db.models import Email, Task, TaskStatus
from backend.db.session import get_db

router = APIRouter(prefix="/api/tasks", tags=["tasks"])


# ─────────────────────────────────────────────────────────────────────────────
# Response schemas
# ─────────────────────────────────────────────────────────────────────────────


class EmailSnippet(BaseModel):
    id: str
    sender: str
    subject: str
    priority: str | None

    model_config = {"from_attributes": True}


class TaskOut(BaseModel):
    id: str
    email_id: str
    task_text: str
    deadline: str | None
    urgency_score: float | None
    status: str
    created_at: str | None
    updated_at: str | None
    email: EmailSnippet | None = None

    model_config = {"from_attributes": True}


class CompleteResponse(BaseModel):
    id: str
    status: str
    message: str


# ─────────────────────────────────────────────────────────────────────────────
# GET /api/tasks
# ─────────────────────────────────────────────────────────────────────────────


@router.get("", response_model=list[TaskOut])
async def list_tasks(
    user_id: str = Query(..., description="Authenticated user ID"),
    status: Literal["pending", "completed"] | None = Query(
        None, description="Filter by task status"
    ),
    urgency_min: float | None = Query(
        None, ge=0.0, le=1.0, description="Minimum urgency_score"
    ),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    db: AsyncSession = Depends(get_db),
) -> list[TaskOut]:
    """
    Return all tasks belonging to *user_id*'s emails.

    Results are ordered by urgency_score descending, then deadline ascending
    (nulls last), so the most pressing items appear first.
    """
    stmt = (
        select(Task)
        .join(Email, Task.email_id == Email.id)
        .where(Email.user_id == user_id)
        .options(selectinload(Task.email))
        .order_by(Task.urgency_score.desc().nullslast(), Task.deadline.asc().nullslast())
        .offset(skip)
        .limit(limit)
    )

    if status:
        stmt = stmt.where(Task.status == TaskStatus(status))

    if urgency_min is not None:
        stmt = stmt.where(Task.urgency_score >= urgency_min)

    result = await db.execute(stmt)
    tasks = result.scalars().all()
    return [_task_to_out(t) for t in tasks]


# ─────────────────────────────────────────────────────────────────────────────
# GET /api/tasks/{id}
# ─────────────────────────────────────────────────────────────────────────────


@router.get("/{task_id}", response_model=TaskOut)
async def get_task(
    task_id: str,
    user_id: str = Query(...),
    db: AsyncSession = Depends(get_db),
) -> TaskOut:
    """Fetch a single task by ID, verifying it belongs to *user_id*."""
    result = await db.execute(
        select(Task)
        .join(Email, Task.email_id == Email.id)
        .where(Task.id == task_id, Email.user_id == user_id)
        .options(selectinload(Task.email))
    )
    task = result.scalar_one_or_none()
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")
    return _task_to_out(task)


# ─────────────────────────────────────────────────────────────────────────────
# POST /api/tasks/{id}/complete
# ─────────────────────────────────────────────────────────────────────────────


@router.post("/{task_id}/complete", response_model=CompleteResponse)
async def complete_task(
    task_id: str,
    user_id: str = Query(...),
    db: AsyncSession = Depends(get_db),
) -> CompleteResponse:
    """Mark a task as completed."""
    result = await db.execute(
        select(Task)
        .join(Email, Task.email_id == Email.id)
        .where(Task.id == task_id, Email.user_id == user_id)
    )
    task = result.scalar_one_or_none()
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")

    if task.status == TaskStatus.completed:
        return CompleteResponse(
            id=task.id,
            status=TaskStatus.completed.value,
            message="Task was already marked as completed.",
        )

    task.status = TaskStatus.completed
    await db.commit()

    return CompleteResponse(
        id=task.id,
        status=TaskStatus.completed.value,
        message="Task marked as completed.",
    )


# ─────────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────────


def _task_to_out(t: Task) -> TaskOut:
    email_snippet: EmailSnippet | None = None
    if t.email:
        email_snippet = EmailSnippet(
            id=t.email.id,
            sender=t.email.sender,
            subject=t.email.subject,
            priority=t.email.priority,
        )
    return TaskOut(
        id=t.id,
        email_id=t.email_id,
        task_text=t.task_text,
        deadline=str(t.deadline) if t.deadline else None,
        urgency_score=t.urgency_score,
        status=t.status.value if hasattr(t.status, "value") else str(t.status),
        created_at=str(t.created_at) if t.created_at else None,
        updated_at=str(t.updated_at) if t.updated_at else None,
        email=email_snippet,
    )
