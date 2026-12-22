# Development and verification

Windows checks performed on 22 December 2026 using local disk, SQLite, Node 25.2.1 and Microsoft Edge.

- A. Created the API, migration, local storage and account flow. The first smoke test passed registration, private folders, PDF byte download, range handling, logout and two-account isolation.
- B. Added drive views, preview, search, stars, move, file copy, versions and the storage breakdown. Verified the 5 MiB to 8 MiB history example and release on purge.
- C. Added grants, transfer cookies, quota reservation, resumable parts, cleanup, operator tools, S3 adapter, Compose profiles and CI. Tested expiry, revocation, failure recovery and competing reservations locally.
- D. Built the React client, added keyboard-operable controls, tested Edge, documented operations and checked packaging. A new Python process retrieved current and pinned historical bytes from the same durable database and store.

## Commands executed

- Used a workspace Python 3.12.16 virtual environment and uv pip compile with --universal. Installed npm dependencies and generated package-lock.json.
- Ran python -m alembic upgrade head, python -m pytest -q, npm test, npm run build and npm run e2e. Ran scripts/setup.ps1, scripts/start.ps1 and scripts/test.ps1 from PowerShell. Confirmed the API readiness response through port 5173 and HTTP 200 at port 8000/docs. An initial sandboxed Vite launch failed to read an ancestor directory. The regular Windows launch succeeded.
- Ran python scripts/package.py. Used Expand-Archive into a new temporary path containing spaces, then reran setup and tests with system Python 3.14.0. The packaging script checks the root directory, required files and ZIP integrity. It excludes local data, dependencies and environment secrets.
- Starlette emitted a deprecation warning for HTTPX TestClient. A sandbox-created pytest cache was unwritable in one run. Neither affected the checks.

## Boundaries

Docker was unavailable. The Compose YAML parsed, but the PostgreSQL, Redis and MinIO profile, Linux CI, real AWS, TLS and SMTP have not been exercised. There is no live cloud deployment. Use synthetic data until production integration and security review.

Local email links are files. Local rate limits are per process and local cleanup is manual. The scanner is an integration hook. Required scanning keeps files unavailable until a trusted scanner is implemented. Content identification is conservative and cannot guarantee safety. The PDF preview shows only the first page. Text preview is limited to 64,000 bytes. File copies create independent versions. Recursive folder copying is not implemented. Batch operations run per selection with independent results. Large uploads proxy through the API, with staged parts and temporary disk during assembly. Physical disk requirements can exceed logical usage until cleanup runs. Failed SQL commits may require offline reconciliation. Local links are reachable only on the host machine.

## Final extracted code

All 17 tests passed with zero failures. The 13 backend tests, 2 Vitest checks and 2 Playwright scenarios ran on the extracted project. The second Edge scenario interrupted the second chunk, refreshed, reselected the original file and verified that the first chunk was not sent again at a 390-pixel viewport. TypeScript and the production Vite build passed.
