"""Private object storage. Only internally generated UUID keys reach adapters."""

import shutil, re, hashlib
from tempfile import TemporaryFile
from contextlib import closing
from typing import Protocol, BinaryIO
from urllib.parse import quote
from fastapi import Request
from fastapi.responses import StreamingResponse
from PIL import Image
from botocore.exceptions import BotoCoreError, ClientError
from .config import cfg
from .security import fail


class Storage(Protocol):
    def put(self, key: str, stream: BinaryIO): ...
    def read(self, key: str, start: int = 0, end: int | None = None): ...
    def remove(self, key: str): ...
    def keys(self): ...
    def check(self): ...


class Disk:
    def __init__(self, root):
        self.root = root

    def put(self, key, stream):
        stream.seek(0)
        with (self.root / key).open("xb") as out:
            shutil.copyfileobj(stream, out, 262144)

    def read(self, key, start=0, end=None):
        with (self.root / key).open("rb") as f:
            f.seek(start)
            while end is None or f.tell() <= end:
                data = f.read(
                    262144 if end is None else min(262144, end - f.tell() + 1)
                )
                if not data:
                    break
                yield data

    def remove(self, key):
        (self.root / key).unlink(missing_ok=True)

    def keys(self):
        return (p.name for p in self.root.iterdir() if p.is_file())

    def check(self):
        if not self.root.is_dir():
            raise OSError()


class S3:
    def __init__(self):
        import boto3
        from botocore.config import Config

        self.bucket = cfg.s3_bucket
        self.client = boto3.client(
            "s3",
            region_name=cfg.aws_region,
            endpoint_url=cfg.s3_endpoint_url or None,
            config=Config(
                retries={"mode": "standard", "max_attempts": 4},
                s3={"addressing_style": "path" if cfg.s3_endpoint_url else "auto"},
            ),
        )

    def put(self, key, stream):
        stream.seek(0)
        self.client.upload_fileobj(stream, self.bucket, key)

    def read(self, key, start=0, end=None):
        opts = (
            {"Range": f"bytes={start}-{end if end is not None else ''}"}
            if start or end is not None
            else {}
        )
        with closing(
            self.client.get_object(Bucket=self.bucket, Key=key, **opts)["Body"]
        ) as body:
            yield from body.iter_chunks(262144)

    def remove(self, key):
        self.client.delete_object(Bucket=self.bucket, Key=key)

    def keys(self):
        for page in self.client.get_paginator("list_objects_v2").paginate(
            Bucket=self.bucket
        ):
            for obj in page.get("Contents", []):
                yield obj["Key"]

    def check(self):
        self.client.head_bucket(Bucket=self.bucket)


store: Storage = (
    Disk(cfg.local_storage_root) if cfg.storage_backend == "local" else S3()
)
storage_errors = (OSError, BotoCoreError, ClientError)


def identify(f):
    f.seek(0)
    head = f.read(8192)
    if head.startswith(b"%PDF-"):
        return "application/pdf"
    if head.startswith((b"\x89PNG", b"\xff\xd8", b"GIF8", b"RIFF")):
        try:
            f.seek(0)
            with Image.open(f, formats=["PNG", "JPEG", "GIF", "WEBP"]) as im:
                if im.width * im.height <= 16000000 and not getattr(
                    im, "is_animated", False
                ):
                    mime = Image.MIME[im.format]
                    im.verify()
                    return mime
        except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
            pass
    if b"\0" not in head and not head.lstrip(b"\xef\xbb\xbf \r\n\t").startswith(
        (b"<", b"MZ", b"#!")
    ):
        try:
            f.seek(0)
            import codecs

            decoder = codecs.getincrementaldecoder("utf8")()
            while chunk := f.read(131072):
                decoder.decode(chunk)
            decoder.decode(b"", final=True)
            return "text/plain"
        except UnicodeError:
            pass
    return "application/octet-stream"


def scan(f):
    """Replace with a trusted scanner returning clean, pending or failed."""
    return "pending" if cfg.require_scan else "unscanned"


def assemble(key, parts, expected):
    checksum = hashlib.sha256()
    with TemporaryFile() as f:
        for part in parts:
            part_hash = hashlib.sha256()
            for chunk in store.read(part.key):
                if f.tell() + len(chunk) > expected:
                    raise OSError("Invalid length")
                checksum.update(chunk)
                part_hash.update(chunk)
                f.write(chunk)
            if part_hash.hexdigest() != part.checksum:
                raise OSError("Integrity check failed")
        if f.tell() != expected:
            raise OSError("Size mismatch")
        mime = identify(f)
        f.seek(0)
        status = scan(f)
        store.put(key, f)
    return dict(
        key=key, checksum=checksum.hexdigest(), mime=mime, scan=status, size=expected
    )


def download(request: Request, item, v, preview=False):
    if cfg.require_scan and v.scan != "clean":
        fail(403, "quarantine", "File held for scanning.")
    if preview and (
        v.size > 8 * 1024**2
        or v.mime in ("application/octet-stream",)
        or item.name.lower().endswith(
            (".html", ".htm", ".svg", ".xml", ".exe", ".js", ".bat", ".cmd", ".ps1")
        )
    ):
        fail(415, "preview", "Download this file to open it.")
    mode = "inline" if preview else "attachment"
    headers = {
        "Content-Disposition": f"{mode}; filename*=UTF-8''{quote(item.name, safe='')}",
        "Accept-Ranges": "bytes",
        "Content-Security-Policy": "default-src 'none'; sandbox",
    }
    start, end = 0, v.size - 1
    status = 200
    if value := request.headers.get("range"):
        m = re.fullmatch(r"bytes=(\d{0,19})-(\d{0,19})", value)
        if not m or not any(m.groups()):
            fail(416, "range", "Invalid range.")
        a, b = m.groups()
        start = int(a) if a else max(0, v.size - int(b))
        end = min(end, int(b)) if a and b else end
        if start > end:
            fail(416, "range", "Range outside file.")
        status = 206
        headers["Content-Range"] = f"bytes {start}-{end}/{v.size}"
    headers["Content-Length"] = str(end - start + 1)
    return StreamingResponse(
        store.read(v.key, start, end) if v.size else iter(()),
        status_code=status,
        media_type=v.mime,
        headers=headers,
    )
