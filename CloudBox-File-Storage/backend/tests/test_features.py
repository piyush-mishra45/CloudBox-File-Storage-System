from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from test_drive import upload, first, P
from conftest import client
from app.db import transaction
from app.schema_v1 import users, now
from app.manage import cleanup
from app.storage import store
from app import security

M = 1024**2


def test_bytes_versions_and_cleanup(a):
    one = upload(a, b"a" * (3 * M))
    id = first(a)
    upload(a, b"b" * (2 * M), target=id)

    def used():
        return a.get(P + "/me/storage").json()

    assert used()["used"] == 5 * M
    assert a.post(f"{P}/files/{id}/versions/{one}/restore").is_success
    assert used()["used"] == 8 * M and used()["active"] == 3 * M
    assert a.post(f"{P}/items/{id}/trash").is_success
    assert used()["trashed"] == 8 * M
    assert a.delete(f"{P}/trash/{id}?confirm=true").is_success
    cleanup()
    assert used()["used"] == 0


def test_concurrent_and_cancel(a):
    with transaction() as db:
        db.execute(users.update().values(quota=10 * M))

    def start(n):
        return a.post(P + "/uploads", json={"name": str(n), "size": 7 * M})

    with ThreadPoolExecutor(2) as pool:
        r = list(pool.map(start, [1, 2]))
    assert sorted(x.status_code for x in r) == [200, 409]
    assert a.delete(
        P + "/uploads/" + next(x for x in r if x.is_success).json()["id"]
    ).is_success
    assert a.get(P + "/me/storage").json()["reserved"] == 0


def test_public(a, monkeypatch):
    upload(a)
    id = first(a)
    url = f"{P}/files/{id}/shares"

    def grant(**opts):
        return a.post(url, json=opts).json()

    g = grant(cap=1, password="pass word")
    upload(a, b"later", target=id)
    c = client()

    def start(g, password=""):
        return c.post(
            P + "/public/transfers",
            json={"token": g["url"].split("#")[1], "password": password},
        )

    assert start(g).status_code == 403
    path = P + "/public/transfers/" + start(g, "pass word").json()["id"] + "/download"
    assert start(g, "pass word").status_code == 410
    assert c.get(path).content == b"Hello"
    assert c.get(path, headers={"Range": "bytes=-2"}).content == b"lo"
    assert a.delete(P + "/shares/" + g["id"]).is_success
    assert c.get(path).status_code == 410
    g = grant()
    monkeypatch.setattr(security, "now", lambda: now() + timedelta(days=2))
    assert start(g).status_code == 410


def test_tree_and_recipient(a, b):
    def folder(name, parent=None):
        return a.post(P + "/folders", json=dict(name=name, parent=parent))

    root = folder("Portfolio").json()["id"]
    assert folder(" PORTFOLIO ").status_code == 409
    sub = folder("nested", root).json()["id"]
    assert a.patch(P + "/folders/" + root, json={"parent": sub}).status_code == 409
    upload(a, parent=sub)
    id = first(a)
    g = a.post(f"{P}/files/{id}/shares", json={"recipient": "bea@example.org"}).json()
    assert b.post(P + "/shares/" + g["id"] + "/download").content == b"Hello"
    assert b.get(P + "/files/" + id).status_code == 404
    assert a.post(P + "/items/" + root + "/trash").is_success
    assert not a.get(P + "/search").json()["items"]
    assert a.post(P + "/trash/" + root + "/restore").is_success
    assert first(a) == id
    assert b.get(P + "/shares/incoming").json() == []


def test_storage_failure(a, monkeypatch):
    upload(a)
    id = first(a)
    path = (
        P
        + "/uploads/"
        + a.post(P + "/uploads", json=dict(name="abc", size=1, target=id)).json()["id"]
    )
    a.put(path + "/parts/1", content=b"x")

    def error(*args):
        raise OSError()

    monkeypatch.setattr(store, "put", error)
    assert a.post(path + "/complete").status_code == 503
    assert a.get(P + "/files/" + id + "/download").content == b"Hello"
    assert a.get(P + "/me/storage").json()["reserved"] == 0


