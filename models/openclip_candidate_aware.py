"""Candidate-aware subject selection.

This module does not change production search or the first subject experiment.
It reads both. A supported subject replaces the production list only when the
nearest photos do not already show that subject. Generic labels do not win by
how often they appear. A broader label loses when a more specific label on the
same photos has compatible text and those photos agree with the specific label.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path

OVERRIDE_BAND = 0.09
TIGHT_GAP = 0.012
NEAR_TEXT = 0.03


def _baseline():
    path = Path(__file__).with_name("openclip_subject_experiment.py")
    spec = importlib.util.spec_from_file_location("openclip_subject_experiment_aware", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


_BASE = None


def baseline():
    global _BASE
    if _BASE is None:
        _BASE = _baseline()
    return _BASE


def _names_on(search, baseline_module, labels):
    found = set()
    for label in labels or []:
        name = baseline_module._name_of(label, search)
        if name:
            found.add(name)
    return found


def _carrier_index(search, baseline_module, candidates):
    sets = {}
    grouped = {}
    for item in candidates:
        seen = set()
        for label in item.get("labels") or []:
            name = baseline_module._name_of(label, search)
            if not name or name in seen:
                continue
            seen.add(name)
            sets.setdefault(name, set()).add(item["image_id"])
            grouped.setdefault(name, []).append(item)
    return sets, grouped


def _singleton_colabel(name, others, sets):
    """A one-photo co-label loses only to another candidate on that same photo.

    Count is not a vote. This only removes a label such as "tick" when "spider"
    is already a candidate and the tick photo is one of the spider photos.
    """
    mine = sets.get(name) or set()
    if len(mine) != 1:
        return False
    for other in others:
        if other == name:
            continue
        ids = sets.get(other) or set()
        if len(ids) >= 2 and mine <= ids:
            return True
    return False


def _agreement(name, grouped, vectors, text_rows, index, limit=3):
    import numpy as np
    values = []
    ordered = sorted(grouped.get(name) or [], key=lambda item: -item["score"])[:limit]
    for item in ordered:
        vector = vectors.get(item["image_id"])
        if vector is None:
            continue
        values.append(float(text_rows[index] @ np.asarray(vector, dtype=np.float32)))
    if not values:
        return 0.0
    return sum(values) / len(values)


def _choose(search, baseline_module, names, support, sets, grouped, reference, text, vectors, text_rows, name_index, shown):
    objects = [
        name for name in names
        if name in reference and name in support and name in text
        and baseline_module._kind(name) == "object"
    ]
    if not objects:
        return None
    best_text = max(text[name] for name in objects)
    near = [name for name in objects if best_text - text[name] <= NEAR_TEXT]
    # Drop a singleton co-label only while another near candidate remains.
    filtered = [name for name in near if not _singleton_colabel(name, near, sets)]
    if filtered:
        near = filtered
    # A label already on the production list can stay in contention. It loses
    # when a more specific reference label is missing from that list and the
    # specific label's own photos agree with it more than with the broad one.
    visible = [name for name in near if name in shown]
    broad = set()
    for name in visible:
        mine = sets.get(name) or set()
        for other in near:
            if other in shown:
                continue
            theirs = sets.get(other) or set()
            if not theirs or not mine or not theirs < mine:
                continue
            specific = _agreement(other, grouped, vectors, text_rows, name_index[other])
            wide = _agreement(other, grouped, vectors, text_rows, name_index[name])
            if specific > wide:
                broad.add(name)
    pool = [name for name in near if name not in broad] or near
    agreements = {
        name: _agreement(name, grouped, vectors, text_rows, name_index[name])
        for name in pool
    }

    def evidence(name):
        # Query compatibility, then whether that concept's own photos agree with it.
        return (round(text[name], 4), round(agreements[name], 4))

    anchor = max(pool, key=evidence)
    for other in pool:
        if other == anchor:
            continue
        if not (sets.get(other) or set()) < (sets.get(anchor) or set()):
            continue
        if text[other] < text[anchor] - 0.015:
            continue
        wide = _agreement(other, grouped, vectors, text_rows, name_index[anchor])
        if agreements[other] > wide:
            anchor = other
    return anchor, agreements


def rerank(search, vector, candidates, vectors, reference_labels):
    """Return (results, info). Production results are returned unchanged when no override is justified."""
    import numpy as np

    baseline_module = baseline()
    names, support, carrier_labels, reference, _counts = baseline_module._collect(
        search, candidates, reference_labels)
    sets, grouped = _carrier_index(search, baseline_module, candidates)
    production_names = list(search._concept_names(candidates))
    joined = list(dict.fromkeys(list(names) + production_names))
    if not joined:
        kept = search._rerank_by_subject(vector, candidates, vectors, reference_labels)
        return kept, {"used_production": True, "reason": "no_concepts", "coverage_anchor": None}
    text_rows = np.asarray(
        search._encode_texts([f"a photo of {name}" for name in joined]), dtype=np.float32)
    query_scores = text_rows @ np.asarray(vector, dtype=np.float32)
    text = {name: float(score) for name, score in zip(joined, query_scores)}
    name_index = {name: index for index, name in enumerate(joined)}
    production = search._rerank_by_subject(vector, candidates, vectors, reference_labels)
    shown = set()
    for item in production:
        shown.update(_names_on(search, baseline_module, item.get("labels")))
    chosen = _choose(
        search, baseline_module, names, support, sets, grouped, reference, text,
        vectors, text_rows, name_index, shown)
    if chosen is None:
        return production, {"used_production": True, "reason": "no_supported_object", "coverage_anchor": None}
    anchor, agreements = chosen
    leader = max(joined, key=lambda name: text[name])
    production_best = max((text[name] for name in production_names), default=text[leader])
    leader_labels = carrier_labels.get(leader) or set()
    leader_is_other = anchor not in leader_labels
    anchor_index = name_index[anchor]
    more_specific_shown = False
    for name in names:
        if name == anchor or name not in shown or name not in text:
            continue
        if baseline_module._kind(name) != "object":
            continue
        if (sets.get(name) or set()) < (sets.get(anchor) or set()) and text[name] >= text[anchor] - NEAR_TEXT:
            more_specific_shown = True
    info = {
        "used_production": False,
        "anchor": anchor,
        "anchor_score": round(text[anchor], 4),
        "anchor_agreement": round(agreements.get(anchor, 0.0), 4),
        "leader": leader,
        "leader_score": round(text[leader], 4),
        "production_best": round(production_best, 4),
        "list_shows_anchor": False,
    }
    if more_specific_shown:
        info["used_production"] = True
        info["reason"] = "more_specific_subject_already_shown"
        return production, info
    if text[leader] - text[anchor] > OVERRIDE_BAND:
        info["used_production"] = True
        info["reason"] = "anchor_too_far_below_leader"
        return production, info

    def prompt_value(item):
        candidate = vectors.get(item["image_id"])
        if candidate is None:
            return None
        return float(text_rows[anchor_index] @ np.asarray(candidate, dtype=np.float32))

    agreeing = False
    for item in production:
        if anchor not in _names_on(search, baseline_module, item.get("labels")):
            continue
        value = prompt_value(item)
        if value is not None and value >= text[anchor] - TIGHT_GAP:
            agreeing = True
            break
    info["list_shows_anchor"] = agreeing
    selected_text = text[anchor]
    rivals = []
    for name in joined:
        if name == anchor or text[name] <= selected_text:
            continue
        if baseline_module._kind(name) == "part":
            continue
        if anchor in (carrier_labels.get(name) or set()):
            continue
        if baseline_module._kind(name) == "scene" and text[name] < text[leader] - 0.005:
            continue
        rivals.append(name)
    rivals = sorted(rivals, key=lambda name: -text[name])[:4]
    rival_index = [name_index[name] for name in rivals]

    def fails_anchor(item):
        candidate = vectors.get(item["image_id"])
        if candidate is None:
            return True
        scores = text_rows @ np.asarray(candidate, dtype=np.float32)
        value = float(scores[anchor_index])
        if value < text[anchor] - TIGHT_GAP:
            return True
        return any(value < float(scores[index]) for index in rival_index)

    production_has_failure = any(fails_anchor(item) for item in production)
    should_override = False
    if not agreeing and leader_is_other:
        should_override = True
    if not agreeing and text[anchor] > production_best + 1e-6:
        should_override = True
    if agreeing and production_has_failure and text[anchor] >= production_best - TIGHT_GAP:
        should_override = True
    if not should_override:
        info["used_production"] = True
        info["reason"] = "production_already_shows_subject" if agreeing else "anchor_not_a_correction"
        return production, info

    reference_words = search._label_words(reference_labels or [])
    displayed = search._diversify(production, search.MAX_TOP_K, vectors)
    displayed_ids = {item["image_id"] for item in displayed}
    accepted = []
    for item in candidates:
        if reference_words and search._image_conflict(reference_words, search._label_words(item.get("labels"))):
            continue
        candidate = vectors.get(item["image_id"])
        if candidate is None or item["score"] < search.VISUAL_CANDIDATE_MIN:
            continue
        carries_anchor = anchor in _names_on(search, baseline_module, item.get("labels"))
        scores = text_rows @ np.asarray(candidate, dtype=np.float32)
        value = float(scores[anchor_index])
        # Only a photo already in the production top 3 keeps the wider window.
        gap = search.SUBJECT_GAP if item["image_id"] in displayed_ids and carries_anchor else TIGHT_GAP
        if value < text[anchor] - gap:
            continue
        if any(value < float(scores[index]) for index in rival_index):
            continue
        accepted.append({**item, "subject_score": value})
    accepted.sort(key=lambda item: (item["score"], item["subject_score"]), reverse=True)
    accepted_ids = {item["image_id"] for item in accepted}
    lost_anchor = [
        item for item in displayed
        if item["image_id"] not in accepted_ids
        and anchor in _names_on(search, baseline_module, item.get("labels"))
    ]
    anchor_was_shown = any(
        anchor in _names_on(search, baseline_module, item.get("labels")) for item in displayed)
    if lost_anchor and anchor_was_shown:
        info["used_production"] = True
        info["reason"] = "would_drop_shown_subject"
        return production, info
    if not accepted and baseline_module._kind(leader) not in ("scene", "activity"):
        info["used_production"] = True
        info["reason"] = "empty_override_not_a_scene"
        return production, info
    info["reason"] = "override"
    info["rivals"] = [{"name": name, "query_score": round(text[name], 4)} for name in rivals]
    info["selected"] = [{
        "name": anchor,
        "query_score": round(text[anchor], 4),
        "support_rank": support[anchor][1],
        "agreement": round(agreements.get(anchor, 0.0), 4),
    }]
    return accepted, info
