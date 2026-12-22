"""Read-only local search over the completed OpenCLIP ViT-B/32 index.

The index at data/local-clip/openclip-vit-b32-laion2b/full/ is loaded once and
never rewritten. Query images are decoded in memory. This module does not call
Jina or any hosted embedding API, and it does not compare vectors across models.
"""

from __future__ import annotations

import html
import json
import os
import re
import threading
import time
from io import BytesIO
from pathlib import Path

os.environ["CUDA_VISIBLE_DEVICES"] = ""
os.environ.setdefault("HF_HUB_OFFLINE", "1")

ROOT = Path(__file__).resolve().parents[1]
STORE = ROOT / "data" / "local-clip" / "openclip-vit-b32-laion2b"
FULL = STORE / "full"
CHECKPOINT = STORE / "weights" / "open_clip_pytorch_model.bin"
IMAGES = ROOT / "data" / "open_images" / "images" / "validation"

MODEL_NAME = "ViT-B-32"
MODEL_ID = "laion/CLIP-ViT-B-32-laion2B-s34B-b79K"
PRETRAINED = "laion2b_s34b_b79k"
DIMENSION = 512
DEFAULT_TOP_K = 6
MAX_TOP_K = 6
CANDIDATE_POOL = 40
IMAGE_ID = re.compile(r"^[0-9a-f]{16}$")

# Cosine cutoffs measured on this 10,000-image index, not probabilities.
# Text matches with supporting labels start around 0.26 (people sharing a meal,
# 0.261–0.263). Wrong neighbors for a named object still reach about 0.31–0.32
# (a unicycle for "bicycle", an SUV for "fire truck"), so label evidence decides
# those, and a label-free text neighbor is kept only at 0.34 or above.
# Image and region neighbors of the same subject in this index start around 0.65.
# Ambiguous crops of the same photos topped out at about 0.636, so 0.64 separates
# them. A score of 0.995 or more is the indexed query image itself.
TEXT_SUPPORTED_MIN = 0.255
TEXT_VISUAL_MIN = 0.34
IMAGE_MIN = 0.64
REGION_MIN = 0.64
SELF_MATCH_MIN = 0.995
# Image neighbors of the same object often land at 0.45–0.63 with ViT-B/32.
# Those stay in the candidate pool. A neighbor is shown only when the query
# image and that neighbor both agree with the same OpenCLIP text concept.
SUBJECT_MARGIN = 0.012
SUBJECT_GAP = 0.05
VISUAL_CANDIDATE_MIN = 0.42
STRONG_VISUAL = 0.80
CONCEPT_LIMIT = 16
REGION_REFERENCE_MIN = 0.85
NEAR_DUPLICATE = 0.93
SPECIFIC_LABEL_MAX = 500

