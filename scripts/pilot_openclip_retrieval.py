"""Retrieval checks for the 100-image OpenCLIP ViT-B/32 pilot.

Reads the saved pilot matrix and does not write the Jina collection,
Qdrant, the Studio page, or the internet-search providers.
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "local-clip" / "openclip-vit-b32-laion2b"
PILOT = DATA / "pilot"
CHECKPOINT = DATA / "weights" / "open_clip_pytorch_model.bin"
OPEN_IMAGES = ROOT / "data" / "open_images" / "images" / "validation"
MODEL_NAME = "ViT-B-32"

os.environ["CUDA_VISIBLE_DEVICES"] = ""

TEXT_QUERIES = [
    ("a boat on the water", True),
    ("a car on a road", True),
    ("a person wearing a hat", True),
    ("a plate of food", True),
    ("a tree outdoors", True),
    ("a koala", True),
    ("a kangaroo", True),
    ("a banana", True),
    ("a fire truck", True),
    ("a sofa in a living room", True),
    ("a spider", True),
    ("a dog", True),
    ("a red bicycle", False),
    ("an airplane in the sky", False),
]

IMAGE_QUERIES = [
    "16a5bb4322ddc426",
    "8aaa87f397062816",
    "fd4b931ba0702cf3",
    "627ae5929f890dd9",
    "0651ced5fb5f7a21",
    "4d1a7164a8e856ad",
]


def log(message):
    print(message, flush=True)


def unit_vector(tensor):
    import torch
    return tensor / tensor.norm(dim=-1, keepdim=True).clamp_min(1e-12)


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


def main():
    import numpy as np
    import torch
    from PIL import Image
    import open_clip

    matrix = np.load(PILOT / "vectors.npy")
    records = [json.loads(line) for line in (PILOT / "images.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    if matrix.shape != (len(records), 512):
        raise RuntimeError(f"unexpected matrix {matrix.shape} for {len(records)} records")
    norms = np.linalg.norm(matrix, axis=1)
    by_id = {row["image_id"]: index for index, row in enumerate(records)}

    torch.set_num_threads(max(1, os.cpu_count() or 1))
    model, _, preprocess = open_clip.create_model_and_transforms(
        MODEL_NAME,
        pretrained=str(CHECKPOINT),
        device="cpu",
    )
    model.eval()
    tokenizer = open_clip.get_tokenizer(MODEL_NAME)

    text_rows = []
    text_times = []
    for query, present in TEXT_QUERIES:
        started = time.perf_counter()
        with torch.inference_mode():
            vector = unit_vector(model.encode_text(tokenizer([query]))).squeeze(0).float().numpy()
        encode_seconds = time.perf_counter() - started
        search_started = time.perf_counter()
        scores = matrix @ vector.astype(np.float32)
        hits = top_hits(scores, records)
        search_seconds = time.perf_counter() - search_started
        total = encode_seconds + search_seconds
        text_times.append(total)
        text_rows.append({
            "query": query,
            "query_type": "text-to-image",
            "concept_present_in_pilot_labels": present,
            "encode_seconds": round(encode_seconds, 4),
            "search_seconds": round(search_seconds, 4),
            "total_seconds": round(total, 4),
            "text_dimensions": int(vector.shape[0]),
            "text_norm": round(float(np.linalg.norm(vector)), 6),
            "results": hits,
        })
        log(f"text {total:.3f}s {query} -> {hits[0]['image_id']} {hits[0]['score']}")

    image_rows = []
    image_times = []
    for image_id in IMAGE_QUERIES:
        path = OPEN_IMAGES / f"{image_id}.jpg"
        started = time.perf_counter()
        with Image.open(path) as image:
            pixel = preprocess(image.convert("RGB")).unsqueeze(0)
        with torch.inference_mode():
            vector = unit_vector(model.encode_image(pixel)).squeeze(0).float().numpy()
        encode_seconds = time.perf_counter() - started
        stored = matrix[by_id[image_id]]
        agreement = float(np.dot(vector.astype(np.float32), stored))
        search_started = time.perf_counter()
        scores = matrix @ vector.astype(np.float32)
        hits = top_hits(scores, records, skip=image_id)
        search_seconds = time.perf_counter() - search_started
        total = encode_seconds + search_seconds
        image_times.append(total)
        image_rows.append({
            "query_image_id": image_id,
            "query_type": "image-to-image",
            "query_labels": [label["name"] for label in records[by_id[image_id]]["positive_labels"]],
            "encode_seconds": round(encode_seconds, 4),
            "search_seconds": round(search_seconds, 4),
            "total_seconds": round(total, 4),
            "agreement_with_stored_vector": round(agreement, 6),
            "image_dimensions": int(vector.shape[0]),
            "image_norm": round(float(np.linalg.norm(vector)), 6),
            "results": hits,
        })
        log(f"image {total:.3f}s {image_id} agreement {agreement:.4f} -> {hits[0]['image_id']} {hits[0]['score']}")

    report = {
        "model": MODEL_NAME,
        "pretrained": "laion2b_s34b_b79k",
        "device": "cpu",
        "shared_space": {
            "image_matrix_shape": list(matrix.shape),
            "image_norm_min": round(float(norms.min()), 6),
            "image_norm_max": round(float(norms.max()), 6),
            "text_dimensions": text_rows[0]["text_dimensions"],
            "text_and_image_dimensions_match": all(
                row["text_dimensions"] == 512 for row in text_rows
            ) and all(row["image_dimensions"] == 512 for row in image_rows),
            "stored_image_reencode_agreement_min": round(
                min(row["agreement_with_stored_vector"] for row in image_rows), 6
            ),
        },
        "latency": {
            "text_query_seconds_average": round(sum(text_times) / len(text_times), 4),
            "text_query_seconds_max": round(max(text_times), 4),
            "image_query_seconds_average": round(sum(image_times) / len(image_times), 4),
            "image_query_seconds_max": round(max(image_times), 4),
            "note": "Each latency is query encoding plus the dot product over the 100 stored vectors. The query image is excluded from its own results.",
        },
        "text_queries": text_rows,
        "image_queries": image_rows,
    }
    (PILOT / "retrieval.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    log("wrote retrieval.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
