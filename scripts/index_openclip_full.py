"""Index the 10,000 Open Images validation photos with the pilot OpenCLIP model.

Reads the local checkpoint and dataset. Writes only
data/local-clip/openclip-vit-b32-laion2b/full/.
Does not download weights, call an embedding API, or modify the pilot,
Jina collection, or Studio page.
"""

from __future__ import annotations

import hashlib
import json
import os
import time
import traceback
from datetime import datetime, timezone
from pathlib import Path

import psutil

ROOT = Path(__file__).resolve().parents[1]
STORE = ROOT / "data" / "local-clip" / "openclip-vit-b32-laion2b"
FULL = STORE / "full"
WORK = FULL / "work"
PILOT = STORE / "pilot"
CHECKPOINT = STORE / "weights" / "open_clip_pytorch_model.bin"
CHECKSUM = STORE / "weights" / "open_clip_pytorch_model.bin.sha256"
OPEN_IMAGES = ROOT / "data" / "open_images"
SELECTED = OPEN_IMAGES / "metadata" / "validation" / "selected_ids.txt"
RECORDS = OPEN_IMAGES / "metadata" / "validation" / "images.jsonl"
CLASSES = OPEN_IMAGES / "metadata" / "shared" / "class-descriptions.csv"
JINA = ROOT / "data" / "jina-clip-v2" / "collection.json"
MODEL_NAME = "ViT-B-32"
PRETRAINED = "laion2b_s34b_b79k"
MODEL_ID = "laion/CLIP-ViT-B-32-laion2B-s34B-b79K"
BATCH = 16
CHECKPOINT_EVERY = 200
EXPECTED_BYTES = 605219813

os.environ["CUDA_VISIBLE_DEVICES"] = ""
os.environ["HF_HUB_OFFLINE"] = "1"

LOG_PATH = FULL / "index.log"


def log(message):
    line = f"{datetime.now().strftime('%H:%M:%S')} {message}"
    print(line, flush=True)
    FULL.mkdir(parents=True, exist_ok=True)
    with LOG_PATH.open("a", encoding="utf-8") as handle:
        handle.write(line + "\n")


def file_sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def atomic_replace(temporary, destination):
    os.replace(temporary, destination)


def write_text_atomic(path, text):
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(text, encoding="utf-8")
    atomic_replace(temporary, path)


def write_json_atomic(path, payload):
    write_text_atomic(path, json.dumps(payload, indent=2, ensure_ascii=False) + "\n")


def fingerprint(path):
    stat = path.stat()
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return {"path": str(path.relative_to(ROOT)), "bytes": stat.st_size, "mtime_ns": stat.st_mtime_ns, "sha256": digest.hexdigest()}


def pilot_fingerprints():
    names = (
        "vectors.npy",
        "images.jsonl",
        "selected_ids.txt",
        "failures.json",
        "measurements.json",
        "retrieval.json",
    )
    return {name: fingerprint(PILOT / name) for name in names}


