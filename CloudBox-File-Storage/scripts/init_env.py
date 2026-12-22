import secrets
from pathlib import Path

root = Path(__file__).resolve().parents[1]
path = root / ".env"
text = (
    path.read_text(encoding="utf-8-sig")
    if path.exists()
    else (root / ".env.example").read_text()
)
lines = text.splitlines()
for i, line in enumerate(lines):
    if line.strip().startswith("SESSION_SECRET="):
        if line.split("=", 1)[1].strip():
            break
        lines[i] = "SESSION_SECRET=" + secrets.token_urlsafe(48)
        path.write_text("\n".join(lines) + "\n", encoding="utf8")
        break
else:
    path.write_text(
        text + "\nSESSION_SECRET=" + secrets.token_urlsafe(48) + "\n", encoding="utf8"
    )

for key in ("MINIO_PASSWORD", "DB_PASSWORD"):
    lines = path.read_text(encoding="utf8").splitlines()
    if not any(line.startswith(key + "=") for line in lines):
        with path.open("a", encoding="utf8") as env:
            env.write("\n" + key + "=" + secrets.token_hex(24) + "\n")
