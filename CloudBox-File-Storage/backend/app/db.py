from contextlib import contextmanager
from sqlalchemy import create_engine, event, select
from .config import cfg
from .schema_v1 import users, events

sqlite = cfg.database_url.startswith("sqlite")
engine = create_engine(
    cfg.database_url,
    pool_pre_ping=True,
    hide_parameters=True,
    connect_args={"check_same_thread": False, "timeout": 30} if sqlite else {},
)
if sqlite:

    @event.listens_for(engine, "connect")
    def sqlite_setup(db, record):
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA journal_mode=WAL")


@contextmanager
def transaction(write=True):
    with engine.connect() as conn:
        if write and sqlite:
            conn.exec_driver_sql("BEGIN IMMEDIATE")
        yield conn
        conn.commit()


def one(db, t, *conditions, lock=False):
    query = select(t).where(*conditions)
    return db.execute(query.with_for_update() if lock else query).mappings().first()


def account(db, id, lock=True):
    return one(db, users, users.c.id == id, lock=lock)


def audit(db, owner, action):
    db.execute(events.insert().values(owner=owner, action=action))
