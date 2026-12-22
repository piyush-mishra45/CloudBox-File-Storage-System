"""Baseline schema, frozen for migration 0001."""

from sqlalchemy import (
    MetaData,
    Table,
    Column,
    String,
    DateTime,
    BigInteger,
    Integer,
    Boolean,
    ForeignKey,
    UniqueConstraint,
    ForeignKeyConstraint,
    Index,
    CheckConstraint,
    Text,
    func,
)
from uuid import uuid4
from datetime import datetime, timezone


def uid():
    return str(uuid4())


def now():
    return datetime.now(timezone.utc)


meta = MetaData()


def col(name, typ=String(64), **kw):
    return Column(name, typ, nullable=kw.pop("nullable", False), **kw)


def ref(name, target, nullable=False, action="CASCADE"):
    return Column(
        name, String(64), ForeignKey(target + ".id", ondelete=action), nullable=nullable
    )


def table(name, *cols):
    return Table(
        name,
        meta,
        col("id", primary_key=True, default=uid),
        col("created", DateTime(timezone=True), default=now),
        *cols,
    )


def owner():
    return ref("owner", "users")


def expiry():
    return col("expires", DateTime(timezone=True), index=True)


users = table(
    "users",
    col("email", String(320), unique=True),
    col("name", String(100)),
    col("password", Text),
    col("quota", BigInteger),
    col("admin", Boolean, default=False),
    col("verified", Boolean, default=False),
    col("suspended", Boolean, default=False),
    CheckConstraint("quota>=0"),
)
sessions = table("sessions", owner(), expiry(), col("digest", unique=True))
tokens = table(
    "recovery_tokens", owner(), expiry(), col("purpose"), col("digest", unique=True)
)
items = table(
    "items",
    owner(),
    col("parent", nullable=True),
    col("name", String(255)),
    col("norm", String(512)),
    col("kind"),
    col("modified", DateTime(timezone=True), default=now),
    col("trashed", nullable=True),
    col("deleted_at", DateTime(timezone=True), nullable=True),
    col("state", default="ready"),
    UniqueConstraint("id", "owner"),
    ForeignKeyConstraint(["parent", "owner"], ["items.id", "items.owner"]),
    CheckConstraint("kind in ('file','folder')"),
)
Index("ix_browse", items.c.owner, items.c.trashed, items.c.modified)
Index(
    "uq_live",
    items.c.owner,
    func.coalesce(items.c.parent, "root"),
    items.c.norm,
    unique=True,
    sqlite_where=items.c.trashed.is_(None),
    postgresql_where=items.c.trashed.is_(None),
)


def item_fk():
    return ForeignKeyConstraint(
        ["item", "owner"], ["items.id", "items.owner"], ondelete="CASCADE"
    )


versions = table(
    "file_versions",
    owner(),
    col("item"),
    item_fk(),
    col("number", Integer),
    col("key", unique=True),
    col("size", BigInteger),
    col("mime"),
    col("checksum"),
    col("scan"),
    col("current", Boolean),
    UniqueConstraint("item", "number"),
    UniqueConstraint("id", "owner"),
    CheckConstraint("size>=0"),
)
Index(
    "uq_current",
    versions.c.item,
    unique=True,
    sqlite_where=versions.c.current.is_(True),
    postgresql_where=versions.c.current.is_(True),
)
favorites = table("favorites", owner(), col("item", unique=True), item_fk())
uploads = table(
    "uploads",
    owner(),
    col("name", String(255)),
    col("parent", nullable=True),
    col("target", nullable=True),
    col("base", nullable=True),
    col("size", BigInteger),
    col("fingerprint", String(180)),
    col("state", default="pending"),
    col("result", nullable=True),
    expiry(),
    UniqueConstraint("id", "owner"),
)
parts = table(
    "upload_parts",
    ref("upload", "uploads"),
    col("number", Integer),
    col("key", unique=True),
    col("checksum"),
    col("size", BigInteger),
    UniqueConstraint("upload", "number"),
)
reservations = table(
    "quota_reservations",
    owner(),
    col("upload", unique=True),
    ForeignKeyConstraint(
        ["upload", "owner"], ["uploads.id", "uploads.owner"], ondelete="CASCADE"
    ),
    col("size", BigInteger),
    CheckConstraint("size>=0"),
)
shares = table(
    "shares",
    owner(),
    col("version"),
    ForeignKeyConstraint(
        ["version", "owner"],
        ["file_versions.id", "file_versions.owner"],
        ondelete="CASCADE",
    ),
    ref("recipient", "users", True),
    col("digest", nullable=True, unique=True),
    col("password", Text, nullable=True),
    col("cap", Integer, nullable=True),
    col("downloads", Integer, default=0),
    col("revoked", Boolean, default=False),
    expiry(),
)
transfers = table(
    "transfer_sessions", ref("share", "shares"), col("digest", unique=True), expiry()
)
events = table("audit_events", ref("owner", "users", True, "SET NULL"), col("action"))
jobs = table(
    "cleanup_jobs",
    col("key", unique=True),
    col("attempts", Integer, default=0),
    col("purge", nullable=True),
)
for t in list(meta.tables.values()):
    if "owner" in t.c:
        Index("ix_" + t.name + "_owner", t.c.owner)
Index("ix_grants", shares.c.recipient, shares.c.revoked)
