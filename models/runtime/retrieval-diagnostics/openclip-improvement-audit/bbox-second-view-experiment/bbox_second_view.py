"""Isolated second-view search. Does not modify production, the index, or judgments.

Entry point: search_full_image() and main(). Not mounted on the server.
One OpenCLIP ViT-B/32 load. Crops stay in memory.
"""
from __future__ import annotations

import csv
import importlib.util
import json
import os
import time
from pathlib import Path

os.environ["CUDA_VISIBLE_DEVICES"] = ""

import psutil
from PIL import Image

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "site" / "index.html").is_file() and (p / "models" / "openclip_local.py").is_file())
IMAGES = ROOT / "data" / "open_images" / "images" / "validation"
JSONL = ROOT / "data" / "local-clip" / "openclip-vit-b32-laion2b" / "full" / "images.jsonl"
BENCH = ROOT / "models" / "runtime" / "retrieval-benchmark"
OUT = Path(__file__).resolve().parent
FAST = (ROOT / "models" / "runtime" / "retrieval-diagnostics" / "candidate-aware-latency-optimization"
        / "candidate_aware_fast.py")

# Whole words that count as an animal subject. SPECIES from the ranker is added at runtime.
# Generic words such as animal, mammal, fauna, pet, and wildlife are intentionally absent.
ANIMAL_EXTRA = frozenset({
    "seal", "otter", "whale", "dolphin", "owl", "penguin", "spider", "butterfly",
    "insect", "fish", "hawk", "falcon", "parrot", "cockatoo", "eagle", "duck",
    "goose", "swan", "shark", "frog", "snake", "turtle", "crab", "bee", "moth",
    "kitten", "puppy", "monarch", "cockatoo",
})
PROTECTED = frozenset({
    "4457e2f6152a5fa9",
    "05982979d60a5646", "1ff71d48170ab844", "0486a16c2b463778",
    "1b56e5dffa79e57b", "152ea862ba79b4ca", "212634d705f533da",
    "0ec0403ce2dee348", "61d4fcd5661df03e", "52091ae4e804074f",
    "1fc9826e638207d3", "1a9d316941c8d16c", "0f25b5278659caae",
    "5cf29a3ca4f13e3d", "41159b18bb637e90", "2531bcca5953b20b",
    "ceac95972a28c2a7", "067eb13172088c35",
    "1888aa8f2a6fc780",
    "0451aa5cf163feab",
    "97a3ed5545a63255", "1e868895fdbc938d", "1da59662fc078356",
})
GATE_QUERIES = ("dog-small", "cat-small", "elephant-plate", "sea-lion")


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def animal_vocabulary(search):
    return set(search.SPECIES) | set(ANIMAL_EXTRA)


def words_of(search, label):
    return search._label_words([label])


def is_animal_label(search, label, vocabulary):
    return bool(words_of(search, label) & vocabulary)


def flag_present(box, key):
    return key in box and box[key] is not None and str(box[key]).strip() != ""


def flag_off(box, key):
    if not flag_present(box, key):
        return False
    return str(box[key]).strip().lower() in {"0", "0.0", "false"}


def box_area(box):
    try:
        left, top, right, bottom = (float(box[key]) for key in ("XMin", "YMin", "XMax", "YMax"))
    except (KeyError, TypeError, ValueError):
        return None
    if not all(0.0 <= value <= 1.0 for value in (left, top, right, bottom)):
        return None
    area = (right - left) * (bottom - top)
    if area <= 0:
        return None
    return area


