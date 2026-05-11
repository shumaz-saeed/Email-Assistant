import secrets
from urllib.parse import urlencode

import httpx
from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.responses import RedirectResponse
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import Flow
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.config import Settings, get_settings
from backend.core.database import get_db
from backend.models.user import User

router = APIRouter(prefix="/api/auth", tags=["auth"])

_states: dict[str, bool] = {}


def _build_flow(settings: Settings) -> Flow:
    client_config = {
        "web": {
            "client_id": settings.google_client_id,
            "client_secret": settings.google_client_secret,
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": "https://oauth2.googleapis.com/token",
            "redirect_uris": [settings.google_redirect_uri],
        }
    }
    flow = Flow.from_client_config(
        client_config,
        scopes=settings.google_scopes,
        redirect_uri=settings.google_redirect_uri,
    )
    return flow


@router.get("/login")
async def login(settings: Settings = Depends(get_settings)):
    """Initiate Google OAuth2 login flow."""
    flow = _build_flow(settings)
    state = secrets.token_urlsafe(32)
    _states[state] = True

    authorization_url, _ = flow.authorization_url(
        access_type="offline",
        include_granted_scopes="true",
        state=state,
        prompt="consent",
    )
    return {"authorization_url": authorization_url}


@router.get("/callback")
async def callback(
    code: str,
    state: str,
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
):
    """Handle Google OAuth2 callback."""
    if state not in _states:
        raise HTTPException(status_code=400, detail="Invalid state parameter")

    del _states[state]

    flow = _build_flow(settings)
    flow.fetch_token(code=code)
    credentials: Credentials = flow.credentials

    async with httpx.AsyncClient() as client:
        resp = await client.get(
            "https://www.googleapis.com/oauth2/v2/userinfo",
            headers={"Authorization": f"Bearer {credentials.token}"},
        )
        if resp.status_code != 200:
            raise HTTPException(status_code=400, detail="Failed to fetch user info")
        user_info = resp.json()

    user_id = user_info["id"]
    email = user_info["email"]
    name = user_info.get("name", "")
    picture = user_info.get("picture", "")

    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()

    if user is None:
        user = User(
            id=user_id,
            email=email,
            name=name,
            picture=picture,
            google_access_token=credentials.token,
            google_refresh_token=credentials.refresh_token,
            token_expiry=credentials.expiry,
        )
        db.add(user)
    else:
        user.google_access_token = credentials.token
        if credentials.refresh_token:
            user.google_refresh_token = credentials.refresh_token
        user.token_expiry = credentials.expiry
        user.name = name
        user.picture = picture

    await db.commit()

    session_token = secrets.token_urlsafe(48)

    redirect_url = f"{settings.frontend_url}/dashboard?token={session_token}&user_id={user_id}"
    return RedirectResponse(url=redirect_url)


@router.get("/me")
async def get_current_user(
    user_id: str,
    db: AsyncSession = Depends(get_db),
):
    """Get current authenticated user info."""
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()

    if user is None:
        raise HTTPException(status_code=401, detail="User not found")

    return {
        "id": user.id,
        "email": user.email,
        "name": user.name,
        "picture": user.picture,
    }
