"""Build a small reproducible CLIP similarity demo using existing project artwork.

This exports actual model representations for fixed examples, not mock scores.
It does not publish model weights or contact a hosted inference provider.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import shutil


def build(weights: Path, root: Path) -> None:
    os.environ.setdefault("HF_HUB_OFFLINE", "1")
    import open_clip
    import torch
    from PIL import Image

    torch.set_num_threads(4)
    model, _, preprocess = open_clip.create_model_and_transforms(
        "ViT-B-32", pretrained=str(weights), device="cpu"
    )
    model.eval()
    tokenizer = open_clip.get_tokenizer("ViT-B-32")
    artwork = [
        ("lens", "Cinema lens", "image-060c9b70fdccc733.webp"),
        ("camera", "Camera concept", "image-cc782dbddf64f5d2.webp"),
        ("coffee", "Espresso-machine concept", "image-1541db28c526da18.webp"),
        ("space", "Observatory concept", "image-5bfa075e9dfda4dd.png"),
    ]
    prompts = [
        ("camera", "A camera with a lens"),
        ("coffee", "An espresso coffee machine"),
        ("space", "A space observatory"),
    ]
    assets = root / "docs" / "assets"
    assets.mkdir(parents=True, exist_ok=True)
    tensors = []
    images = []
    for key, title, filename in artwork:
        source = root / "site" / "assets" / "embedded" / filename
        shutil.copy2(source, assets / f"demo-{key}{source.suffix}")
        with Image.open(source) as image:
            tensors.append(preprocess(image.convert("RGB")))
        images.append({"id": key, "title": title, "src": f"assets/demo-{key}{source.suffix}"})
    with torch.inference_mode():
        visual = model.encode_image(torch.stack(tensors))
        visual /= visual.norm(dim=-1, keepdim=True).clamp_min(1e-12)
        text = model.encode_text(tokenizer([title for _, title in prompts]))
        text /= text.norm(dim=-1, keepdim=True).clamp_min(1e-12)
    for row, vector in zip(images, visual.tolist()):
        row["vector"] = [round(value, 7) for value in vector]
    queries = [
        {"id": key, "text": title, "vector": [round(x, 7) for x in vector]}
        for (key, title), vector in zip(prompts, text.tolist())
    ]
    payload = {
        "model": "OpenCLIP ViT-B-32",
        "checkpoint": "laion2b_s34b_b79k",
        "dimensions": 512,
        "metric": "cosine",
        "scope": "Fixed examples using precomputed real embeddings; no browser model inference, full-archive search, subject filtering, or DINO reranking.",
        "images": images,
        "queries": queries,
    }
    (assets / "demo-vectors.json").write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")
    print(json.dumps({"images": len(images), "queries": len(queries), "dimensions": 512, "scores": (text @ visual.T).tolist()}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--weights", required=True, type=Path, help="Compatible local OpenCLIP checkpoint")
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args()
    if not args.weights.is_file():
        parser.error("The checkpoint file does not exist.")
    build(args.weights, args.root)
