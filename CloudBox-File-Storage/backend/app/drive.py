from datetime import datetime
from typing import Literal
from fastapi import APIRouter, Request, Query
from pydantic import BaseModel
from sqlalchemy import select, func, and_, or_
from .schema_v1 import (
    items as t,
    versions as v,
    favorites as f,
    shares,
    users,
    now,
    uid,
    jobs,
)
from .repository import (
    create,
    item,
    parent,
    collision,
    usage,
    capacity,
    version,
    add_version,
)
from .security import User, Admin, Db, fail, missing, utc
from .storage import download, assemble
from .db import one, audit

router = APIRouter()


def listing(db, owner):
    return (
        select(
            t,
            v.c.size,
            v.c.mime,
            v.c.number,
            v.c.id.label("version"),
            v.c.scan,
            (f.c.id.is_not(None)).label("starred"),
        )
        .outerjoin(v, and_(v.c.item == t.c.id, v.c.current.is_(True)))
        .outerjoin(f, f.c.item == t.c.id)
        .where(t.c.owner == owner, t.c.state == "ready")
    )


def trail(db, owner, p):
    result = []
    while p:
        node = parent(db, owner, p)
        result.append({"name": node.name, "id": node.id})
        p = node.parent
    return result[::-1]


@router.get("/drive")
@router.get("/recent")
@router.get("/favorites")
@router.get("/trash")
@router.get("/search")
def browse(
    request: Request,
    user=User,
    db=Db,
    parent_id: str | None = None,
    q: str = "",
    kind: Literal["file", "folder"] | None = None,
    minimum: int | None = None,
    maximum: int | None = None,
    after: datetime | None = None,
    sort: Literal["name", "size", "modified"] = "name",
    desc: bool = False,
    cursor: str | None = None,
    limit: int = Query(80, ge=1, le=200),
):
    section = request.url.path.split("/")[-1]
    stmt = listing(db, user.id)
    crumbs = []
    if section == "trash":
        stmt = stmt.where(t.c.trashed == t.c.id)
    else:
        stmt = stmt.where(t.c.trashed.is_(None))
    if section == "drive":
        crumbs = trail(db, user.id, parent_id)
        stmt = stmt.where(t.c.parent == parent_id)
    if section == "favorites":
        stmt = stmt.where(f.c.id.is_not(None))
    if section == "recent":
        stmt = stmt.where(t.c.kind == "file")
    if q:
        stmt = stmt.where(t.c.norm.contains(q.casefold(), autoescape=True))
    if kind:
        stmt = stmt.where(t.c.kind == kind)
    if minimum is not None:
        stmt = stmt.where(v.c.size >= minimum)
    if maximum is not None:
        stmt = stmt.where(v.c.size <= maximum)
    if after:
        stmt = stmt.where(t.c.modified >= utc(after))
    order = {
        "name": t.c.norm,
        "size": func.coalesce(v.c.size, -1),
        "modified": t.c.modified,
    }[sort]
    if cursor:
        point = db.scalar(
            stmt.with_only_columns(order, maintain_column_froms=True).where(
                t.c.id == cursor
            )
        )
        if point is None:
            fail(400, "cursor", "Refresh this list.")
        stmt = stmt.where(
            or_(
                order < point if desc else order > point,
                and_(order == point, t.c.id > cursor),
            )
        )
    rows = (
        db.execute(
            stmt.order_by(order.desc() if desc else order, t.c.id).limit(limit + 1)
        )
        .mappings()
        .all()
    )
    return {
        "items": rows[:limit],
        "cursor": rows[limit - 1].id if len(rows) > limit else None,
        "breadcrumbs": crumbs,
    }


@router.get("/me/storage")
def meter(user=User, db=Db):
    return {**usage(db, user.id), "quota": user.quota}


@router.get("/admin/usage")
def totals(user=Admin, db=Db):
    return {
        "accounts": db.scalar(select(func.count()).select_from(users)),
        "bytes": db.scalar(select(func.sum(v.c.size))) or 0,
        "versions": db.scalar(select(func.count()).select_from(v)),
    }


class Folder(BaseModel):
    name: str
    parent: str | None = None


@router.post("/folders")
def mkdir(data: Folder, user=User, db=Db):
    return {"id": create(db, user.id, data.parent, data.name, "folder")}


class Edit(BaseModel):
    name: str | None = None
    parent: str | None = None
    starred: bool | None = None


def destination(db, i, data):
    p = data.parent if "parent" in data.model_fields_set else i.parent
    if p == i.id or any(x["id"] == i.id for x in trail(db, i.owner, p)):
        fail(409, "cycle", "Cannot move into this folder.")
    name, norm = collision(
        db, i.owner, p, data.name if data.name is not None else i.name, i.id
    )
    return dict(parent=p, name=name, norm=norm, modified=now())


