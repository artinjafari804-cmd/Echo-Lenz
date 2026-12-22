"""Request-scoped second view. Does not load a model, mount a route, or store images.

The caller supplies an in-memory RGB image, the OpenCLIP module that is already
loaded, the candidate-aware baseline results, and the boxes for that image.
This module does not decide that an upload is a dataset image.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path

_RULES = None
_RESULT_LIMIT = 3
_LOW_RAM_BYTES = int(1.2 * 1024 ** 3)

# The only second-view crops that have been visually reviewed as relevant.
# Areas are computed from these coordinates. Larger boxes are not accepted.
REVIEWED_CROP_BOXES = (
    {
        "query_id": "dog-small",
        "name": "Dog",
        "XMin": 0.8082596,
        "YMin": 0.46460176,
        "XMax": 0.9587021,
        "YMax": 0.63495576,
    },
    {
        "query_id": "cat-small",
        "name": "Cat",
        "XMin": 0.63274336,
        "YMin": 0.7787611,
        "XMax": 0.8082596,
        "YMax": 0.9137168,
    },
)


def _rules():
    global _RULES
    if _RULES is None:
        path = Path(__file__).resolve().parent / "bbox_second_view.py"
        spec = importlib.util.spec_from_file_location("bbox_second_view_existing_rules", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        _RULES = module
    return _RULES


def reviewed_area_ceiling():
    """Largest area among the two reviewed successful crops."""
    rules = _rules()
    areas = [rules.box_area(box) for box in REVIEWED_CROP_BOXES]
    if any(area is None for area in areas):
        return None
    return max(areas)


def _memory_too_low():
    try:
        import psutil
        return psutil.virtual_memory().available < _LOW_RAM_BYTES
    except Exception:
        return True


def _resolve_boxes(annotations):
    if annotations is None:
        return None
    if callable(annotations):
        resolved = annotations()
    else:
        resolved = annotations
    if resolved is None:
        return None
    if not isinstance(resolved, list):
        raise TypeError("annotations")
    return resolved


def _score(item):
    if not isinstance(item, dict):
        return None
    score = item.get("score", item.get("display_score"))
    try:
        return None if score is None else float(score)
    except (TypeError, ValueError):
        return None


def _labels(item):
    if not isinstance(item, dict):
        return []
    return [label for label in (item.get("labels") or []) if isinstance(label, str)]


def _public_box(box):
    return {
        "name": box["name"],
        "area": round(box["area"], 6),
        "XMin": box["XMin"],
        "YMin": box["YMin"],
        "XMax": box["XMax"],
        "YMax": box["YMax"],
    }


def _closed(reason, rejected=None):
    return {
        "use_second_view": False,
        "reason": reason,
        "selected": None,
        "rejected_reasons": list(rejected or []),
    }


def select_box(search, boxes, baseline):
    """Choose at most one box. Returns (box or None, decision)."""
    rules = _rules()
    if boxes is None:
        return None, _closed("missing_annotations")
    vocabulary = rules.animal_vocabulary(search)
    shown = []
    for item in baseline or []:
        for label in _labels(item):
            if rules.is_animal_label(search, label, vocabulary):
                shown.append(label)
    if shown:
        return None, _closed("full_frame_already_shows_animal")
    strong = getattr(search, "STRONG_VISUAL", None)
    if isinstance(strong, (int, float)) and not isinstance(strong, bool):
        for item in baseline or []:
            score = _score(item)
            if score is not None and score >= float(strong):
                return None, _closed("strong_baseline_preserved")
    ceiling = reviewed_area_ceiling()
    if ceiling is None:
        return None, _closed("no_validated_area_ceiling")
    real = []
    rejected = []
    for box in boxes:
        if not isinstance(box, dict):
            rejected.append("malformed")
            continue
        name = box.get("name", box.get("DisplayName"))
        if not isinstance(name, str) or not name.strip():
            rejected.append("malformed")
            continue
        area = rules.box_area(box)
        if area is None:
            rejected.append("invalid_coordinates")
            continue
        candidate = {
            "name": name.strip(),
            "area": area,
            "XMin": float(box["XMin"]),
            "YMin": float(box["YMin"]),
            "XMax": float(box["XMax"]),
            "YMax": float(box["YMax"]),
            "IsDepiction": box.get("IsDepiction"),
            "IsGroupOf": box.get("IsGroupOf"),
            "IsInside": box.get("IsInside"),
        }
        words = rules.words_of(search, candidate["name"])
        if not words or not (words & vocabulary):
            continue
        if not words <= vocabulary:
            rejected.append("generic_word_match")
            continue
        if not all(rules.flag_present(candidate, key) for key in ("IsDepiction", "IsGroupOf", "IsInside")):
            rejected.append("flags_missing")
            continue
        if not rules.flag_off(candidate, "IsDepiction"):
            rejected.append("depiction")
            continue
        if not rules.flag_off(candidate, "IsGroupOf"):
            rejected.append("group")
            continue
        if not rules.flag_off(candidate, "IsInside"):
            rejected.append("inside")
            continue
        if area > ceiling:
            rejected.append("oversized")
            continue
        covered = False
        for item in baseline or []:
            for label in _labels(item):
                if words <= rules.words_of(search, label):
                    covered = True
        if covered:
            rejected.append("label_already_displayed")
            continue
        real.append(candidate)
    names = {box["name"].strip().lower() for box in real}
    if not names:
        for reason in (
            "depiction", "group", "inside", "oversized", "generic_word_match",
            "invalid_coordinates", "flags_missing", "malformed",
        ):
            if reason in rejected:
                return None, _closed(reason, rejected)
        return None, _closed("no_eligible_real_animal_box", rejected)
    if len(names) > 1:
        return None, _closed("multiple_animal_labels", rejected)
    best = max(box["area"] for box in real)
    winners = [box for box in real if box["area"] == best]
    if len(winners) != 1:
        return None, _closed("tied_boxes", rejected)
    return winners[0], {
        "use_second_view": True,
        "reason": "single_real_animal_box_missed_by_full_frame",
        "selected": _public_box(winners[0]),
        "rejected_reasons": rejected,
    }


def crop_memory(image, box):
    """Crop a copy. The source image is not saved and is not mutated."""
    width, height = image.size
    if width < 2 or height < 2:
        return None
    x0 = max(0, min(width - 1, int(round(float(box["XMin"]) * width))))
    y0 = max(0, min(height - 1, int(round(float(box["YMin"]) * height))))
    x1 = max(x0 + 1, min(width, int(round(float(box["XMax"]) * width))))
    y1 = max(y0 + 1, min(height, int(round(float(box["YMax"]) * height))))
    if x1 - x0 < 2 or y1 - y0 < 2:
        return None
    return image.crop((x0, y0, x1, y1)).copy()


def _copy_result(item):
    return {
        "image_id": item["image_id"],
        "score": _score(item),
        "labels": _labels(item),
    }


def _limit(search):
    raw = getattr(search, "MAX_TOP_K", _RESULT_LIMIT)
    try:
        value = int(raw)
    except (TypeError, ValueError):
        value = _RESULT_LIMIT
    if value < 1:
        value = 1
    return min(_RESULT_LIMIT, value)


def _rank_crop(search, selector, cropped):
    if selector is None or not hasattr(selector, "rerank"):
        raise RuntimeError("selector_unavailable")
    state = getattr(search, "_STATE", None)
    if not isinstance(state, dict) or state.get("model") is None or state.get("preprocess") is None or state.get("matrix") is None:
        raise RuntimeError("model_not_loaded")
    vector = search.encode_image(cropped)
    try:
        candidates, reference, vectors = search._nearest(vector, "image")
        selected, _info = selector.rerank(search, vector, candidates, vectors, reference)
        diversified = search._diversify(selected, _limit(search), vectors)
    finally:
        del vector
    return diversified or []


def _prepare(items, exclude_image_id):
    chosen = []
    seen = set()
    for item in items:
        if not isinstance(item, dict):
            continue
        image_id = item.get("image_id")
        if not isinstance(image_id, str) or not image_id or image_id == exclude_image_id or image_id in seen:
            continue
        seen.add(image_id)
        chosen.append(_copy_result(item))
        if len(chosen) == _RESULT_LIMIT:
            break
    return chosen


def _apply(image, search, baseline, annotations, selector, exclude_image_id):
    if image is None or getattr(image, "mode", None) != "RGB":
        return baseline, _closed("query_not_rgb")
    if _memory_too_low():
        return baseline, _closed("low_memory")
    state = getattr(search, "_STATE", None)
    if not isinstance(state, dict) or state.get("model") is None or state.get("preprocess") is None or state.get("matrix") is None:
        return baseline, _closed("model_not_loaded")
    boxes = _resolve_boxes(annotations)
    chosen, decision = select_box(search, boxes, baseline)
    if chosen is None:
        return baseline, decision
    cropped = crop_memory(image, chosen)
    if cropped is None:
        decision = _closed("crop_too_small")
        decision["selected"] = _public_box(chosen)
        return baseline, decision
    try:
        ranked = _rank_crop(search, selector, cropped)
    finally:
        cropped.close()
    prepared = _prepare(ranked, exclude_image_id)
    if baseline and len(prepared) < len(list(baseline)):
        decision = _closed("incomplete_crop_list")
        decision["selected"] = _public_box(chosen)
        return baseline, decision
    if not prepared:
        decision = _closed("crop_returned_empty")
        decision["selected"] = _public_box(chosen)
        return baseline, decision
    decision = dict(decision)
    decision["use_second_view"] = True
    return prepared, decision


def apply_second_view(image, search, baseline, annotations, selector, exclude_image_id=None):
    """Return the crop ranking, or the original baseline object when the crop is not used.

    `annotations` is a box list, or a zero-argument callable that returns one.
    It is not an image ID. This function does not look up an upload in the index.
    """
    try:
        return _apply(image, search, baseline, annotations, selector, exclude_image_id)
    except Exception as exc:
        return baseline, _closed("error_fallback", [type(exc).__name__])
