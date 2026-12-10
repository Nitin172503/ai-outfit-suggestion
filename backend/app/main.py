import logging

from fastapi import FastAPI, Response
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from starlette.middleware.base import BaseHTTPMiddleware

from app.api.routes import auth, colorbook, libraries, outfits, wardrobe
from app.core.config import get_settings
from app.db.session import SessionLocal

settings = get_settings()
logger = logging.getLogger("outfit_ai")

# Interactive docs are handy in development and just extra attack surface in
# production.
is_prod = settings.environment.lower() == "production"
app = FastAPI(
    title=settings.app_name,
    docs_url=None if is_prod else "/docs",
    redoc_url=None if is_prod else "/redoc",
    openapi_url=None if is_prod else "/openapi.json",
)

# Auth is a bearer token in the Authorization header, not a cookie, so
# credentialed cross-site requests aren't needed (or wanted).
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault("X-Frame-Options", "DENY")
        return response


app.add_middleware(SecurityHeadersMiddleware)

app.include_router(auth.router, prefix="/api")
app.include_router(wardrobe.router, prefix="/api")
app.include_router(outfits.router, prefix="/api")
app.include_router(libraries.router, prefix="/api")
app.include_router(colorbook.router, prefix="/api")


@app.get("/api/health")
def health(response: Response):
    """Liveness + database reachability, for load balancers and uptime checks."""
    try:
        with SessionLocal() as db:
            db.execute(text("SELECT 1"))
    except Exception:  # noqa: BLE001 - any DB failure means "not healthy"
        logger.exception("health check: database unreachable")
        response.status_code = 503
        return {"status": "unavailable", "database": "down"}
    return {"status": "ok", "database": "up"}
