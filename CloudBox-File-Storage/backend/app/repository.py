import unicodedata
from sqlalchemy import select, func
from .schema_v1 import items, versions, reservations, parts, jobs
from .db import one
from .security import missing, fail


def normalized(name):
    name = unicodedata.normalize("NFKC", name).strip()
    if (
        not name
        or len(name) > 220
        or name.endswith(".")
        or any(
            c in '<>:"/\\|?*' or unicodedata.category(c).startswith("C") for c in name
        )
    ):
        fail(422, "name", "Choose a valid name without path characters.")
    return name, name.casefold()


def item(db, owner, id, trash=False, kind=None):
    i = one(
        db, items, items.c.id == id, items.c.owner == owner, items.c.state == "ready"
    )
    if not i or bool(i.trashed) != trash or (kind and i.kind != kind):
        missing()
    return i


def parent(db, owner, id):
    if id is not None:
        return item(db, owner, id, kind="folder")


def version(db, i, id=None):
    v = one(
        db,
        versions,
        versions.c.item == i.id,
        versions.c.owner == i.owner,
        versions.c.id == id if id else versions.c.current.is_(True),
    )
    if not v:
        missing()
    return v


def collision(db, owner, parent_id, name, ignore=None):
    label, norm = normalized(name)
    if one(
        db,
        items,
        items.c.owner == owner,
        items.c.parent == parent_id,
        items.c.norm == norm,
        items.c.trashed.is_(None),
        items.c.id != ignore,
    ):
        fail(
            409, "duplicate", "Name already in use. Rename it or upload a new version."
        )
    return label, norm


def create(db, owner, p, name, kind):
    parent(db, owner, p)
    label, norm = collision(db, owner, p, name)
    return db.execute(
        items.insert().values(name=label, norm=norm, kind=kind, owner=owner, parent=p)
    ).inserted_primary_key[0]


def usage(db, owner):
    sums = dict(active=0, historical=0, trashed=0, reserved=0)
    for trashed, current, total in db.execute(
        select(
            items.c.trashed.is_not(None).label("deleted"),
            versions.c.current,
            func.sum(versions.c.size),
        )
        .join(items, items.c.id == versions.c.item)
        .where(items.c.owner == owner)
        .group_by(items.c.trashed.is_not(None), versions.c.current)
    ):
        sums["trashed" if trashed else "active" if current else "historical"] += int(
            total
        )
    sums["reserved"] = int(
        db.scalar(
            select(func.sum(reservations.c.size)).where(reservations.c.owner == owner)
        )
        or 0
    )
    return {**sums, "used": sum(sums.values())}


def capacity(db, user, n):
    if usage(db, user.id)["used"] + n > user.quota:
        fail(409, "quota", "Storage full. Empty trash or cancel pending uploads.")


def add_version(db, i, info):
    old = one(db, versions, versions.c.item == i.id, versions.c.current.is_(True))
    if old:
        db.execute(
            versions.update().where(versions.c.id == old.id).values(current=False)
        )
    db.execute(items.update().where(items.c.id == i.id).values(modified=func.now()))
    return db.execute(
        versions.insert().values(
            owner=i.owner,
            item=i.id,
            number=old.number + 1 if old else 1,
            current=True,
            **info,
        )
    ).inserted_primary_key[0]


def release(db, id):
    for key in db.scalars(select(parts.c.key).where(parts.c.upload == id)):
        db.execute(jobs.insert().values(key=key))
    db.execute(parts.delete().where(parts.c.upload == id))
    db.execute(reservations.delete().where(reservations.c.upload == id))
