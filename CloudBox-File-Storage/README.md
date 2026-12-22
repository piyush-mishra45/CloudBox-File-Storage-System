# CloudBox

A private file drive built with FastAPI, SQLAlchemy, React and TypeScript. Local mode runs on one computer with SQLite and private disk storage. No cloud account is needed.

## Start on Windows

Extract the ZIP first. Open the folder containing this README in PowerShell. Install Python 3.12 and Node.js 22.12+ with npm if needed. The scripts also detect Python 3.13 and 3.14 on PATH.

```powershell
.\scripts\setup.ps1
.\scripts\start.ps1
```

Open [CloudBox](http://localhost:5173), click **Create account** and pick a password of at least 10 characters. Keep the terminal open. Press Ctrl+C there to stop both servers. On later runs use only the second command. The [local API reference](http://localhost:8000/docs) lists the routes.

The first setup downloads packages and generates local secrets. Keep the root .env file and backend/.private together. The database, mailbox and objects are private. Do not publish them. Open the latest file in backend/.private/mailbox for email confirmation or password reset. Local accounts can sign in immediately. Production requires email verification.

## Two-minute demo

1. Register alex@example.org and create **Portfolio**. Upload a disposable PDF. Click its name, select **Share**, leave recipient blank and select **Create share**. Save the 24-hour URL immediately.
2. Use **Upload new version** in the details drawer to replace the PDF. Reopen it and use the restore arrow beside version 1. History should now show three versions.
3. In a private window, open the link and download the original. Register bea@example.org with a different password. Search for Portfolio. No private result should appear. A share addressed to Bea appears in **Shared with me**.
4. Under **Shared by me**, revoke the link. Reload the public URL and try again. Select the folder checkbox and choose **Trash**, then restore it. Revoked links stay revoked. Restart and confirm history persists.
5. To simulate interruption, refresh while uploading a large synthetic file. Select **Resume** in the transfer queue and reselect the same file. To compare downloaded bytes on Windows, use `Get-FileHash` on each copy.

## Manual startup

After setup, open two PowerShell terminals at the project root.

```powershell
# Terminal 1
Set-Location backend
..\.venv\Scripts\python.exe -m uvicorn app.main:app --port 8000 --no-access-log
```
```powershell
# Terminal 2
Set-Location frontend
npm.cmd run dev
```

On macOS or Linux use Bash from the project root.

```bash
python3.12 -m venv .venv
.venv/bin/python scripts/init_env.py
.venv/bin/pip install -r backend/requirements.txt
(cd backend && ../.venv/bin/python -m alembic upgrade head)
(cd frontend && npm ci)
# Run in separate terminals
(cd backend && ../.venv/bin/python -m uvicorn app.main:app --port 8000 --no-access-log)
(cd frontend && npm run dev)
```

## Maintenance and tests

Run these from the root. Use a registered account you control in place of the example address.

```powershell
.\scripts\test.ps1
Set-Location backend
..\.venv\Scripts\python.exe -m app.manage admin alex@example.org
..\.venv\Scripts\python.exe -m app.manage cleanup
..\.venv\Scripts\python.exe -m app.manage reconcile --dry-run
```

Cleanup releases expired reservations, removes staged parts, processes permanent deletion requests and purges trash after 30 days. Run it periodically in local mode. A deletion remains charged until cleanup succeeds. Offline only, run reconcile --apply with a dedicated bucket to queue orphan objects, then run cleanup. Investigate missing objects from backups first.

Tests use temporary storage and a separate SQLite database. Playwright uses Edge on Windows and Chromium on Linux. Allow ports 5178 and 8018. In Bash run `(cd backend && ../.venv/bin/python -m pytest -q)` and `(cd frontend && npm test && npm run build && npx playwright install chromium && npm run e2e)`. Use only disposable infrastructure for TEST_DATABASE_URL and TEST_STORAGE. Tests drop the test schema.

## Docker alternative

Stop local servers first. With Docker Compose v2 installed, run from the root.

```powershell
python scripts/init_env.py
docker compose up --build
```

Open the same URLs. This starts PostgreSQL, Redis, MinIO with private buckets, migrations, API, cleanup worker and Nginx frontend. This development profile uses separate named volumes and generated passwords. Use `docker compose down` to stop it. Keep volumes to preserve data. The optional integration command is `docker compose --profile integration run --build --rm integration`. It uses a separate test database and bucket.

## Troubleshooting

- If Windows blocks a downloaded script, inspect it and use the manual commands or follow your machine's script signing policy. No global setting change is required.
- If a port is busy, first check whether the app is already running. Stop the old window with Ctrl+C before restarting. Use localhost consistently to match the configured origin.
- If a moved virtual environment fails, extract the source into a new folder and rerun setup. Virtual environments depend on their original Python installation.
- If login or uploads fail after changing settings, restart both servers and sign in again. Use the manual commands to see startup errors. Confirm the readiness URL at [API readiness](http://localhost:8000/api/v1/readiness).
- Public links generated on localhost work on this computer. External sharing requires a reachable HTTPS deployment.

See [architecture and API](docs/architecture.md), [configuration and AWS deployment](docs/operations.md) and [test results and limitations](DEVELOPMENT_STATUS.md).
