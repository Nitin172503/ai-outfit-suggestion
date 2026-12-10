from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.core import ratelimit
from app.core.ratelimit import client_ip, too_many
from app.core.security import create_access_token, hash_password, verify_password
from app.db.session import get_db
from app.models.user import User
from app.schemas.auth import ChangePassword, DeleteAccount, Token, UserCreate, UserLogin, UserOut

router = APIRouter(prefix="/auth", tags=["auth"])

_dummy_hash: str | None = None


def _burn_password_check(password: str) -> None:
    """Spend the same time on unknown emails as on real ones so response
    timing doesn't reveal which addresses have accounts."""
    global _dummy_hash
    if _dummy_hash is None:
        _dummy_hash = hash_password("not-a-real-password")
    verify_password(password, _dummy_hash)


@router.post("/register", response_model=Token, status_code=status.HTTP_201_CREATED)
def register(payload: UserCreate, request: Request, db: Session = Depends(get_db)):
    settings = get_settings()
    ip_key = f"register:{client_ip(request)}"
    if ratelimit.count(db, ip_key, 3600) >= settings.register_max_per_hour:
        raise too_many(3600)
    ratelimit.hit(db, ip_key)

    if db.query(User).filter(User.email == payload.email).first():
        raise HTTPException(status.HTTP_409_CONFLICT, "An account with this email already exists")

    user = User(email=payload.email, hashed_password=hash_password(payload.password), full_name=payload.full_name)
    db.add(user)
    try:
        db.commit()
    except IntegrityError:  # lost a race with a concurrent registration
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "An account with this email already exists") from None
    db.refresh(user)
    return Token(access_token=create_access_token(user.email), user=UserOut.model_validate(user))


@router.post("/login", response_model=Token)
def login(payload: UserLogin, request: Request, db: Session = Depends(get_db)):
    settings = get_settings()
    key = f"login:{client_ip(request)}:{payload.email}"
    if ratelimit.count(db, key, settings.login_window_seconds) >= settings.login_max_failures:
        raise too_many(settings.login_window_seconds)

    user = db.query(User).filter(User.email == payload.email).first()
    if user is None:
        _burn_password_check(payload.password)
    if user is None or not verify_password(payload.password, user.hashed_password):
        ratelimit.hit(db, key)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Incorrect email or password")

    ratelimit.reset(db, key)
    return Token(access_token=create_access_token(user.email), user=UserOut.model_validate(user))


@router.get("/me", response_model=UserOut)
def me(current_user: User = Depends(get_current_user)):
    return current_user


@router.post("/change-password", status_code=status.HTTP_204_NO_CONTENT)
def change_password(
    payload: ChangePassword, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)
):
    if current_user.email == get_settings().demo_email:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "The shared demo account's password can't be changed")
    if not verify_password(payload.current_password, current_user.hashed_password):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Current password is incorrect")
    current_user.hashed_password = hash_password(payload.new_password)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/me", status_code=status.HTTP_204_NO_CONTENT)
def delete_account(payload: DeleteAccount, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    """Permanently delete the account and everything in it (wardrobe photos,
    outfits, libraries). Requires the password so a stolen token alone can't
    wipe an account."""
    if current_user.email == get_settings().demo_email:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "The shared demo account can't be deleted")
    if not verify_password(payload.password, current_user.hashed_password):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Password is incorrect")
    db.delete(current_user)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