def load_annotations():
    """Read boxes already stored on the index metadata. Does not write the file."""
    boxes = {}
    with JSONL.open(encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            row = json.loads(line)
            image_id = row.get("image_id")
            parsed = []
            for box in row.get("boxes") or []:
                if not isinstance(box, dict):
                    continue
                name = box.get("DisplayName")
                area = box_area(box)
                if not isinstance(name, str) or not name or area is None:
                    continue
                parsed.append({
                    "name": name,
                    "area": area,
                    "XMin": float(box["XMin"]),
                    "YMin": float(box["YMin"]),
                    "XMax": float(box["XMax"]),
                    "YMax": float(box["YMax"]),
                    "IsDepiction": box.get("IsDepiction"),
                    "IsGroupOf": box.get("IsGroupOf"),
                    "IsInside": box.get("IsInside"),
                })
            boxes[image_id] = parsed
    return boxes


def choose_box(search, boxes, displayed_items):
    """Return the gate decision. At most one box. No 1%–35% area window."""
    vocabulary = animal_vocabulary(search)
    rejected = []
    shown = []
    for item in displayed_items:
        for label in item.get("labels") or []:
            if is_animal_label(search, label, vocabulary):
                shown.append(label)
    if shown:
        return {
            "use_second_view": False,
            "reason": "full_frame_already_shows_animal",
            "shown_animal_labels": sorted(set(shown)),
            "selected": None,
            "rejected": rejected,
        }
    real = []
    for box in boxes:
        if not is_animal_label(search, box["name"], vocabulary):
            continue
        if not flag_present(box, "IsDepiction") or not flag_present(box, "IsGroupOf") or not flag_present(box, "IsInside"):
            rejected.append({**_public_box(box), "reason": "flags_missing"})
            continue
        if not flag_off(box, "IsDepiction"):
            rejected.append({**_public_box(box), "reason": "depiction"})
            continue
        if not flag_off(box, "IsGroupOf"):
            rejected.append({**_public_box(box), "reason": "group"})
            continue
        if not flag_off(box, "IsInside"):
            rejected.append({**_public_box(box), "reason": "inside"})
            continue
        covered = False
        for item in displayed_items:
            for label in item.get("labels") or []:
                if words_of(search, box["name"]) <= words_of(search, label):
                    covered = True
        if covered:
            rejected.append({**_public_box(box), "reason": "label_already_displayed"})
            continue
        real.append(box)
    names = {box["name"].strip().lower() for box in real}
    if not names:
        return {
            "use_second_view": False,
            "reason": "no_eligible_real_animal_box",
            "shown_animal_labels": [],
            "selected": None,
            "rejected": rejected,
        }
    if len(names) > 1:
        return {
            "use_second_view": False,
            "reason": "multiple_animal_labels",
            "shown_animal_labels": [],
            "selected": None,
            "rejected": rejected,
            "candidate_labels": sorted(names),
        }
    chosen = max(real, key=lambda box: (box["area"], box["name"]))
    return {
        "use_second_view": True,
        "reason": "single_real_animal_box_missed_by_full_frame",
        "shown_animal_labels": [],
        "selected": _public_box(chosen),
        "rejected": rejected,
    }


def _public_box(box):
    return {
        "name": box["name"],
        "area": round(box["area"], 6),
        "XMin": box["XMin"],
        "YMin": box["YMin"],
        "XMax": box["XMax"],
        "YMax": box["YMax"],
        "IsDepiction": box.get("IsDepiction"),
        "IsGroupOf": box.get("IsGroupOf"),
        "IsInside": box.get("IsInside"),
    }


def crop_image(image_id, box):
    with Image.open(IMAGES / f"{image_id}.jpg") as image:
        rgb = image.convert("RGB")
        width, height = rgb.size
    x0 = max(0, min(width - 1, int(round(box["XMin"] * width))))
    y0 = max(0, min(height - 1, int(round(box["YMin"] * height))))
    x1 = max(x0 + 1, min(width, int(round(box["XMax"] * width))))
    y1 = max(y0 + 1, min(height, int(round(box["YMax"] * height))))
    if x1 - x0 < 2 or y1 - y0 < 2:
        return None
    crop = rgb.crop((x0, y0, x1, y1))
    return crop, [x0, y0, x1, y1], [width, height]


def ids_of(items):
    return [item["image_id"] for item in items]


def dedupe(items):
    chosen = []
    seen = set()
    for item in items:
        if item["image_id"] in seen:
            continue
        seen.add(item["image_id"])
        chosen.append(item)
    return chosen


def pack_results(items, full_scores, crop_scores):
    rows = []
    for item in items:
        image_id = item["image_id"]
        rows.append({
            "image_id": image_id,
            "labels": list(item.get("labels") or []),
            "full_frame_similarity": full_scores.get(image_id),
            "crop_similarity": crop_scores.get(image_id),
            "display_score": round(float(item["score"]), 4),
        })
    return rows


def percentile(values, fraction):
    ordered = sorted(values)
    if not ordered:
        return None
    index = max(0, min(len(ordered) - 1, int(round(fraction * (len(ordered) - 1)))))
    return ordered[index]


def pack_times(values):
    if not values:
        return {"n": 0, "mean_seconds": None, "p95_seconds": None}
    return {
        "n": len(values),
        "mean_seconds": round(sum(values) / len(values), 4),
        "p95_seconds": round(percentile(values, 0.95), 4),
    }


def load_judgments():
    table = {}
    with (BENCH / "manual-judgments.csv").open(encoding="utf-8", newline="") as handle:
        for record in csv.DictReader(handle):
            if record.get("image_id"):
                table[(record["query_id"], record["image_id"])] = record["judgment"]
    viewed_path = ROOT / "models" / "runtime" / "retrieval-diagnostics" / "_score_viewed.py"
    namespace = {}
    exec(viewed_path.read_text(encoding="utf-8").split("\ntable = {}")[0], namespace)
    for key, mark in namespace["VIEWED"].items():
        table.setdefault(key, mark)
    for key, mark in {
        ("dog-clear", "1bed833e2c31bbb4"): "relevant",
        ("dog-clear", "21d69ab3243987f2"): "relevant",
        ("dog-clear", "7dde7e31b8b71bfd"): "relevant",
        ("penguin", "2285e2bc33ba20f5"): "relevant",
        ("penguin", "603e9c69b38bc96c"): "relevant",
        ("train", "2f3269b85abf9486"): "relevant",
        ("bag", "19543c00b7ec8dfe"): "relevant",
    }.items():
        table.setdefault(key, mark)
    return table


def marks_for(table, query_id, image_ids):
    return [table.get((query_id, image_id)) for image_id in image_ids]


def metric_block(rows, key):
    p1, p3, mrr = [], [], []
    relevant = irrelevant = partial = uncertain = unjudged = 0
    empty = 0
    for row in rows:
        found = row[key]
        if not found:
            empty += 1
            continue
        p1.append(1 if found[0] == "relevant" else 0)
        p3.append(sum(mark == "relevant" for mark in found) / len(found))
        rank = next((index for index, mark in enumerate(found, start=1) if mark == "relevant"), None)
        mrr.append(0 if rank is None else 1 / rank)
        relevant += sum(mark == "relevant" for mark in found)
        irrelevant += sum(mark == "irrelevant" for mark in found)
        partial += sum(mark == "partially_relevant" for mark in found)
        uncertain += sum(mark == "uncertain" for mark in found)
        unjudged += sum(mark is None for mark in found)
    return {
        "queries": len(rows),
        "queries_with_results": len(p1),
        "empty_results": empty,
        "precision_at_1": round(sum(p1) / len(p1), 4) if p1 else None,
        "precision_at_3": round(sum(p3) / len(p3), 4) if p3 else None,
        "mrr": round(sum(mrr) / len(mrr), 4) if mrr else None,
        "relevant": relevant,
        "irrelevant": irrelevant,
        "partially_relevant": partial,
        "uncertain": uncertain,
        "unjudged": unjudged,
    }


def movement(base_ids, base_marks, new_ids, new_marks):
    base = set(base_ids)
    gained = [image_id for image_id, mark in zip(new_ids, new_marks)
              if mark == "relevant" and image_id not in base]
    lost = [image_id for image_id, mark in zip(base_ids, base_marks)
            if mark == "relevant" and image_id not in set(new_ids)]
    new_fp = [image_id for image_id, mark in zip(new_ids, new_marks)
              if mark == "irrelevant" and image_id not in base]
    removed_fp = [image_id for image_id, mark in zip(base_ids, base_marks)
                  if mark == "irrelevant" and image_id not in set(new_ids)]
    unjudged = [image_id for image_id, mark in zip(new_ids, new_marks)
                if mark is None and image_id not in base]
    return gained, lost, new_fp, removed_fp, unjudged


def rank_image(search, selector, rgb, mode):
    vector = search.encode_image(rgb)
    candidates, reference, vectors = search._nearest(vector, mode)
    production = search._diversify(
        search._rerank_by_subject(vector, candidates, vectors, reference), 3, vectors)
    selected, info = selector.rerank(search, vector, candidates, vectors, reference)
    aware = search._diversify(selected, 3, vectors)
    full_scores = {item["image_id"]: round(float(item["score"]), 4) for item in candidates}
    return vector, candidates, production, aware, info, full_scores


def main():
    available = psutil.virtual_memory().available
    if available < 2.5 * 1024 ** 3:
        raise SystemExit(f"stop_low_ram available_bytes={available}")
    process = psutil.Process()
    rss_before = process.memory_info().rss
    search = load("openclip_local_bbox_view", ROOT / "models" / "openclip_local.py")
    selector = load("candidate_aware_fast_bbox_view", FAST)
    bench = load("benchmark_regions_bbox_view", BENCH / "run_benchmark.py")
    region_boxes = {query_id: box for query_id, _image_id, _category, _origin, box in bench.REGIONS}
    annotations = load_annotations()
    judgments = load_judgments()
    saved = [json.loads(line) for line in (BENCH / "retrieval-results.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    if len(saved) != 112:
        raise SystemExit(f"expected 112 queries, found {len(saved)}")
    peak = rss_before
    lowest_available = available
    rows = []
    times = {scenario: {"production": [], "selector": [], "experiment": []}
             for scenario in ("full-image", "region", "text")}
    for index, row in enumerate(saved):
        if psutil.virtual_memory().available < 1.2 * 1024 ** 3:
            raise SystemExit(f"stop_memory_pressure query={row['query_id']}")
        scenario = row["scenario"]
        query_id = row["query_id"]
        started = time.perf_counter()
        gate = None
        crop_meta = None
        crop_scores = {}
        if scenario == "text":
            envelope = search.search_text(row["query_text"], top_k=3)
            production = aware = experiment = envelope["results"]
            info = {"reason": "text_uses_production"}
            full_scores = {item["image_id"]: item.get("score") for item in production}
        else:
            image_id = row["source_image_id"]
            if scenario == "region":
                box = region_boxes[query_id]
                cropped = crop_image(image_id, {
                    "XMin": box[0], "YMin": box[1], "XMax": box[2], "YMax": box[3],
                })
                if cropped is None:
                    raise SystemExit(f"region crop failed {query_id}")
                rgb = cropped[0]
            else:
                with Image.open(IMAGES / f"{image_id}.jpg") as image:
                    rgb = image.convert("RGB")
                    rgb.load()
            _vector, _candidates, production, aware, info, full_scores = rank_image(
                search, selector, rgb, "region" if scenario == "region" else "image")
            experiment = aware
            if scenario == "full-image":
                gate = choose_box(search, annotations.get(image_id, []), aware)
                if gate["use_second_view"]:
                    cropped = crop_image(image_id, gate["selected"])
                    if cropped is None:
                        gate = {**gate, "use_second_view": False, "reason": "crop_too_small"}
                    else:
                        crop, pixels, source_pixels = cropped
                        crop_meta = {
                            "pixels": pixels,
                            "source_pixels": source_pixels,
                            "width": pixels[2] - pixels[0],
                            "height": pixels[3] - pixels[1],
                        }
                        c_vector, c_candidates, _c_prod, c_aware, _c_info, _c_full = rank_image(
                            search, selector, crop, "image")
                        del c_vector
                        filtered = [item for item in c_aware if item["image_id"] != image_id]
                        filtered = dedupe(filtered)
                        crop_scores = {
                            item["image_id"]: round(float(item["score"]), 4) for item in c_candidates
                        }
                        if filtered:
                            experiment = filtered
                        else:
                            gate = {**gate, "use_second_view": False, "reason": "crop_returned_empty"}
            else:
                gate = {"use_second_view": False, "reason": "region_keeps_full_frame_selector",
                        "selected": None, "rejected": [], "shown_animal_labels": []}
        elapsed = time.perf_counter() - started
        peak = max(peak, process.memory_info().rss)
        lowest_available = min(lowest_available, psutil.virtual_memory().available)
        if index > 0 or scenario != "full-image":
            times[scenario]["experiment"].append(elapsed)
        prod_ids = ids_of(production)
        aware_ids = ids_of(aware)
        exp_ids = ids_of(experiment)
        saved_ids = ids_of(row.get("results") or [])
        prod_marks = marks_for(judgments, query_id, prod_ids)
        aware_marks = marks_for(judgments, query_id, aware_ids)
        exp_marks = marks_for(judgments, query_id, exp_ids)
        gained, lost, new_fp, removed_fp, unjudged = movement(aware_ids, aware_marks, exp_ids, exp_marks)
        gained_p, lost_p, new_fp_p, removed_fp_p, unjudged_p = movement(prod_ids, prod_marks, exp_ids, exp_marks)
        record = {
            "query_id": query_id,
            "scenario": scenario,
            "source_image_id": row.get("source_image_id"),
            "production_ids": prod_ids,
            "selector_ids": aware_ids,
            "experiment_ids": exp_ids,
            "production_marks": prod_marks,
            "selector_marks": aware_marks,
            "experiment_marks": exp_marks,
            "saved_production_match": prod_ids == saved_ids,
            "selector_reason": info.get("reason") if isinstance(info, dict) else None,
            "gate": gate,
            "crop": crop_meta,
            "seconds": round(elapsed, 4),
            "full_frame_results": pack_results(aware, full_scores, {}),
            "experiment_results": pack_results(experiment, full_scores, crop_scores),
            "relevant_gained_vs_selector": gained,
            "relevant_lost_vs_selector": lost,
            "new_false_positives_vs_selector": new_fp,
            "false_positives_removed_vs_selector": removed_fp,
            "unjudged_new_vs_selector": unjudged,
            "relevant_gained_vs_production": gained_p,
            "relevant_lost_vs_production": lost_p,
            "new_false_positives_vs_production": new_fp_p,
            "false_positives_removed_vs_production": removed_fp_p,
            "unjudged_new_vs_production": unjudged_p,
            "protected_lost_vs_selector": sorted(
                image_id for image_id in aware_ids if image_id in PROTECTED and image_id not in exp_ids),
        }
        rows.append(record)
        print(query_id, "crop" if gate and gate.get("use_second_view") else "frame", exp_ids, flush=True)
    prepared = []
    for record in rows:
        prepared.append({
            **record,
            "production_marks": record["production_marks"],
            "selector_marks": record["selector_marks"],
            "experiment_marks": record["experiment_marks"],
        })
    metrics = {}
    for scenario in ("full-image", "region", "text"):
        subset = [row for row in prepared if row["scenario"] == scenario]
        metrics[scenario] = {
            "production": metric_block(subset, "production_marks"),
            "selector": metric_block(subset, "selector_marks"),
            "experiment": metric_block(subset, "experiment_marks"),
        }
    image_rows = [row for row in rows if row["scenario"] != "text"]
    summary = {
        "queries": len(rows),
        "second_views": [
            {
                "query_id": row["query_id"],
                "source_image_id": row["source_image_id"],
                "reason": row["gate"]["reason"],
                "box": row["gate"].get("selected"),
                "crop": row["crop"],
                "full_frame_ids": row["selector_ids"],
                "crop_ids": row["experiment_ids"],
                "experiment_results": row["experiment_results"],
                "marks": row["experiment_marks"],
                "unjudged": row["unjudged_new_vs_selector"],
            }
            for row in rows if row.get("gate") and row["gate"].get("use_second_view")
        ],
        "metrics": metrics,
        "latency_warm": {scenario: {name: pack_times(values) for name, values in arms.items()}
                         for scenario, arms in times.items()},
        "memory": {
            "rss_before_bytes": rss_before,
            "rss_peak_bytes": peak,
            "lowest_available_bytes": lowest_available,
        },
        "production_id_mismatches_vs_saved": [
            row["query_id"] for row in rows if row["scenario"] != "text" and not row["saved_production_match"]
        ],
        "protected_lost": [
            {"query_id": row["query_id"], "ids": row["protected_lost_vs_selector"]}
            for row in image_rows if row["protected_lost_vs_selector"]
        ],
        "relevant_gained_vs_selector": sum(len(row["relevant_gained_vs_selector"]) for row in image_rows),
        "relevant_lost_vs_selector": sum(len(row["relevant_lost_vs_selector"]) for row in image_rows),
        "new_false_positives_vs_selector": sum(len(row["new_false_positives_vs_selector"]) for row in image_rows),
        "false_positives_removed_vs_selector": sum(len(row["false_positives_removed_vs_selector"]) for row in image_rows),
        "unjudged_new_vs_selector": sum(len(row["unjudged_new_vs_selector"]) for row in image_rows),
        "relevant_gained_vs_production": sum(len(row["relevant_gained_vs_production"]) for row in image_rows),
        "relevant_lost_vs_production": sum(len(row["relevant_lost_vs_production"]) for row in image_rows),
        "new_false_positives_vs_production": sum(len(row["new_false_positives_vs_production"]) for row in image_rows),
        "false_positives_removed_vs_production": sum(len(row["false_positives_removed_vs_production"]) for row in image_rows),
        "changed_vs_selector": [row["query_id"] for row in rows if row["experiment_ids"] != row["selector_ids"]],
    }
    gate_report = []
    by_id = {row["query_id"]: row for row in rows}
    for query_id in GATE_QUERIES:
        item = by_id[query_id]
        gate_report.append({
            "query_id": query_id,
            "source_image_id": item["source_image_id"],
            "gate": item["gate"],
            "crop": item["crop"],
            "selector_ids": item["selector_ids"],
            "experiment_ids": item["experiment_ids"],
            "full_frame_results": item["full_frame_results"],
            "experiment_results": item["experiment_results"],
            "marks": item["experiment_marks"],
        })
    (OUT / "results.json").write_text(json.dumps({
        "summary": summary,
        "gate_tests": gate_report,
        "rows": rows,
    }, indent=2), encoding="utf-8")
    print("second_views", len(summary["second_views"]), "peak_mb", round(peak / 1048576, 1), flush=True)


if __name__ == "__main__":
    main()
