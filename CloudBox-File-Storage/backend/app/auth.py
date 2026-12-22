from datetime import timedelta
from email.message import EmailMessage
from pathlib import Path
import smtplib, ssl
from fastapi import APIRouter, Request, Response, BackgroundTasks
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select
from .config import cfg
from .db import one, audit, account
from .schema_v1 import users, sessions, tokens, events, now, uid
from .security import (
    hasher,
    matches,
    digest,
    secret,
    fail,
    expired,
    limit,
    Db,
    User,
    Admin,
)

router = APIRouter()
Password = Field(min_length=10, max_length=256)


class Address(BaseModel):
    email: EmailStr


class Credentials(Address):
    password: str = Field(min_length=1, max_length=256)


class Signup(Credentials):
    name: str = Field(min_length=1, max_length=100)
    password: str = Password


class Token(BaseModel):
    token: str = Field(max_length=128)


class Reset(Token):
    password: str = Password


class Profile(BaseModel):
    name: str = Field(min_length=1, max_length=100)


def deliver(email, purpose, raw):
    url = f"{cfg.frontend_origin}/{purpose}#{raw}"
    if cfg.app_env != "production":
        path = Path(".private/mailbox")
        path.mkdir(parents=True, exist_ok=True)
        (path / (uid() + ".txt")).write_text(email + "\n" + url, encoding="utf8")
        return
    msg = EmailMessage()
    msg["Subject"] = "CloudBox account request"
    msg["To"] = email
    msg["From"] = cfg.email_from
    msg.set_content("Use this one-time link within 30 minutes.\n" + url)
    with smtplib.SMTP(cfg.smtp_host, cfg.smtp_port, timeout=10) as server:
        server.starttls(context=ssl.create_default_context())
        if cfg.smtp_user:
            server.login(cfg.smtp_user, cfg.smtp_password)
        server.send_message(msg)


def issue(db, user, purpose, tasks):
    raw = secret()
    db.execute(
        tokens.delete().where(tokens.c.owner == user.id, tokens.c.purpose == purpose)
    )
    db.execute(
        tokens.insert().values(
            owner=user.id,
            purpose=purpose,
            digest=digest(raw),
            expires=now() + timedelta(minutes=30),
        )
    )
    tasks.add_task(deliver, user.email, purpose, raw)


def consume(db, raw, purpose):
    token = one(db, tokens, tokens.c.digest == digest(raw), tokens.c.purpose == purpose)
    if (
        not token
        or expired(token)
        or db.execute(tokens.delete().where(tokens.c.id == token.id)).rowcount != 1
    ):
        fail(400, "invalid_token", "That link has expired or was already used.")
    return token.owner


def public_user(u):
    return {
        k: u[k]
        for k in ("id", "name", "email", "admin", "verified", "quota", "suspended")
    }


def signin(db, user, response):
    raw = secret()
    db.execute(
        sessions.insert().values(
            owner=user.id, digest=digest(raw), expires=now() + timedelta(days=7)
        )
    )
    response.set_cookie(
        "cb_session",
        raw,
        httponly=True,
        samesite="lax",
        secure=cfg.app_env == "production",
        max_age=604800,
    )
    audit(db, user.id, "signed_in")
    return {**public_user(user), "csrf": digest("csrf:" + raw)}


@router.post("/auth/register")
def register(data: Signup, response: Response, tasks: BackgroundTasks, db=Db):
    email = data.email.casefold()
    if one(db, users, users.c.email == email):
        fail(409, "registered", "Email already registered.")
    id = uid()
    db.execute(
        users.insert().values(
            id=id,
            email=email,
            name=data.name.strip() or "Member",
            password=hasher.hash(data.password),
            quota=cfg.default_quota_bytes,
        )
    )
    u = account(db, id)
    issue(db, u, "verify", tasks)
    if cfg.app_env == "production":
        return {"verification_required": True}
    return signin(db, u, response)