STOPWORDS = frozenset({
    "a", "an", "the", "of", "in", "on", "with", "and", "or", "to", "from", "at",
    "by", "for", "into", "beside", "together", "near", "over", "under",
})
PERSON_WORDS = frozenset({
    "person", "people", "man", "woman", "men", "women", "child", "boy", "girl", "adult", "human",
})
OPTIONAL_WORDS = frozenset({
    "eating", "riding", "feeding", "wearing", "sitting", "playing", "holding", "standing", "walking",
})
ADJECTIVES = frozenset({
    "red", "yellow", "blue", "green", "black", "white", "purple", "orange", "pink",
    "commercial", "large", "small", "little", "big", "young", "old",
})
OPTIONAL_SCENES = frozenset({
    "sea", "ocean", "field", "beach", "sky", "forest", "street", "road", "water", "grass",
})
CONTAINERS = frozenset({"bowl", "plate", "cup", "glass", "basket", "box", "bunch", "bunches", "pair"})
SCENE_WORDS = frozenset({
    "coast", "sea", "ocean", "field", "sky", "rock", "cliff", "grass", "road", "street",
    "beach", "forest", "water", "shore", "landscape", "mountain", "room", "kitchen", "background",
})
GENERIC_WORDS = frozenset({
    "person", "people", "man", "woman", "girl", "boy", "child", "adult", "human", "body", "face",
    "hair", "head", "eye", "arm", "nose", "mouth", "ear", "hand", "leg", "skin", "mammal", "animal",
    "fauna", "clothing", "plant", "tree", "sky", "wheel", "room", "house", "building", "furniture",
    "vehicle", "transport", "car", "tire", "photo", "photograph", "close", "up", "macro", "photography",
    "indoor", "outdoor", "nature", "daytime", "wall", "floor",
})
SPECIES = frozenset({
    "dog", "cat", "deer", "kangaroo", "spider", "giraffe", "penguin", "zebra", "horse", "lion",
    "tiger", "bear", "fox", "wolf", "rabbit", "panda", "bobcat", "elephant", "bird", "duck", "eagle",
    "koala", "whale", "dolphin", "snake", "frog", "cow", "sheep", "goat", "pig", "chicken",
})
SYNONYMS = {
    "sofa": ("sofa", "couch", "loveseat"),
    "couch": ("sofa", "couch", "loveseat"),
    "airplane": ("airplane", "aircraft", "jet", "airbus", "boeing"),
    "plane": ("airplane", "aircraft", "jet", "airbus", "boeing"),
    "aircraft": ("airplane", "aircraft", "jet", "airbus", "boeing"),
    "bike": ("bicycle", "bike", "cycling", "bmx"),
    "bicycle": ("bicycle", "bike", "cycling", "bmx"),
    "hat": ("hat", "headgear", "fedora", "cap", "sombrero", "beanie"),
    "cap": ("hat", "headgear", "cap"),
    "meal": ("meal", "food", "cuisine", "dish", "breakfast", "lunch", "dinner", "brunch"),
    "food": ("meal", "food", "cuisine", "dish"),
    "fruit": ("fruit", "apple", "banana", "mango", "pear", "grape"),
    "stove": ("stove", "oven"),
    "oven": ("stove", "oven"),
    "kitten": ("cat", "kitten"),
    "cat": ("cat", "kitten"),
    "puppy": ("dog", "puppy"),
    "dog": ("dog",),
    "banana": ("banana",),
    "bananas": ("banana",),
    "phone": ("phone", "smartphone", "telephone"),
    "smartphone": ("phone", "smartphone", "telephone"),
}

_LOCK = threading.Lock()
_STATUS_CACHE={"stamp":None,"checked":0,"count":0}
_STATE = {
    "matrix": None,
    "records": None,
    "ids": None,
    "model": None,
    "preprocess": None,
    "tokenizer": None,
    "manifest": None,
}


class LocalSearchError(ValueError):
    def __init__(self, code, message):
        super().__init__(code)
        self.code = code
        self.message = message


def _manifest():
    path = FULL / "manifest.json"
    if not path.is_file():
        raise LocalSearchError("index_unavailable", "The local OpenCLIP index is not available.")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise LocalSearchError("invalid_index", "The local OpenCLIP manifest could not be read.") from exc
    if data.get("model_name") != MODEL_NAME or data.get("pretrained") != PRETRAINED:
        raise LocalSearchError("invalid_index", "The local index was built with a different OpenCLIP checkpoint.")
    if data.get("embedding_dimension") != DIMENSION or data.get("dtype") != "float32":
        raise LocalSearchError("invalid_index", "The local index dimensions do not match OpenCLIP ViT-B/32.")
    if not CHECKPOINT.is_file() or CHECKPOINT.stat().st_size != data.get("checkpoint_bytes"):
        raise LocalSearchError("model_unavailable", "The local OpenCLIP checkpoint is missing or does not match the index.")
    return data


