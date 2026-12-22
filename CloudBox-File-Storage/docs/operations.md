# Configuration and operations

The server reads environment variables before the root .env file. Relative storage paths resolve from backend. The client uses only same-origin /api requests. Never put credentials in client configuration.

| Variable | Local default and validation |
|---|---|
| APP_ENV | local, test or production. Test mode disables request throttling. |
| SESSION_SECRET | Generated once. At least 32 random characters. Rotation invalidates sessions and outstanding tokens. |
| DATABASE_URL | sqlite:///.private/cloudbox.db. Production requires postgresql+psycopg:// and a persistent database. |
| STORAGE_BACKEND, LOCAL_STORAGE_ROOT | local or s3. Local files live in .private/objects outside the web root. |
| S3_BUCKET, AWS_REGION, S3_ENDPOINT_URL | Dedicated bucket required for s3. Region defaults to us-east-1. Leave endpoint empty for AWS. |
| REDIS_URL | Empty uses process-local counters. Production requires Redis. Use a private authenticated TLS connection. |
| FRONTEND_ORIGIN | http://localhost:5173 with no path or trailing slash. Use one exact HTTPS origin in production. |
| MAX_FILE_BYTES, DEFAULT_QUOTA_BYTES | Positive integers. 104857600 per file, 1073741824 for a new account. |
| TRASH_RETENTION_DAYS | Positive integer, default 30. |
| SMTP_HOST, SMTP_PORT, EMAIL_FROM | Host and sender required in production. Port defaults to 587 with STARTTLS. |
| SMTP_USER, SMTP_PASSWORD | Supply both for an authenticated SMTP relay. |
| REQUIRE_SCAN | false labels files unscanned. true holds downloads and shares until a scanner returns clean. |
| DB_PASSWORD, MINIO_PASSWORD | Generated hex values for the local Compose stack only. |

## AWS deployment plan

No resources are provisioned by this project. Review costs before enabling services. Ongoing charges can include compute, load balancer, PostgreSQL, Redis, backups, object storage, requests, logs, email, outbound data and network gateways.

1. Build from the repository root using `docker build -t cloudbox-api ./backend` and `docker build -t cloudbox-web ./frontend`. Push tagged images to your private registry. Use a dedicated VPC with PostgreSQL, Redis and a dedicated S3 bucket. Enable [S3 Block Public Access](https://docs.aws.amazon.com/AmazonS3/latest/userguide/access-control-block-public-access.html), encryption and bucket versioning.
2. Configure an [ECS task IAM role](https://docs.aws.amazon.com/AmazonECS/latest/developerguide/task-iam-roles.html) for the API and worker. Boto3 uses its standard credential chain. Restrict ListBucket to the bucket ARN. Limit GetObject, PutObject, DeleteObject and AbortMultipartUpload to objects in that bucket. Check the [S3 action reference](https://docs.aws.amazon.com/AmazonS3/latest/userguide/using-with-s3-policy-actions.html). Set a lifecycle rule for incomplete multipart uploads. Keep object access private.
3. Set APP_ENV=production, HTTPS FRONTEND_ORIGIN, STORAGE_BACKEND=s3 and the settings above. Store database credentials, Redis URL, SESSION_SECRET and SMTP credentials in a secret manager. Configure TLS for database and Redis connections. Provide enough temporary disk for concurrent file assembly. The backend needs no durable local object directory in S3 mode.
4. Back up the database. Run a one-off backend task with `python -m alembic upgrade head` in /srv/backend. Start the API using the image command `python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --no-access-log`. Start one worker with `python -m app.manage worker`. Check /api/v1/readiness. For the web image, arrange private DNS for backend:8000 or change the upstream in frontend/nginx.conf before building. Serve port 80 behind an HTTPS load balancer. Redirect HTTP to HTTPS. Restrict direct API ingress to the web proxy. Configure trusted proxy addresses for the actual network topology to preserve client IP rate limits. Avoid logs of request bodies, cookies, filenames or query strings.
5. Register and verify an operator account, then use `python -m app.manage admin operator@example.org` from an authorized one-off backend task. Check isolation, quotas, mail delivery, range retries and revocation with synthetic accounts before enabling public traffic. Integrate and validate a scanner in app/storage.py before relying on malware checks.

## Backup drill

Pause writes and the cleanup worker. Take a consistent PostgreSQL snapshot and preserve matching object versions, configuration and encrypted secrets. For local mode stop both servers and back up backend/.private plus .env to protected storage. Restore into an isolated environment with a separate bucket and disabled outbound mail. Check migration revision and run `python -m app.manage reconcile --dry-run`. Resolve missing objects before activating the worker. Compare sample SHA-256 values, test history and verify revoked links remain denied. Record the recovery point and time. Only switch traffic after verification.
