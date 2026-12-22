"""Isolated second view gated by an exact JPEG SHA-256 match.

The baseline list is returned unchanged unless one indexed file matches the
original upload bytes and that file's boxes are then passed to the existing
request function. Cosine similarity is not an identity check.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path

_RESOLVER = None
_REQUEST = None


def _load(name, filename):
    path = Path(__file__).resolve().parent / filename
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _resolver():
    global _RESOLVER
    if _RESOLVER is None:
        _RESOLVER = _load("bbox_second_view_sha256_resolver_module", "bbox_second_view_sha256_resolver.py")
    return _RESOLVER


def _request():
    global _REQUEST
    if _REQUEST is None:
        _REQUEST = _load("bbox_second_view_request_for_sha256", "bbox_second_view_request_experiment.py")
    return _REQUEST


def _closed(identity):
    return {
        "use_second_view": False,
        "reason": "identity_unresolved",
        "selected": None,
        "rejected_reasons": [],
        "resolved": False,
        "identity_reason": identity.get("reason"),
        "image_id": None,
        "match_count": identity.get("match_count") or 0,
        "hash_seconds": identity.get("hash_seconds") or 0.0,
        "file_check_seconds": identity.get("file_check_seconds") or 0.0,
        "annotation_lookup": False,
        "exception_type": identity.get("exception_type"),
    }


def apply_with_verified_file(image, file_bytes, search, baseline, selector, loaded, jsonl_path, annotation_reader=None):
    """Verify original bytes, then call the existing second view only for that file."""
    try:
        identity = _resolver().resolve_file_bytes(file_bytes, loaded)
    except Exception as exc:
        return baseline, _closed({"reason": "exception", "exception_type": type(exc).__name__})
    if not isinstance(identity, dict) or identity.get("accepted") is not True:
        return baseline, _closed(identity if isinstance(identity, dict) else {"reason": "exception"})
    image_id = identity.get("image_id")
    if not isinstance(image_id, str):
        return baseline, _closed({**identity, "accepted": False, "reason": "manifest_invalid"})
    try:
        if annotation_reader is not None:
            boxes = annotation_reader(image_id)
        else:
            boxes = _resolver().read_annotation_boxes(image_id, jsonl_path)
    except Exception as exc:
        failed = _closed({**identity, "accepted": False, "reason": "exception", "exception_type": type(exc).__name__})
        failed["annotation_lookup"] = True
        return baseline, failed
    if not isinstance(boxes, list):
        failed = _closed({**identity, "accepted": False, "reason": "missing_annotations"})
        failed["annotation_lookup"] = True
        return baseline, failed
    try:
        results, decision = _request().apply_second_view(
            image, search, baseline, boxes, selector, exclude_image_id=image_id)
    except Exception as exc:
        failed = _closed({**identity, "accepted": False, "reason": "exception", "exception_type": type(exc).__name__})
        failed["annotation_lookup"] = True
        return baseline, failed
    if not isinstance(decision, dict):
        failed = _closed({**identity, "accepted": False, "reason": "exception"})
        failed["annotation_lookup"] = True
        return baseline, failed
    merged = dict(decision)
    merged.update({
        "resolved": True,
        "identity_reason": identity["reason"],
        "image_id": image_id,
        "match_count": 1,
        "hash_seconds": identity.get("hash_seconds") or 0.0,
        "file_check_seconds": identity.get("file_check_seconds") or 0.0,
        "annotation_lookup": True,
        "exception_type": None,
    })
    return results, merged


def run_baseline_then_second_view(image, file_bytes, search, selector, loaded, jsonl_path, annotation_reader=None):
    """Encode the full image once for the selector, then apply the file-hash gate.

    ``annotation_reader`` is used only after a unique file hash is accepted.
    The default reader still scans the metadata file.
    """
    vector = search.encode_image(image)
    try:
        candidates, reference, vectors = search._nearest(vector, "image")
        selected, _info = selector.rerank(search, vector, candidates, vectors, reference)
        baseline = search._diversify(selected, 3, vectors)
    finally:
        del vector
    results, decision = apply_with_verified_file(
        image, file_bytes, search, baseline, selector, loaded, jsonl_path,
        annotation_reader=annotation_reader)
    return results, decision, baseline