def status():
    """File-level readiness. Does not load the model or the embedding matrix."""
    try:
        manifest = _manifest()
    except LocalSearchError as exc:
        return {"ready": False, "indexed": 0, "model_loaded": _STATE["model"] is not None,
                "model": MODEL_ID, "checkpoint": PRETRAINED, "dimensions": DIMENSION, "error": exc.code}
    # NTFS directory entries already contain file type metadata. Avoid ten
    # thousand separate OneDrive stat calls on every health check/focus event.
    stamp=IMAGES.stat().st_mtime_ns if IMAGES.exists() else None
    if _STATE["matrix"] is not None:
        available=len(_STATE["records"] or [])
    elif stamp==_STATUS_CACHE["stamp"] and time.monotonic()-_STATUS_CACHE["checked"]<30:
        available=_STATUS_CACHE["count"]
    else:
        available=sum(1 for entry in os.scandir(IMAGES) if entry.name.endswith('.jpg') and IMAGE_ID.fullmatch(entry.name[:-4]) and entry.is_file()) if stamp else 0
        _STATUS_CACHE.update(stamp=stamp,checked=time.monotonic(),count=available)
    ready = available > 0 and (FULL / "vectors.npy").is_file() and (FULL / "images.jsonl").is_file() and (FULL / "validation.json").is_file()
    return {"ready": ready, "indexed": available,
            "model_loaded": _STATE["model"] is not None, "model": MODEL_ID,
            "checkpoint": PRETRAINED, "dimensions": DIMENSION, "error": None if ready else "index_unavailable"}


