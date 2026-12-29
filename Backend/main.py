import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv

# Before the imports below: they read the environment while loading
load_dotenv(dotenv_path=Path(__file__).parent / ".env")

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from core.guardrails import MAX_UPLOAD_BYTES
from core.site import load_site
from db.database import AsyncSessionLocal, init_db
from routes import auth, upload, query, feedback, settings, figures, admin

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    await init_db()
    async with AsyncSessionLocal() as db:
        await load_site(db)     # applies the rate limits chosen by an administrator
    print("✅ Database initialized")
    yield
    # Shutdown
    print("👋 Shutting down...")

app = FastAPI(
    title="Maktab e Hikmat API",
    description="Retrieval Augmented Generation for Maktab e Hikmat",
    version="1.0.0",
    lifespan=lifespan
)

# ─── Errors: always {"detail": "<plain sentence>"} ────────
SERVER_ERROR = "Something went wrong on our side. Please try again in a moment."
STATUS_TEXT = {
    401: "Please sign in to continue.",
    403: "You do not have access to this.",
    404: "We could not find what you asked for.",
    405: "This action is not supported here.",
    413: "This request is too large.",
}
# Starlette's and FastAPI's own wording, which is not a sentence for readers
BUILT_IN_DETAILS = {"Not Found", "Method Not Allowed", "Not authenticated", "Unauthorized", "Forbidden",
                    "Request Entity Too Large", "Internal Server Error", "Bad Request"}


def error(status: int, detail: str, headers: dict | None = None) -> JSONResponse:
    return JSONResponse({"detail": detail}, status_code=status, headers=headers)


@app.exception_handler(StarletteHTTPException)
async def http_error(request: Request, exc: StarletteHTTPException):
    detail = exc.detail
    if not isinstance(detail, str) or not detail or detail in BUILT_IN_DETAILS:
        detail = STATUS_TEXT.get(exc.status_code, SERVER_ERROR if exc.status_code >= 500 else "This request could not be completed.")
    return error(exc.status_code, detail, exc.headers)


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError):
    problem = exc.errors()[0]
    field = next((str(part) for part in reversed(problem["loc"]) if isinstance(part, str)), "")
    name = field.replace("_", " ")
    kind, limits = problem["type"], problem.get("ctx") or {}
    if kind == "json_invalid" or field in ("", "body"):
        detail = "This request could not be read. Please check it and try again."
    elif field == "email":
        detail = "Please enter a valid email address."
    elif kind == "value_error" and problem["loc"][0] == "body":
        detail = str(limits.get("error", f"Please check the {name}."))
    elif kind == "missing":
        detail = f"Please fill in the {name}."
    elif kind == "string_too_long":
        detail = f"The {name} is too long. The limit is {limits['max_length']} characters."
    elif kind == "string_too_short":
        detail = f"The {name} is too short. It needs at least {limits['min_length']} characters."
    else:
        detail = f"Please check the {name}. The value is not valid."
    return error(422, detail)


# ─── Middleware ───────────────────────────────────────────
MAX_BODY_BYTES = 1024 * 1024
MAX_UPLOAD_BODY_BYTES = MAX_UPLOAD_BYTES + MAX_BODY_BYTES      # the file plus its form fields


class SafeErrors:
    """Limits the request body and turns unhandled exceptions into a plain 500.

    It sits inside CORSMiddleware, because errors handled by Starlette itself lack the CORS headers and
    the browser would report a network failure instead of the message.
    """

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        is_upload = scope["path"].rstrip("/") == "/upload/pdf"
        limit = MAX_UPLOAD_BODY_BYTES if is_upload else MAX_BODY_BYTES
        too_large = "This file is too large. The limit is 20 MB." if is_upload else STATUS_TEXT[413]
        declared = dict(scope["headers"]).get(b"content-length", b"")
        if declared.isdigit() and int(declared) > limit:
            return await error(413, too_large, {"Connection": "close"})(scope, receive, send)

        received, started = 0, False

        async def limited_receive():
            nonlocal received
            message = await receive()
            received += len(message.get("body", b""))
            if received > limit:
                raise HTTPException(413, too_large)
            return message

        async def tracked_send(message):
            nonlocal started
            started = started or message["type"] == "http.response.start"
            await send(message)

        try:
            await self.app(scope, limited_receive, tracked_send)
        except Exception:
            logger.exception("Unhandled error in %s %s", scope["method"], scope["path"])
            if started:
                raise
            await error(500, SERVER_ERROR)(scope, receive, send)


class SecurityHeaders:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        headers = {
            b"x-content-type-options": b"nosniff",
            b"x-frame-options": b"DENY",
            b"referrer-policy": b"no-referrer",
            b"cache-control": b"no-store",      # answers and files are private
        }
        if not scope["path"].startswith(("/docs", "/redoc")):       # these pages load scripts
            headers[b"content-security-policy"] = b"default-src 'none'; frame-ancestors 'none'"
        if scope["scheme"] == "https":
            headers[b"strict-transport-security"] = b"max-age=31536000"

        async def send_with_headers(message):
            if message["type"] == "http.response.start":
                present = {name.lower() for name, _ in message["headers"]}
                message["headers"] = [*message["headers"], *((k, v) for k, v in headers.items() if k not in present)]
            await send(message)

        await self.app(scope, receive, send_with_headers)


CORS_ORIGINS = [
    origin.strip().rstrip("/")
    for origin in (os.getenv("CORS_ORIGINS") or "http://localhost:3000,http://localhost:3001").split(",")
    if origin.strip()
]

# The last one added runs first
app.add_middleware(SafeErrors)
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials="*" not in CORS_ORIGINS,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Retry-After"],
)
app.add_middleware(SecurityHeaders)

# Routes
app.include_router(auth.router,     prefix="/auth",     tags=["Authentication"])
app.include_router(upload.router,   prefix="/upload",   tags=["Upload"])
app.include_router(query.router,    prefix="/query",    tags=["Query"])
app.include_router(feedback.router, prefix="/feedback", tags=["Feedback"])
app.include_router(settings.router, prefix="/settings", tags=["Settings"])
app.include_router(figures.router,  prefix="/figures",  tags=["Figures"])
app.include_router(admin.public,                        tags=["Site"])
app.include_router(admin.router,    prefix="/admin",    tags=["Admin"])

@app.get("/")
async def root():
    return {
        "message": "Maktab e Hikmat API is running",
        "docs": "/docs"
    }

@app.get("/health")
async def health():
    return {"status": "ok"}
