"""Maintenance commands. Run from backend/ using python -m app.manage."""

import argparse, time, re
from datetime import timedelta
from sqlalchemy import select
from .config import cfg
from .schema_v1 import (
    users,
    items,
    versions,
    parts,
    uploads,
    jobs,
    tokens,
    transfers,
    sessions,
    now,
)
from .db import transaction, account, one, audit
from .repository import release
from .drive import queue_purge
from .storage import store, storage_errors


def cleanup():
    with transaction() as db:
        for t in (transfers, tokens, sessions):
            db.execute(t.delete().where(t.c.expires <= now()))
        for u in (
            db.execute(select(uploads).where(uploads.c.expires <= now()))
            .mappings()
            .all()
        ):
            account(db, u.owner)
            release(db, u.id)
            db.execute(uploads.delete().where(uploads.c.id == u.id))
        cutoff = now() - timedelta(days=cfg.trash_retention_days)
        for i in (
            db.execute(
                select(items).where(
                    items.c.trashed == items.c.id,
                    items.c.state == "ready",
                    items.c.deleted_at <= cutoff,
                )
            )
            .mappings()
            .all()
        ):
            account(db, i.owner)
            if one(
                db,
                items,
                items.c.id == i.id,
                items.c.trashed == i.id,
                items.c.state == "ready",
            ):
                queue_purge(db, i.owner, i.id)
    with transaction() as db:
        for job in (
            db.execute(
                select(jobs)
                .order_by(jobs.c.attempts)
                .limit(500)
                .with_for_update(skip_locked=True)
            )
            .mappings()
            .all()
        ):
            try:
                store.remove(job.key)
            except storage_errors:
                db.execute(
                    jobs.update()
                    .where(jobs.c.id == job.id)
                    .values(attempts=job.attempts + 1)
                )
            else:
                db.execute(jobs.delete().where(jobs.c.id == job.id))
        for root in (
            db.execute(
                select(items).where(
                    items.c.state == "deleting", items.c.id == items.c.trashed
                )
            )
            .mappings()
            .all()
        ):
            account(db, root.owner)
            if one(db, jobs, jobs.c.purge == root.id):
                continue
            subtree = select(items.c.id).where(items.c.trashed == root.id)
            db.execute(
                items.update().where(items.c.parent.in_(subtree)).values(parent=None)
            )
            db.execute(items.delete().where(items.c.trashed == root.id))
            audit(db, root.owner, "purged")


def reconcile(apply=False):
    # Run offline with a dedicated bucket. Never remove unrelated keys.
    with transaction() as db:
        referenced = set(db.scalars(select(versions.c.key))) | set(
            db.scalars(select(parts.c.key))
        )
        known = referenced | set(db.scalars(select(jobs.c.key)))
        present = {k for k in store.keys() if re.fullmatch("[0-9a-f-]{36}", k)}
        print(
            "Missing objects",
            len(referenced - present),
            "Unreferenced objects",
            len(present - known),
        )
        if apply:
            for key in present - known:
                db.execute(jobs.insert().values(key=key))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["admin", "cleanup", "worker", "reconcile"])
    parser.add_argument("email", nargs="?")
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    if args.command == "admin":
        with transaction() as db:
            if (
                not args.email
                or not db.execute(
                    users.update()
                    .where(users.c.email == args.email.casefold())
                    .values(admin=True)
                ).rowcount
            ):
                raise SystemExit("Register that account first.")
    elif args.command == "cleanup":
        cleanup()
    elif args.command == "reconcile":
        reconcile(args.apply and not args.dry_run)
    else:
        while True:
            try:
                cleanup()
            except Exception:
                print("Cleanup failed. Retrying.", flush=True)
            time.sleep(60)


if __name__ == "__main__":
    main()
