"""Online SQLite backup, integrity verification, and atomic restore utilities.

For PostgreSQL production deployments (Phase 7), use ``pg_dump -Fc`` / ``pg_restore``
and AWS RDS automated snapshots + Point-in-Time Recovery (see PHASE5_ARCHITECTURE.md).

Usage:
    python -m app.db.backup create [--label pre-release]
    python -m app.db.backup verify <backup_path>
    python -m app.db.backup restore <backup_path> [--target <db_path>]
    python -m app.db.backup list
"""

import argparse
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
from typing import Optional

from app.config import get_settings
from app.db.engine import sqlite_file_path


@dataclass(frozen=True)
class BackupMetadata:
    backup_path: str
    checksum_path: str
    sha256: str
    size_bytes: int
    integrity_status: str
    created_at: str


@dataclass(frozen=True)
class RestoreResult:
    restored_from: str
    target_path: str
    safety_backup_path: Optional[str]
    integrity_status: str


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _sqlite_integrity_check(path: Path) -> str:
    conn = sqlite3.connect(str(path), timeout=5.0)
    try:
        row = conn.execute("PRAGMA integrity_check").fetchone()
        return str(row[0]) if row else "unknown"
    finally:
        conn.close()


def _sanitize_label(label: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9._-]+", "-", label.strip()).strip("-")
    return cleaned or "snapshot"


def create_backup(
    source_db_path: Path,
    backup_dir: Path,
    *,
    label: Optional[str] = None,
) -> BackupMetadata:
    """Create a consistent online backup of a live SQLite WAL database + SHA-256 sidecar."""
    if not source_db_path.exists():
        raise FileNotFoundError(f"Source database does not exist: {source_db_path}")

    backup_dir.mkdir(parents=True, exist_ok=True)
    now = datetime.now(timezone.utc)
    stamp = now.strftime("%Y%m%dT%H%M%S_%fZ")
    suffix = f"-{_sanitize_label(label)}" if label else ""
    backup_path = backup_dir / f"shaadisetu-{stamp}{suffix}.db"
    temp_path = backup_dir / f".{backup_path.name}.tmp"

    src_conn = sqlite3.connect(str(source_db_path), timeout=10.0)
    dst_conn = sqlite3.connect(str(temp_path), timeout=10.0)
    try:
        # SQLite online backup API produces a transactionally consistent snapshot
        # even while writers are active in WAL mode.
        src_conn.backup(dst_conn)
        dst_conn.commit()
    except Exception:
        dst_conn.close()
        src_conn.close()
        temp_path.unlink(missing_ok=True)
        raise
    else:
        dst_conn.close()
        src_conn.close()

    integrity = _sqlite_integrity_check(temp_path)
    if integrity != "ok":
        temp_path.unlink(missing_ok=True)
        raise RuntimeError(f"Backup failed SQLite integrity check: {integrity}")

    os.replace(temp_path, backup_path)
    sha256 = _sha256_file(backup_path)
    checksum_path = Path(f"{backup_path}.sha256")
    checksum_path.write_text(f"{sha256}  {backup_path.name}\n", encoding="utf-8")

    return BackupMetadata(
        backup_path=str(backup_path),
        checksum_path=str(checksum_path),
        sha256=sha256,
        size_bytes=backup_path.stat().st_size,
        integrity_status=integrity,
        created_at=now.isoformat(),
    )


def verify_backup(backup_path: Path, *, require_checksum: bool = True) -> BackupMetadata:
    """Validate backup existence, SHA-256 checksum sidecar, and SQLite integrity."""
    if not backup_path.exists():
        raise FileNotFoundError(f"Backup file not found: {backup_path}")

    checksum_path = Path(f"{backup_path}.sha256")
    actual_sha = _sha256_file(backup_path)
    if checksum_path.exists():
        expected_sha = checksum_path.read_text(encoding="utf-8").strip().split()[0]
        if actual_sha.lower() != expected_sha.lower():
            raise ValueError(
                f"Checksum mismatch for {backup_path.name}: "
                f"expected {expected_sha}, got {actual_sha}"
            )
    elif require_checksum:
        raise FileNotFoundError(
            f"Missing SHA-256 checksum sidecar for {backup_path.name}: {checksum_path}"
        )

    integrity = _sqlite_integrity_check(backup_path)
    if integrity != "ok":
        raise ValueError(f"SQLite integrity check failed for {backup_path.name}: {integrity}")

    mtime = datetime.fromtimestamp(backup_path.stat().st_mtime, tz=timezone.utc)
    return BackupMetadata(
        backup_path=str(backup_path),
        checksum_path=str(checksum_path) if checksum_path.exists() else "",
        sha256=actual_sha,
        size_bytes=backup_path.stat().st_size,
        integrity_status=integrity,
        created_at=mtime.isoformat(),
    )


