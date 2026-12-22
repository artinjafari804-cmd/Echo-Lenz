"""CPU pilot for OpenCLIP ViT-B/32 laion2b_s34b_b79k on 100 Open Images.

This script does not read or write the Jina collection, Qdrant, the Studio
page, or the internet-search providers. It stores weights and the 100-image
pilot under data/local-clip/openclip-vit-b32-laion2b/.
"""

from __future__ import annotations

import csv
import hashlib
import json
import os
import threading
import time
import urllib.request
from pathlib import Path

import psutil

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "local-clip" / "openclip-vit-b32-laion2b"
WEIGHTS = DATA / "weights"
PILOT = DATA / "pilot"
OPEN_IMAGES = ROOT / "data" / "open_images"
SELECTED = OPEN_IMAGES / "metadata" / "validation" / "selected_ids.txt"
RECORDS = OPEN_IMAGES / "metadata" / "validation" / "images.jsonl"
CLASSES = OPEN_IMAGES / "metadata" / "shared" / "class-descriptions.csv"
MODEL_NAME = "ViT-B-32"
PRETRAINED = "laion2b_s34b_b79k"
CHECKPOINT_URL = (
    "https://huggingface.co/laion/CLIP-ViT-B-32-laion2B-s34B-b79K"
    "/resolve/main/open_clip_pytorch_model.bin"
)
CHECKPOINT = WEIGHTS / "open_clip_pytorch_model.bin"

os.environ["CUDA_VISIBLE_DEVICES"] = ""
os.environ["HF_HUB_DISABLE_XET"] = "1"
os.environ["HF_HOME"] = str(WEIGHTS / "hf-home")
os.environ["HF_HUB_CACHE"] = str(WEIGHTS / "hf-home" / "hub")
os.environ["TORCH_HOME"] = str(WEIGHTS / "torch")


def log(message):
    print(message, flush=True)


def select_ids():
    ids = []
    for line in SELECTED.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            ids.append(line.split("/", 1)[-1])
    if len(ids) != 10000:
        raise RuntimeError(f"expected 10000 selected ids, found {len(ids)}")
    chosen = [ids[index] for index in range(0, 10000, 100)]
    if len(chosen) != 100:
        raise RuntimeError(f"expected 100 pilot ids, found {len(chosen)}")
    return chosen


