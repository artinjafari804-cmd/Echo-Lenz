"""Latency-optimized candidate-aware selector.

This does not replace production or the candidate-aware baseline. It runs the
same decisions. The baseline encodes the concept prompts and then production
encodes its own subset again. Those two matrices match exactly, so this
variant encodes the union once and reuses those rows for the production
decision. Nothing is cached across searches.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "site" / "index.html").is_file() and (p / "models" / "openclip_local.py").is_file())
_BASELINE = None


def baseline_selector():
    global _BASELINE
    if _BASELINE is None:
        path = ROOT / "models" / "openclip_candidate_aware.py"
        spec = importlib.util.spec_from_file_location("openclip_candidate_aware_baseline", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        _BASELINE = module
    return _BASELINE


def _production_from_shared(search, vector, candidates, vectors, reference_labels, text_rows, name_index):
    """Production's subject filter, using prompt rows that were already encoded."""
    import numpy as np

    names = list(search._concept_names(candidates))
    reference_words = search._label_words(reference_labels or [])
    if not names:
        return [item for item in candidates if item["score"] >= search.STRONG_VISUAL]
    if any(name not in name_index for name in names):
        return search._rerank_by_subject(vector, candidates, vectors, reference_labels)
    text = text_rows[[name_index[name] for name in names]]
    vector = np.asarray(vector, dtype=np.float32)
    query_scores = text @ vector
    best = float(np.max(query_scores))
    best_visual = max(item["score"] for item in candidates)
    if best < 0.20 and best_visual < 0.70:
        return []
    subject_rows = [index for index, score in enumerate(query_scores) if best - float(score) <= search.SUBJECT_MARGIN]
    subject_text = text[subject_rows]
    accepted = []
    for item in candidates:
        if reference_words and search._image_conflict(reference_words, search._label_words(item.get("labels"))):
            continue
        candidate = vectors.get(item["image_id"])
        if candidate is None:
            continue
        subject_score = float(np.max(subject_text @ np.asarray(candidate, dtype=np.float32)))
        visual_ok = item["score"] >= search.VISUAL_CANDIDATE_MIN
        agrees = subject_score >= best - search.SUBJECT_GAP
        strong = item["score"] >= search.STRONG_VISUAL and subject_score >= best - 0.08
        if visual_ok and agrees or strong:
            accepted.append({**item, "subject_score": subject_score})
    accepted.sort(key=lambda item: (item["score"], item["subject_score"]), reverse=True)
    return accepted


def rerank(search, vector, candidates, vectors, reference_labels):
    """Same contract and same decisions as the baseline selector."""
    import numpy as np

    aware = baseline_selector()
    base = aware.baseline()
    names, support, carrier_labels, reference, _counts = base._collect(
        search, candidates, reference_labels)
    sets, grouped = aware._carrier_index(search, base, candidates)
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
    production = _production_from_shared(
        search, vector, candidates, vectors, reference_labels, text_rows, name_index)
    shown = set()
    for item in production:
        shown.update(aware._names_on(search, base, item.get("labels")))
    chosen = aware._choose(
        search, base, names, support, sets, grouped, reference, text,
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
        if base._kind(name) != "object":
            continue
        if (sets.get(name) or set()) < (sets.get(anchor) or set()) and text[name] >= text[anchor] - aware.NEAR_TEXT:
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
    if text[leader] - text[anchor] > aware.OVERRIDE_BAND:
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
        if anchor not in aware._names_on(search, base, item.get("labels")):
            continue
        value = prompt_value(item)
        if value is not None and value >= text[anchor] - aware.TIGHT_GAP:
            agreeing = True
            break
    info["list_shows_anchor"] = agreeing
    selected_text = text[anchor]
    rivals = []
    for name in joined:
        if name == anchor or text[name] <= selected_text:
            continue
        if base._kind(name) == "part":
            continue
        if anchor in (carrier_labels.get(name) or set()):
            continue
        if base._kind(name) == "scene" and text[name] < text[leader] - 0.005:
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
        if value < text[anchor] - aware.TIGHT_GAP:
            return True
        return any(value < float(scores[index]) for index in rival_index)

    production_has_failure = any(fails_anchor(item) for item in production)
    should_override = False
    if not agreeing and leader_is_other:
        should_override = True
    if not agreeing and text[anchor] > production_best + 1e-6:
        should_override = True
    if agreeing and production_has_failure and text[anchor] >= production_best - aware.TIGHT_GAP:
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
        carries_anchor = anchor in aware._names_on(search, base, item.get("labels"))
        scores = text_rows @ np.asarray(candidate, dtype=np.float32)
        value = float(scores[anchor_index])
        gap = search.SUBJECT_GAP if item["image_id"] in displayed_ids and carries_anchor else aware.TIGHT_GAP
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
        and anchor in aware._names_on(search, base, item.get("labels"))
    ]
    anchor_was_shown = any(
        anchor in aware._names_on(search, base, item.get("labels")) for item in displayed)
    if lost_anchor and anchor_was_shown:
        info["used_production"] = True
        info["reason"] = "would_drop_shown_subject"
        return production, info
    if not accepted and base._kind(leader) not in ("scene", "activity"):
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
