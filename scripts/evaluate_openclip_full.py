"""Validate the full OpenCLIP index and run retrieval against it.

Reads data/local-clip/openclip-vit-b32-laion2b/full/. Does not rewrite vectors
or touch the pilot, Jina collection, or Studio page.
"""

from __future__ import annotations

import hashlib
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STORE = ROOT / "data" / "local-clip" / "openclip-vit-b32-laion2b"
FULL = STORE / "full"
PILOT = STORE / "pilot"
CHECKPOINT = STORE / "weights" / "open_clip_pytorch_model.bin"
OPEN_IMAGES = ROOT / "data" / "open_images"
JINA = ROOT / "data" / "jina-clip-v2" / "collection.json"
MODEL_NAME = "ViT-B-32"

os.environ["CUDA_VISIBLE_DEVICES"] = ""
os.environ["HF_HUB_OFFLINE"] = "1"

TEXT_QUERIES = [
    ("a dog", "animal"),
    ("a cat", "animal"),
    ("a spider", "animal"),
    ("a red fire truck", "vehicle"),
    ("a commercial airplane", "vehicle"),
    ("a bicycle", "vehicle"),
    ("a bowl of fruit", "food"),
    ("a plate of pasta", "food"),
    ("a sofa in a living room", "furniture"),
    ("a person wearing a hat", "person"),
    ("people eating a meal together", "activity"),
    ("a child riding a bicycle", "activity"),
    ("a lighthouse beside the sea", "outdoor"),
    ("a kitchen with a stove", "indoor"),
    ("a man feeding kangaroos", "multiple objects"),
    ("bunches of yellow bananas", "object"),
]

IMAGE_QUERIES = [
    "16a5bb4322ddc426",
    "8aaa87f397062816",
    "fd4b931ba0702cf3",
    "627ae5929f890dd9",
    "0651ced5fb5f7a21",
    "4d1a7164a8e856ad",
    "2252976659da4529",
    "0efd6a0bd4c36142",
    "0170ea8e1a33375a",
    "84a60c2bf148ad59",
    "0a3ad61d7db7f17f",
    "0f0fdd964c00ccdc",
]


def log(message):
    print(message, flush=True)


def unit_vector(tensor):
    return tensor / tensor.norm(dim=-1, keepdim=True).clamp_min(1e-12)


