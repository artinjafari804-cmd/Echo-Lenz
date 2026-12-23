"""Export searchable public Open Images metadata and compact numerical features.

Run against the existing local archive. Images, private paths, API settings and
original model weights are deliberately not copied to the public distribution.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import re
import numpy as np
from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parents[1]
CC = "https://creativecommons.org/licenses/by/2.0/"


def signature(path):
    with Image.open(path) as image:
        image.draft("RGB", (72, 72))
        small = ImageOps.exif_transpose(image).convert("RGB").resize((8, 8), Image.Resampling.BOX)
        return small.tobytes()


def quantize(matrix):
    assert np.isfinite(matrix).all()
    peak = np.max(np.abs(matrix), axis=1, keepdims=True)
    assert np.all(peak > 0)
    return np.rint(matrix * (127.0 / peak)).astype(np.int8)


def main(data):
    clip = data / "local-clip/openclip-vit-b32-laion2b/full"
    dino = data / "local-dinov2"
    ids = json.loads((dino / "ids.json").read_text("utf-8"))
    labels = {}
    records = []
    paths = []
    with (clip / "images.jsonl").open(encoding="utf-8") as file:
        for i, line in enumerate(file):
            row = json.loads(line)
            key = row["image_id"]
            assert re.fullmatch("[a-f0-9]{16}", key) and key == ids[i]
            assert row["license_url"] == CC
            names = [e["name"] for e in row["positive_labels"]]
            words = [labels.setdefault(name, len(labels)) for name in dict.fromkeys(names)]
            page = row["landing_page_url"] or ""
            if not re.match(r"^https?://(?:www\.)?flickr\.com/photos/", page):
                page = ""
            records.append([key, words, row["creator"] or "", page.replace("http://", "https://"), (row["title"] or "")[:120]])
            paths.append(data / "open_images/images/validation" / (key + ".jpg"))
    assert len(records) == len(set(ids)) == 10000
    output = ROOT / "docs/assets/catalog"
    output.mkdir(exist_ok=True, parents=True)
    (output / "index.json").write_text(json.dumps(dict(labels=list(labels), rows=records),
        ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    for name, file, dim in [("clip", clip / "vectors.npy", 512), ("dino", dino / "candidate.npy", 384)]:
        matrix = np.load(file, allow_pickle=False)
        assert matrix.shape == (len(records), dim)
        quantize(matrix).tofile(output / (name + ".dat"))
    with ThreadPoolExecutor(max_workers=5) as pool, (output / "visual.dat").open("wb") as file:
        for i, pixels in enumerate(pool.map(signature, paths)):
            file.write(pixels)
            if i % 1000 == 0:
                print(i, "images processed", flush=True)
    print("Exported", len(records), "public records and", len(labels), "distinct labels.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("data", type=Path)
    main(parser.parse_args().data)
