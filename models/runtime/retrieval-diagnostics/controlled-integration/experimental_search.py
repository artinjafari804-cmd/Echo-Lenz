"""Arm E search for the isolated experimental endpoint.

Full-image search encodes the upload once, runs the candidate-aware selector,
applies the empty-slot correction, then resolves identity from the original
file bytes. Annotation boxes are read only after that identity check accepts
one file. Region search uses the crop and stops before identity. Text search
stays on production text ranking.

The caller passes the OpenCLIP module the server already loaded. This file
does not construct a model, does not open a second index, and does not store
the query image, the query text, or the result.
"""
from __future__ import annotations

import importlib.util
import time
from pathlib import Path

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "site" / "index.html").is_file() and (p / "models" / "openclip_local.py").is_file())
_FAST = None
_ARM = None


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def fast_selector():
    """Load the optimized selector module. The cache holds code, not queries."""
    global _FAST
    if _FAST is None:
        path = (ROOT / "models" / "runtime" / "retrieval-diagnostics"
                / "candidate-aware-latency-optimization" / "candidate_aware_fast.py")
        _FAST = _load("candidate_aware_fast_endpoint", path)
    return _FAST


def arm():
    """Load Arm E helpers once. The cache holds code and the annotation table."""
    global _ARM
    if _ARM is not None:
        return _ARM
    audit = ROOT / "models" / "runtime" / "retrieval-diagnostics" / "openclip-improvement-audit"
    correction = _load(
        "arm_e_correction",
        audit / "targeted-selector-regression-correction" / "targeted_selector_correction.py")
    resolver = _load(
        "arm_e_resolver",
        audit / "bbox-second-view-experiment" / "bbox_second_view_sha256_resolver.py")
    request = _load(
        "arm_e_request",
        audit / "bbox-second-view-experiment" / "bbox_second_view_sha256_request.py")
    index_module = _load(
        "arm_e_annotation_index",
        audit / "annotation-optimization-regression-audit" / "annotation_index.py")
    paths = resolver.default_paths()
    manifest = resolver.load_manifest(
        paths["manifest"], paths["root"], paths["images"], paths["jsonl"])
    index = index_module.build_annotation_index(paths["jsonl"])
    check = index_module.validate_annotation_index(index, paths["jsonl"])
    _ARM = {
        "correction": correction,
        "request": request,
        "index_module": index_module,
        "manifest": manifest,
        "index": index,
        "index_ok": bool(check.get("valid")),
        "jsonl": paths["jsonl"],
    }
    return _ARM


def _boxes_after_identity(image_id):
    """Dictionary lookup. Callers may use this only after identity is accepted."""
    loaded = arm()
    if not loaded["index_ok"]:
        return None
    found = loaded["index_module"].lookup_boxes(loaded["index"], image_id)
    if not found.get("ok"):
        return None
    return found.get("boxes")


def _record(search, item):
    record = item.get("record") if isinstance(item, dict) else None
    if isinstance(record, dict) and record.get("image_id"):
        return record
    image_id = item.get("image_id") if isinstance(item, dict) else None
    ids = search._STATE.get("ids") or {}
    records = search._STATE.get("records") or []
    row = ids.get(image_id)
    if isinstance(row, int) and 0 <= row < len(records):
        return records[row]
    return None


def _public_items(search, items, limit):
    shown = []
    for item in items or []:
        if len(shown) >= limit:
            break
        record = _record(search, item)
        if record is None:
            continue
        shown.append(search._public_result(record, item.get("score") or 0.0))
    return shown


def rank_image(search, raw, top_k, mode):
    """Rank one image or region and return the public envelope plus the decision.

    Full-image identity uses ``raw`` unchanged. A region does not enter identity
    or annotation lookup. A failed identity or second view keeps the selector list.
    """
    if mode not in ("image", "region"):
        raise search.LocalSearchError("invalid_mode", "Image search mode must be image or region.")
    if not isinstance(raw, (bytes, bytearray)) or not raw:
        raise search.LocalSearchError("invalid_image", "The image could not be read.")
    started = time.perf_counter()
    raw = bytes(raw)
    limit = search.clamp_top_k(top_k)
    rgb = search._open_rgb(raw)
    encodes = 0
    try:
        vector = search.encode_image(rgb)
        encodes += 1
        try:
            candidates, reference, vectors = search._nearest(vector, mode)
            selected, info = fast_selector().rerank(
                search, vector, candidates, vectors, reference)
            shown, trace = arm()["correction"].apply_to_display(
                search, fast_selector(), vector, candidates, vectors, reference, selected, info)
        finally:
            del vector
        decision = {
            "resolved": False,
            "reason": "not_eligible_query_type",
            "use_second_view": False,
            "same_baseline_object": True,
            "annotation_read": False,
        }
        displayed = shown
        if mode == "image":
            before = id(shown)
            displayed, decision = arm()["request"].apply_with_verified_file(
                rgb, raw, search, shown, fast_selector(),
                arm()["manifest"], arm()["jsonl"], annotation_reader=_boxes_after_identity)
            decision = dict(decision)
            decision["same_baseline_object"] = id(displayed) == before
            if decision.get("use_second_view"):
                encodes += 1
        results = _public_items(search, displayed, limit)
    finally:
        rgb.close()
    envelope = search._envelope(mode, None, results, started)
    detail = {
        "reason": (trace or {}).get("reason"),
        "anchor": info.get("anchor"),
        "selector_reason": info.get("reason"),
        "added": list((trace or {}).get("added") or []),
        "displayed": [item["image_id"] for item in results],
        "count": len(results),
        "image_encodes": encodes,
        "identity": {
            "resolved": bool(decision.get("resolved")),
            "reason": decision.get("reason"),
            "use_second_view": bool(decision.get("use_second_view")),
            "same_baseline_object": bool(decision.get("same_baseline_object")),
            "annotation_lookup": bool(decision.get("annotation_lookup")),
        },
        "model_id": id(search._STATE["model"]) if search._STATE.get("model") is not None else None,
    }
    return envelope, detail


def annotate_match(envelope):
    """Mark an existing result list as success or no_match.

    This does not add results, scores, or a new acceptance rule. An empty list
    stays empty. Caller errors are raised before an envelope exists.
    """
    if not isinstance(envelope, dict):
        raise TypeError("search envelope")
    results = [item for item in (envelope.get("results") or []) if isinstance(item, dict)][:3]
    marked = dict(envelope)
    marked["results"] = results
    marked["count"] = len(results)
    marked["match_status"] = "success" if results else "no_match"
    if results and marked.get("status") == "no_relevant_matches":
        marked["status"] = "ok"
    if not results:
        marked["status"] = "no_relevant_matches"
    return marked


def search_image(search, raw, top_k, mode):
    """Public experimental image or region search. Same envelope as production."""
    envelope, _detail = rank_image(search, raw, top_k, mode)
    return annotate_match(envelope)


def search_text(search, query, top_k):
    """Production text ranking. No image identity and no second view."""
    return annotate_match(search.search_text(query, top_k))
