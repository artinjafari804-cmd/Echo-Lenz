"""Local YOLOE object masks for measured silhouette and frame-area comparisons."""
import os
import threading
from io import BytesIO
from pathlib import Path

import cv2
import numpy as np
import psutil
from PIL import Image, UnidentifiedImageError

WEIGHTS = Path(__file__).resolve().parent / "weights" / "yolo26n-seg.pt"
MAX_WEIGHT_BYTES = 30_000_000
# OpenCLIP is already resident during a search. 1.2 GiB still leaves room for this
# small CPU model; a 2.5 GiB floor refused to load it on this laptop.
MIN_FREE_BYTES = int(1.2 * 1024 ** 3)
MIN_CONFIDENCE = 0.25
MIN_AREA = 0.005
MAX_AREA = 0.98
CANVAS = 64
# One subject has to clear this floor. Two shared classes that both clear it
# are not scored, because neither class is selected over the other.
RELIABLE_CONFIDENCE = 0.5
# COCO names this checkpoint swaps on one bag. A dog is not in this set.
LUGGAGE_NAMES = frozenset({"backpack", "handbag", "suitcase"})
FISH_NAMES = frozenset({'fish', 'aquarium fish', 'goldfish', 'koi', 'roach', 'catfish', 'clown fish', 'trout', 'salmon', 'carp', 'tuna', 'blowfish', 'swordfish', 'flatfish'})
_LOCK = threading.Lock()
_MODEL = None
_LOAD_FAILED = False


def shape_similarity(left_mask, right_mask):
    """Scale-invariant mask IoU on a 64 by 64 canvas.

    Each mask is cropped to its own foreground and resized. Position and size
    are removed. Rotation is not removed, so a turned object can score lower.
    """
    left = _canvas(left_mask)
    right = _canvas(right_mask)
    if left is None or right is None:
        return None
    union = np.logical_or(left, right).sum()
    if union == 0:
        return None
    score = 100.0 * float(np.logical_and(left, right).sum()) / float(union)
    return round(max(0.0, min(100.0, score)), 1)


def size_similarity(left_fraction, right_fraction):
    """Compare object area divided by the full image area. Raw pixels are not used."""
    if not _fraction(left_fraction) or not _fraction(right_fraction):
        return None
    score = 100.0 * (1.0 - abs(left_fraction - right_fraction) / max(left_fraction, right_fraction))
    return round(max(0.0, min(100.0, score)), 1)


