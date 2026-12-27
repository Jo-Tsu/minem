#!/usr/bin/env python3
"""Audit and clean MineM runtime metadata without touching referenced assets."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import time
import shutil
import sqlite3
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from minem.runtime_layout import maintenance_runtime_root

RUNTIME_ROOT = maintenance_runtime_root(ROOT)
DB_PATH = RUNTIME_ROOT / "data" / "materials.db"
UPLOADS = RUNTIME_ROOT / "uploads"
EXTRACTED = RUNTIME_ROOT / "extracted"


def relative_runtime_path(path: Path) -> str:
    return path.resolve().relative_to(RUNTIME_ROOT.resolve()).as_posix()


def upload_files(upload_id: str) -> list[Path]:
    if "/" in upload_id or "\\" in upload_id:
        return []
    return sorted(path for path in UPLOADS.glob(f"{upload_id}.*") if path.is_file())


def file_sha1(path: Path) -> str:
    digest = hashlib.sha1()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def normalized_paths(row: sqlite3.Row) -> tuple[str, str]:
    upload_id = row["id"]
    files = upload_files(upload_id)
    extract_dir = EXTRACTED / upload_id
    stored = row["stored_path"] or ""
    extracted = row["extract_path"] or ""
    if files:
        stored = relative_runtime_path(files[0])
    elif extract_dir.is_dir() and (
        "material-library" in stored
        or stored.rstrip("/").endswith(f"/extracted/{upload_id}")
    ):
        stored = relative_runtime_path(extract_dir)
    if extract_dir.is_dir():
        extracted = relative_runtime_path(extract_dir)
    elif "material-library" in extracted:
        extracted = relative_runtime_path(extract_dir)
    return stored, extracted


def zero_asset_uploads(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute(
        """
        select u.*, count(a.id) referenced_assets
        from uploads u
        left join assets a on a.upload_id = u.id
        group by u.id
        having count(a.id) = 0 and coalesce(u.asset_count, 0) = 0
        order by u.created_at
        """
    ).fetchall()
    return [dict(row) for row in rows]


def eligible_batch(conn, upload, cutoff):
    """Only old failed imports qualify. Missing task history is not proof."""
    key = upload["id"]
    if not re.fullmatch(r"import-\d{8}-\d{6}-[0-9a-f]+", key) or upload["created_at"] >= cutoff:
        return False
    tasks = conn.execute("select status,updated_at from import_tasks where upload_id=?", (key,)).fetchall()
    if not tasks or any(status != "failed" or stamp >= cutoff for status, stamp in tasks):
        return False
    for table in ("assets", "asset_history", "report_page_slots", "report_page_candidates",
                  "report_page_arrangements", "report_page_normalizations", "report_export_tasks"):
        names = [row[1] for row in conn.execute(f"pragma table_info({table})") if row[2].lower()=="text"]
        if names and conn.execute(f"select 1 from {table} where " + " or ".join(
                f'instr("{column}",?1)>0' for column in names) + " limit 1", (key,)).fetchone():
            return False
    files = upload_files(key)
    directory = EXTRACTED / key
    if any(path.is_symlink() or path.stat().st_mtime * 1000 >= cutoff for path in [directory, *files] if path.exists()):
        return False
    if directory.is_symlink():
        return False
    if directory.exists() and any(path.is_symlink() or path.stat().st_mtime * 1000 >= cutoff for path in directory.rglob("*")):
        return False
    # Cross-batch references can live inside HTML, CSS or player data.
    for root in (EXTRACTED, RUNTIME_ROOT / "maintenance" / "history"):
        for path in root.rglob("*"):
            if directory in path.parents or path.suffix.lower() not in {".html",".htm",".js",".css",".json",".svg"}:
                continue
            if path.is_file() and key.encode() in path.read_bytes():
                return False
    return True


def main() -> int:
    parser = argparse.ArgumentParser(description="Audit and clean MineM runtime metadata")
    parser.add_argument("--apply", action="store_true", help="Remove only unreferenced failed imports older than seven days")
    args = parser.parse_args()

    conn = sqlite3.connect(DB_PATH if args.apply else DB_PATH.as_uri()+"?mode=ro", uri=not args.apply)
    if args.apply:
        conn.execute("begin immediate")
    conn.row_factory = sqlite3.Row
    upload_columns = {row[1] for row in conn.execute("pragma table_info(uploads)").fetchall()}
    has_content_hash = "content_hash" in upload_columns
    path_updates = []
    for row in conn.execute("select * from uploads order by created_at").fetchall():
        stored, extracted = normalized_paths(row)
        if stored != row["stored_path"] or extracted != row["extract_path"]:
            path_updates.append({
                "id": row["id"],
                "storedPath": stored,
                "extractPath": extracted,
            })

    zero_uploads = zero_asset_uploads(conn)
    backup_files = sorted((RUNTIME_ROOT / "data").glob("materials.db.before-*"))
    legacy_tag_counts = {
        "assets": conn.execute("select count(*) from assets where trim(coalesce(tags, '')) <> ''").fetchone()[0],
        "assetHistory": conn.execute("select count(*) from asset_history where trim(coalesce(tags, '')) <> ''").fetchone()[0],
    }
    hash_updates = []
    for row in conn.execute("select id from uploads order by created_at").fetchall():
        files = upload_files(row["id"])
        current = ""
        if has_content_hash:
            current = conn.execute("select content_hash from uploads where id = ?", (row["id"],)).fetchone()[0] or ""
        if files and not current:
            hash_updates.append({"id": row["id"], "contentHash": file_sha1(files[0])})
    removable_files = []
    removable_dirs = []
    cutoff = int(time.time()*1000) - 7*86400000
    eligible = [u for u in zero_uploads if eligible_batch(conn, u, cutoff)]
    for upload in eligible:
        removable_files.extend(upload_files(upload["id"]))
        extract_dir = EXTRACTED / upload["id"]
        if extract_dir.is_dir() and extract_dir.resolve().is_relative_to(EXTRACTED.resolve()):
            removable_dirs.append(extract_dir)

    payload = {
        "apply": args.apply,
        "pathUpdates": path_updates,
        "eligibleFailedImports": [u["id"] for u in eligible],
        "zeroAssetUploads": [item["id"] for item in zero_uploads],
        "backupFiles": [path.name for path in backup_files],
        "contentHashUpdates": hash_updates,
        "legacyTagCounts": legacy_tag_counts,
        "removableFiles": [relative_runtime_path(path) for path in removable_files],
        "removableDirectories": [relative_runtime_path(path) for path in removable_dirs],
    }

    if args.apply:
        # Path/hash migration, tags and backups are separate from garbage collection.
        with conn:
            for upload in eligible:
                conn.execute("delete from import_tasks where upload_id=? and status='failed'", (upload["id"],))
                conn.execute("delete from uploads where id=?", (upload["id"],))
        for path in removable_files:
            path.unlink(missing_ok=True)
        for path in removable_dirs:
            shutil.rmtree(path)
    conn.close()

    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
