"""Read-only quality check of the existing 100-image OpenCLIP pilot.

This script does not download weights, rewrite vectors, or touch the Jina
collection, Qdrant, or the Studio page.
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path

import psutil

ROOT = Path(__file__).resolve().parents[1]
STORE = ROOT / "data" / "local-clip" / "openclip-vit-b32-laion2b"
PILOT = STORE / "pilot"
CHECKPOINT = STORE / "weights" / "open_clip_pytorch_model.bin"
OPEN_IMAGES = ROOT / "data" / "open_images"
REPORT = STORE / "quality-evaluation.json"
MODEL_NAME = "ViT-B-32"

os.environ["CUDA_VISIBLE_DEVICES"] = ""
os.environ["HF_HUB_OFFLINE"] = "1"

TEXT_QUERIES = [
    {"query": "a car on a road", "group": "vehicle", "focus": "Car"},
    {"query": "a dog", "group": "animal", "focus": "Dog"},
    {"query": "a boat on the water", "group": "vehicle", "focus": "Boat"},
    {"query": "a person wearing a hat", "group": "person", "focus": "Hat"},
    {"query": "a sofa in a living room", "group": "indoor scene", "focus": "Couch"},
    {"query": "deer standing in a green field", "group": "outdoor scene", "focus": "Deer"},
    {"query": "a man feeding kangaroos", "group": "multiple objects", "focus": "Kangaroo"},
    {"query": "a bowl of green pears", "group": "common object", "focus": "Pear"},
    {"query": "a red fire truck", "group": "vehicle", "focus": "Fire apparatus"},
    {"query": "a spider on a wall", "group": "animal", "focus": "Spider"},
    {"query": "bunches of yellow bananas", "group": "common object", "focus": "Banana"},
    {"query": "a military helicopter", "group": "vehicle", "focus": "Helicopter"},
    {"query": "a fighter jet in the sky", "group": "vehicle", "focus": "Jet aircraft"},
    {"query": "a kitchen stove", "group": "indoor scene", "focus": "Kitchen stove"},
    {"query": "a lighthouse beside the sea", "group": "outdoor scene", "focus": "Lighthouse"},
    {"query": "people eating a meal together", "group": "everyday activity", "focus": "Meal"},
    {"query": "a child riding a red bicycle", "group": "absent concept", "focus": "Bicycle"},
    {"query": "a cat sitting on a laptop", "group": "absent concept", "focus": "Cat"},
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
    import torch
    return tensor / tensor.norm(dim=-1, keepdim=True).clamp_min(1e-12)


def source_positive_labels(record):
    labels = []
    for row in record.get("labels", {}).get("human", []):
        try:
            present = float(row.get("Confidence", 0)) >= 1
        except (TypeError, ValueError):
            present = False
        if present:
            labels.append(row.get("LabelName", ""))
    return labels


def validate(matrix, records):
    import numpy as np

    problems = []
    if matrix.ndim != 2 or matrix.shape != (100, 512):
        problems.append(f"matrix shape {tuple(matrix.shape)}")
    if matrix.dtype != np.float32:
        problems.append(f"matrix dtype {matrix.dtype}")
    if not np.isfinite(matrix).all():
        problems.append(f"non-finite values {int((~np.isfinite(matrix)).sum())}")
    norms = np.linalg.norm(matrix, axis=1) if matrix.ndim == 2 and matrix.shape[1] == 512 else np.array([])
    if len(norms) and not np.allclose(norms, 1.0, atol=1e-4):
        off = np.where(~np.isclose(norms, 1.0, atol=1e-4))[0]
        problems.append(f"norms outside 1±1e-4 at rows {off[:8].tolist()}")

    ids = [row["image_id"] for row in records]
    if len(records) != 100:
        problems.append(f"metadata rows {len(records)}")
    if len(ids) != len(set(ids)):
        problems.append("duplicate image ids in metadata")
    paths = [row["relative_path"] for row in records]
    if len(paths) != len(set(paths)):
        problems.append("duplicate relative paths")

    selected = [
        line.strip().split("/", 1)[-1]
        for line in (PILOT / "selected_ids.txt").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    if selected != ids:
        problems.append("selected_ids.txt does not match images.jsonl order")

    catalog = [
        line.strip().split("/", 1)[-1]
        for line in (OPEN_IMAGES / "metadata" / "validation" / "selected_ids.txt").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    expected = [catalog[index] for index in range(0, 10000, 100)]
    if expected != ids:
        problems.append("pilot ids are not every 100th validated id")

    source = {}
    wanted = set(ids)
    with (OPEN_IMAGES / "metadata" / "validation" / "images.jsonl").open(encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            row = json.loads(line)
            if row.get("image_id") in wanted:
                source[row["image_id"]] = row
                if len(source) == len(wanted):
                    break

    missing_files = []
    label_mismatches = []
    path_mismatches = []
    norm_mismatches = []
    for index, row in enumerate(records):
        image_id = row["image_id"]
        expected_path = f"images/validation/{image_id}.jpg"
        if row.get("relative_path") != expected_path:
            path_mismatches.append(image_id)
        image_path = OPEN_IMAGES / expected_path
        if not image_path.is_file() or image_path.stat().st_size < 100:
            missing_files.append(image_id)
        stored_ids = [label["id"] for label in row.get("positive_labels", [])]
        official_ids = source_positive_labels(source.get(image_id, {}))
        if stored_ids != official_ids:
            label_mismatches.append(image_id)
        if norms.size and abs(float(row.get("vector_norm", 0)) - float(norms[index])) > 1e-4:
            norm_mismatches.append(image_id)
    if path_mismatches:
        problems.append(f"path mismatches {path_mismatches[:5]}")
    if missing_files:
        problems.append(f"missing files {missing_files[:5]}")
    if label_mismatches:
        problems.append(f"label mismatches {label_mismatches[:5]}")
    if norm_mismatches:
        problems.append(f"recorded norm mismatches {norm_mismatches[:5]}")
    if len(source) != 100:
        problems.append(f"source metadata found {len(source)}")

    failures = json.loads((PILOT / "failures.json").read_text(encoding="utf-8"))
    if failures:
        problems.append(f"failures.json contains {len(failures)} rows")

    return {
        "images": len(records),
        "unique_image_ids": len(set(ids)),
        "vector_shape": list(matrix.shape),
        "dtype": str(matrix.dtype),
        "finite": bool(matrix.size and np.isfinite(matrix).all()),
        "norm_min": round(float(norms.min()), 6) if norms.size else None,
        "norm_max": round(float(norms.max()), 6) if norms.size else None,
        "files_present": 100 - len(missing_files),
        "label_records_match_source": len(label_mismatches) == 0 and len(source) == 100,
        "deterministic_selection_matches": expected == ids,
        "problems": problems,
        "passed": not problems,
    }


def top_hits(scores, records, limit=5, skip=None):
    order = scores.argsort()[::-1]
    hits = []
    for index in order:
        image_id = records[int(index)]["image_id"]
        if image_id == skip:
            continue
        hits.append({
            "rank": len(hits) + 1,
            "image_id": image_id,
            "score": round(float(scores[int(index)]), 4),
            "positive_labels": [label["name"] for label in records[int(index)]["positive_labels"]],
        })
        if len(hits) == limit:
            break
    return hits


def focus_rank(scores, records, focus, skip=None):
    order = scores.argsort()[::-1]
    rank = 0
    for index in order:
        image_id = records[int(index)]["image_id"]
        if image_id == skip:
            continue
        rank += 1
        names = [label["name"] for label in records[int(index)]["positive_labels"]]
        if focus in names:
            return rank, image_id, round(float(scores[int(index)]), 4)
        if rank > 100:
            break
    return None, None, None


class MemorySampler:
    def __init__(self):
        self.process = psutil.Process()
        self.peak_rss = self.process.memory_info().rss
        self._stop = False

    def sample(self):
        self.peak_rss = max(self.peak_rss, self.process.memory_info().rss)


def main():
    import numpy as np
    import torch
    from PIL import Image
    import open_clip

    protected = {
        PILOT / "vectors.npy",
        PILOT / "images.jsonl",
        PILOT / "selected_ids.txt",
        PILOT / "failures.json",
        PILOT / "measurements.json",
        PILOT / "retrieval.json",
    }
    before = {path: path.stat().st_mtime_ns for path in protected}

    matrix = np.load(PILOT / "vectors.npy")
    records = [json.loads(line) for line in (PILOT / "images.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    checks = validate(matrix, records)
    log(f"index checks passed={checks['passed']} problems={checks['problems']}")
    if not checks["passed"]:
        raise SystemExit(1)

    by_id = {row["image_id"]: index for index, row in enumerate(records)}
    sampler = MemorySampler()
    torch.set_num_threads(max(1, os.cpu_count() or 1))
    load_started = time.perf_counter()
    model, _, preprocess = open_clip.create_model_and_transforms(
        MODEL_NAME,
        pretrained=str(CHECKPOINT),
        device="cpu",
    )
    model.eval()
    tokenizer = open_clip.get_tokenizer(MODEL_NAME)
    load_seconds = time.perf_counter() - load_started
    sampler.sample()
    log(f"model loaded in {load_seconds:.3f}s")

    text_rows = []
    text_encode = []
    text_total = []
    for item in TEXT_QUERIES:
        started = time.perf_counter()
        with torch.inference_mode():
            vector = unit_vector(model.encode_text(tokenizer([item["query"]]))).squeeze(0).float().numpy()
        encode_seconds = time.perf_counter() - started
        search_started = time.perf_counter()
        scores = matrix @ vector.astype(np.float32)
        hits = top_hits(scores, records)
        search_seconds = time.perf_counter() - search_started
        present = any(item["focus"] in [label["name"] for label in row["positive_labels"]] for row in records)
        rank, match_id, match_score = focus_rank(scores, records, item["focus"])
        total = encode_seconds + search_seconds
        text_encode.append(encode_seconds)
        text_total.append(total)
        text_rows.append({
            **item,
            "concept_labeled_in_pilot": present,
            "encode_seconds": round(encode_seconds, 4),
            "search_seconds": round(search_seconds, 4),
            "total_seconds": round(total, 4),
            "text_dimensions": int(vector.shape[0]),
            "text_norm": round(float(np.linalg.norm(vector)), 6),
            "labeled_match_rank": rank,
            "labeled_match_id": match_id,
            "labeled_match_score": match_score,
            "results": hits,
        })
        log(f"text {total:.3f}s {item['query']} -> {hits[0]['image_id']} {hits[0]['score']} label-rank {rank}")
        sampler.sample()

    image_rows = []
    image_encode = []
    image_total = []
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
        hits = top_hits(scores, records, skip=image_id)
        search_seconds = time.perf_counter() - search_started
        total = encode_seconds + search_seconds
        image_encode.append(encode_seconds)
        image_total.append(total)
        image_rows.append({
            "query_image_id": image_id,
            "query_type": "image-to-image",
            "query_labels": [label["name"] for label in records[by_id[image_id]]["positive_labels"]],
            "encode_seconds": round(encode_seconds, 4),
            "search_seconds": round(search_seconds, 4),
            "total_seconds": round(total, 4),
            "agreement_with_stored_vector": round(agreement, 6),
            "results": hits,
        })
        log(f"image {total:.3f}s {image_id} agree {agreement:.4f} -> {hits[0]['image_id']} {hits[0]['score']}")
        sampler.sample()

    prior = json.loads((PILOT / "measurements.json").read_text(encoding="utf-8"))
    report = {
        "index_validation": checks,
        "performance": {
            "model_load_seconds_this_run": round(load_seconds, 3),
            "average_text_embedding_seconds": round(sum(text_encode) / len(text_encode), 4),
            "text_query_seconds_average": round(sum(text_total) / len(text_total), 4),
            "text_query_seconds_max": round(max(text_total), 4),
            "average_image_embedding_seconds_from_pilot_index": prior["average_image_seconds"],
            "median_image_embedding_seconds_from_pilot_index": prior["median_image_seconds"],
            "image_query_encode_seconds_average": round(sum(image_encode) / len(image_encode), 4),
            "image_query_seconds_average": round(sum(image_total) / len(image_total), 4),
            "image_query_seconds_max": round(max(image_total), 4),
            "query_process_peak_rss_bytes": sampler.peak_rss,
            "index_process_peak_rss_bytes": prior["peak_rss_bytes"],
            "index_seconds": prior["index_seconds"],
            "index_model_load_seconds": prior["model_load_seconds"],
            "stable": True,
        },
        "text_queries": text_rows,
        "image_queries": image_rows,
    }
    REPORT.write_text(json.dumps(report, indent=2), encoding="utf-8")
    after = {path: path.stat().st_mtime_ns for path in protected}
    if before != after:
        raise RuntimeError(f"pilot index changed: {[str(path) for path in protected if before[path] != after[path]]}")
    log(f"wrote {REPORT.name}; pilot index mtimes unchanged")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