def load_metadata():
    rows = []
    with (FULL / "images.jsonl").open(encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                rows.append(json.loads(line))
    return rows


def validate(matrix, rows):
    import numpy as np
    problems = []
    ids = [row["image_id"] for row in rows]
    expected = [
        line.strip().split("/", 1)[-1]
        for line in (OPEN_IMAGES / "metadata" / "validation" / "selected_ids.txt").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    failures = json.loads((FULL / "failures.json").read_text(encoding="utf-8"))
    accounted = ids + [row["image_id"] for row in failures]
    if matrix.shape != (len(rows), 512):
        problems.append(f"shape {matrix.shape} vs {len(rows)} rows")
    if matrix.dtype != np.float32:
        problems.append(f"dtype {matrix.dtype}")
    if matrix.size and not np.isfinite(matrix).all():
        problems.append("non-finite values")
    if matrix.size:
        norms = np.linalg.norm(matrix, axis=1)
        if not np.allclose(norms, 1.0, atol=1e-4):
            problems.append("norms are not unit length")
    else:
        norms = np.zeros((0,))
    if len(ids) != len(set(ids)):
        problems.append("duplicate ids in metadata")
    if sorted(accounted) != sorted(expected) or len(accounted) != len(expected):
        problems.append(f"accounted {len(accounted)} expected {len(expected)}")
    missing_files = []
    bad_paths = []
    license_changed = []
    for row in rows:
        image_id = row["image_id"]
        relative = f"images/validation/{image_id}.jpg"
        if row.get("relative_path") != relative:
            bad_paths.append(image_id)
        path = OPEN_IMAGES / relative
        if not path.is_file():
            missing_files.append(image_id)
        if row.get("license_verified") is True:
            license_changed.append(image_id)
    if bad_paths:
        problems.append(f"bad paths {len(bad_paths)}")
    if missing_files:
        problems.append(f"missing files {len(missing_files)}")
    if license_changed:
        problems.append(f"license_verified true on {len(license_changed)}")
    leftovers = list(FULL.glob("*.tmp")) + list(FULL.glob("*.tmp.npy")) + list((FULL / "work").glob("*.tmp*"))
    if leftovers:
        problems.append(f"temporary files {[path.name for path in leftovers]}")
    pilot_names = ["vectors.npy", "images.jsonl", "failures.json", "measurements.json", "retrieval.json", "selected_ids.txt"]
    return {
        "passed": not problems,
        "problems": problems,
        "indexed_images": len(rows),
        "failed_images": len(failures),
        "expected_images": len(expected),
        "duplicate_ids": len(ids) - len(set(ids)),
        "vector_shape": list(matrix.shape),
        "dtype": str(matrix.dtype),
        "finite": bool(matrix.size and np.isfinite(matrix).all()),
        "norm_min": round(float(norms.min()), 6) if norms.size else None,
        "norm_max": round(float(norms.max()), 6) if norms.size else None,
        "files_checked": len(rows) - len(missing_files),
        "license_verified_true": len(license_changed),
        "pilot_bytes": {name: (PILOT / name).stat().st_size for name in pilot_names},
        "pilot_mtime_ns": {name: (PILOT / name).stat().st_mtime_ns for name in pilot_names},
        "jina_bytes": JINA.stat().st_size,
        "jina_mtime_ns": JINA.stat().st_mtime_ns,
        "jina_sha256_prefix": hashlib.sha256(JINA.read_bytes()).hexdigest()[:16],
        "checked_at": datetime.now(timezone.utc).isoformat(),
    }


def top_hits(scores, rows, limit=5, skip=None):
    order = scores.argsort()[::-1]
    hits = []
    for index in order:
        image_id = rows[int(index)]["image_id"]
        if image_id == skip:
            continue
        hits.append({
            "rank": len(hits) + 1,
            "image_id": image_id,
            "score": round(float(scores[int(index)]), 4),
            "positive_labels": [label["name"] for label in rows[int(index)].get("positive_labels", [])],
        })
        if len(hits) == limit:
            break
    return hits


def main():
    import numpy as np
    import torch
    from PIL import Image
    import open_clip

    matrix = np.load(FULL / "vectors.npy")
    rows = load_metadata()
    checks = validate(matrix, rows)
    (FULL / "validation.json").write_text(json.dumps(checks, indent=2), encoding="utf-8")
    log(f"validation passed={checks['passed']} indexed={checks['indexed_images']} failed={checks['failed_images']}")
    if not checks["passed"]:
        log(str(checks["problems"]))
        return 1
    by_id = {row["image_id"]: index for index, row in enumerate(rows)}

    torch.set_num_threads(max(1, os.cpu_count() or 1))
    load_started = time.perf_counter()
    model, _, preprocess = open_clip.create_model_and_transforms(
        MODEL_NAME, pretrained=str(CHECKPOINT), device="cpu"
    )
    model.eval()
    tokenizer = open_clip.get_tokenizer(MODEL_NAME)
    load_seconds = time.perf_counter() - load_started
    log(f"model loaded in {load_seconds:.2f}s")

    text_rows = []
    text_times = []
    for query, group in TEXT_QUERIES:
        started = time.perf_counter()
        with torch.inference_mode():
            vector = unit_vector(model.encode_text(tokenizer([query]))).squeeze(0).float().numpy()
        encode_seconds = time.perf_counter() - started
        search_started = time.perf_counter()
        scores = matrix @ vector.astype(np.float32)
        hits = top_hits(scores, rows)
        search_seconds = time.perf_counter() - search_started
        total = encode_seconds + search_seconds
        text_times.append(total)
        text_rows.append({
            "query": query,
            "group": group,
            "query_type": "text-to-image",
            "encode_seconds": round(encode_seconds, 4),
            "search_seconds": round(search_seconds, 4),
            "total_seconds": round(total, 4),
            "results": hits,
        })
        log(f"text {total:.3f}s {query} -> {hits[0]['image_id']} {hits[0]['score']}")

    image_rows = []
    image_times = []
    for image_id in IMAGE_QUERIES:
        path = OPEN_IMAGES / "images" / "validation" / f"{image_id}.jpg"
        started = time.perf_counter()
        with Image.open(path) as image:
            pixel = preprocess(image.convert("RGB")).unsqueeze(0)
        with torch.inference_mode():
            vector = unit_vector(model.encode_image(pixel)).squeeze(0).float().numpy()
        encode_seconds = time.perf_counter() - started
        stored = matrix[by_id[image_id]]
        agreement = float(np.dot(vector.astype(np.float32), stored))
        search_started = time.perf_counter()
        scores = matrix @ stored
        hits = top_hits(scores, rows, skip=image_id)
        search_seconds = time.perf_counter() - search_started
        total = encode_seconds + search_seconds
        image_times.append(total)
        image_rows.append({
            "query_image_id": image_id,
            "query_type": "image-to-image",
            "query_labels": [label["name"] for label in rows[by_id[image_id]].get("positive_labels", [])],
            "encode_seconds": round(encode_seconds, 4),
            "search_seconds": round(search_seconds, 4),
            "total_seconds": round(total, 4),
            "agreement_with_stored_vector": round(agreement, 6),
            "results": hits,
        })
        log(f"image {total:.3f}s {image_id} agree {agreement:.4f} -> {hits[0]['image_id']} {hits[0]['score']}")

    report = {
        "model_load_seconds": round(load_seconds, 3),
        "text_embedding_seconds_average": round(sum(row["encode_seconds"] for row in text_rows) / len(text_rows), 4),
        "text_query_seconds_average": round(sum(text_times) / len(text_times), 4),
        "text_query_seconds_max": round(max(text_times), 4),
        "image_query_seconds_average": round(sum(image_times) / len(image_times), 4),
        "image_query_seconds_max": round(max(image_times), 4),
        "text_queries": text_rows,
        "image_queries": image_rows,
    }
    (FULL / "retrieval.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    log("wrote retrieval.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