@router.patch("/files/{id}")
@router.patch("/folders/{id}")
def edit(id: str, data: Edit, request: Request, user=User, db=Db):
    i = item(db, user.id, id, kind=request.url.path.split("/")[-2][:-1])
    if data.starred is not None:
        db.execute(f.delete().where(f.c.item == id))
        if data.starred:
            db.execute(f.insert().values(item=id, owner=user.id))
    if data.model_fields_set - {"starred"}:
        db.execute(t.update().where(t.c.id == id).values(**destination(db, i, data)))
    return {"ok": True}


@router.get("/files/{id}")
def metadata(id: str, user=User, db=Db):
    item(db, user.id, id, kind="file")
    return db.execute(listing(db, user.id).where(t.c.id == id)).mappings().one()


@router.get("/files/{id}/versions")
def history(id: str, user=User, db=Db):
    item(db, user.id, id, kind="file")
    return (
        db.execute(
            select(
                v.c.id,
                v.c.number,
                v.c.size,
                v.c.created,
                v.c.mime,
                v.c.checksum,
                v.c.current,
                v.c.owner,
                v.c.scan,
            )
            .where(v.c.item == id, v.c.owner == user.id)
            .order_by(v.c.number.desc())
        )
        .mappings()
        .all()
    )


@router.get("/files/{id}/download")
@router.get("/files/{id}/preview")
def read(id: str, request: Request, version_id: str | None = None, user=User, db=Db):
    i = item(db, user.id, id, kind="file")
    return download(
        request, i, version(db, i, version_id), request.url.path.endswith("/preview")
    )


@router.post("/files/{id}/versions/{version_id}/restore")
def restore_version(id: str, version_id: str, user=User, db=Db):
    i = item(db, user.id, id, kind="file")
    original = version(db, i, version_id)
    capacity(db, user, original.size)
    return {"version": add_version(db, i, assemble(uid(), [original], original.size))}


@router.post("/files/{id}/copy")
def copy_file(id: str, data: Folder, user=User, db=Db):
    source = version(db, item(db, user.id, id, kind="file"))
    capacity(db, user, source.size)
    target = create(db, user.id, data.parent, data.name, "file")
    add_version(db, item(db, user.id, target), assemble(uid(), [source], source.size))
    return {"id": target}


@router.post("/items/{id}/trash")
def trash(id: str, user=User, db=Db):
    item(db, user.id, id)
    layer = [id]
    while layer:
        db.execute(
            t.update()
            .where(t.c.owner == user.id, t.c.id.in_(layer))
            .values(trashed=id, deleted_at=now())
        )
        layer = list(
            db.scalars(
                select(t.c.id).where(
                    t.c.owner == user.id, t.c.parent.in_(layer), t.c.trashed.is_(None)
                )
            )
        )
    affected = (
        select(v.c.id)
        .join(t, t.c.id == v.c.item)
        .where(t.c.trashed == id, t.c.owner == user.id)
    )
    db.execute(
        shares.update().where(shares.c.version.in_(affected)).values(revoked=True)
    )
    audit(db, user.id, "trashed")
    return {"ok": True}


@router.post("/trash/{id}/restore")
def recover(id: str, data: Edit = Edit(), user=User, db=Db):
    i = item(db, user.id, id, True)
    if i.trashed != id:
        missing()
    if (
        i.parent
        and "parent" not in data.model_fields_set
        and not one(db, t, t.c.id == i.parent, t.c.trashed.is_(None))
    ):
        fail(409, "destination", "Choose a destination for this item.")
    db.execute(t.update().where(t.c.id == id).values(**destination(db, i, data)))
    db.execute(
        t.update()
        .where(t.c.trashed == id, t.c.owner == user.id)
        .values(trashed=None, deleted_at=None)
    )
    return {"ok": True}


def queue_purge(db, owner, id):
    i = item(db, owner, id, True)
    if i.trashed != id:
        missing()
    db.execute(
        t.update().where(t.c.trashed == id, t.c.owner == owner).values(state="deleting")
    )
    for key in db.scalars(
        select(v.c.key)
        .join(t, t.c.id == v.c.item)
        .where(t.c.trashed == id, t.c.owner == owner)
    ):
        db.execute(jobs.insert().values(key=key, purge=id))
    audit(db, owner, "purge_queued")


@router.delete("/trash/{id}")
def purge(id: str, confirm: bool = False, user=User, db=Db):
    if not confirm:
        fail(400, "confirm", "Confirm permanent deletion.")
    queue_purge(db, user.id, id)
    return {"queued": True}
