"""Download a reproducible Open Images V7 validation subset.

The official training split can be added later beside this validation split.
Image files live under images/{split}/, official tables under
annotations/{split}/official/, and joined records under metadata/{split}/.
Shared class tables live under metadata/shared/. Nothing in this script
embeds images or talks to Qdrant.

Selection is deterministic. Boxable classes are ordered from rarest to most
common in the eligible validation pool, then by class ID. Each class receives
eligible images in Image ID order until 16 selected images contain that class
or the 10,000 image cap is reached. Remaining slots go to eligible images that
add the most still-uncovered human-verified positive labels, with Image ID as
the tie break. When no selected image would add a new label, the rest are
taken in Image ID order.
"""

from __future__ import annotations

import base64
import csv
import hashlib
import json
import os
import shutil
import sys
import threading
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "open_images"
SPLIT = "validation"
TARGET_IMAGES = 10_000
TARGET_PER_CLASS = 16
MIN_FREE_BYTES = 8 * 1024 ** 3
WORKERS = 5
CVDF_BUCKET = "open-images-dataset"
SCHEMA_VERSION = 1

SOURCES = {
    "metadata/shared/class-descriptions.csv":
        "https://storage.googleapis.com/openimages/v7/oidv7-class-descriptions.csv",
    "metadata/shared/class-descriptions-boxable.csv":
        "https://storage.googleapis.com/openimages/v7/oidv7-class-descriptions-boxable.csv",
    "metadata/shared/bbox_labels_600_hierarchy.json":
        "https://storage.googleapis.com/openimages/2018_04/bbox_labels_600_hierarchy.json",
    "annotations/validation/official/validation-images-with-rotation.csv":
        "https://storage.googleapis.com/openimages/2018_04/validation/validation-images-with-rotation.csv",
    "annotations/validation/official/validation-annotations-bbox.csv":
        "https://storage.googleapis.com/openimages/v5/validation-annotations-bbox.csv",
    "annotations/validation/official/validation-annotations-human-imagelabels.csv":
        "https://storage.googleapis.com/openimages/v7/oidv7-val-annotations-human-imagelabels.csv",
    "annotations/validation/official/validation-annotations-machine-imagelabels.csv":
        "https://storage.googleapis.com/openimages/v7/oidv7-val-annotations-machine-imagelabels.csv",
}


def log(message):
    print(message, flush=True)


def positive_confidence(value):
    try:
        return float(value) >= 1.0
    except (TypeError, ValueError):
        return False


def read_csv(path):
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        yield from csv.DictReader(handle)