def load_names():
    names = {}
    with CLASSES.open(encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            names[row["LabelName"]] = row["DisplayName"]
    return names


def load_records(chosen):
    wanted = set(chosen)
    found = {}
    with RECORDS.open(encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            row = json.loads(line)
            if row.get("image_id") in wanted:
                found[row["image_id"]] = row
                if len(found) == len(wanted):
                    break
    missing = [image_id for image_id in chosen if image_id not in found]
    if missing:
        raise RuntimeError(f"missing metadata for {missing[:5]}")
    return found


def positive_labels(record, names):
    labels = []
    for row in record.get("labels", {}).get("human", []):
        try:
            present = float(row.get("Confidence", 0)) >= 1
        except (TypeError, ValueError):
            present = False
        if not present:
            continue
        label_id = row.get("LabelName", "")
        labels.append({"id": label_id, "name": names.get(label_id, label_id)})
    return labels


class MemorySampler:
    def __init__(self):
        self.process = psutil.Process()
        self.peak_rss = 0
        self.cpu_samples = []
        self._stop = threading.Event()
        self.process.cpu_percent(interval=None)
        self._thread = threading.Thread(target=self._run, daemon=True)

    def _run(self):
        while not self._stop.wait(0.4):
            info = self.process.memory_info()
            self.peak_rss = max(self.peak_rss, info.rss)
            self.cpu_samples.append(self.process.cpu_percent(interval=None))

    def __enter__(self):
        self.peak_rss = self.process.memory_info().rss
        self._thread.start()
        return self

    def __exit__(self, *_args):
        self._stop.set()
        self._thread.join(timeout=2)
        self.peak_rss = max(self.peak_rss, self.process.memory_info().rss)

    def summary(self):
        samples = [value for value in self.cpu_samples if value is not None]
        return {
            "peak_rss_bytes": self.peak_rss,
            "cpu_percent_average": round(sum(samples) / len(samples), 1) if samples else None,
            "cpu_percent_peak": round(max(samples), 1) if samples else None,
            "cpu_sample_count": len(samples),
        }


def file_sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def checkpoint_size():
    request = urllib.request.Request(
        CHECKPOINT_URL,
        method="HEAD",
        headers={"User-Agent": "echolenz-openclip-pilot"},
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        size = int(response.headers.get("Content-Length") or 0)
        etag = response.headers.get("ETag", "").strip('"')
    if size <= 0:
        raise RuntimeError("official checkpoint size was not advertised")
    return size, etag


def download_checkpoint():
    expected_size, etag = checkpoint_size()
    WEIGHTS.mkdir(parents=True, exist_ok=True)
    partial = CHECKPOINT.with_suffix(".bin.partial")
    checksum_path = CHECKPOINT.with_suffix(".bin.sha256")
    if CHECKPOINT.is_file() and CHECKPOINT.stat().st_size == expected_size and checksum_path.is_file():
        digest = file_sha256(CHECKPOINT)
        recorded = checksum_path.read_text(encoding="utf-8").strip().split()[0]
        if digest == recorded:
            log(f"checkpoint already present {digest[:16]}")
            return {"sha256": digest, "size": expected_size, "etag": etag}
        log("existing checkpoint hash mismatch; downloading again")
        CHECKPOINT.unlink()
    if partial.is_file() and partial.stat().st_size > expected_size:
        partial.unlink()
    started = time.perf_counter()
    last_error = None
    for attempt in range(1, 7):
        downloaded = partial.stat().st_size if partial.is_file() else 0
        headers = {"User-Agent": "echolenz-openclip-pilot"}
        if downloaded:
            headers["Range"] = f"bytes={downloaded}-"
        request = urllib.request.Request(CHECKPOINT_URL, headers=headers)
        try:
            with urllib.request.urlopen(request, timeout=180) as response, partial.open("ab" if downloaded else "wb") as output:
                status = getattr(response, "status", 200)
                if downloaded and status != 206:
                    output.seek(0)
                    output.truncate()
                    downloaded = 0
                next_report = ((downloaded // (32 * 1024 * 1024)) + 1) * 32 * 1024 * 1024
                while downloaded < expected_size:
                    chunk = response.read(1024 * 1024)
                    if not chunk:
                        break
                    output.write(chunk)
                    downloaded += len(chunk)
                    if downloaded >= next_report:
                        log(f"downloaded {downloaded / 1048576:.0f} / {expected_size / 1048576:.0f} MiB")
                        next_report += 32 * 1024 * 1024
            if partial.stat().st_size == expected_size:
                break
            last_error = f"incomplete download {partial.stat().st_size} of {expected_size}"
            log(f"download attempt {attempt} stopped at {partial.stat().st_size} bytes")
        except Exception as exc:
            last_error = str(exc)
            log(f"download attempt {attempt} failed: {exc}")
            time.sleep(min(30, 2 * attempt))
    else:
        raise RuntimeError(f"checkpoint download failed: {last_error}")
    with partial.open("rb") as handle:
        magic = handle.read(4)
    if magic != b"PK\x03\x04":
        raise RuntimeError(f"checkpoint is not a PyTorch zip archive: {magic!r}")
    digest = file_sha256(partial)
    partial.replace(CHECKPOINT)
    checksum_path.write_text(f"{digest}  open_clip_pytorch_model.bin\n", encoding="utf-8")
    seconds = round(time.perf_counter() - started, 3)
    log(f"checkpoint saved {digest[:16]} in {seconds:.1f}s")
    return {"sha256": digest, "size": expected_size, "etag": etag, "download_seconds": seconds}


def unit_vector(tensor):
    import torch
    return tensor / tensor.norm(dim=-1, keepdim=True).clamp_min(1e-12)


def main():
    import numpy as np
    import torch
    from PIL import Image
    import open_clip

    torch.set_num_threads(max(1, os.cpu_count() or 1))
    PILOT.mkdir(parents=True, exist_ok=True)
    WEIGHTS.mkdir(parents=True, exist_ok=True)
    names = load_names()
    chosen = select_ids()
    records = load_records(chosen)
    log(f"pilot images {len(chosen)}")
    checkpoint = download_checkpoint()

    started = time.perf_counter()
    with MemorySampler() as sampler:
        load_started = time.perf_counter()
        model, _, preprocess = open_clip.create_model_and_transforms(
            MODEL_NAME,
            pretrained=str(CHECKPOINT),
            device="cpu",
        )
        model.eval()
        tokenizer = open_clip.get_tokenizer(MODEL_NAME)
        load_seconds = time.perf_counter() - load_started
        log(f"model loaded in {load_seconds:.2f}s")

        vectors = []
        metadata = []
        failures = []
        image_times = []
        index_started = time.perf_counter()
        for number, image_id in enumerate(chosen, start=1):
            path = OPEN_IMAGES / "images" / "validation" / f"{image_id}.jpg"
            item_started = time.perf_counter()
            try:
                with Image.open(path) as image:
                    pixel = preprocess(image.convert("RGB")).unsqueeze(0)
                with torch.inference_mode():
                    vector = unit_vector(model.encode_image(pixel)).squeeze(0).float().numpy()
                if vector.shape != (512,) or not np.isfinite(vector).all():
                    raise ValueError(f"bad vector shape {vector.shape}")
                norm = float(np.linalg.norm(vector))
                vectors.append(vector.astype(np.float32))
                metadata.append({
                    "image_id": image_id,
                    "relative_path": f"images/validation/{image_id}.jpg",
                    "positive_labels": positive_labels(records[image_id], names),
                    "vector_norm": round(norm, 6),
                    "seconds": round(time.perf_counter() - item_started, 4),
                })
            except Exception as exc:
                failures.append({"image_id": image_id, "error": str(exc)})
                log(f"failed {image_id}: {exc}")
            image_times.append(time.perf_counter() - item_started)
            if number % 10 == 0:
                log(f"embedded {number}/{len(chosen)}")
        index_seconds = time.perf_counter() - index_started
    total_seconds = time.perf_counter() - started
    if len(vectors) != 100 or failures:
        log(f"completed with failures: {len(failures)}")

    matrix = np.stack(vectors).astype(np.float32)
    np.save(PILOT / "vectors.npy", matrix)
    (PILOT / "images.jsonl").write_text(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in metadata),
        encoding="utf-8",
    )
    (PILOT / "failures.json").write_text(json.dumps(failures, indent=2), encoding="utf-8")
    (PILOT / "selected_ids.txt").write_text("".join(f"validation/{row['image_id']}\n" for row in metadata), encoding="utf-8")

    probe_started = time.perf_counter()
    with torch.inference_mode():
        text_vector = unit_vector(model.encode_text(tokenizer(["a red bicycle"]))).squeeze(0).float().numpy()
        image_vector = matrix[0]
    probe_seconds = time.perf_counter() - probe_started
    same_space = {
        "text_dimensions": int(text_vector.shape[0]),
        "image_dimensions": int(image_vector.shape[0]),
        "text_norm": round(float(np.linalg.norm(text_vector)), 6),
        "image_norm": round(float(np.linalg.norm(image_vector)), 6),
        "cosine_defined": bool(text_vector.shape == image_vector.shape),
        "probe_seconds": round(probe_seconds, 4),
    }
    measurements = {
        "model": MODEL_NAME,
        "pretrained": PRETRAINED,
        "checkpoint_sha256": file_sha256(CHECKPOINT),
        "checkpoint_bytes": CHECKPOINT.stat().st_size,
        "checkpoint_download_seconds": checkpoint.get("download_seconds"),
        "device": "cpu",
        "torch": torch.__version__,
        "logical_cpus": psutil.cpu_count(),
        "physical_cpus": psutil.cpu_count(logical=False),
        "ram_bytes": psutil.virtual_memory().total,
        "selection": "every 100th id in data/open_images/metadata/validation/selected_ids.txt, positions 0,100,...,9900",
        "images_requested": 100,
        "images_embedded": len(metadata),
        "failed_images": failures,
        "model_load_seconds": round(load_seconds, 3),
        "index_seconds": round(index_seconds, 3),
        "total_pilot_seconds": round(total_seconds, 3),
        "average_image_seconds": round(sum(image_times) / len(image_times), 4) if image_times else None,
        "median_image_seconds": round(float(np.median(image_times)), 4) if image_times else None,
        **sampler.summary(),
        "shared_space_probe": same_space,
    }
    (PILOT / "measurements.json").write_text(json.dumps(measurements, indent=2), encoding="utf-8")
    log(json.dumps({key: measurements[key] for key in (
        "images_embedded", "model_load_seconds", "average_image_seconds", "index_seconds", "peak_rss_bytes", "cpu_percent_average"
    )}))
    return 0 if len(metadata) == 100 and not failures else 1


if __name__ == "__main__":
    raise SystemExit(main())
