P = "/api/v1"


def upload(c, data=b"Hello", **props):
    r = c.post(P + "/uploads", json={"name": "notes.txt", "size": len(data), **props})
    assert r.is_success, r.text
    id = r.json()["id"]
    path = P + "/uploads/" + id
    for n, start in enumerate(range(0, len(data), r.json()["chunk"]), 1):
        part = c.put(
            path + "/parts/" + str(n), content=data[start : start + r.json()["chunk"]]
        )
        assert part.is_success, part.text
    done = c.post(path + "/complete")
    assert done.is_success, done.text
    assert c.post(path + "/complete").json() == done.json()
    return done.json()["version"]


def first(c):
    return c.get(P + "/search?kind=file").json()["items"][0]["id"]


def test_basic(a, b):
    folder = a.post(P + "/folders", json={"name": "Portfolio"}).json()["id"]
    upload(a, b"%PDF-1.4 sample", parent=folder, name="sample.pdf")
    file = first(a)
    assert a.get(P + "/drive?parent_id=" + folder).json()["items"][0]["id"] == file
    path = P + "/files/" + file
    assert a.get(path + "/download").content == b"%PDF-1.4 sample"
    assert a.get(path + "/download", headers={"Range": "bytes=1-3"}).content == b"PDF"
    assert not b.get(P + "/search").json()["items"]
    for suffix in ("", "/versions", "/download", "/preview"):
        assert b.get(path + suffix).status_code == 404
    assert a.post(P + "/auth/logout").is_success
    assert a.get(P + "/drive").status_code == 401
