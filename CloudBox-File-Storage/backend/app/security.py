import hashlib, hmac, secrets, time, threading
from datetime import timezone
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import HTTPException, Request, Depends
from redis import Redis
from .config import cfg
from .db import transaction, one, account
from .schema_v1 import sessions, now

hasher = PasswordHasher()


def matches(encoded, value):
    try:
        return hasher.verify(encoded, value)
    except VerifyMismatchError:
        return False


def secret():
    return secrets.token_urlsafe(32)


def digest(raw):
    return hmac.new(
        cfg.session_secret.encode(), raw.encode(), hashlib.sha256
    ).hexdigest()


def utc(dt):
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt


def expired(row):
    return utc(row.expires) <= now()


def fail(status, code, message):
    raise HTTPException(status, {"code": code, "message": message})


def missing():
    fail(404, "not_found", "Item unavailable or access denied.")


cache = Redis.from_url(cfg.redis_url, socket_timeout=3) if cfg.redis_url else None
counts = {}
mutex = threading.Lock()


def limit(key, max_count):
    if cfg.app_env == "test":
        return
    bucket = int(time.time() // 60)
    k = f"cb:{bucket}:{digest(key)}"
    if cache:
        n = cache.pipeline().incr(k).expire(k, 120).execute()[0]
    else:
        with mutex:
            if counts.get("window") != bucket:
                counts.clear()
                counts["window"] = bucket
            n = counts[k] = counts.get(k, 0) + 1
    if n > max_count:
        fail(429, "rate_limit", "Too many attempts. Try again in one minute.")


def connection(request: Request):
    with transaction(request.method not in ("GET", "HEAD")) as db:
        yield db


Db = Depends(connection, scope="function")


def current(request: Request, db=Db):
    value = request.cookies.get("cb_session", "")
    s = one(db, sessions, sessions.c.digest == digest(value))
    if not s or expired(s):
        fail(401, "login", "Sign in to continue.")
    write = request.method not in ("GET", "HEAD")
    user = account(db, s.owner, write)
    if not user or user.suspended or not one(db, sessions, sessions.c.id == s.id):
        fail(401, "login", "Session unavailable.")
    if write and not hmac.compare_digest(
        request.headers.get("x-csrf-token", ""), digest("csrf:" + value)
    ):
        fail(403, "csrf", "Refresh this page to continue.")
    limit("user:" + user.id, 600)
    request.state.sid = s.id
    return user


User = Depends(current)


def admin(user=User):
    if not user.admin:
        fail(403, "denied", "Administrator access required.")
    return user


Admin = Depends(admin)
