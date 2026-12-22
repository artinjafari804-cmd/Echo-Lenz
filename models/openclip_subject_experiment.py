"""Experimental subject selection for OpenCLIP image and region search.

This module does not replace production search. It reuses the loaded checkpoint,
the existing index, and the existing conflict rules. Image search calls it only
when the production flag is turned on after the comparison.

The production failure was that one text score, within 0.012 of the single
winner, became the only subject. A cockatoo prompt then outranked the nearest
owl, and labels such as deer, guitar, and unicycle never entered the 16 names
because closer photos carried other words. Here a subject from the query
photograph is kept when a neighbor actually carries it and its text score is
close to the best prompt. Candidates must agree with that subject more than
with a competing animal, instrument, or scene.
"""
from __future__ import annotations

BAG_WORDS = frozenset({
    "backpack", "suitcase", "luggage", "bag", "hand luggage", "handbag",
    "luggage and bags",
})
SCENE_NAMES = frozenset({
    "snow", "winter", "blizzard", "winter storm", "grassland", "meadow", "prairie",
    "pasture", "english lavender", "french lavender", "lavender plant", "lavender",
    "lavandula dentata", "wildflower", "flora", "herb", "wildlife", "freezing",
    "frost", "ice", "flower", "annual plant", "grass family", "purple", "green",
})
ACTIVITY_NAMES = frozenset({
    "musician", "stunt performer", "extreme sport", "stunt", "performance",
    "cycling", "bmx racing", "inline skating", "orienteering", "running",
    "nap", "sleep", "sleeping", "trail", "hiking", "suite", "balcony",
    "outdoor recreation", "bicycle racing", "baking",
})
PART_NAMES = frozenset({
    "beak", "wing", "feather", "tail", "paw", "snout", "horn", "whisker", "fin",
    "eye", "nose", "mouth", "ear", "leg", "arm", "hand", "foot", "head", "face",
    "wheel", "tire", "bumper", "grille", "rim", "window", "door", "brick",
    "button", "zipper", "windshield", "cushion", "icing", "headgear", "whiskers",
})
# A supported subject may override the single highest prompt only inside this band.
OVERRIDE_BAND = 0.09
# Once the subject is chosen, a neighbor must sit this close to the query's own
# score on that subject. This is the same width as the old winner margin, but it
# is applied to the subject instead of to a lookalike.
ANCHOR_GAP = 0.012
# A neighbor that actually carries the subject label may sit slightly farther
# from the query prompt than an unlabeled lookalike. The black backpack's
# nearest real backpack is 0.024 below the query, while the unicycle stunt
# frame is 0.013 below and does not carry the unicycle label.
LABEL_GAP = 0.035
NEAR_TEXT = 0.03
NEIGHBOR_CONCEPTS = 16


def _name_of(label, search):
    import re
    words = re.findall(r"[a-z0-9]+", str(label).lower())
    if not words or all(word in search.GENERIC_WORDS or word in search.SCENE_WORDS for word in words):
        return None
    return " ".join(words)


def _kind(name):
    if name in SCENE_NAMES or "lavender" in name:
        return "scene"
    if name in ACTIVITY_NAMES:
        return "activity"
    if name in PART_NAMES:
        return "part"
    return "object"


def _collect(search, candidates, reference_labels):
    support = {}
    carrier_labels = {}
    counts = {}
    for rank, item in enumerate(candidates, start=1):
        seen = set()
        for label in item.get("labels") or []:
            name = _name_of(label, search)
            if name is None or name in seen:
                continue
            seen.add(name)
            counts[name] = counts.get(name, 0) + 1
            if name not in support or item["score"] > support[name][0]:
                support[name] = (float(item["score"]), rank, item["image_id"])
                carrier_labels[name] = {(_name_of(other, search) or "") for other in (item.get("labels") or [])}
    ranked = sorted(support, key=lambda name: (-support[name][0], len(name.split()), name))
    names = []
    for name in ranked:
        if name not in names:
            names.append(name)
        if len(names) == NEIGHBOR_CONCEPTS:
            break
    for label in reference_labels or []:
        name = _name_of(label, search)
        if name and name in support and name not in names:
            names.append(name)
    reference = set()
    for label in reference_labels or []:
        name = _name_of(label, search)
        if name:
            reference.add(name)
    return names, support, carrier_labels, reference, counts