def write_csv(path, fieldnames, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, extrasaction="ignore", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def sha256_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def download_table(session, relative, url):
    destination = DATA / relative
    destination.parent.mkdir(parents=True, exist_ok=True)
    partial = destination.with_suffix(destination.suffix + ".partial")
    head = session.head(url, timeout=60, allow_redirects=True)
    head.raise_for_status()
    remote_size = int(head.headers.get("Content-Length") or 0)
    if destination.exists() and remote_size and destination.stat().st_size == remote_size:
        log(f"annotation present {relative}")
        return destination
    existing = partial.stat().st_size if partial.exists() else 0
    headers = {"Range": f"bytes={existing}-"} if existing else {}
    with session.get(url, headers=headers, stream=True, timeout=(20, 180)) as response:
        if response.status_code == 200:
            existing = 0
            mode = "wb"
        elif response.status_code == 206:
            mode = "ab"
        else:
            response.raise_for_status()
            mode = "wb"
        with partial.open(mode) as handle:
            for chunk in response.iter_content(1024 * 1024):
                if chunk:
                    handle.write(chunk)
    if remote_size and partial.stat().st_size != remote_size:
        raise RuntimeError(f"Incomplete annotation download: {relative}")
    partial.replace(destination)
    log(f"annotation saved {relative} ({destination.stat().st_size} bytes)")
    return destination


def select_images(eligible_ids, box_labels, human_positive, class_ids, per_class=TARGET_PER_CLASS, limit=TARGET_IMAGES):
    """Return selected ids, inclusion reasons, and per-class selected counts."""
    class_set = set(class_ids)
    images_by_class = defaultdict(list)
    for image_id in eligible_ids:
        for label in box_labels.get(image_id, ()):
            if label in class_set:
                images_by_class[label].append(image_id)
    for label in images_by_class:
        images_by_class[label].sort()
    ordered_classes = sorted(class_ids, key=lambda label: (len(images_by_class[label]), label))
    selected = []
    selected_set = set()
    reasons = {}
    for label in ordered_classes:
        if len(selected) >= limit:
            break
        have = sum(1 for image_id in images_by_class[label] if image_id in selected_set)
        if have >= per_class:
            continue
        for image_id in images_by_class[label]:
            if len(selected) >= limit or have >= per_class:
                break
            if image_id in selected_set:
                continue
            selected.append(image_id)
            selected_set.add(image_id)
            reasons[image_id] = {"stage": "class_quota", "quota_class": label}
            have += 1
    covered = set()
    for image_id in selected:
        covered.update(human_positive.get(image_id, ()))
    remaining = [image_id for image_id in eligible_ids if image_id not in selected_set]
    gains = {}
    images_by_human = defaultdict(set)
    for image_id in remaining:
        labels = human_positive.get(image_id, ())
        gains[image_id] = len(set(labels) - covered)
        for label in labels:
            images_by_human[label].add(image_id)
    while len(selected) < limit and gains:
        image_id = min(gains, key=lambda candidate: (-gains[candidate], candidate))
        gain = gains.pop(image_id)
        for label in human_positive.get(image_id, ()):
            images_by_human[label].discard(image_id)
        new_labels = set(human_positive.get(image_id, ())) - covered
        covered.update(new_labels)
        for label in new_labels:
            for other in images_by_human[label]:
                gains[other] -= 1
        selected.append(image_id)
        reasons[image_id] = {"stage": "label_fill" if gain > 0 else "id_fill", "quota_class": None}
    counts = {label: sum(1 for image_id in images_by_class[label] if image_id in set(selected)) for label in class_ids}
    return selected, reasons, counts, {label: len(images_by_class[label]) for label in class_ids}


def jpeg_dimensions(payload):
    """Return width and height when the buffer is a complete baseline JPEG."""
    if len(payload) < 4 or payload[:2] != b"\xff\xd8":
        return None
    position = 2
    width = height = None
    saw_eoi = False
    while position + 1 < len(payload):
        if payload[position] != 0xFF:
            return None
        while position < len(payload) and payload[position] == 0xFF:
            position += 1
        if position >= len(payload):
            return None
        marker = payload[position]
        position += 1
        if marker == 0xD9:
            saw_eoi = True
            break
        if marker == 0xD8 or marker == 0x01 or 0xD0 <= marker <= 0xD7:
            continue
        if position + 2 > len(payload):
            return None
        segment_length = int.from_bytes(payload[position:position + 2], "big")
        if segment_length < 2 or position + segment_length > len(payload):
            return None
        if marker in (0xC0, 0xC1, 0xC2) and segment_length >= 7:
            height = int.from_bytes(payload[position + 3:position + 5], "big")
            width = int.from_bytes(payload[position + 5:position + 7], "big")
        if marker == 0xDA:
            position += segment_length
            while position + 1 < len(payload):
                if payload[position] != 0xFF:
                    position += 1
                    continue
                marker_byte = payload[position + 1]
                if marker_byte == 0x00 or 0xD0 <= marker_byte <= 0xD7:
                    position += 2
                    continue
                break
            continue
        position += segment_length
    if not saw_eoi or not width or not height:
        return None
    return width, height


def official_md5_matches(payload, official_value):
    if not official_value:
        return False, "missing"
    try:
        padded = official_value.strip() + "=" * ((-len(official_value.strip())) % 4)
        expected = base64.b64decode(padded, validate=False)
    except Exception:
        return False, "unparseable"
    if len(expected) != 16:
        return False, "unparseable"
    if hashlib.md5(payload).digest() == expected:
        return True, "match"
    return False, "mismatch"


def image_url(image_id):
    return f"https://{CVDF_BUCKET}.s3.amazonaws.com/{SPLIT}/{image_id}.jpg"


def download_one_image(image_id, official_md5):
    destination = DATA / "images" / SPLIT / f"{image_id}.jpg"
    rejected = DATA / "images" / SPLIT / "_rejected" / f"{image_id}.jpg"
    partial = destination.with_suffix(".jpg.partial")
    destination.parent.mkdir(parents=True, exist_ok=True)
    session = requests.Session()
    last_error = "download failed"
    for attempt in range(6):
        try:
            if destination.exists() and attempt == 0:
                payload = destination.read_bytes()
                dimensions = jpeg_dimensions(payload)
                if dimensions:
                    rejected.parent.mkdir(parents=True, exist_ok=True)
                    etag = session.head(image_url(image_id), timeout=60).headers.get("ETag", "")
                    etag_hex = etag.strip().strip('"')
                    etag_matches = bool(etag_hex) and "-" not in etag_hex and etag_hex == hashlib.md5(payload).hexdigest()
                    return file_result(image_id, destination, payload, dimensions, official_md5, etag, etag_matches)
                rejected.parent.mkdir(parents=True, exist_ok=True)
                destination.replace(rejected)
            existing = partial.stat().st_size if partial.exists() and attempt == 0 else 0
            if attempt:
                existing = 0
                partial.unlink(missing_ok=True)
            headers = {"Range": f"bytes={existing}-"} if existing else {}
            with session.get(image_url(image_id), headers=headers, stream=True, timeout=(20, 180)) as response:
                etag = response.headers.get("ETag", "")
                if response.status_code == 416 and partial.exists():
                    payload = partial.read_bytes()
                    dimensions = jpeg_dimensions(payload)
                    etag_hex = etag.strip().strip('"')
                    etag_matches = bool(etag_hex) and "-" not in etag_hex and etag_hex == hashlib.md5(payload).hexdigest()
                    if dimensions and (not etag_hex or "-" in etag_hex or etag_matches):
                        partial.replace(destination)
                        return file_result(image_id, destination, payload, dimensions, official_md5, etag, etag_matches)
                    partial.unlink(missing_ok=True)
                    continue
                if response.status_code == 404:
                    return {"image_id": image_id, "status": "missing", "error": "CVDF object not found"}
                if response.status_code == 200:
                    mode = "wb"
                elif response.status_code == 206:
                    mode = "ab"
                else:
                    response.raise_for_status()
                    mode = "wb"
                with partial.open(mode) as handle:
                    for chunk in response.iter_content(256 * 1024):
                        if chunk:
                            handle.write(chunk)
            payload = partial.read_bytes()
            dimensions = jpeg_dimensions(payload)
            etag_hex = etag.strip().strip('"')
            etag_matches = bool(etag_hex) and "-" not in etag_hex and etag_hex == hashlib.md5(payload).hexdigest()
            if dimensions is None or (etag_hex and "-" not in etag_hex and not etag_matches):
                last_error = "jpeg incomplete" if dimensions is None else "etag mismatch"
                partial.unlink(missing_ok=True)
                continue
            partial.replace(destination)
            return file_result(image_id, destination, payload, dimensions, official_md5, etag, etag_matches)
        except OSError as exc:
            if exc.errno == 28:
                raise
            last_error = str(exc)
            time.sleep(min(20, 2 ** attempt))
        except requests.RequestException as exc:
            last_error = str(exc)
            time.sleep(min(20, 2 ** attempt))
    if partial.exists():
        rejected.parent.mkdir(parents=True, exist_ok=True)
        partial.replace(rejected)
    structural = "jpeg" in last_error or "etag" in last_error
    return {"image_id": image_id, "status": "corrupt" if structural else "error", "error": last_error}


def file_result(image_id, path, payload, dimensions, official_md5, etag, etag_matches):
    matched, md5_status = official_md5_matches(payload, official_md5)
    digest = hashlib.md5(payload).digest()
    return {
        "image_id": image_id,
        "status": "valid",
        "bytes": len(payload),
        "sha256": hashlib.sha256(payload).hexdigest(),
        "md5_hex": digest.hex(),
        "md5_base64": base64.b64encode(digest).decode("ascii"),
        "official_original_md5": official_md5 or "",
        "md5_matches_official_original": matched,
        "official_md5_status": md5_status,
        "etag": etag,
        "etag_matches_file_md5": bool(etag_matches),
        "width": dimensions[0],
        "height": dimensions[1],
        "relative_path": path.relative_to(DATA).as_posix(),
        "error": "",
    }


def load_previous_results(path):
    results = {}
    if not path.exists():
        return results
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            row = json.loads(line)
            results[row["image_id"]] = row
    return results


def free_bytes():
    DATA.mkdir(parents=True, exist_ok=True)
    return shutil.disk_usage(DATA).free


def directory_size(path):
    total = 0
    files = 0
    if not path.exists():
        return total, files
    for current, _dirs, names in os.walk(path):
        for name in names:
            file_path = Path(current) / name
            if file_path.is_file():
                total += file_path.stat().st_size
                files += 1
    return total, files


def build_records():
    official = DATA / "annotations" / SPLIT / "official"
    names = {}
    for row in read_csv(DATA / "metadata" / "shared" / "class-descriptions.csv"):
        names[row["LabelName"]] = row["DisplayName"]
    boxable = []
    for row in read_csv(DATA / "metadata" / "shared" / "class-descriptions-boxable.csv"):
        boxable.append(row["LabelName"])
        names.setdefault(row["LabelName"], row["DisplayName"])
    metadata = {}
    for row in read_csv(official / "validation-images-with-rotation.csv"):
        metadata[row["ImageID"]] = row
    boxes = defaultdict(list)
    box_labels = defaultdict(set)
    for row in read_csv(official / "validation-annotations-bbox.csv"):
        boxes[row["ImageID"]].append(row)
        box_labels[row["ImageID"]].add(row["LabelName"])
    human = defaultdict(list)
    human_positive = defaultdict(set)
    for row in read_csv(official / "validation-annotations-human-imagelabels.csv"):
        human[row["ImageID"]].append(row)
        if positive_confidence(row["Confidence"]):
            human_positive[row["ImageID"]].add(row["LabelName"])
    machine = defaultdict(list)
    for row in read_csv(official / "validation-annotations-machine-imagelabels.csv"):
        machine[row["ImageID"]].append(row)
    eligible = sorted(
        image_id for image_id in metadata
        if box_labels[image_id] and human_positive[image_id]
    )
    return names, boxable, metadata, boxes, box_labels, human, human_positive, machine, eligible


def write_selection(names, boxable, metadata, boxes, box_labels, human, human_positive, machine, eligible):
    selected, reasons, selected_counts, eligible_counts = select_images(
        eligible, box_labels, human_positive, boxable)
    reports = DATA / "reports" / SPLIT
    reports.mkdir(parents=True, exist_ok=True)
    metadata_dir = DATA / "metadata" / SPLIT
    metadata_dir.mkdir(parents=True, exist_ok=True)
    (metadata_dir / "selected_ids.txt").write_text(
        "".join(f"{SPLIT}/{image_id}\n" for image_id in selected), encoding="utf-8")
    coverage_rows = []
    shortfall_rows = []
    for label in sorted(boxable, key=lambda item: names.get(item, item).lower()):
        eligible_count = eligible_counts.get(label, 0)
        selected_count = selected_counts.get(label, 0)
        if selected_count >= TARGET_PER_CLASS:
            reason = "met_target"
        elif eligible_count < TARGET_PER_CLASS:
            reason = "fewer_than_16_eligible"
        else:
            reason = "selection_cap_reached"
        row = {
            "class_id": label,
            "display_name": names.get(label, ""),
            "eligible_images": eligible_count,
            "selected_images": selected_count,
            "target": TARGET_PER_CLASS,
            "shortfall": max(0, TARGET_PER_CLASS - selected_count),
            "reason": reason,
        }
        coverage_rows.append(row)
        if reason != "met_target":
            shortfall_rows.append(row)
    write_csv(reports / "category_coverage.csv", list(coverage_rows[0]), coverage_rows)
    write_csv(
        reports / "class_shortfall.csv",
        ["class_id", "display_name", "eligible_images", "selected_images", "target", "shortfall", "reason"],
        shortfall_rows)
    human_counts = defaultdict(int)
    for image_id in selected:
        for label in human_positive[image_id]:
            human_counts[label] += 1
    human_rows = [
        {"class_id": label, "display_name": names.get(label, ""), "selected_images": human_counts[label]}
        for label in sorted(human_counts, key=lambda item: (-human_counts[item], item))
    ]
    write_csv(reports / "human_label_coverage.csv", ["class_id", "display_name", "selected_images"], human_rows)
    subset = DATA / "annotations" / SPLIT / "subset"
    selected_set = set(selected)
    write_csv(
        subset / "image-metadata.csv",
        list(next(iter(metadata.values()))),
        [metadata[image_id] for image_id in selected if image_id in metadata])
    box_fields = list(next(iter(boxes.values()))[0])
    write_csv(subset / "boxes.csv", box_fields, [row for image_id in selected for row in boxes[image_id]])
    human_fields = list(next(iter(human.values()))[0])
    write_csv(subset / "human-imagelabels.csv", human_fields, [row for image_id in selected for row in human[image_id]])
    machine_fields = list(next(iter(machine.values()))[0])
    write_csv(
        subset / "machine-imagelabels.csv",
        machine_fields,
        [row for image_id in selected for row in machine.get(image_id, ())])
    stage_counts = defaultdict(int)
    for reason in reasons.values():
        stage_counts[reason["stage"]] += 1
    selection = {
        "schema_version": SCHEMA_VERSION,
        "dataset": "open-images-v7",
        "split": SPLIT,
        "strategy": (
            "Eligible validation images need official metadata, at least one bounding box, "
            "and at least one human-verified positive label. Boxable classes are ordered by "
            "eligible frequency ascending, then class ID. Images are added in Image ID order "
            "until each class has 16 selected images or 10000 images are selected. Remaining "
            "slots maximize newly covered human-verified positive labels, ties broken by Image ID. "
            "A final ID-order fill is used only after no remaining image adds a new label."
        ),
        "eligible_images": len(eligible),
        "selected_images": len(selected),
        "target_images": TARGET_IMAGES,
        "target_per_class": TARGET_PER_CLASS,
        "stage_counts": dict(stage_counts),
        "classes_below_target": len(shortfall_rows),
        "reasons": reasons,
    }
    (metadata_dir / "selection.json").write_text(json.dumps({
        key: value for key, value in selection.items() if key != "reasons"
    }, indent=2), encoding="utf-8")
    (metadata_dir / "selection_reasons.json").write_text(json.dumps(reasons, indent=2), encoding="utf-8")
    return selected, reasons, selection


def write_schema():
    schema = {
        "schema_version": SCHEMA_VERSION,
        "dataset": "open-images",
        "version": "v7",
        "prepared_splits": [SPLIT],
        "reserved_splits": ["train", "test"],
        "layout": {
            "images": "images/{split}/{image_id}.jpg",
            "official_annotations": "annotations/{split}/official/",
            "subset_annotations": "annotations/{split}/subset/",
            "shared_class_tables": "metadata/shared/",
            "image_records": "metadata/{split}/images.jsonl",
            "reports": "reports/{split}/",
        },
        "image_record": {
            "license_verified": "false until a separate review checks the recorded license",
            "labels.human": "rows from the human-verified image-label table",
            "labels.machine": "rows from the machine-generated image-label table",
            "annotations.boxes": "rows from the official box table, with that table's own columns",
            "official_metadata": "the complete source metadata row",
        },
    }
    path = DATA / "metadata" / "schema.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(schema, indent=2), encoding="utf-8")


def compile_records(selected, reasons, metadata, boxes, human, machine, results):
    lines = []
    for image_id in selected:
        result = results.get(image_id, {"status": "missing", "error": "no download result"})
        official = metadata[image_id]
        record = {
            "schema_version": SCHEMA_VERSION,
            "dataset": "open-images-v7",
            "split": SPLIT,
            "image_id": image_id,
            "selection": reasons.get(image_id, {}),
            "license_verified": False,
            "license_review_status": "not_reviewed",
            "official_metadata": official,
            "labels": {"human": human.get(image_id, []), "machine": machine.get(image_id, [])},
            "annotations": {"boxes": boxes.get(image_id, [])},
            "file": {
                "relative_path": result.get("relative_path", ""),
                "bytes": result.get("bytes", 0),
                "sha256": result.get("sha256", ""),
                "md5_hex": result.get("md5_hex", ""),
                "md5_base64": result.get("md5_base64", ""),
                "official_original_md5": official.get("OriginalMD5", ""),
                "md5_matches_official_original": bool(result.get("md5_matches_official_original", False)),
                "official_md5_status": result.get("official_md5_status", ""),
                "etag_matches_file_md5": result.get("etag_matches_file_md5", False),
                "jpeg_valid": result.get("status") == "valid",
                "width": result.get("width"),
                "height": result.get("height"),
                "cvdf_bucket": CVDF_BUCKET,
                "cvdf_key": f"{SPLIT}/{image_id}.jpg",
            },
            "download_status": result.get("status", "missing"),
            "download_error": result.get("error", ""),
        }
        lines.append(json.dumps(record, ensure_ascii=False))
    destination = DATA / "metadata" / SPLIT / "images.jsonl"
    destination.write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_final_reports(selected, metadata, results):
    reports = DATA / "reports" / SPLIT
    valid = [row for row in results.values() if row.get("status") == "valid"]
    corrupt = [row for row in results.values() if row.get("status") == "corrupt"]
    missing = [image_id for image_id in selected if results.get(image_id, {}).get("status") != "valid"]
    sha_groups = defaultdict(list)
    original_groups = defaultdict(list)
    for row in valid:
        sha_groups[row["sha256"]].append(row["image_id"])
        official = metadata[row["image_id"]].get("OriginalMD5", "")
        if official:
            original_groups[official].append(row["image_id"])
    duplicate_files = {key: value for key, value in sha_groups.items() if len(value) > 1}
    duplicate_originals = {key: value for key, value in original_groups.items() if len(value) > 1}
    license_counts = defaultdict(int)
    missing_license = missing_author = missing_title = 0
    for image_id in selected:
        row = metadata[image_id]
        license_url = (row.get("License") or "").strip()
        if license_url:
            license_counts[license_url] += 1
        else:
            missing_license += 1
        if not (row.get("Author") or "").strip():
            missing_author += 1
        if not (row.get("Title") or "").strip():
            missing_title += 1
    disk_bytes, disk_files = directory_size(DATA)
    md5_match = sum(1 for row in valid if row.get("md5_matches_official_original"))
    validation = {
        "dataset": "open-images-v7",
        "split": SPLIT,
        "selected_images": len(selected),
        "downloaded_files": len(valid) + len(corrupt),
        "valid_images": len(valid),
        "corrupted_or_incomplete_images": len(corrupt),
        "download_errors": len([row for row in results.values() if row.get("status") == "error"]),
        "missing_or_failed_images": len([image_id for image_id in selected if results.get(image_id, {}).get("status") in (None, "missing", "error") or image_id not in results]),
        "duplicate_file_groups": len(duplicate_files),
        "duplicate_file_images": sum(len(value) for value in duplicate_files.values()),
        "duplicate_official_md5_groups": len(duplicate_originals),
        "duplicate_official_md5_images": sum(len(value) for value in duplicate_originals.values()),
        "official_original_md5_matches": md5_match,
        "official_original_md5_mismatches": sum(1 for row in valid if row.get("official_md5_status") == "mismatch"),
        "official_original_md5_missing": sum(1 for row in valid if row.get("official_md5_status") == "missing"),
        "cvdf_etag_matches": sum(1 for row in valid if row.get("etag_matches_file_md5")),
        "official_original_md5_note": (
            "OriginalMD5 is the checksum of the Flickr original published in the Open Images metadata. "
            "CVDF serves those images rescaled to at most 1024 pixels on the long side, so a mismatch "
            "with the downloaded file is recorded separately from JPEG corruption. Transfer integrity "
            "uses the CVDF ETag, which is the MD5 of the hosted object."
        ),
        "annotations_complete": all(
            (DATA / "annotations" / SPLIT / "subset" / name).exists()
            for name in ("image-metadata.csv", "boxes.csv", "human-imagelabels.csv", "machine-imagelabels.csv")
        ) and len(valid) == len(selected),
        "disk_bytes": disk_bytes,
        "disk_files": disk_files,
        "free_bytes_after": free_bytes(),
        "unusable_ids": missing,
    }
    licensing = {
        "images": len(selected),
        "license_verified_true": 0,
        "license_verified_false": len(selected),
        "recorded_license_counts": dict(sorted(license_counts.items())),
        "missing_license_url": missing_license,
        "missing_author": missing_author,
        "missing_title": missing_title,
        "requires_further_license_review": len(selected),
        "note": (
            "License, author, title, and source URL values are copied from the official metadata. "
            "license_verified is false for every image because those values have not been checked "
            "against the live license or creator page. A recorded CC license is not a completed review "
            "and is not a commercial-use clearance."
        ),
    }
    (reports / "validation_report.json").write_text(json.dumps(validation, indent=2), encoding="utf-8")
    (reports / "licensing_report.json").write_text(json.dumps(licensing, indent=2), encoding="utf-8")
    (reports / "duplicate_files.json").write_text(json.dumps(duplicate_files, indent=2), encoding="utf-8")
    (reports / "duplicate_official_md5.json").write_text(json.dumps(duplicate_originals, indent=2), encoding="utf-8")
    return validation, licensing


def main():
    DATA.mkdir(parents=True, exist_ok=True)
    write_schema()
    with requests.Session() as session:
        checksums = {}
        for relative, url in SOURCES.items():
            path = download_table(session, relative, url)
            checksums[relative] = {"url": url, "bytes": path.stat().st_size, "sha256": sha256_file(path)}
    (DATA / "metadata" / "source_checksums.json").write_text(json.dumps(checksums, indent=2), encoding="utf-8")
    log("reading annotations")
    names, boxable, metadata, boxes, box_labels, human, human_positive, machine, eligible = build_records()
    if len(boxable) < 500:
        raise RuntimeError(f"Expected about 600 boxable classes, found {len(boxable)}")
    selected, reasons, selection = write_selection(
        names, boxable, metadata, boxes, box_labels, human, human_positive, machine, eligible)
    log(f"selected {len(selected)} images from {len(eligible)} eligible; classes below 16: {selection['classes_below_target']}")
    available = free_bytes()
    log(f"free bytes before images: {available}")
    if available < MIN_FREE_BYTES:
        stop = {
            "stopped": True,
            "reason": "free disk space is below 8 GB",
            "free_bytes": available,
            "minimum_free_bytes": MIN_FREE_BYTES,
        }
        (DATA / "reports" / SPLIT / "download_stopped.json").write_text(json.dumps(stop, indent=2), encoding="utf-8")
        log("stopped before image download because free space is below 8 GB")
        return 2
    state_path = DATA / "metadata" / SPLIT / "download_state.jsonl"
    results = load_previous_results(state_path)
    pending = []
    for image_id in selected:
        previous = results.get(image_id)
        image_path = DATA / "images" / SPLIT / f"{image_id}.jpg"
        if previous and previous.get("status") == "valid" and image_path.exists() and image_path.stat().st_size == previous.get("bytes"):
            continue
        pending.append(image_id)
    log(f"images to download: {len(pending)}")
    lock = threading.Lock()
    completed = len(selected) - len(pending)
    state_handle = state_path.open("a", encoding="utf-8")
    try:
        with ThreadPoolExecutor(max_workers=WORKERS) as executor:
            futures = {
                executor.submit(download_one_image, image_id, metadata[image_id].get("OriginalMD5", "")): image_id
                for image_id in pending
            }
            for future in as_completed(futures):
                image_id = futures[future]
                try:
                    result = future.result()
                except OSError as exc:
                    if exc.errno == 28:
                        executor.shutdown(wait=False, cancel_futures=True)
                        stop = {"stopped": True, "reason": "disk filled during download", "free_bytes": free_bytes()}
                        (DATA / "reports" / SPLIT / "download_stopped.json").write_text(json.dumps(stop, indent=2), encoding="utf-8")
                        log("stopped because the disk filled")
                        return 2
                    result = {"image_id": image_id, "status": "error", "error": str(exc)}
                results[image_id] = result
                with lock:
                    state_handle.write(json.dumps(result) + "\n")
                    state_handle.flush()
                    completed += 1
                    if completed % 100 == 0 or completed == len(selected):
                        log(f"images processed {completed}/{len(selected)}")
    finally:
        state_handle.close()
    compile_records(selected, reasons, metadata, boxes, human, machine, results)
    validation, licensing = write_final_reports(selected, metadata, results)
    log(json.dumps({"valid_images": validation["valid_images"], "disk_bytes": validation["disk_bytes"], "license_verified_false": licensing["license_verified_false"]}))
    return 0 if validation["valid_images"] == len(selected) else 1


if __name__ == "__main__":
    sys.exit(main())