def foreground_mask(raw):
    """Extract a single contrasting foreground only on a nearly uniform border.

    This estimates a visible silhouette, not an object category. Crowded scenes,
    large background variation and competing foreground components are rejected.
    """
    image = _open_image(raw)
    image.thumbnail((384, 384), Image.Resampling.LANCZOS)
    rgb = np.asarray(image)
    height, width = rgb.shape[:2]
    if min(height, width) < 32:
        return None
    lab = cv2.cvtColor(rgb, cv2.COLOR_RGB2LAB).astype(np.float32)
    border = np.concatenate((lab[0], lab[-1], lab[:, 0], lab[:, -1]))
    background = np.median(border, axis=0)
    variation = np.linalg.norm(border - background, axis=1)
    if float(np.percentile(variation, 85)) > 22:
        return None
    distance = np.linalg.norm(lab - background, axis=2)
    candidate = (distance > 35).astype(np.uint8)
    candidate = cv2.morphologyEx(candidate, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    count, labels, stats, _ = cv2.connectedComponentsWithStats(candidate)
    areas = stats[1:, cv2.CC_STAT_AREA]
    if not len(areas) or areas.max() < height * width * .01:
        return None
    largest = int(areas.argmax()) + 1
    if float(areas.max()) / max(1, float(areas.sum())) < .85:
        return None
    x, y, box_width, box_height, area = stats[largest]
    if x <= 1 or y <= 1 or x + box_width >= width - 1 or y + box_height >= height - 1:
        return None
    if not .01 <= area / float(height * width) <= .72:
        return None
    mask = np.where(distance < 15, cv2.GC_BGD, cv2.GC_PR_BGD).astype(np.uint8)
    mask[labels == largest] = cv2.GC_PR_FGD
    interior = cv2.erode((labels == largest).astype(np.uint8), np.ones((3, 3), np.uint8)) > 0
    mask[interior & (distance > 50)] = cv2.GC_FGD
    if not np.any(mask == cv2.GC_FGD):
        return None
    cv2.grabCut(rgb, mask, None, np.zeros((1, 65)), np.zeros((1, 65)), 3, cv2.GC_INIT_WITH_MASK)
    binary = (mask == cv2.GC_FGD) | (mask == cv2.GC_PR_FGD)
    _, components, regions, _ = cv2.connectedComponentsWithStats(binary.astype(np.uint8))
    component_areas = regions[1:, cv2.CC_STAT_AREA]
    if not len(component_areas) or component_areas.max() / max(1, component_areas.sum()) < .9:
        return None
    binary = components == int(component_areas.argmax()) + 1
    if binary[0].any() or binary[-1].any() or binary[:, 0].any() or binary[:, -1].any():
        return None
    fraction = float(binary.mean())
    if not .01 <= fraction <= .72:
        return None
    return binary, fraction


def compare_foreground(left, right, similarity):
    """Require two usable silhouettes and independent visual agreement."""
    first, second = foreground_mask(left), foreground_mask(right)
    if first is None or second is None or similarity(left, right) < .60:
        return None
    return {'shape': shape_similarity(first[0], second[0]),
            'size': size_similarity(first[1], second[1]),
            'object_class': 'foreground', 'shape_reason': None, 'size_reason': None,
            'comparison_method': 'foreground_outline'}


def select_pair(query_instances, result_instances):
    """Pick one instance from each image, or nothing when the subject is not unique.

    The class must occur in both images. A class is a reliable subject when its
    strongest query instance is at or above the reliable floor. Exactly one
    reliable shared class is compared. Two or more are ambiguous and are not
    scored, so a person is not used in place of a bicycle. A weaker extra class
    does not compete. No class name is preferred.

    Within the chosen class, each image contributes its largest instance at the
    reliable floor or above. A dog is not compared with a car.

    If no class is shared, a backpack, handbag, or suitcase may be compared
    with either of the other two. Measured masks show this checkpoint giving
    those names to one bag. The fallback is not used when a real shared class
    exists, so a person in both photos is not replaced by the bags.
    """
    decision = _match(query_instances, result_instances)
    if decision[0] != "pair":
        return None
    return decision[1], decision[2]


def compare_instances(query_instances, result_instances):
    decision = _match(query_instances, result_instances)
    if decision[0] != "pair":
        detected = bool(query_instances) and bool(result_instances)
        if decision[0] == "ambiguous":
            reason = "ambiguous_object"
        else:
            reason = "no_shared_object" if detected else "object_not_detected"
        return {
            "shape": None,
            "size": None,
            "shape_reason": reason,
            "size_reason": reason,
            "object_class": None,
        }
    query, result = decision[1], decision[2]
    shape = shape_similarity(query["mask"], result["mask"])
    size = size_similarity(query["area_fraction"], result["area_fraction"])
    return {
        "shape": shape,
        "size": size,
        "shape_reason": None if shape is not None else "invalid_mask",
        "size_reason": None if size is not None else "object_not_detected",
        "object_class": query["class_name"],
    }


class LocalSegmenter:
    """One CPU segmentation model, reused for every image."""

    @property
    def model_name(self):
        path = str(getattr(_MODEL,'ckpt_path',''))
        return 'YOLOE-26s-seg · object vocabulary' if 'yoloe' in path else 'YOLO26n-seg'

    def instances(self, raw):
        image = _open_image(raw)
        model = _model()
        width, height = image.size
        with _LOCK:
            predicted = model.predict(
                image,
                device="cpu",
                verbose=False,
                conf=MIN_CONFIDENCE,
                imgsz=640,
                save=False,
            )
        if not predicted:
            return []
        return _read_instances(predicted[0], width, height)


def _model():
    global _MODEL, _LOAD_FAILED
    with _LOCK:
        if _MODEL is not None:
            return _MODEL
        if _LOAD_FAILED:
            raise RuntimeError("segmentation model is unavailable")
        if psutil.virtual_memory().available < MIN_FREE_BYTES:
            raise RuntimeError("not enough free memory for segmentation")
        general = WEIGHTS.parent / 'yoloe-26s-seg-pf.pt'
        selected = general if general.is_file() else WEIGHTS
        if not selected.is_file() or selected.stat().st_size > 100_000_000:
            _LOAD_FAILED = True
            raise RuntimeError("segmentation weights are missing")
        os.environ["CUDA_VISIBLE_DEVICES"] = ""
        from ultralytics import YOLO, YOLOE

        _MODEL = YOLOE(str(selected)) if selected == general else YOLO(str(selected))
        if selected == general:
            # Keep physical object classes from the trained vocabulary. Abstract
            # concepts (e.g. orbit/nature) otherwise suppress the actual subject.
            import torch
            base = YOLO(str(WEIGHTS))
            physical = set(base.names.values()) | FISH_NAMES
            del base
            ids = [key for key, name in _MODEL.names.items() if name in physical]
            names = {i: _MODEL.names[key] for i, key in enumerate(ids)}
            head = _MODEL.model.model[-1]
            for branch in ('lrpc', 'one2one_lrpc'):
                for layer in getattr(head, branch):
                    vocab = layer.vocab
                    vocab.weight = torch.nn.Parameter(vocab.weight[ids].detach().clone())
                    vocab.bias = torch.nn.Parameter(vocab.bias[ids].detach().clone())
                    if hasattr(vocab, 'out_features'): vocab.out_features = len(ids)
                    if hasattr(vocab, 'out_channels'): vocab.out_channels = len(ids)
            head.nc = len(ids)
            head.no = head.nc + head.reg_max * 4
            _MODEL.model.names = names
        return _MODEL


def _open_image(raw):
    try:
        image = Image.open(BytesIO(raw))
        image.load()
        return image.convert("RGB")
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise RuntimeError("invalid image") from exc


def _read_instances(result, width, height):
    masks = getattr(result, "masks", None)
    boxes = getattr(result, "boxes", None)
    if masks is None or boxes is None or masks.data is None:
        return []
    data = masks.data.detach().cpu().numpy() if hasattr(masks.data, "detach") else np.asarray(masks.data)
    classes = boxes.cls.detach().cpu().numpy()
    confidences = boxes.conf.detach().cpu().numpy()
    names = result.names if isinstance(result.names, dict) else {}
    found = []
    for mask, class_id, confidence in zip(data, classes, confidences):
        binary = np.asarray(mask) > 0.5
        if binary.shape != (height, width):
            binary = cv2.resize(binary.astype(np.uint8), (width, height), interpolation=cv2.INTER_NEAREST) > 0
        area = float(binary.sum()) / float(width * height)
        confidence = float(confidence)
        if confidence < MIN_CONFIDENCE or area < MIN_AREA or area > MAX_AREA:
            continue
        class_id = int(class_id)
        name = str(names.get(class_id, class_id))
        normalized = name.lower().replace('_', ' ').replace('(animal)', '').strip()
        if normalized in FISH_NAMES:
            name, class_id = 'fish', 1_000_000
        found.append(
            {
                "class_id": class_id,
                "class_name": name,
                "confidence": confidence,
                "area_fraction": area,
                "mask": binary,
            }
        )
    return found


def _canvas(mask):
    """Place the foreground in a square canvas without stretching its aspect ratio."""
    mask = np.asarray(mask, dtype=bool)
    if mask.ndim != 2:
        return None
    coordinates = np.argwhere(mask)
    if coordinates.shape[0] < 16:
        return None
    top, left = coordinates.min(axis=0)
    bottom, right = coordinates.max(axis=0) + 1
    crop = mask[top:bottom, left:right].astype(np.uint8)
    height, width = crop.shape
    scale = CANVAS / float(max(height, width))
    resized_width = max(1, int(round(width * scale)))
    resized_height = max(1, int(round(height * scale)))
    resized = cv2.resize(crop, (resized_width, resized_height), interpolation=cv2.INTER_NEAREST)
    canvas = np.zeros((CANVAS, CANVAS), dtype=bool)
    origin_y = (CANVAS - resized_height) // 2
    origin_x = (CANVAS - resized_width) // 2
    canvas[origin_y:origin_y + resized_height, origin_x:origin_x + resized_width] = resized > 0
    return canvas


def _fraction(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and 0 < float(value) <= 1


def _match(query_instances, result_instances):
    query_groups = _group(query_instances)
    result_groups = _group(result_instances)
    shared = set(query_groups) & set(result_groups)
    if shared:
        chosen = _subject_class(shared, query_groups)
        if chosen is None:
            return ("ambiguous",)
        return (
            "pair",
            _largest_reliable(query_groups[chosen]),
            _largest_reliable(result_groups[chosen]),
        )
    query_bags = _luggage(query_instances)
    result_bags = _luggage(result_instances)
    if query_bags and result_bags:
        return ("pair", _largest_reliable(query_bags), _largest_reliable(result_bags))
    return ("none",)


def _subject_class(shared, query_groups):
    """Return the only reliable shared class.

    Several reliable classes have no winner. One reliable class is kept even
    when another shared class is below the floor. A single weak class can still
    be compared. Several weak classes cannot.
    """
    confident = [
        class_id
        for class_id in shared
        if max(item["confidence"] for item in query_groups[class_id]) >= RELIABLE_CONFIDENCE
    ]
    if len(confident) == 1:
        return confident[0]
    if len(confident) > 1:
        return None
    if len(shared) == 1:
        return next(iter(shared))
    return None


def _largest_reliable(instances):
    """Use the largest mask that clears the confidence floor.

    A smaller, slightly more confident background object is not treated as the
    subject when a larger instance of the same class is also reliable. Equal
    areas keep the earlier instance.
    """
    confident = [item for item in instances if item["confidence"] >= RELIABLE_CONFIDENCE]
    return max(confident or list(instances), key=lambda item: item["area_fraction"])


def _luggage(instances):
    return [item for item in instances or [] if item.get("class_name") in LUGGAGE_NAMES]


def _group(instances):
    groups = {}
    for instance in instances or []:
        if "mask" not in instance or "class_id" not in instance:
            continue
        groups.setdefault(instance["class_id"], []).append(instance)
    return groups


def _best(instances):
    return _largest_reliable(instances)

