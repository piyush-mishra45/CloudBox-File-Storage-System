"""Open a second application process over the same durable state."""

import os
import subprocess
import sys
from pathlib import Path
from test_drive import upload, first, P
from app.db import engine


def test_reopen(a):
    upload(a, b"%PDF-1.4 A", name="portfolio.pdf")
    id = first(a)
    url = a.post(f"{P}/files/{id}/shares", json={}).json()["url"]
    upload(a, b"%PDF-1.4 B", target=id)
    engine.dispose()
    script = """
import os
from fastapi.testclient import TestClient
from app.main import app
c=TestClient(app,headers={"origin":"http://localhost:5173"})
res=c.post("/api/v1/auth/login",json={"email":"alex@example.org","password":"test passphrase"})
assert res.is_success
path="/api/v1/files/"+os.environ["FILE_ID"]
assert c.get(path+"/download").content==b"%PDF-1.4 B"
assert len(c.get(path+"/versions").json())==2
transfer=c.post("/api/v1/public/transfers",json={"token":os.environ["SHARE_TOKEN"]}).json()
assert c.get("/api/v1/public/transfers/"+transfer["id"]+"/download").content==b"%PDF-1.4 A"
"""
    subprocess.run(
        [sys.executable, "-c", script],
        cwd=Path(__file__).resolve().parents[1],
        env={**os.environ, "FILE_ID": id, "SHARE_TOKEN": url.split("#")[1]},
        check=True,
        timeout=40,
    )
