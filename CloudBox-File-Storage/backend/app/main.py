from fastapi import FastAPI, Request, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteError
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from . import auth, drive, uploads, sharing
from .config import cfg
from .schema_v1 import uid
from .db import engine
from .security import limit, cache
from .storage import store

app = FastAPI(
    title="CloudBox",
    openapi_url=None if cfg.app_env == "production" else "/openapi.json",
)
prefix = "/api/v1"
for module in (auth, drive, uploads, sharing):
    app.include_router(module.router, prefix=prefix)


def problem(code, message, status):
    return JSONResponse({"code": code, "message": message}, status_code=status)


@app.exception_handler(StarletteError)
async def http_error(request, exc):
    if isinstance(exc.detail, dict):
        return JSONResponse(exc.detail, status_code=exc.status_code)
    return problem("http", str(exc.detail), exc.status_code)


@app.exception_handler(RequestValidationError)
async def invalid(request, exc):
    return problem("validation", "Check the supplied fields and try again.", 422)


@app.exception_handler(IntegrityError)
async def duplicate(request, exc):
    return problem("conflict", "Already exists. Refresh and try again.", 409)


@app.middleware("http")
async def guard(request: Request, call_next):
    try:
        path = request.url.path
        if "/auth/" in path or "/public/" in path:
            limit("ip:" + (request.client.host if request.client else "local"), 60)
        if (
            request.method not in ("HEAD", "GET", "OPTIONS")
            and request.headers.get("origin") != cfg.frontend_origin
        ):
            result = problem("origin", "Origin not trusted.", 403)
        else:
            result = await call_next(request)
    except HTTPException as exc:
        result = await http_error(request, exc)
    except Exception:
        result = problem("unavailable", "Operation unavailable. Please retry.", 503)
    result.headers.update(
        {
            "X-Request-ID": uid(),
            "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "no-referrer",
            "Cache-Control": "private, no-store",
        }
    )
    return result


app.add_middleware(
    CORSMiddleware,
    allow_origins=[cfg.frontend_origin],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Content-Type", "X-CSRF-Token"],
)


@app.get(prefix + "/health")
def health():
    return {"ok": True}


@app.get(prefix + "/readiness")
def ready():
    with engine.connect() as db:
        db.execute(text("select id from users limit 1"))
    if cache:
        cache.ping()
    store.check()
    return {"ok": True}