def test_resume(a, b):
    data = b"k" * (6 * M)
    path = (
        P
        + "/uploads/"
        + a.post(P + "/uploads", json=dict(name="abc", size=len(data) + 1)).json()["id"]
    )
    assert a.put(path + "/parts/1", content=data).is_success
    assert b.put(path + "/parts/2", content=b"a").status_code == 404
    assert a.get(path).json()["parts"] == [1]
    assert a.post(path + "/complete").status_code == 409
    assert a.put(path + "/parts/2", content=b"e").is_success
    assert a.post(path + "/complete").is_success
    assert a.get(P + "/files/" + first(a) + "/download").content == data + b"e"


def test_access(a):
    assert (
        a.post(
            P + "/folders",
            headers={"origin": "https://untrusted.example"},
            json={"name": "bad"},
        ).status_code
        == 403
    )
    assert (
        a.post(
            P + "/folders", headers={"x-csrf-token": "bad"}, json={"name": "bad"}
        ).status_code
        == 403
    )
    assert a.get(P + "/admin/users").status_code == 403
    assert (
        a.post(P + "/uploads", json=dict(name="large", size=101 * M)).status_code == 413
    )
    assert a.post(P + "/folders", json={"name": "../unsafe"}).status_code == 422


def test_recovery(a):
    from pathlib import Path

    email = "alex@example.org"
    a.post(P + "/auth/forgot-password", json={"email": email})
    token = next(
        p.read_text().split("#")[1]
        for p in sorted(
            Path(".private/mailbox").glob("*"),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        if "/reset#" in p.read_text()
    )
    data = dict(token=token, password="new passphrase")
    assert a.post(P + "/auth/reset-password", json=data).is_success
    assert a.post(P + "/auth/reset-password", json=data).status_code == 400
    assert a.get(P + "/me").status_code == 401
    assert a.post(
        P + "/auth/login", json={"email": email, "password": data["password"]}
    ).is_success


def test_storage_contract():
    from io import BytesIO
    from app.schema_v1 import uid

    key = uid()
    store.put(key, BytesIO(b"cloudbox"))
    assert b"".join(store.read(key, 1, 3)) == b"lou"
    store.remove(key)
    store.remove(key)


def test_cleanup_retries_and_quarantine(a, monkeypatch):
    from app.config import cfg

    monkeypatch.setattr(cfg, "require_scan", True)
    upload(a)
    id = first(a)
    assert a.post(P + "/files/" + id + "/shares", json={}).status_code == 403
    assert a.get(P + "/files/" + id + "/download").status_code == 403
    a.post(P + "/items/" + id + "/trash")
    a.delete(P + "/trash/" + id + "?confirm=true")

    def failing(key):
        raise OSError("offline")

    with monkeypatch.context() as patch:
        patch.setattr(store, "remove", failing)
        cleanup()
        assert a.get(P + "/me/storage").json()["trashed"] == 5
    cleanup()
    assert a.get(P + "/me/storage").json()["used"] == 0


def test_copy_conflict_search_and_cursor(a):
    upload(a, b"<svg/>", name="icon.svg")
    id = first(a)
    assert a.get(P + "/files/" + id + "/preview").status_code == 415
    assert a.post(P + "/files/" + id + "/copy", json={"name": "other.svg"}).is_success
    assert a.get(P + "/me/storage").json()["used"] == 12
    page = a.get(P + "/search?limit=1").json()
    assert page["items"][0]["name"] == "icon.svg"
    last = a.get(P + "/search?limit=1&cursor=" + page["cursor"]).json()
    assert last["items"][0]["name"] == "other.svg"
    assert last["cursor"] is None
    assert a.patch(P + "/files/" + id, json={"starred": True}).is_success
    assert len(a.get(P + "/favorites").json()["items"]) == 1
