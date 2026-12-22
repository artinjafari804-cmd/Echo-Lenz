"""Isolated empty-slot backfill. The production selector is not modified.

A production result is appended only when the selector overrode the list, the
diversified display already has one or two results, and the image itself shows
all of the following:

- It missed the anchor text floor by a positive amount no larger than half the
  selector's existing tight gap.
- No rival prompt outscored the anchor prompt on that image.
- Its visual score leads the strongest kept result by more than twice the
  existing tight gap.
- It is not a near-duplicate of a kept result.

An empty display stays empty. A full display stays unchanged. The tight gap
inside the selector is not reduced.
"""
from __future__ import annotations

SHORTFALL_FRACTION = 0.5
LEAD_MULTIPLE = 2.0


def limits(tight_gap):
    return tight_gap * SHORTFALL_FRACTION, tight_gap * LEAD_MULTIPLE


def select_backfill(shown, production, measurements, shortfall_limit, lead_minimum,
                    near_duplicate, display_limit=3):
    """Append production rows that meet the evidence rule. Order is preserved."""
    if not shown or len(shown) >= display_limit:
        return []
    best = max(float(item["score"]) for item in shown)
    chosen = []
    seen = {item["image_id"] for item in shown}
    for item in production:
        if len(shown) + len(chosen) >= display_limit:
            break
        image_id = item["image_id"]
        if image_id in seen:
            continue
        measure = measurements.get(image_id)
        if not measure:
            continue
        shortfall = measure["shortfall"]
        if shortfall <= 0 or shortfall > shortfall_limit:
            continue
        if measure["loses_to_rival"]:
            continue
        if float(item["score"]) - best <= lead_minimum:
            continue
        if measure["max_cosine_to_shown"] >= near_duplicate:
            continue
        chosen.append(item)
        seen.add(image_id)
    return chosen


def _measure(search, vector, item, vectors, shown, rows, query_anchor, tight_gap):
    import numpy as np

    candidate = vectors.get(item["image_id"])
    if candidate is None or float(item["score"]) < search.VISUAL_CANDIDATE_MIN:
        return None
    candidate = np.asarray(candidate, dtype=np.float32)
    scores = rows @ candidate
    value = float(scores[0])
    loses = any(value < float(scores[index]) for index in range(1, scores.shape[0]))
    max_cosine = 0.0
    for kept in shown:
        other = vectors.get(kept["image_id"])
        if other is not None:
            max_cosine = max(max_cosine, float(candidate @ np.asarray(other, dtype=np.float32)))
    best = max(float(kept["score"]) for kept in shown) if shown else None
    return {
        "shortfall": (query_anchor - tight_gap) - value,
        "anchor_value": value,
        "anchor_floor": query_anchor - tight_gap,
        "visual_score": float(item["score"]),
        "visual_lead": None if best is None else float(item["score"]) - best,
        "loses_to_rival": loses,
        "max_cosine_to_shown": max_cosine,
        "rival_values": [float(scores[index]) for index in range(1, scores.shape[0])],
    }


def apply_to_display(search, selector, vector, candidates, vectors, reference, selected, info):
    """Return the diversified selector list, plus an appended backfill when the rule passes."""
    shown = list(search._diversify(selected, search.MAX_TOP_K, vectors))
    trace = {
        "applied": False,
        "reason": "selector_display_unchanged",
        "added": [],
        "measurements": {},
    }
    if info.get("used_production") or info.get("reason") != "override" or not info.get("anchor"):
        trace["reason"] = "selector_did_not_override"
        return shown, trace
    if not shown:
        trace["reason"] = "empty_display_left_empty"
        return shown, trace
    if len(shown) >= search.MAX_TOP_K:
        trace["reason"] = "no_open_display_slot"
        return shown, trace
    anchor = info["anchor"]
    rivals = [row["name"] for row in info.get("rivals") or []]
    prompts = [f"a photo of {anchor}"] + [f"a photo of {name}" for name in rivals]
    rows = search._encode_texts(prompts)
    import numpy as np
    query_anchor = float(rows[0] @ np.asarray(vector, dtype=np.float32))
    aware = selector.baseline_selector()
    production = search._diversify(
        search._rerank_by_subject(vector, candidates, vectors, reference), search.MAX_TOP_K, vectors)
    reference_words = search._label_words(reference or [])
    measurements = {}
    for item in production:
        if item["image_id"] in {kept["image_id"] for kept in shown}:
            continue
        if reference_words and search._image_conflict(reference_words, search._label_words(item.get("labels"))):
            continue
        measure = _measure(search, vector, item, vectors, shown, rows, query_anchor, aware.TIGHT_GAP)
        if measure is not None:
            measurements[item["image_id"]] = measure
    trace["measurements"] = measurements
    shortfall_limit, lead_minimum = limits(aware.TIGHT_GAP)
    added = select_backfill(
        shown, production, measurements, shortfall_limit, lead_minimum,
        search.NEAR_DUPLICATE, search.MAX_TOP_K)
    if not added:
        trace["reason"] = "no_item_met_the_evidence_rule"
        return shown, trace
    trace["applied"] = True
    trace["reason"] = "empty_slot_visual_lead_near_miss"
    trace["added"] = [item["image_id"] for item in added]
    trace["shortfall_limit"] = shortfall_limit
    trace["lead_minimum"] = lead_minimum
    return shown + added, trace


def measure_candidate(search, selector, vector, item, vectors, shown, info):
    """Score one candidate against the selector anchor. Audit only; ranking does not call this."""
    anchor = info.get("anchor")
    if not anchor:
        return None, []
    rivals = [row["name"] for row in info.get("rivals") or []]
    prompts = [f"a photo of {anchor}"] + [f"a photo of {name}" for name in rivals]
    rows = search._encode_texts(prompts)
    import numpy as np
    query_anchor = float(rows[0] @ np.asarray(vector, dtype=np.float32))
    aware = selector.baseline_selector()
    return _measure(search, vector, item, vectors, shown, rows, query_anchor, aware.TIGHT_GAP), rivals
