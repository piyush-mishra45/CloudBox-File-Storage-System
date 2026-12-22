# Architecture

```mermaid
flowchart LR
    Client[React + TanStack Query] --> Proxy[Vite or Nginx]
    Proxy --> API[FastAPI]
    API --> SQL[(SQLite or PostgreSQL)]
    API --> Store[(Private disk or S3)]
    API --> Limits[Local counters or Redis]
    API --> Mail[Local mailbox or SMTP]
    Worker[Manual cleanup or worker] --> SQL
    Worker --> Store
```

## Entity relationships

```mermaid
erDiagram
    USERS ||--o{ SESSIONS : authenticates
    USERS ||--o{ RECOVERY_TOKENS : receives
    USERS ||--o{ ITEMS : owns
    ITEMS o|--o{ ITEMS : contains
    ITEMS ||--o| FAVORITES : marks
    ITEMS ||--o{ FILE_VERSIONS : retains
    USERS ||--o{ UPLOADS : starts
    UPLOADS ||--o{ UPLOAD_PARTS : stages
    UPLOADS ||--o| QUOTA_RESERVATIONS : holds
    FILE_VERSIONS ||--o{ SHARES : pins
    USERS o|--o{ SHARES : receives
    SHARES ||--o{ TRANSFER_SESSIONS : authorizes
    USERS o|--o{ AUDIT_EVENTS : performs
    ITEMS o|..o{ CLEANUP_JOBS : schedules
```

Folders and files share the items table and a normalized sibling namespace. Composite foreign keys tie children, versions and grants to the correct owner. Current versions have a partial unique index. A new file and its first current version commit together. The creator is the owner since incoming grants are read-only. Object names are server-generated UUIDs. Cleanup jobs deliberately outlive staging records. The initial schema is frozen in backend/app/schema_v1.py and installed by migration 0001. Add future changes in new migrations.

SQLite uses WAL and BEGIN IMMEDIATE for writes. PostgreSQL locks the user row before quota or item changes. The owner lock serializes writes, including final assembly, for that account. Concurrent replacements compare the current version against the upload's base version. Each part is checked independently. Completion rehashes the staged bytes into a temporary file with a full SHA-256, inspects the type and writes a fresh object. SQL then switches the current version and releases the reservation together. Repeating completion returns its existing version until the upload record expires. Failed assembly queues cleanup. A crash between storage and database commit can leave an orphan. Use offline reconciliation to find it.

Usage counts each retained version once, plus pending reservations. A trashed tree keeps its charge until cleanup deletes every queued object and then deletes metadata. Trash revokes grants transactionally. Restoring the tree does not reactivate grants. A folder deleted separately before its parent remains an independent trash root.

## API walkthrough

Use [Swagger UI](http://localhost:8000/docs) locally or [OpenAPI JSON](http://localhost:8000/openapi.json). All paths below begin with /api/v1. For writes send the configured Origin and use JSON except for binary parts. Keep the HttpOnly session cookie. Set X-CSRF-Token from the login response or GET /me when signed in. Use the frontend proxy for same-origin requests.

| Request | Body or parameters | Example result |
|---|---|---|
| POST /auth/register | `{"email":"alex@example.org","name":"Alex","password":"<choose a password>"}` | Account with csrf, or verification_required |
| POST /folders | `{"name":"Portfolio","parent":null}` | `{"id":"<folder>"}` |
| POST /uploads | `{"name":"demo.txt","parent":"<folder>","size":5}` | id, chunk size and parts |
| PUT /uploads/{id}/parts/1 | five bytes spelling hello | checksum |
| POST /uploads/{id}/complete | empty | version UUID |
| GET /drive | parent_id, sort=name, desc=false, limit=80, cursor from prior page | items, breadcrumbs, cursor |
| POST /files/{id}/shares | `{"hours":24,"cap":1}` | id, version and one-time url |
| POST /public/transfers | `{"token":"<fragment>","password":""}` | transfer id and path-specific cookie |
| GET /public/transfers/{id}/download | optional Range header | 200 or 206 |
| DELETE /shares/{id} | empty | `{"ok":true}` |

For a replacement supply target with the file ID when starting an upload. Parts are numbered from 1 and occupy 6 MiB except for the last part. Zero-byte files have no parts. GET /uploads lists unfinished transfers. The UI compares a digest of per-part hashes before resuming. GET /files/{id}/versions returns history. Add version_id to the private download query to choose a prior version.

A counted public download starts at successful transfer creation. The grant row is locked before checking its cap and incrementing the counter. A ten-minute HttpOnly cookie allows range retries of that transfer. Every request checks expiry, revocation and owner status. Authenticated recipient downloads count at the authorized POST. Already delivered bytes and running responses cannot be recalled. Public URLs carry secrets in fragments. The client submits them in request bodies. There is no public preview route.

Errors have an X-Request-ID header and a JSON body such as `{"code":"duplicate","message":"Name already in use. Rename it or upload a new version."}`. Typical responses include 409 duplicate, stale or quota, 413 size, 429 rate_limit, 410 expired or limit, 404 not_found for unavailable private items and 503 storage for failed assembly. Quota includes old versions and pending uploads. Retry a rate limit after a minute.