def _load_index():
    if _STATE["matrix"] is not None:
        return
    manifest = _manifest()
    import numpy as np

    matrix_path = FULL / "vectors.npy"
    meta_path = FULL / "images.jsonl"
    if not matrix_path.is_file() or not meta_path.is_file():
        raise LocalSearchError("index_unavailable", "The local OpenCLIP index files are missing.")
    matrix = np.load(matrix_path, mmap_mode="r")
    if matrix.ndim != 2 or matrix.shape[1] != DIMENSION or matrix.dtype != np.float32:
        raise LocalSearchError("invalid_index", "The embedding matrix is not a float32 matrix of 512-dimensional vectors.")
    if not np.isfinite(matrix).all():
        raise LocalSearchError("invalid_index", "The embedding matrix contains non-finite values.")
    records = []
    ids = {}
    with meta_path.open(encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            row = json.loads(line)
            image_id = row.get("image_id")
            if not isinstance(image_id, str) or not IMAGE_ID.fullmatch(image_id) or image_id in ids:
                raise LocalSearchError("invalid_index", "The index metadata contains a missing or duplicate image ID.")
            labels = []
            for label in row.get("positive_labels") or []:
                name = label.get("name") if isinstance(label, dict) else None
                if isinstance(name, str) and name and name not in labels:
                    labels.append(name)
            verified = row.get("license_verified")
            records.append({
                "image_id": image_id,
                "title": row.get("title") if isinstance(row.get("title"), str) else "",
                "creator": row.get("creator") if isinstance(row.get("creator"), str) else "",
                "source_url": row.get("source_url") if isinstance(row.get("source_url"), str) else "",
                "landing_page_url": row.get("landing_page_url") if isinstance(row.get("landing_page_url"), str) else "",
                "license_url": row.get("license_url") if isinstance(row.get("license_url"), str) else "",
                "license_verified": verified if isinstance(verified, bool) else False,
                "labels": labels,
            })
            ids[image_id] = len(records) - 1
    if matrix.shape[0] != len(records) or manifest.get("indexed_images") != len(records):
        raise LocalSearchError("invalid_index", "The embedding matrix, metadata, and manifest counts do not match.")
    # The supplied Photos dataset is a subset of the original index. Never rank
    # entries whose image files are absent, otherwise result cards become 404s.
    available_names={entry.name for entry in os.scandir(IMAGES) if entry.is_file()}
    available_rows = [i for i, record in enumerate(records)
                      if record["image_id"]+'.jpg' in available_names]
    if not available_rows:
        raise LocalSearchError("index_unavailable", "No indexed photos are available locally.")
    matrix = matrix[available_rows]
    records = [records[i] for i in available_rows]
    ids = {record["image_id"]: i for i, record in enumerate(records)}
    counts = {}
    for record in records:
        for word in _label_words(record["labels"]):
            counts[word] = counts.get(word, 0) + 1
    _STATE["matrix"] = matrix
    _STATE["records"] = records
    _STATE["ids"] = ids
    _STATE["frequencies"] = counts
    _STATE["manifest"] = manifest


def _load_model():
    if _STATE["model"] is not None:
        return
    _load_index()
    import torch
    import open_clip

    torch.set_num_threads(max(1, min(4, os.cpu_count() or 1)))
    model, _, preprocess = open_clip.create_model_and_transforms(
        MODEL_NAME, pretrained=str(CHECKPOINT), device="cpu")
    model.eval()
    image_size = getattr(model.visual, "image_size", None)
    if image_size not in (224, (224, 224)):
        raise LocalSearchError("model_unavailable", "The loaded OpenCLIP model does not use 224 pixel images.")
    if getattr(model, "context_length", None) != 77:
        raise LocalSearchError("model_unavailable", "The loaded OpenCLIP model does not use 77 text tokens.")
    _STATE["model"] = model
    _STATE["preprocess"] = preprocess
    _STATE["tokenizer"] = open_clip.get_tokenizer(MODEL_NAME)


def clamp_top_k(value):
    if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= MAX_TOP_K:
        return DEFAULT_TOP_K
    return value


def image_path(image_id):
    """Resolve one indexed dataset image. Rejects every other path."""
    if not isinstance(image_id, str) or not IMAGE_ID.fullmatch(image_id):
        raise LocalSearchError("not_found", "That image is not in the local dataset.")
    with _LOCK:
        _load_index()
        known = image_id in _STATE["ids"]
    if not known:
        raise LocalSearchError("not_found", "That image is not in the local dataset.")
    root = IMAGES.resolve()
    path = (root / f"{image_id}.jpg").resolve()
    if path.parent != root or not path.is_file():
        raise LocalSearchError("not_found", "That image file is not available.")
    return path


def indexed_vector(image_id):
    """Reuse a validated dataset embedding for comparison without encoding again."""
    if not isinstance(image_id, str) or not IMAGE_ID.fullmatch(image_id):
        raise LocalSearchError('not_found', 'That image is not indexed.')
    with _LOCK:
        _load_index()
        index = _STATE['ids'].get(image_id)
        if index is None:
            raise LocalSearchError('not_found', 'That image is not indexed.')
        return _STATE['matrix'][index].copy()


def _text(value):
    return html.unescape(value).strip() if isinstance(value, str) else ""


def _public_result(record, score):
    image_id = record["image_id"]
    url = "/dataset-image/" + image_id
    labels = [_text(label) for label in record["labels"] if _text(label)]
    record = {**record, "labels": labels, "title": _text(record["title"]), "creator": _text(record["creator"])}
    title = record["title"] or ", ".join(labels[:3]) or image_id
    page = record["landing_page_url"] or record["source_url"]
    return {
        "image_id": image_id,
        "score": round(float(score), 4),
        "title": title,
        "labels": list(record["labels"]),
        "creator": record["creator"],
        "source_url": record["source_url"],
        "landing_page_url": record["landing_page_url"],
        "source_page": page,
        "license_url": record["license_url"],
        "license_verified": record["license_verified"],
        "thumbnail_url": url,
        "media_url": url,
        "image_url": url,
        "source_name": "Internal Database",
    }


def _label_words(labels):
    words = set()
    for label in labels or []:
        if not isinstance(label, str):
            continue
        for word in re.findall(r"[a-z0-9]+", label.lower()):
            if word:
                words.add(word)
    return words


def _query_tokens(query):
    tokens = []
    for word in re.findall(r"[a-z0-9]+", (query or "").lower()):
        if word in STOPWORDS or word in PERSON_WORDS or word in OPTIONAL_WORDS or word in ADJECTIVES:
            continue
        if word in OPTIONAL_SCENES or word in CONTAINERS:
            continue
        if word not in tokens:
            tokens.append(word)
    return tokens


def _token_matches(token, words):
    options = SYNONYMS.get(token, (token,))
    for option in options:
        if option in words:
            return True
        if len(option) >= 5:
            for word in words:
                if len(word) >= 5 and (word.startswith(option) or option.startswith(word)):
                    return True
    return False


def _text_conflict(tokens, words):
    token_set = set(tokens)
    if "bicycle" in token_set and "unicycle" not in token_set and "unicycle" in words and "bicycle" not in words:
        return True
    if "unicycle" in token_set and "bicycle" not in token_set and "bicycle" in words and "unicycle" not in words:
        return True
    if "fire" in token_set and {"truck", "engine", "apparatus"} & token_set and "ambulance" in words and "fire" not in words:
        return True
    query_species = token_set & SPECIES
    candidate_species = words & SPECIES
    if query_species and candidate_species and query_species.isdisjoint(candidate_species):
        return True
    return False


def _image_conflict(reference_words, words):
    if not reference_words:
        return False
    reference_fire = "fire" in reference_words and {"apparatus", "department", "engine", "truck"} & reference_words
    if reference_fire and "ambulance" in words and "fire" not in words:
        return True
    if "ambulance" in reference_words and "fire" in words and "ambulance" not in words:
        return True
    if "bicycle" in reference_words and "unicycle" in words and "bicycle" not in words:
        return True
    if "unicycle" in reference_words and "bicycle" in words and "unicycle" not in words:
        return True
    reference_species = reference_words & SPECIES
    candidate_species = words & SPECIES
    if reference_species and candidate_species and reference_species.isdisjoint(candidate_species):
        return True
    return False


def _specific_words(words, frequencies):
    counts = frequencies or {}
    return {word for word in words if word not in GENERIC_WORDS and counts.get(word, 1) <= SPECIFIC_LABEL_MAX}


def _diversify(accepted, limit, vectors):
    if len(accepted) <= limit or not vectors:
        return accepted[:limit]
    chosen = []
    for item in accepted:
        vector = vectors.get(item["image_id"])
        duplicate = False
        if vector is not None:
            for other in chosen:
                previous = vectors.get(other["image_id"])
                if previous is not None and float(vector @ previous) >= NEAR_DUPLICATE:
                    duplicate = True
                    break
        if duplicate:
            continue
        chosen.append(item)
        if len(chosen) == limit:
            break
    if len(chosen) < limit:
        for item in accepted:
            if item in chosen:
                continue
            chosen.append(item)
            if len(chosen) == limit:
                break
    chosen.sort(key=lambda item: item["score"], reverse=True)
    return chosen


def filter_candidates(candidates, mode="text", query="", limit=DEFAULT_TOP_K, reference_labels=None,
                      frequencies=None, vectors=None):
    """Keep only candidates that clear the mode's relevance evidence, then at most `limit`."""
    limit = clamp_top_k(limit)
    floor = {"image": IMAGE_MIN, "region": REGION_MIN}.get(mode, TEXT_SUPPORTED_MIN)
    prepared = []
    for item in candidates or []:
        score = float(item.get("score", 0.0))
        if score != score:
            continue
        prepared.append({
            "image_id": item.get("image_id"),
            "score": score,
            "labels": list(item.get("labels") or []),
            "words": _label_words(item.get("labels") or []),
            "record": item.get("record"),
        })
    prepared.sort(key=lambda item: item["score"], reverse=True)
    reference_words = _label_words(reference_labels or [])

    if mode == "text":
        tokens = _query_tokens(query)
        supportive = [token for token in tokens if any(
            item["score"] >= TEXT_SUPPORTED_MIN and _token_matches(token, item["words"]) for item in prepared)]
        required = [token for token in supportive if token not in SCENE_WORDS] or supportive
        accepted = []
        if supportive:
            for item in prepared:
                if item["score"] < TEXT_SUPPORTED_MIN:
                    continue
                if not all(_token_matches(token, item["words"]) for token in required):
                    continue
                if _text_conflict(tokens, item["words"]):
                    continue
                accepted.append(item)
        else:
            visual = [item for item in prepared if item["score"] >= TEXT_VISUAL_MIN]
            if visual:
                best = visual[0]["score"]
                accepted = [item for item in visual if best - item["score"] <= 0.01]
    else:
        accepted = []
        eligible = [item for item in prepared if item["score"] >= floor and not _image_conflict(reference_words, item["words"])]
        specific_reference = _specific_words(reference_words, frequencies)
        if specific_reference:
            overlapped = [item for item in eligible if _specific_words(item["words"], frequencies) & specific_reference]
            if overlapped:
                eligible = overlapped
            else:
                eligible = [item for item in eligible if item["score"] >= 0.82]
        accepted = eligible

    chosen = _diversify(accepted, limit, vectors)
    return chosen


def _nearest(vector, mode):
    import numpy as np

    matrix = _STATE["matrix"]
    scores = np.asarray(matrix @ np.ascontiguousarray(vector, dtype=np.float32))
    pool = min(CANDIDATE_POOL, int(scores.shape[0]))
    if pool <= 0:
        return [], None, {}
    chosen = np.argpartition(-scores, pool - 1)[:pool]
    order = chosen[np.argsort(-scores[chosen])]
    records = _STATE["records"]
    reference = None
    candidates = []
    vectors = {}
    for index in order:
        row = int(index)
        score = float(scores[row])
        if not np.isfinite(score):
            continue
        record = records[row]
        if score >= SELF_MATCH_MIN:
            reference = reference or record["labels"]
            continue
        if mode == "region" and reference is None and score >= REGION_REFERENCE_MIN:
            reference = record["labels"]
        candidates.append({
            "image_id": record["image_id"],
            "score": score,
            "labels": record["labels"],
            "record": record,
        })
        vectors[record["image_id"]] = np.asarray(matrix[row], dtype=np.float32)
    if mode == "image" and reference is None:
        reference = None
    return candidates, reference, vectors


def _encode_texts(prompts):
    import torch

    with _LOCK:
        _load_model()
        model = _STATE["model"]
        tokenizer = _STATE["tokenizer"]
        with torch.inference_mode():
            text = model.encode_text(tokenizer(prompts))
            text = text / text.norm(dim=-1, keepdim=True).clamp_min(1e-12)
            return text.float().cpu().numpy()


def _concept_names(candidates):
    """Labels carried by the closest neighbors, with scenery left out.

    A rare subject such as "lighthouse" can sit on the nearest photo while
    "cliff" and "coast" appear on almost every other neighbor. Ranking by
    raw label counts therefore selects the background. Ranking by the
    closest photo that carries the label keeps the subject in the list.
    """
    best_visual = {}
    for item in candidates:
        for label in item.get("labels") or []:
            words = re.findall(r"[a-z0-9]+", label.lower())
            if not words or all(word in GENERIC_WORDS or word in SCENE_WORDS for word in words):
                continue
            name = " ".join(words)
            best_visual[name] = max(best_visual.get(name, 0.0), float(item["score"]))
    ranked = sorted(best_visual, key=lambda name: (-best_visual[name], len(name.split()), name))
    return ranked[:CONCEPT_LIMIT]


def _rerank_by_subject(vector, candidates, vectors, reference_labels):
    """Keep neighbors that depict the query image's strongest text concept."""
    import numpy as np

    vector = np.asarray(vector, dtype=np.float32)
    names = _concept_names(candidates)
    reference_words = _label_words(reference_labels or [])
    if not names:
        return [item for item in candidates if item["score"] >= STRONG_VISUAL]
    text = np.asarray(_encode_texts([f"a photo of {name}" for name in names]), dtype=np.float32)
    query_scores = text @ vector
    best = float(np.max(query_scores))
    best_visual = max(item["score"] for item in candidates)
    # A weak text concept plus a weak visual neighbor is not enough evidence.
    if best < 0.20 and best_visual < 0.70:
        return []
    subject_rows = [index for index, score in enumerate(query_scores) if best - float(score) <= SUBJECT_MARGIN]
    subject_text = text[subject_rows]
    accepted = []
    for item in candidates:
        if reference_words and _image_conflict(reference_words, _label_words(item.get("labels"))):
            continue
        candidate = vectors.get(item["image_id"])
        if candidate is None:
            continue
        subject_score = float(np.max(subject_text @ np.asarray(candidate, dtype=np.float32)))
        visual_ok = item["score"] >= VISUAL_CANDIDATE_MIN
        agrees = subject_score >= best - SUBJECT_GAP
        strong = item["score"] >= STRONG_VISUAL and subject_score >= best - 0.08
        if visual_ok and agrees or strong:
            accepted.append({**item, "subject_score": subject_score})
    accepted.sort(key=lambda item: (item["score"], item["subject_score"]), reverse=True)
    return accepted


def _rank(vector, top_k, mode="text", query=""):
    candidates, reference, vectors = _nearest(vector, mode)
    if mode in ("image", "region"):
        chosen = _rerank_by_subject(vector, candidates, vectors, reference)
        chosen = _diversify(chosen, clamp_top_k(top_k), vectors)
    else:
        chosen = filter_candidates(
            candidates, mode=mode, query=query, limit=top_k, reference_labels=reference,
            frequencies=_STATE.get("frequencies"), vectors=vectors)
    return [_public_result(item["record"], item["score"]) for item in chosen if item.get("record")]


def _embed_text(query):
    import torch

    with _LOCK:
        _load_model()
        model = _STATE["model"]
        tokenizer = _STATE["tokenizer"]
        with torch.inference_mode():
            vector = model.encode_text(tokenizer([query]))
            vector = vector / vector.norm(dim=-1, keepdim=True).clamp_min(1e-12)
            return vector.squeeze(0).float().cpu().numpy()


def encode_image(image):
    """Embed one RGB PIL image with the same preprocessing as the index."""
    import torch

    with _LOCK:
        _load_model()
        pixel = _STATE["preprocess"](image).unsqueeze(0)
        model = _STATE["model"]
        with torch.inference_mode():
            vector = model.encode_image(pixel)
            vector = vector / vector.norm(dim=-1, keepdim=True).clamp_min(1e-12)
            return vector.squeeze(0).float().cpu().numpy()


def encode_images(images):
    """Batch comparison images using the same model as local retrieval."""
    import torch
    with _LOCK:
        _load_model()
        pixels = torch.stack([_STATE['preprocess'](image) for image in images])
        with torch.inference_mode():
            vectors = _STATE['model'].encode_image(pixels)
            vectors = vectors / vectors.norm(dim=-1, keepdim=True).clamp_min(1e-12)
            return vectors.float().cpu().numpy()


def _open_rgb(raw):
    from PIL import Image, UnidentifiedImageError

    try:
        with Image.open(BytesIO(raw)) as image:
            rgb = image.convert("RGB")
            rgb.load()
            return rgb
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError) as exc:
        raise LocalSearchError("invalid_image", "The image could not be read.") from exc