def restore_backup(
    backup_path: Path,
    target_db_path: Path,
    *,
    safety_backup_dir: Optional[Path] = None,
) -> RestoreResult:
    """Verify and atomically restore ``backup_path`` onto ``target_db_path``.

    A safety backup of the current live database (if it exists) is taken first so a
    mistaken restore is always reversible. Stop running server processes before restoring.
    """
    verify_backup(backup_path)

    safety_path: Optional[str] = None
    if target_db_path.exists():
        safety_dir = safety_backup_dir or backup_path.parent
        safety_meta = create_backup(target_db_path, safety_dir, label="pre-restore")
        safety_path = safety_meta.backup_path

    target_db_path.parent.mkdir(parents=True, exist_ok=True)
    temp_restore = target_db_path.parent / f".{target_db_path.name}.restore.tmp"

    src_conn = sqlite3.connect(str(backup_path), timeout=10.0)
    dst_conn = sqlite3.connect(str(temp_restore), timeout=10.0)
    try:
        src_conn.backup(dst_conn)
        dst_conn.commit()
    except Exception:
        dst_conn.close()
        src_conn.close()
        temp_restore.unlink(missing_ok=True)
        raise
    else:
        dst_conn.close()
        src_conn.close()

    integrity = _sqlite_integrity_check(temp_restore)
    if integrity != "ok":
        temp_restore.unlink(missing_ok=True)
        raise RuntimeError(f"Restored copy failed integrity check: {integrity}")

    # Remove stale WAL/SHM sidecars from the replaced DB before swapping the file in.
    for sidecar_suffix in ("-wal", "-shm"):
        Path(f"{target_db_path}{sidecar_suffix}").unlink(missing_ok=True)
    os.replace(temp_restore, target_db_path)

    return RestoreResult(
        restored_from=str(backup_path),
        target_path=str(target_db_path),
        safety_backup_path=safety_path,
        integrity_status=integrity,
    )


def list_backups(backup_dir: Path) -> list[dict[str, object]]:
    """Return available SQLite backups in ``backup_dir``, newest first."""
    if not backup_dir.exists():
        return []
    entries = []
    for path in sorted(backup_dir.glob("*.db"), key=lambda p: p.stat().st_mtime, reverse=True):
        checksum_path = Path(f"{path}.sha256")
        entries.append(
            {
                "backup_path": str(path),
                "size_bytes": path.stat().st_size,
                "has_checksum": checksum_path.exists(),
                "modified_at": datetime.fromtimestamp(
                    path.stat().st_mtime, tz=timezone.utc
                ).isoformat(),
            }
        )
    return entries


def _resolve_default_sqlite_path() -> Path:
    settings = get_settings()
    url = settings.resolved_database_url()
    if not url:
        raise RuntimeError("Backup CLI requires a SQLite database (storage_backend='sqlite').")
    path = sqlite_file_path(url)
    if path is None:
        raise RuntimeError("Backup CLI does not support in-memory SQLite databases.")
    return path


def main() -> int:
    parser = argparse.ArgumentParser(description="ShaadiSetu SQLite backup & recovery CLI.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    p_create = subparsers.add_parser("create", help="Create a verified online backup.")
    p_create.add_argument("--source", type=Path, default=None)
    p_create.add_argument("--backup-dir", type=Path, default=None)
    p_create.add_argument("--label", type=str, default=None)

    p_verify = subparsers.add_parser("verify", help="Verify checksum and SQLite integrity.")
    p_verify.add_argument("backup_path", type=Path)
    p_verify.add_argument(
        "--allow-missing-checksum",
        action="store_true",
        help="Allow verifying raw .db files that lack a .sha256 sidecar.",
    )

    p_restore = subparsers.add_parser("restore", help="Restore a verified backup.")
    p_restore.add_argument("backup_path", type=Path)
    p_restore.add_argument("--target", type=Path, default=None)
    p_restore.add_argument("--safety-dir", type=Path, default=None)

    p_list = subparsers.add_parser("list", help="List backups in the backup directory.")
    p_list.add_argument("--backup-dir", type=Path, default=None)

    args = parser.parse_args()
    settings = get_settings()

    if args.command == "create":
        source = args.source or _resolve_default_sqlite_path()
        backup_dir = args.backup_dir or settings.resolved_backup_dir()
        meta = create_backup(source, backup_dir, label=args.label)
        print(json.dumps(asdict(meta), indent=2))
    elif args.command == "verify":
        meta = verify_backup(
            args.backup_path, require_checksum=not args.allow_missing_checksum
        )
        print(json.dumps(asdict(meta), indent=2))
    elif args.command == "restore":
        target = args.target or _resolve_default_sqlite_path()
        res = restore_backup(
            args.backup_path,
            target,
            safety_backup_dir=args.safety_dir or settings.resolved_backup_dir(),
        )
        print(json.dumps(asdict(res), indent=2))
    elif args.command == "list":
        backup_dir = args.backup_dir or settings.resolved_backup_dir()
        print(json.dumps(list_backups(backup_dir), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
