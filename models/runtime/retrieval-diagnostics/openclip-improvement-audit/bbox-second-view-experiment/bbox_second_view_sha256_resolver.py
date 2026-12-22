"""Exact JPEG SHA-256 identity for the isolated second-view experiment.

The digest is the hash of the original file bytes. A decoded image is not
re-encoded and hashed. Annotations are not read here.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import time
from pathlib import Path

IMAGE_ID = re.compile(r"^[0-9a-f]{16}$")
SHA256 = re.compile(r"^[0-9a-f]{64}$")
RECORD_FIELDS = ("image_id", "relative_path", "file_size", "sha256")


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def sha256_file(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _project_root():
    root = Path(__file__).resolve()
    for parent in root.parents:
        if (parent / "models" / "openclip_local.py").is_file():
            return parent
    raise RuntimeError("project root was not found")


def default_paths():
    root = _project_root()
    return {
        "root": root,
        "images": root / "data" / "open_images" / "images" / "validation",
        "jsonl": root / "data" / "local-clip" / "openclip-vit-b32-laion2b" / "full" / "images.jsonl",
        "manifest": Path(__file__).resolve().parent / "sha256-second-view-integration" / "jpeg-sha256-manifest.json",
    }


def _unresolved(reason, **extra):
    result = {
        "accepted": False,
        "reason": reason,
        "image_id": None,
        "match_count": 0,
        "hash_seconds": 0.0,
        "file_check_seconds": 0.0,
    }
    result.update(extra)
    return result


def _record_digest(records):
    payload = json.dumps(records, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return sha256_bytes(payload)


def _jsonl_ids(path):
    found = []
    seen = set()
    with Path(path).open(encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            row = json.loads(line)
            image_id = row.get("image_id") if isinstance(row, dict) else None
            if not isinstance(image_id, str) or IMAGE_ID.fullmatch(image_id) is None or image_id in seen:
                return None
            seen.add(image_id)
            found.append(image_id)
    return found


def _jpeg_names(images):
    names = {}
    for entry in os.scandir(images):
        if entry.name.endswith('.jpg') and entry.is_file():
            names.setdefault(entry.name, Path(entry.path))
    return names


def build_manifest(images, jsonl_path, destination, root):
    """Write a metadata manifest. Image bytes are not stored.

    Returns a result dict. On failure the destination is left unchanged.
    """
    started = time.perf_counter()
    images = Path(images)
    root = Path(root)
    index_ids = _jsonl_ids(jsonl_path)
    files = _jpeg_names(images)
    if index_ids is None:
        return {"ok": False, "reason": "manifest_index_mismatch", "seconds": time.perf_counter() - started}
    if set(index_ids) != {path.stem for path in files.values()}:
        return {"ok": False, "reason": "manifest_index_mismatch", "seconds": time.perf_counter() - started}
    records = []
    seen_hash = {}
    for image_id in sorted(index_ids):
        path = files.get(f"{image_id}.jpg")
        if path is None:
            return {"ok": False, "reason": "manifest_missing_file", "seconds": time.perf_counter() - started}
        resolved = path.resolve()
        if resolved.parent != images.resolve() or resolved.name != f"{image_id}.jpg":
            return {"ok": False, "reason": "manifest_unexpected_path", "seconds": time.perf_counter() - started}
        try:
            relative = resolved.relative_to(root.resolve()).as_posix()
        except ValueError:
            return {"ok": False, "reason": "manifest_unexpected_path", "seconds": time.perf_counter() - started}
        digest = sha256_file(resolved)
        if digest in seen_hash:
            return {
                "ok": False,
                "reason": "manifest_duplicate_hash",
                "image_ids": [seen_hash[digest], image_id],
                "seconds": time.perf_counter() - started,
            }
        seen_hash[digest] = image_id
        records.append({
            "image_id": image_id,
            "relative_path": relative,
            "file_size": resolved.stat().st_size,
            "sha256": digest,
        })
    payload = {
        "version": 1,
        "algorithm": "sha256",
        "file_count": len(records),
        "records_sha256": _record_digest(records),
        "records": records,
    }
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_suffix(destination.suffix + ".tmp")
    temporary.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    os.replace(temporary, destination)
    return {
        "ok": True,
        "path": str(destination),
        "file_count": len(records),
        "seconds": time.perf_counter() - started,
    }


def _invalid(reason, started):
    return {
        "valid": False,
        "reason": reason,
        "by_hash": {},
        "root": None,
        "validation_seconds": time.perf_counter() - started,
    }


def load_manifest(path, root, images, jsonl_path):
    """Validate structure, uniqueness, paths, and file sizes. Do not rehash the dataset."""
    started = time.perf_counter()
    path = Path(path)
    root = Path(root)
    images = Path(images)
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return _invalid("manifest_malformed", started)
    if not isinstance(payload, dict) or payload.get("version") != 1 or payload.get("algorithm") != "sha256":
        return _invalid("manifest_malformed", started)
    records = payload.get("records")
    if not isinstance(records, list) or payload.get("file_count") != len(records):
        return _invalid("manifest_malformed", started)
    if payload.get("records_sha256") != _record_digest(records):
        return _invalid("manifest_checksum_mismatch", started)
    by_hash = {}
    by_id = {}
    image_root = images.resolve()
    directory_entries = {entry.name:entry for entry in os.scandir(image_root)}
    project_root = root.resolve()
    for record in records:
        if not isinstance(record, dict) or tuple(sorted(record)) != tuple(sorted(RECORD_FIELDS)):
            return _invalid("manifest_malformed", started)
        image_id = record["image_id"]
        relative = record["relative_path"]
        size = record["file_size"]
        digest = record["sha256"]
        if (not isinstance(image_id, str) or IMAGE_ID.fullmatch(image_id) is None
                or not isinstance(relative, str) or not isinstance(size, int) or isinstance(size, bool)
                or size < 0 or not isinstance(digest, str) or SHA256.fullmatch(digest) is None):
            return _invalid("manifest_malformed", started)
        if image_id in by_id or digest in by_hash:
            reason = "manifest_duplicate_hash" if digest in by_hash else "manifest_duplicate_id"
            return _invalid(reason, started)
        candidate = project_root / relative
        if candidate.parent != image_root or candidate.name != f"{image_id}.jpg":
            return _invalid("manifest_unexpected_path", started)
        entry=directory_entries.get(candidate.name)
        if entry is None or entry.is_symlink() or not entry.is_file():
            return _invalid("manifest_missing_file", started)
        if entry.stat(follow_symlinks=False).st_size != size:
            return _invalid("manifest_stale_file_size", started)
        by_id[image_id] = record
        by_hash[digest] = record
    try:
        index_ids = _jsonl_ids(jsonl_path)
    except (OSError, json.JSONDecodeError):
        return _invalid("manifest_index_mismatch", started)
    directory_ids = {path.stem for path in _jpeg_names(images).values()}
    if index_ids is None or set(index_ids) != set(by_id) or directory_ids != set(by_id):
        return _invalid("manifest_index_mismatch", started)
    return {
        "valid": True,
        "reason": None,
        "by_hash": by_hash,
        "root": project_root,
        "images": image_root,
        "validation_seconds": time.perf_counter() - started,
    }


def resolve_file_bytes(data, loaded):
    """Match original file bytes to one manifest record, then rehash that file."""
    try:
        return _resolve(data, loaded)
    except Exception as exc:
        return _unresolved("exception", exception_type=type(exc).__name__)


def _resolve(data, loaded):
    if not isinstance(loaded, dict) or loaded.get("valid") is not True:
        reason = loaded.get("reason") if isinstance(loaded, dict) and loaded.get("reason") else "manifest_invalid"
        return _unresolved(reason)
    if not isinstance(data, (bytes, bytearray)) or isinstance(data, memoryview) or not data:
        return _unresolved("original_bytes_unavailable")
    started = time.perf_counter()
    digest = sha256_bytes(bytes(data))
    hash_seconds = time.perf_counter() - started
    matches = loaded["by_hash"].get(digest, [])
    if isinstance(matches, dict):
        matches = [matches]
    if len(matches) > 1:
        return _unresolved("ambiguous_file_hash", match_count=len(matches), hash_seconds=hash_seconds)
    if len(matches) == 0:
        return _unresolved("no_file_hash_match", hash_seconds=hash_seconds)
    record = matches[0]
    root = loaded.get("root")
    if not isinstance(root, Path):
        return _unresolved("manifest_invalid", hash_seconds=hash_seconds)
    path = (root / record["relative_path"]).resolve()
    check_started = time.perf_counter()
    images = loaded.get("images")
    if not isinstance(images, Path) or path.parent != images or path.name != f"{record['image_id']}.jpg":
        return _unresolved(
            "manifest_unexpected_path", hash_seconds=hash_seconds,
            file_check_seconds=time.perf_counter() - check_started)
    if not path.is_file():
        return _unresolved(
            "indexed_file_missing", hash_seconds=hash_seconds,
            file_check_seconds=time.perf_counter() - check_started)
    if path.stat().st_size != record["file_size"]:
        return _unresolved(
            "indexed_file_changed", hash_seconds=hash_seconds,
            file_check_seconds=time.perf_counter() - check_started)
    current = sha256_file(path)
    file_check_seconds = time.perf_counter() - check_started
    if current != digest or current != record["sha256"]:
        return _unresolved(
            "indexed_file_changed", hash_seconds=hash_seconds, file_check_seconds=file_check_seconds)
    return {
        "accepted": True,
        "reason": "unique_file_hash",
        "image_id": record["image_id"],
        "match_count": 1,
        "hash_seconds": hash_seconds,
        "file_check_seconds": file_check_seconds,
    }


def read_annotation_boxes(image_id, jsonl_path):
    """Read one image's boxes. Call this only after identity has been accepted."""
    with Path(jsonl_path).open(encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            row = json.loads(line)
            if isinstance(row, dict) and row.get("image_id") == image_id:
                boxes = row.get("boxes")
                return boxes if isinstance(boxes, list) else None
    return None