def _envelope(mode, query, results, started):
    manifest = _STATE["manifest"] or {}
    return {
        "source": "internal",
        "mode": mode,
        "query": query,
        "count": len(results),
        "indexed": len(_STATE["records"] or []),
        "model": MODEL_ID,
        "checkpoint": PRETRAINED,
        "dimensions": DIMENSION,
        "similarity": "cosine",
        "checkpoint_sha256": manifest.get("checkpoint_sha256"),
        "elapsed_seconds": round(time.perf_counter() - started, 4),
        "status": "ok" if results else "no_relevant_matches",
        "results": results,
    }


def search_text(query, top_k=DEFAULT_TOP_K):
    if not isinstance(query, str):
        raise LocalSearchError("empty_query", "Enter a description before searching.")
    query = " ".join(query.split())
    if not query:
        raise LocalSearchError("empty_query", "Enter a description before searching.")
    if len(query) > 500:
        raise LocalSearchError("query_too_long", "Use 500 characters or fewer.")
    started = time.perf_counter()
    results = _rank(_embed_text(query), clamp_top_k(top_k), "text", query)
    return _envelope("text", query, results, started)


def search_image(raw, top_k=DEFAULT_TOP_K, mode="image"):
    if mode not in ("image", "region"):
        raise LocalSearchError("invalid_mode", "Image search mode must be image or region.")
    if not isinstance(raw, (bytes, bytearray)) or not raw:
        raise LocalSearchError("invalid_image", "The image could not be read.")
    started = time.perf_counter()
    rgb = _open_rgb(bytes(raw))
    results = _rank(encode_image(rgb), clamp_top_k(top_k), mode)
    return _envelope(mode, None, results, started)