def _choose(names, support, reference, query_scores, counts):
    """Return (anchor, selected, rivals) or None when production selection should stand."""
    text = {name: float(score) for name, score in zip(names, query_scores)}
    if not text:
        return None
    objects = [name for name in names if name in reference and name in support and _kind(name) == "object"]
    if not objects:
        return None
    best_object = max(objects, key=lambda name: text[name])
    near = [name for name in objects if text[best_object] - text[name] <= NEAR_TEXT]
    # On one photograph, prefer the word that also appears on other neighbors.
    # A single co-label such as "tick" on a spider should not beat "spider".
    anchor = min(near, key=lambda name: (
        support[name][1], -counts.get(name, 0), len(name.split()), -text[name]))
    global_best = max(text.values())
    if global_best - text[anchor] > OVERRIDE_BAND:
        return None
    selected = [anchor]
    if anchor in BAG_WORDS:
        for name in objects:
            if name in BAG_WORDS and name not in selected and text[anchor] - text[name] <= NEAR_TEXT:
                selected.append(name)
    # The agreement window stays at 0.012. A wider window lets a banjo pass as a
    # guitar. Queries where that window rejects every neighbor fall back to
    # production unless the leading prompt is a scene or an activity, which is
    # how a snowy chair stays empty instead of returning snow.
    agree_gap = ANCHOR_GAP
    selected_text = max(text[name] for name in selected)
    higher = [name for name in names if name not in selected and text[name] > selected_text and _kind(name) != "part"]
    object_rivals = sorted(
        (name for name in higher if _kind(name) in ("object", "activity")),
        key=lambda name: -text[name])[:3]
    scenes = [name for name in higher if _kind(name) == "scene"]
    rivals = list(object_rivals)
    if scenes:
        winning_scene = max(scenes, key=lambda name: text[name])
        # Only a scene that is itself the leading prompt can veto the subject.
        # A deer in grass still scores well on "meadow", and that must not remove it.
        if text[winning_scene] >= max(text.values()) - 0.005:
            rivals.append(winning_scene)
    return anchor, selected, rivals, text, agree_gap


def rerank(search, vector, candidates, vectors, reference_labels):
    """Return (results, info). info['used_legacy'] is true when production logic ran."""
    import numpy as np

    names, support, carrier_labels, _reference, counts = _collect(search, candidates, reference_labels)
    if not names:
        return search._rerank_by_subject(vector, candidates, vectors, reference_labels), {
            "used_legacy": True, "reason": "no_concepts"}
    text_rows = np.asarray(
        search._encode_texts([f"a photo of {name}" for name in names]), dtype=np.float32)
    query_scores = text_rows @ np.asarray(vector, dtype=np.float32)
    chosen = _choose(names, support, _reference, query_scores, counts)
    if chosen is None:
        return search._rerank_by_subject(vector, candidates, vectors, reference_labels), {
            "used_legacy": True,
            "reason": "anchor_not_close_enough",
            "concepts": [
                {"name": name, "query_score": round(float(score), 4),
                 "support_rank": None if name not in support else support[name][1]}
                for name, score in sorted(zip(names, query_scores), key=lambda item: -item[1])[:8]
            ],
        }
    anchor, selected, rival_names, text, agree_gap = chosen
    # A higher label is not a rival when its own closest photo is also the anchor subject.
    rivals = []
    for name in rival_names:
        labels = carrier_labels.get(name) or set()
        if anchor in labels:
            continue
        rivals.append(name)
    if anchor in BAG_WORDS:
        for name in names:
            if name in BAG_WORDS and name not in selected and name not in rivals:
                rivals.append(name)
    rival_index = [names.index(name) for name in rivals]
    selected_index = [names.index(name) for name in selected]
    reference_words = search._label_words(reference_labels or [])
    accepted = []
    for item in candidates:
        if reference_words and search._image_conflict(reference_words, search._label_words(item.get("labels"))):
            continue
        candidate = vectors.get(item["image_id"])
        if candidate is None or item["score"] < search.VISUAL_CANDIDATE_MIN:
            continue
        scores = text_rows @ np.asarray(candidate, dtype=np.float32)
        best_selected = None
        best_value = None
        for index in selected_index:
            value = float(scores[index])
            if best_value is None or value > best_value:
                best_value = value
                best_selected = index
        if best_value is None:
            continue
        own_query = text[names[best_selected]]
        anchor_value = float(scores[names.index(anchor)])
        carries_anchor = any(
            _name_of(label, search) == anchor for label in (item.get("labels") or []))
        # The wider label gap is only for luggage. Other subjects already agree
        # inside 0.012, and a metadata label such as Owl on a hawk must not widen it.
        close_enough = best_value >= own_query - agree_gap or (
            anchor in BAG_WORDS
            and carries_anchor
            and anchor_value >= text[anchor] - LABEL_GAP)
        if not close_enough:
            continue
        if any(best_value < float(scores[index]) for index in rival_index):
            continue
        accepted.append({**item, "subject_score": best_value})
    accepted.sort(key=lambda item: (item["score"], item["subject_score"]), reverse=True)
    if not accepted:
        leader = max(text, key=text.get)
        # An empty chair result is intentional: snow was the leading prompt and
        # no neighbor agreed with chair. An empty flower or phone result is the
        # tight gap rejecting good neighbors, so production stands.
        if _kind(leader) not in ("scene", "activity"):
            return search._rerank_by_subject(vector, candidates, vectors, reference_labels), {
                "used_legacy": True,
                "reason": "empty_anchor_not_a_scene",
                "anchor": anchor,
                "leader": leader,
            }
    info = {
        "used_legacy": False,
        "anchor": anchor,
        "agree_gap": agree_gap,
        "selected": [
            {"name": name, "query_score": round(text[name], 4), "support_rank": support[name][1]}
            for name in selected
        ],
        "rivals": [
            {"name": name, "query_score": round(text[name], 4)}
            for name in rivals
        ],
    }
    return accepted, info
