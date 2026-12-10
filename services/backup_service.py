"""Consistent SQLite backups with optional S3-compatible remote copy (e.g. Cloudflare R2)."""
from __future__ import annotations
import os, sqlite3, time
from pathlib import Path
from config import DB_FILE, DATA_DIR, R2_ACCOUNT_ID, R2_ACCESS_KEY_ID, R2_SECRET_ACCESS_KEY, R2_BUCKET, R2_ENDPOINT

def r2_is_configured() -> bool:
    return bool(R2_ACCOUNT_ID and R2_ACCESS_KEY_ID and R2_SECRET_ACCESS_KEY and R2_BUCKET and R2_ENDPOINT)

def create_database_backup() -> dict:
    backup_dir = Path(DATA_DIR) / "backups"
    backup_dir.mkdir(parents=True, exist_ok=True)
    filename = f"ai-blogger-{time.strftime('%Y%m%d-%H%M%S')}.sqlite3"
    destination = backup_dir / filename
    source = sqlite3.connect(DB_FILE, timeout=30)
    target = sqlite3.connect(str(destination))
    try:
        source.backup(target)
        integrity = target.execute("PRAGMA integrity_check").fetchone()
        if not integrity or integrity[0] != "ok":
            raise RuntimeError("SQLite backup integrity check failed")
        target.commit()
    finally:
        target.close(); source.close()
    result = {"filename": filename, "local_path": str(destination), "remote_uploaded": False, "storage": "local"}
    if r2_is_configured():
        try:
            import boto3
            client = boto3.client("s3", endpoint_url=R2_ENDPOINT, aws_access_key_id=R2_ACCESS_KEY_ID, aws_secret_access_key=R2_SECRET_ACCESS_KEY, region_name="auto")
            key = f"backups/{filename}"
            client.upload_file(str(destination), R2_BUCKET, key, ExtraArgs={"ContentType": "application/vnd.sqlite3"})
            result.update({"remote_uploaded": True, "storage": "local+r2", "object_key": key})
        except Exception as exc:
            # Keep the verified local backup; do not hide remote upload failures.
            result["remote_error"] = type(exc).__name__
    return result