def search_blend(images, prompt='', top_k=DEFAULT_TOP_K):
    """Search one shared semantic vector from two to four reference images.

    A text prompt leads a scene search while the images contribute appearance.
    The collage preview is never used as a substitute for these separate vectors.
    """
    import numpy as np
    import re
    if not isinstance(images, list) or not 2 <= len(images) <= 4:
        raise LocalSearchError("invalid_image", "Select two to four images for a blend.")
    if not isinstance(prompt, str) or len(prompt) > 300:
        raise LocalSearchError("query_too_long", "Use a shorter description.")
    started = time.perf_counter()
    vectors = [encode_image(_open_rgb(bytes(raw))) for raw in images]
    mixed = np.mean(np.stack(vectors, axis=0), axis=0)
    mixed /= max(float(np.linalg.norm(mixed)), 1e-12)
    prompt = " ".join(prompt.split())
    prompt_vector = None
    if prompt:
        # CLIP understands a scene description better than an instruction.
        scene = re.sub(r"^(?:i want|find|show me|give me|search for)\s+", "", prompt, flags=re.I)
        prompt_vector = _embed_text("a photo of " + scene)
        # The requested relationship leads; examples contribute appearance.
        query = .68 * prompt_vector + .32 * mixed
        query /= max(float(np.linalg.norm(query)), 1e-12)
    else:
        query = mixed
    candidates, _reference, stored_vectors = _nearest(np.asarray(query, dtype=np.float32), "image")
    if prompt_vector is not None:
        # Expand the pool with visual neighbors, then rank the union against
        # the scene and every supplied photo. No photo is discarded.
        visual_candidates, _, visual_vectors = _nearest(np.asarray(mixed, dtype=np.float32), "image")
        by_id = {item["image_id"]: item for item in candidates}
        by_id.update({item["image_id"]: item for item in visual_candidates if item["image_id"] not in by_id})
        stored_vectors.update(visual_vectors)
        candidates = list(by_id.values())
        for item in candidates:
            vector = stored_vectors[item["image_id"]]
            visual = [float(vector @ sample) for sample in vectors]
            item["score"] = float(.62 * (vector @ prompt_vector) +
                                  .25 * np.mean(visual) + .13 * min(visual))
        candidates.sort(key=lambda item: item["score"], reverse=True)
    if candidates and candidates[0]["score"] >= (0.31 if prompt_vector is not None else 0.30):
        # A blend of unlike subjects naturally spreads similarity scores.
        # Once its best match clears the relevance gate, keep six ranked
        # candidates instead of applying the single-image score window.
        chosen = _diversify(candidates, clamp_top_k(top_k), stored_vectors)
        results = [_public_result(item["record"], item["score"]) for item in chosen]
    else:
        results = []
        if prompt_vector is not None:
            # If the requested relationship is absent, show real neighbors
            # of each input instead of unrelated scene matches.
            seen = set()
            per_image = max(1, (clamp_top_k(top_k) + len(vectors) - 1) // len(vectors))
            for sample in vectors:
                nearby, _, _ = _nearest(np.asarray(sample, dtype=np.float32), "image")
                added = 0
                for item in nearby[:clamp_top_k(top_k)]:
                    key = item["image_id"]
                    if key not in seen:
                        seen.add(key)
                        results.append(_public_result(item["record"], item["score"]))
                        added += 1
                    if added >= per_image or len(results) >= clamp_top_k(top_k):
                        break
                if len(results) >= clamp_top_k(top_k):
                    break
    envelope = _envelope("blend", prompt or None, results, started)
    envelope["reference_count"] = len(images)
    envelope["match_type"] = ("components" if prompt_vector is not None and
                              candidates and candidates[0]["score"] < 0.31 else
                              "conceptual" if prompt_vector is not None else "visual_blend")
    return envelope
