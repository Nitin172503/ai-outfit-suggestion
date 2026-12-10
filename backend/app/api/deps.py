from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import decode_access_token
from app.db.session import get_db
from app.models.user import User

bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    unauthorized = HTTPException(
        status.HTTP_401_UNAUTHORIZED, "Not authenticated", headers={"WWW-Authenticate": "Bearer"}
    )
    if credentials is None:
        raise unauthorized
    email = decode_access_token(credentials.credentials)
    if email is None:
        raise unauthorized
    user = db.query(User).filter(User.email == email.lower()).first()
    if user is None:
        raise unauthorized
    return user


def get_writable_user(current_user: User = Depends(get_current_user)) -> User:
    """For actions that add or destroy content — refused on the shared demo account."""
    settings = get_settings()
    if settings.demo_read_only and current_user.email == settings.demo_email:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "The demo account is read-only. Create your own free account to add and change items.",
        )
    return current_user
