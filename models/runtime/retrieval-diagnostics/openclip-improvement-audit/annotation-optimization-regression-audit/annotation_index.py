"""In-memory annotation boxes for the isolated second-view path.

The table is built from images.jsonl once. A lookup checks that the file
still has the size and modification time observed at build time, then
returns the boxes already parsed for that dataset ID. It does not decide
identity and it does not keep query images.
"""
from __future__ import annotations

import hashlib
import json
import re
import time
from pathlib import Path

IMAGE_ID = re.compile(r"^[0-9a-f]{16}$")


def _invalid(reason, started, **extra):
    result = {
        "valid": False,
        "reason": reason,
        "boxes": {},
        "ids": [],
        "file_sha256": None,
        "file_size": None,
        "mtime_ns": None,
        "record_count": 0,
        "build_seconds": time.perf_counter() - started,
    }
    result.update(extra)
    return result


def build_annotation_index(jsonl_path):
    """Parse every metadata row once. Duplicate or malformed rows fail closed."""
    started = time.perf_counter()
    path = Path(jsonl_path)
    before = path.stat()
    boxes = {}
    ids = []
    digest = hashlib.sha256()
    open_started = time.perf_counter()
    handle = path.open("rb")
    open_seconds = time.perf_counter() - open_started
    parse_started = time.perf_counter()
    try:
        for line_number, line in enumerate(handle, start=1):
            digest.update(line)
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                return _invalid("malformed_json", started, line_number=line_number, open_seconds=open_seconds)
            if not isinstance(row, dict):
                return _invalid("malformed_record", started, line_number=line_number)
            image_id = row.get("image_id")
            if not isinstance(image_id, str) or IMAGE_ID.fullmatch(image_id) is None:
                return _invalid("malformed_record", started, line_number=line_number)
            if image_id in boxes:
                return _invalid("duplicate_id", started, image_id=image_id)
            record_boxes = row.get("boxes")
            if not isinstance(record_boxes, list):
                return _invalid("malformed_boxes", started, image_id=image_id)
            boxes[image_id] = record_boxes
            ids.append(image_id)
    finally:
        handle.close()
    parse_seconds = time.perf_counter() - parse_started
    after = path.stat()
    if after.st_size != before.st_size or after.st_mtime_ns != before.st_mtime_ns:
        return _invalid("metadata_changed_during_build", started)
    return {
        "valid": True,
        "reason": None,
        "boxes": boxes,
        "ids": ids,
        "path": path,
        "file_sha256": digest.hexdigest(),
        "file_size": before.st_size,
        "mtime_ns": before.st_mtime_ns,
        "record_count": len(ids),
        "open_seconds": open_seconds,
        "parse_seconds": parse_seconds,
        "build_seconds": time.perf_counter() - started,
    }


def validate_annotation_index(index, jsonl_path):
    """Re-read the metadata file once and compare its bytes and IDs."""
    started = time.perf_counter()
    path = Path(jsonl_path)
    if not index.get("valid"):
        return {"valid": False, "reason": index.get("reason") or "index_invalid",
                "validation_seconds": time.perf_counter() - started}
    current = path.stat()
    if current.st_size != index["file_size"] or current.st_mtime_ns != index["mtime_ns"]:
        return {"valid": False, "reason": "metadata_stale",
                "validation_seconds": time.perf_counter() - started}
    digest = hashlib.sha256()
    found = []
    seen = set()
    with path.open("rb") as handle:
        for line in handle:
            digest.update(line)
            if not line.strip():
                continue
            row = json.loads(line)
            image_id = row.get("image_id") if isinstance(row, dict) else None
            if image_id in seen or image_id not in index["boxes"]:
                return {"valid": False, "reason": "metadata_mismatch",
                        "validation_seconds": time.perf_counter() - started}
            if row.get("boxes") != index["boxes"][image_id]:
                return {"valid": False, "reason": "metadata_mismatch",
                        "validation_seconds": time.perf_counter() - started}
            seen.add(image_id)
            found.append(image_id)
    if digest.hexdigest() != index["file_sha256"] or found != index["ids"]:
        return {"valid": False, "reason": "metadata_mismatch",
                "validation_seconds": time.perf_counter() - started}
    return {"valid": True, "reason": None, "validation_seconds": time.perf_counter() - started}


def lookup_boxes(index, image_id):
    """Return one record's original box list after a staleness check."""
    started = time.perf_counter()
    path = index.get("path")
    if not index.get("valid") or not isinstance(path, Path):
        return {"ok": False, "reason": "index_invalid", "boxes": None,
                "seconds": time.perf_counter() - started}
    try:
        current = path.stat()
    except OSError:
        return {"ok": False, "reason": "metadata_missing", "boxes": None,
                "seconds": time.perf_counter() - started}
    if current.st_size != index["file_size"] or current.st_mtime_ns != index["mtime_ns"]:
        return {"ok": False, "reason": "metadata_stale", "boxes": None,
                "seconds": time.perf_counter() - started}
    if image_id not in index["boxes"]:
        return {"ok": False, "reason": "missing_record", "boxes": None,
                "seconds": time.perf_counter() - started}
    return {"ok": True, "reason": "found", "boxes": index["boxes"][image_id],
            "seconds": time.perf_counter() - started}


def profile_linear_scan(jsonl_path, probes):
    """Time the current one-id scan without building the dictionary."""
    path = Path(jsonl_path)
    open_started = time.perf_counter()
    with path.open("rb") as handle:
        open_seconds = time.perf_counter() - open_started
        read_started = time.perf_counter()
        payload = handle.read()
    read_seconds = time.perf_counter() - read_started
    lines = payload.splitlines()
    parse_started = time.perf_counter()
    rows = [json.loads(line) for line in lines if line.strip()]
    parse_seconds = time.perf_counter() - parse_started
    scans = []
    for image_id in probes:
        started = time.perf_counter()
        found = False
        parsed = 0
        for line in lines:
            if not line.strip():
                continue
            parsed += 1
            row = json.loads(line)
            if isinstance(row, dict) and row.get("image_id") == image_id:
                found = True
                break
        scans.append({
            "image_id": image_id,
            "found": found,
            "records_parsed": parsed,
            "seconds": time.perf_counter() - started,
        })
    return {
        "open_seconds": open_seconds,
        "read_seconds": read_seconds,
        "full_parse_seconds": parse_seconds,
        "record_count": len(rows),
        "file_size": path.stat().st_size,
        "scans": scans,
    }