@router.post("/auth/login")
def login(data: Credentials, response: Response, db=Db):
    email = data.email.casefold()
    limit("email:" + email, 10)
    u = one(db, users, users.c.email == email, lock=True)
    if not u or not matches(u.password, data.password) or u.suspended:
        fail(401, "credentials", "Email or password unavailable.")
    if cfg.app_env == "production" and not u.verified:
        fail(403, "verify", "Verify your email before signing in.")
    return signin(db, u, response)


@router.post("/auth/logout")
def logout(request: Request, response: Response, user=User, db=Db):
    db.execute(sessions.delete().where(sessions.c.id == request.state.sid))
    response.delete_cookie("cb_session")
    return {"ok": True}


@router.post("/auth/verify")
def verify(data: Token, db=Db):
    db.execute(
        users.update()
        .where(users.c.id == consume(db, data.token, "verify"))
        .values(verified=True)
    )
    return {"ok": True}


@router.post("/auth/forgot-password")
def forgot(data: Address, tasks: BackgroundTasks, db=Db):
    email = data.email.casefold()
    limit("recover:" + email, 4)
    user = one(db, users, users.c.email == email, lock=True)
    if user:
        issue(db, user, "reset", tasks)
    return {"message": "If the account exists, a link is on its way."}


@router.post("/auth/reset-password")
def reset(data: Reset, db=Db):
    id = consume(db, data.token, "reset")
    db.execute(
        users.update()
        .where(users.c.id == id)
        .values(password=hasher.hash(data.password), verified=True)
    )
    db.execute(sessions.delete().where(sessions.c.owner == id))
    audit(db, id, "password_reset")
    return {"ok": True}


@router.get("/me")
def me(request: Request, user=User):
    return {
        **public_user(user),
        "csrf": digest("csrf:" + request.cookies["cb_session"]),
        "local": cfg.app_env != "production",
        "maxFile": cfg.max_file_bytes,
    }


@router.patch("/me")
def edit(data: Profile, user=User, db=Db):
    db.execute(
        users.update()
        .where(users.c.id == user.id)
        .values(name=data.name.strip() or "Member")
    )
    return {"ok": True}


@router.get("/me/sessions")
def active(request: Request, user=User, db=Db):
    return [
        dict(row._mapping, current=row.id == request.state.sid)
        for row in db.execute(
            select(sessions.c.id, sessions.c.created, sessions.c.expires).where(
                sessions.c.owner == user.id, sessions.c.expires > now()
            )
        )
    ]


@router.delete("/me/sessions/{id}")
def revoke(id: str, user=User, db=Db):
    db.execute(
        sessions.delete().where(sessions.c.owner == user.id, sessions.c.id == id)
    )
    return {"ok": True}


@router.get("/me/activity")
def activity(user=User, db=Db):
    return (
        db.execute(
            select(events)
            .where(events.c.owner == user.id)
            .order_by(events.c.created.desc())
            .limit(50)
        )
        .mappings()
        .all()
    )


@router.get("/admin/events")
def log(user=Admin, db=Db):
    return (
        db.execute(select(events).order_by(events.c.created.desc()).limit(100))
        .mappings()
        .all()
    )


@router.get("/admin/users")
def accounts(user=Admin, db=Db):
    return [
        public_user(u)
        for u in db.execute(select(users).order_by(users.c.email)).mappings()
    ]


class Changes(BaseModel):
    suspended: bool | None = None
    quota: int | None = Field(default=None, ge=0, le=2**62)


@router.patch("/admin/users/{id}")
def change(id: str, data: Changes, user=Admin, db=Db):
    if id == user.id or not account(db, id) or not data.model_dump(exclude_none=True):
        fail(400, "invalid", "Select another account and an action.")
    db.execute(
        users.update()
        .where(users.c.id == id)
        .values(**data.model_dump(exclude_none=True))
    )
    if data.suspended:
        db.execute(sessions.delete().where(sessions.c.owner == id))
    audit(db, user.id, "account_updated")
    return {"ok": True}
