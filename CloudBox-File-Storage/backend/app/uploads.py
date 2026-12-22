from datetime import timedelta
import hashlib
from tempfile import SpooledTemporaryFile
from fastapi import APIRouter, Request, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from .config import cfg
from .db import one, audit
from .repository import (
    item,
    version,
    parent,
    collision,
    create,
    capacity,
    release,
    add_version,
)
from .schema_v1 import uploads, reservations, parts, uid, now, jobs
from .security import User, Db, fail, missing, expired
from .storage import assemble, store, storage_errors

router = APIRouter()
CHUNK = 6 * 1024**2


class Start(BaseModel):
    name: str
    size: int = Field(ge=0)
    parent: str | None = None
    target: str | None = None
    fingerprint: str = Field(default="", max_length=180)


def lookup(db, owner, id):
    u = one(db, uploads, uploads.c.id == id, uploads.c.owner == owner)
    if not u:
        missing()
    return u


def describe(db, u):
    return {
        **u,
        "chunk": CHUNK,
        "parts": list(db.scalars(select(parts.c.number).where(parts.c.upload == u.id))),
    }


def pending(u):
    if u.state != "pending" or expired(u):
        fail(409, "closed", "Upload is closed. Start a new transfer.")


@router.post("/uploads")
def start(data: Start, user=User, db=Db):
    if data.size > cfg.max_file_bytes:
        fail(413, "size", "File exceeds the upload limit.")
    capacity(db, user, data.size)
    base = None
    if data.target:
        i = item(db, user.id, data.target, kind="file")
        base = version(db, i).id
        data.name = i.name
        data.parent = i.parent
    else:
        parent(db, user.id, data.parent)
        data.name = collision(db, user.id, data.parent, data.name)[0]
    id = uid()
    db.execute(
        uploads.insert().values(
            id=id,
            owner=user.id,
            base=base,
            expires=now() + timedelta(hours=24),
            **data.model_dump(),
        )
    )
    db.execute(reservations.insert().values(owner=user.id, size=data.size, upload=id))
    return describe(db, lookup(db, user.id, id))


@router.get("/uploads")
def active(user=User, db=Db):
    return [
        describe(db, u)
        for u in db.execute(
            select(uploads).where(
                uploads.c.owner == user.id,
                uploads.c.state == "pending",
                uploads.c.expires > now(),
            )
        ).mappings()
    ]


@router.get("/uploads/{id}")
def status(id: str, user=User, db=Db):
    return describe(db, lookup(db, user.id, id))


async def stream_part(request: Request):
    with SpooledTemporaryFile(max_size=512 * 1024) as f:
        checksum = hashlib.sha256()
        async for data in request.stream():
            if f.tell() + len(data) > CHUNK:
                fail(413, "size", "Part too large.")
            checksum.update(data)
            f.write(data)
        yield f, checksum.hexdigest()


@router.put("/uploads/{id}/parts/{number}")
def put(id: str, number: int, body=Depends(stream_part), user=User, db=Db):
    u = lookup(db, user.id, id)
    pending(u)
    f, checksum = body
    size = f.tell()
    if number < 1 or not size or size != min(CHUNK, u.size - (number - 1) * CHUNK):
        fail(400, "length", "Unexpected part size.")
    previous = one(db, parts, parts.c.upload == id, parts.c.number == number)
    if previous:
        if checksum != previous.checksum:
            fail(409, "checksum", "Part does not match. Cancel and start again.")
    else:
        key = uid()
        store.put(key, f)
        db.execute(
            parts.insert().values(
                upload=id, number=number, key=key, checksum=checksum, size=size
            )
        )
    return {"checksum": checksum}


@router.post("/uploads/{id}/complete")
def finish(id: str, user=User, db=Db):
    u = lookup(db, user.id, id)
    if u.state == "ready":
        return {"version": u.result}
    pending(u)
    rows = (
        db.execute(select(parts).where(parts.c.upload == id).order_by(parts.c.number))
        .mappings()
        .all()
    )
    if sum(r.size for r in rows) != u.size:
        fail(409, "incomplete", "Upload missing parts.")
    if u.target:
        i = item(db, user.id, u.target, kind="file")
        if version(db, i).id != u.base:
            fail(409, "stale", "Newer version exists. Restart upload.")
    else:
        parent(db, user.id, u.parent)
        collision(db, user.id, u.parent, u.name)
    key = uid()
    try:
        info = assemble(key, rows, u.size)
    except storage_errors:
        db.execute(jobs.insert().values(key=key))
        db.execute(uploads.update().where(uploads.c.id == id).values(state="failed"))
        release(db, id)
        db.commit()
        fail(503, "storage", "Storage failed. Retry the upload.")
    if not u.target:
        i = item(db, user.id, create(db, user.id, u.parent, u.name, "file"))
    result = add_version(db, i, info)
    db.execute(
        uploads.update().where(uploads.c.id == id).values(state="ready", result=result)
    )
    release(db, id)
    audit(db, user.id, "version_created")
    return {"version": result}


@router.delete("/uploads/{id}")
def abort(id: str, user=User, db=Db):
    u = lookup(db, user.id, id)
    if u.state == "pending":
        release(db, id)
        db.execute(uploads.delete().where(uploads.c.id == id))
    return {"ok": True}
