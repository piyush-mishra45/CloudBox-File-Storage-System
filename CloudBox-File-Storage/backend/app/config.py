from pathlib import Path
from typing import Literal
from urllib.parse import urlparse
from pydantic import PositiveInt
from pydantic_settings import BaseSettings, SettingsConfigDict


class Config(BaseSettings):
    model_config = SettingsConfigDict(env_file="../.env", extra="ignore")
    app_env: Literal["local", "test", "production"] = "local"
    session_secret: str
    frontend_origin: str = "http://localhost:5173"
    database_url: str = "sqlite:///.private/cloudbox.db"
    storage_backend: Literal["local", "s3"] = "local"
    local_storage_root: Path = Path(".private/objects")
    s3_bucket: str = ""
    aws_region: str = "us-east-1"
    s3_endpoint_url: str = ""
    redis_url: str = ""
    max_file_bytes: PositiveInt = 104857600
    default_quota_bytes: PositiveInt = 1073741824
    trash_retention_days: PositiveInt = 30
    require_scan: bool = False
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    email_from: str = ""

    def validate_environment(self):
        if len(self.session_secret) < 32:
            raise ValueError("Set SESSION_SECRET to at least 32 random characters")
        origin = urlparse(self.frontend_origin)
        if (
            not origin.hostname
            or origin.path
            or origin.query
            or origin.fragment
            or origin.username
            or origin.scheme not in ("http", "https")
        ):
            raise ValueError("Expected a single FRONTEND_ORIGIN without trailing slash")
        if self.storage_backend == "s3" and not (self.s3_bucket and self.aws_region):
            raise ValueError("Set S3_BUCKET and AWS_REGION")
        if self.app_env == "production":
            if not (
                origin.scheme == "https"
                and self.database_url.startswith("postgresql+psycopg://")
                and self.redis_url
                and self.storage_backend == "s3"
                and self.smtp_host
                and self.email_from
            ):
                raise ValueError(
                    "Production requires HTTPS origin, postgresql+psycopg, Redis, S3 and SMTP"
                )
        if self.database_url.startswith("sqlite:///"):
            Path(self.database_url[10:]).parent.mkdir(parents=True, exist_ok=True)
        if self.storage_backend == "local":
            self.local_storage_root.mkdir(parents=True, exist_ok=True)


cfg = Config()
cfg.validate_environment()