def load_names():
    import csv
    names = {}
    with CLASSES.open(encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            names[row["LabelName"]] = row["DisplayName"]
    return names


def load_ids():
    ids = []
    for line in SELECTED.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            ids.append(line.split("/", 1)[-1])
    if len(ids) != 10000 or len(set(ids)) != 10000:
        raise RuntimeError(f"expected 10000 unique ids, found {len(ids)}")
    return ids


def load_records(ids):
    wanted = set(ids)
    found = {}
    with RECORDS.open(encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            row = json.loads(line)
            image_id = row.get("image_id")
            if image_id in wanted:
                found[image_id] = row
    missing = [image_id for image_id in ids if image_id not in found]
    if missing:
        raise RuntimeError(f"missing metadata for {len(missing)} images, first {missing[:5]}")
    mismatched = []
    for image_id in ids:
        relative = (found[image_id].get("file") or {}).get("relative_path")
        if relative != f"images/validation/{image_id}.jpg":
            mismatched.append(image_id)
    if mismatched:
        raise RuntimeError(f"metadata paths disagree with image ids, first {mismatched[:5]}")
    return found


def named_labels(rows, names):
    labeled = []
    for row in rows or []:
        item = dict(row)
        label_id = row.get("LabelName", "")
        if label_id in names:
            item["DisplayName"] = names[label_id]
        labeled.append(item)
    return labeled


def named_boxes(rows, names):
    labeled = []
    for row in rows or []:
        item = dict(row)
        label_id = row.get("LabelName", "")
        if label_id in names:
            item["DisplayName"] = names[label_id]
        labeled.append(item)
    return labeled


def metadata_row(record, names, vector_norm):
    official = record.get("official_metadata") or {}
    labels = record.get("labels") or {}
    annotations = record.get("annotations") or {}
    human = named_labels(labels.get("human"), names)
    positive = []
    for row in human:
        try:
            present = float(row.get("Confidence", 0)) >= 1
        except (TypeError, ValueError):
            present = False
        if present:
            positive.append({
                "id": row.get("LabelName", ""),
                "name": row.get("DisplayName", row.get("LabelName", "")),
            })
    file_info = record.get("file") or {}
    return {
        "image_id": record["image_id"],
        "relative_path": file_info.get("relative_path"),
        "positive_labels": positive,
        "labels": {
            "human": human,
            "machine": named_labels(labels.get("machine"), names),
        },
        "boxes": named_boxes(annotations.get("boxes"), names),
        "source_url": official.get("OriginalURL") or None,
        "landing_page_url": official.get("OriginalLandingURL") or None,
        "creator": official.get("Author") or None,
        "creator_profile_url": official.get("AuthorProfileURL") or None,
        "title": official.get("Title") or None,
        "license_url": official.get("License") or None,
        "license_verified": record.get("license_verified"),
        "license_review_status": record.get("license_review_status"),
        "vector_norm": round(float(vector_norm), 6),
    }


def logged_embedding_seconds():
    """Recover the completed run's load and index times from its own log."""
    load_seconds = None
    start = None
    end = None
    if not LOG_PATH.is_file():
        return None, None
    for line in LOG_PATH.read_text(encoding="utf-8").splitlines():
        if load_seconds is None and "model loaded in " in line:
            load_seconds = float(line.split("model loaded in ", 1)[1].split("s", 1)[0])
            start = line.split()[0]
        if end is None and "position 10000/10000" in line:
            end = line.split()[0]
    if not start or not end:
        return load_seconds, None

    def parse(stamp):
        hours, minutes, seconds = [int(part) for part in stamp.split(":")]
        return hours * 3600 + minutes * 60 + seconds

    elapsed = parse(end) - parse(start)
    if elapsed < 0:
        elapsed += 24 * 3600
    return load_seconds, elapsed


def verify_checkpoint():
    if not CHECKPOINT.is_file():
        raise RuntimeError(f"local checkpoint missing: {CHECKPOINT}")
    if CHECKPOINT.stat().st_size != EXPECTED_BYTES:
        raise RuntimeError(f"checkpoint size {CHECKPOINT.stat().st_size} != {EXPECTED_BYTES}")
    recorded = CHECKSUM.read_text(encoding="utf-8").strip().split()[0] if CHECKSUM.is_file() else ""
    digest = file_sha256(CHECKPOINT)
    if recorded and digest != recorded:
        raise RuntimeError("checkpoint hash does not match the saved sidecar")
    return digest


def describe_preprocess(preprocess):
    steps = []
    for step in getattr(preprocess, "transforms", []):
        name = getattr(step, "__name__", "")
        steps.append(name if name else str(step))
    return steps


class MemorySampler:
    def __init__(self):
        self.process = psutil.Process()
        self.peak_rss = self.process.memory_info().rss
        self.cpu_samples = []
        self._stop = False
        self.process.cpu_percent(interval=None)

    def sample(self):
        if self._stop:
            return
        self.peak_rss = max(self.peak_rss, self.process.memory_info().rss)
        self.cpu_samples.append(self.process.cpu_percent(interval=None))

    def summary(self):
        samples = [value for value in self.cpu_samples if value is not None]
        return {
            "peak_rss_bytes": self.peak_rss,
            "cpu_percent_average": round(sum(samples) / len(samples), 1) if samples else None,
            "cpu_percent_peak": round(max(samples), 1) if samples else None,
            "cpu_sample_count": len(samples),
        }


def save_progress(matrix, count, next_index, failures, started_at):
    import numpy as np
    WORK.mkdir(parents=True, exist_ok=True)
    temporary = WORK / "vectors.tmp.npy"
    np.save(temporary, np.ascontiguousarray(matrix[:count]))
    atomic_replace(temporary, WORK / "vectors.npy")
    write_json_atomic(WORK / "failures.json", failures)
    write_json_atomic(WORK / "state.json", {
        "next_index": next_index,
        "embedded": count,
        "failed": len(failures),
        "started_at": started_at,
    })


def load_progress():
    import numpy as np
    state_path = WORK / "state.json"
    if not state_path.is_file():
        return None
    state = json.loads(state_path.read_text(encoding="utf-8"))
    matrix = np.load(WORK / "vectors.npy")
    failures = json.loads((WORK / "failures.json").read_text(encoding="utf-8"))
    if matrix.ndim != 2 or matrix.shape[1] != 512 or matrix.shape[0] != state["embedded"]:
        raise RuntimeError(f"checkpoint matrix {matrix.shape} does not match state {state}")
    if not np.isfinite(matrix).all():
        raise RuntimeError("checkpoint contains non-finite values")
    norms = np.linalg.norm(matrix, axis=1)
    if matrix.shape[0] and not np.allclose(norms, 1.0, atol=1e-4):
        raise RuntimeError("checkpoint vectors are not unit length")
    return state, matrix, failures


def open_image(path, preprocess):
    from PIL import Image
    last_error = None
    for _attempt in range(3):
        try:
            with Image.open(path) as image:
                return preprocess(image.convert("RGB")), None
        except Exception as exc:
            last_error = exc
            time.sleep(0.2)
    return None, last_error


def main():
    import numpy as np
    import torch
    from PIL import Image
    import open_clip
    import importlib.metadata as importlib_metadata

    Image.MAX_IMAGE_PIXELS = None
    FULL.mkdir(parents=True, exist_ok=True)
    free = psutil.disk_usage(str(ROOT)).free
    if free < 2 * 1024 ** 3:
        raise RuntimeError(f"less than 2 GiB free on the data drive ({free} bytes)")

    before_pilot = pilot_fingerprints()
    before_jina = fingerprint(JINA) if JINA.is_file() else None
    ids = load_ids()
    names = load_names()
    records = load_records(ids)
    digest = verify_checkpoint()
    log(f"checkpoint {digest[:16]} size {CHECKPOINT.stat().st_size}")

    resumed = load_progress()
    if resumed:
        state, saved, failures = resumed
        matrix = np.zeros((10000, 512), dtype=np.float32)
        matrix[: saved.shape[0]] = saved
        count = int(saved.shape[0])
        next_index = int(state["next_index"])
        started_at = state["started_at"]
        log(f"resuming at {next_index} with {count} vectors and {len(failures)} failures")
    else:
        matrix = np.zeros((10000, 512), dtype=np.float32)
        count = 0
        next_index = 0
        failures = []
        started_at = datetime.now(timezone.utc).isoformat()
        WORK.mkdir(parents=True, exist_ok=True)

    sampler = MemorySampler()
    torch.set_num_threads(max(1, os.cpu_count() or 1))
    load_started = time.perf_counter()
    model, _, preprocess = open_clip.create_model_and_transforms(
        MODEL_NAME,
        pretrained=str(CHECKPOINT),
        device="cpu",
    )
    model.eval()
    load_seconds = time.perf_counter() - load_started
    image_size = getattr(model.visual, "image_size", None)
    context_length = int(getattr(model, "context_length", 0))
    preprocess_steps = describe_preprocess(preprocess)
    log(f"model loaded in {load_seconds:.2f}s image_size={image_size} context={context_length}")
    if image_size not in (224, (224, 224)) or context_length != 77:
        raise RuntimeError(f"unexpected model geometry image_size={image_size} context={context_length}")

    if count == 0:
        pilot_matrix = np.load(PILOT / "vectors.npy")
        pilot_rows = [json.loads(line) for line in (PILOT / "images.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
        pilot_index = {row["image_id"]: index for index, row in enumerate(pilot_rows)}
        probe_id = ids[0]
        pixel, error = open_image(OPEN_IMAGES / "images" / "validation" / f"{probe_id}.jpg", preprocess)
        if error:
            raise RuntimeError(f"pilot agreement image failed: {error}")
        with torch.inference_mode():
            probe = model.encode_image(pixel.unsqueeze(0))
            probe = probe / probe.norm(dim=-1, keepdim=True).clamp_min(1e-12)
            probe = probe.squeeze(0).float().numpy()
        agreement = float(np.dot(probe, pilot_matrix[pilot_index[probe_id]]))
        log(f"pilot agreement {probe_id} {agreement:.6f}")
        if agreement < 0.999:
            raise RuntimeError(f"new embedding does not match the pilot vector ({agreement})")

    index_started = time.perf_counter()
    image_seconds = []
    failed_ids = {row["image_id"] for row in failures}

    def encode_pixels(pixels):
        batch = torch.stack(pixels)
        with torch.inference_mode():
            vectors = model.encode_image(batch)
            vectors = vectors / vectors.norm(dim=-1, keepdim=True).clamp_min(1e-12)
            return vectors.float().numpy()

    while next_index < len(ids):
        batch_ids = ids[next_index:next_index + BATCH]
        pixels = []
        accepted = []
        item_started = time.perf_counter()
        for image_id in batch_ids:
            if image_id in failed_ids:
                continue
            path = OPEN_IMAGES / "images" / "validation" / f"{image_id}.jpg"
            if not path.is_file():
                failures.append({"image_id": image_id, "error": "missing file"})
                failed_ids.add(image_id)
                continue
            pixel, error = open_image(path, preprocess)
            if error:
                failures.append({"image_id": image_id, "error": f"{type(error).__name__}: {error}"})
                failed_ids.add(image_id)
                log(f"failed {image_id}: {error}")
                continue
            pixels.append(pixel)
            accepted.append(image_id)
        if pixels:
            try:
                vectors = encode_pixels(pixels)
            except Exception as exc:
                log(f"batch failed, retrying one by one: {exc}")
                vectors = []
                kept = []
                for image_id, pixel in zip(accepted, pixels):
                    try:
                        vectors.append(encode_pixels([pixel])[0])
                        kept.append(image_id)
                    except Exception as item_error:
                        failures.append({"image_id": image_id, "error": f"{type(item_error).__name__}: {item_error}"})
                        failed_ids.add(image_id)
                        log(f"failed {image_id}: {item_error}")
                accepted = kept
                vectors = np.stack(vectors) if vectors else np.zeros((0, 512), dtype=np.float32)
            for image_id, vector in zip(accepted, vectors):
                if vector.shape != (512,) or not np.isfinite(vector).all():
                    failures.append({"image_id": image_id, "error": f"bad vector {vector.shape}"})
                    failed_ids.add(image_id)
                    continue
                matrix[count] = vector.astype(np.float32)
                count += 1
        elapsed = time.perf_counter() - item_started
        if batch_ids:
            image_seconds.append(elapsed / len(batch_ids))
        next_index += len(batch_ids)
        sampler.sample()
        if next_index % CHECKPOINT_EVERY < BATCH or next_index >= len(ids):
            save_progress(matrix, count, next_index, failures, started_at)
            rate = count / max(time.perf_counter() - index_started, 1e-6)
            log(f"embedded {count} failed {len(failures)} position {next_index}/10000 {rate:.1f} img/s")

    spot_cpu = None
    if not image_seconds and count:
        spot_pixels = []
        for image_id in ids[:32]:
            pixel, error = open_image(OPEN_IMAGES / "images" / "validation" / f"{image_id}.jpg", preprocess)
            if pixel is not None:
                spot_pixels.append(pixel)
        sampler.process.cpu_percent(interval=None)
        if spot_pixels:
            encode_pixels(spot_pixels)
        spot_cpu = sampler.process.cpu_percent(interval=None)
        sampler.sample()
    index_seconds = time.perf_counter() - index_started
    final = np.ascontiguousarray(matrix[:count])
    norms = np.linalg.norm(final, axis=1) if count else np.zeros((0,))
    ordered_ids = []
    seen = set()
    failure_ids = {row["image_id"] for row in failures}
    for image_id in ids:
        if image_id in failure_ids or image_id in seen:
            continue
        ordered_ids.append(image_id)
        seen.add(image_id)
    if len(ordered_ids) != count:
        raise RuntimeError(f"metadata ids {len(ordered_ids)} do not match vectors {count}")

    metadata = []
    lines = []
    for index, image_id in enumerate(ordered_ids):
        row = metadata_row(records[image_id], names, norms[index])
        metadata.append(row)
        lines.append(json.dumps(row, ensure_ascii=False))
    temporary = FULL / "vectors.tmp.npy"
    np.save(temporary, final)
    atomic_replace(temporary, FULL / "vectors.npy")
    write_text_atomic(FULL / "images.jsonl", "".join(line + "\n" for line in lines))
    write_json_atomic(FULL / "failures.json", failures)

    license_true = sum(1 for row in metadata if row.get("license_verified") is True)
    versions = {}
    for package in ("open_clip_torch", "torch", "torchvision", "numpy", "pillow"):
        try:
            versions[package] = importlib_metadata.version(package)
        except importlib_metadata.PackageNotFoundError:
            versions[package] = None
    if not image_seconds:
        logged_load, logged_index = logged_embedding_seconds()
        if logged_index:
            index_seconds = logged_index
            load_seconds = logged_load or load_seconds
    manifest = {
        "status": "complete" if count == 10000 and not failures else "completed_with_failures",
        "model_name": MODEL_NAME,
        "model_id": MODEL_ID,
        "pretrained": PRETRAINED,
        "checkpoint_sha256": digest,
        "checkpoint_bytes": CHECKPOINT.stat().st_size,
        "embedding_dimension": 512,
        "dtype": "float32",
        "image_size": list(image_size) if isinstance(image_size, tuple) else image_size,
        "text_context_length": context_length,
        "preprocess": preprocess_steps,
        "normalization": "L2",
        "similarity": "cosine via dot product of L2-normalized vectors",
        "dataset": "open-images-v7",
        "split": "validation",
        "expected_images": 10000,
        "indexed_images": count,
        "failed_images": len(failures),
        "created_at": datetime.now(timezone.utc).isoformat(),
        "started_at": started_at,
        "device": "cpu",
        "torch": torch.__version__,
        "versions": versions,
        "license_verified_true": license_true,
        "license_status": "license_verified was copied from the source records. No independent license review was performed.",
        "paid_api_used": False,
    }
    write_json_atomic(FULL / "manifest.json", manifest)
    report = {
        "model_load_seconds": round(load_seconds, 3),
        "index_seconds": round(index_seconds, 3),
        "average_image_seconds": round(sum(image_seconds) / len(image_seconds), 4) if image_seconds else round(index_seconds / count, 4) if count else None,
        "indexed_images": count,
        "failed_images": len(failures),
        "cpu_percent_spot_batch": spot_cpu,
        **sampler.summary(),
    }
    write_json_atomic(FULL / "execution-report.json", report)
    for temporary_path in WORK.glob("*.tmp*"):
        temporary_path.unlink()
    after_pilot = pilot_fingerprints()
    after_jina = fingerprint(JINA) if JINA.is_file() else None
    if before_pilot != after_pilot or before_jina != after_jina:
        raise RuntimeError("pilot or Jina files changed during indexing")
    log(json.dumps(report))
    return 0 if count == 10000 and not failures else 2


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception:
        log(traceback.format_exc())
        raise
