from datetime import timedelta
from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select
from .config import cfg
from .db import one, account, audit
from .schema_v1 import shares as s, users, transfers as t, versions, items, now, uid
from .security import (
    User,
    Db,
    secret,
    digest,
    fail,
    expired,
    hasher,
    matches,
    limit,
    missing,
)
from .repository import item, version
from .storage import download

router = APIRouter()


class Grant(BaseModel):
    recipient: EmailStr | None = None
    hours: int = Field(default=24, ge=1, le=8760)
    password: str | None = Field(default=None, min_length=8, max_length=256)
    cap: int | None = Field(default=None, ge=1, le=100000)
    version_id: str | None = None


@router.post("/files/{id}/shares")
def grant(id: str, data: Grant, user=User, db=Db):
    i = item(db, user.id, id, kind="file")
    v = version(db, i, data.version_id)
    if cfg.require_scan and v.scan != "clean":
        fail(403, "quarantine", "Scan required.")
    recipient = None
    raw = None
    if data.recipient:
        target = one(
            db,
            users,
            users.c.email == data.recipient.casefold(),
            users.c.suspended.is_(False),
        )
        if not target or target.id == user.id:
            fail(400, "recipient", "Choose another registered account.")
        if data.password:
            fail(400, "password", "Use password protection for public links only.")
        recipient = target.id
    else:
        raw = secret()
    id = uid()
    db.execute(
        s.insert().values(
            id=id,
            owner=user.id,
            version=v.id,
            recipient=recipient,
            digest=digest(raw) if raw else None,
            password=hasher.hash(data.password) if data.password else None,
            expires=now() + timedelta(hours=data.hours),
            cap=data.cap,
        )
    )
    audit(db, user.id, "grant_created")
    return {
        "id": id,
        "version": v.number,
        "url": cfg.frontend_origin + "/public#" + raw if raw else None,
    }


@router.get("/shares/incoming")
@router.get("/shares/outgoing")
def grants(request: Request, user=User, db=Db):
    outgoing = request.url.path.endswith("/outgoing")
    query = (
        select(
            s.c.id,
            s.c.expires,
            s.c.downloads,
            s.c.cap,
            items.c.name,
            versions.c.number,
            versions.c.size,
            users.c.email,
        )
        .join_from(s, versions, s.c.version == versions.c.id)
        .join_from(versions, items, versions.c.item == items.c.id)
        .outerjoin(users, users.c.id == (s.c.recipient if outgoing else s.c.owner))
        .where(
            s.c.revoked.is_(False),
            s.c.owner == user.id if outgoing else s.c.recipient == user.id,
            items.c.trashed.is_(None),
        )
    )
    if not outgoing:
        query = query.where(s.c.expires > now(), users.c.suspended.is_(False))
    return db.execute(query.order_by(s.c.created.desc())).mappings().all()


@router.delete("/shares/{id}")
def revoke(id: str, user=User, db=Db):
    if not db.execute(
        s.update().where(s.c.id == id, s.c.owner == user.id).values(revoked=True)
    ).rowcount:
        missing()
    audit(db, user.id, "grant_revoked")
    return {"ok": True}


def check(db, g):
    if not g or expired(g) or g.revoked or account(db, g.owner, False).suspended:
        fail(410, "expired", "This link has expired or been revoked.")
    v = one(db, versions, versions.c.id == g.version, versions.c.owner == g.owner)
    if not v:
        missing()
    if cfg.require_scan and v.scan != "clean":
        fail(403, "quarantine", "Scan required.")
    return item(db, g.owner, v.item, kind="file"), v


def count(db, g):
    if g.cap and g.downloads >= g.cap:
        fail(410, "limit", "Download limit reached.")
    db.execute(s.update().where(s.c.id == g.id).values(downloads=s.c.downloads + 1))


class Public(BaseModel):
    token: str = Field(max_length=128)
    password: str = Field(default="", max_length=256)


@router.post("/public/transfers")
def transfer(data: Public, response: Response, db=Db):
    token = digest(data.token)
    limit("grant:" + token, 20)
    g = one(db, s, s.c.digest == token, lock=True)
    i, v = check(db, g)
    if g.password and not matches(g.password, data.password):
        fail(403, "password", "Enter the correct link password.")
    count(db, g)
    id = uid()
    value = secret()
    db.execute(
        t.insert().values(
            id=id,
            share=g.id,
            digest=digest(value),
            expires=now() + timedelta(minutes=10),
        )
    )
    response.set_cookie(
        "cb_transfer",
        value,
        httponly=True,
        samesite="strict",
        secure=cfg.app_env == "production",
        max_age=600,
        path="/api/v1/public/transfers/" + id,
    )
    return {"id": id, "name": i.name, "number": v.number}


@router.get("/public/transfers/{id}/download")
def public_download(id: str, request: Request, db=Db):
    session = one(
        db,
        t,
        t.c.id == id,
        t.c.digest == digest(request.cookies.get("cb_transfer", "")),
    )
    if not session or expired(session):
        missing()
    return download(request, *check(db, one(db, s, s.c.id == session.share)))


@router.post("/shares/{id}/download")
def incoming(id: str, request: Request, user=User, db=Db):
    g = one(db, s, s.c.id == id, s.c.recipient == user.id, lock=True)
    if not g:
        missing()
    i, v = check(db, g)
    count(db, g)
    return download(request, i, v)
