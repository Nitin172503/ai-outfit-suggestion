"""Sliding-window limiter for auth endpoints, stored in the database.

Kept in the database rather than process memory so the limit holds across
multiple server instances (and serverless functions, where memory doesn't
survive between requests in any dependable way).
"""

from datetime import datetime, timedelta

from fastapi import HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.rate_event import RateEvent

_MAX_AGE = timedelta(days=1)


def count(db: Session, key: str, window_seconds: int) -> int:
    since = datetime.utcnow() - timedelta(seconds=window_seconds)
    return db.query(RateEvent).filter(RateEvent.key == key, RateEvent.created_at >= since).count()


def hit(db: Session, key: str) -> None:
    now = datetime.utcnow()
    db.query(RateEvent).filter(RateEvent.created_at < now - _MAX_AGE).delete()
    db.add(RateEvent(key=key, created_at=now))
    db.commit()


def reset(db: Session, key: str) -> None:
    db.query(RateEvent).filter(RateEvent.key == key).delete()
    db.commit()


def client_ip(request: Request) -> str:
    if get_settings().trust_proxy_headers:
        forwarded = request.headers.get("x-forwarded-for", "")
        if forwarded:
            return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def too_many(retry_after: int) -> HTTPException:
    return HTTPException(
        status.HTTP_429_TOO_MANY_REQUESTS,
        "Too many attempts. Please wait a few minutes and try again.",
        headers={"Retry-After": str(retry_after)},
    )
