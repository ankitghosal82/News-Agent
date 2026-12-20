from fastapi import HTTPException, Request, status

from backend.app.core.config import get_settings


def require_auth(request: Request) -> None:
    if get_settings().app_password and request.session.get("authenticated") is not True:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Sign in to access the research workspace.",
        )
