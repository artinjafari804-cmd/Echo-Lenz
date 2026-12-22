"""Optional mSightFlow instance segmentation for the experimental visual path.

Masks are decoded in memory into the same instance records used by the local
YOLO26n-seg model. The API key is read from the environment and is never
returned, logged, or written beside an image.
"""
import base64
import math
import os
from io import BytesIO

import numpy as np
import requests
from PIL import Image, UnidentifiedImageError

from local_segmentation import MAX_AREA, MIN_AREA, MIN_CONFIDENCE

ENDPOINT = "https://msightflow.ai/api/instance-segment/"
MODEL = "yolo11_seg_coco"
# The same 80 names, in the same order, as the COCO checkpoint used locally.
COCO_NAMES = (
    "person", "bicycle", "car", "motorcycle", "airplane", "bus", "train", "truck", "boat",
    "traffic light", "fire hydrant", "stop sign", "parking meter", "bench", "bird", "cat", "dog",
    "horse", "sheep", "cow", "elephant", "bear", "zebra", "giraffe", "backpack", "umbrella",
    "handbag", "tie", "suitcase", "frisbee", "skis", "snowboard", "sports ball", "kite",
    "baseball bat", "baseball glove", "skateboard", "surfboard", "tennis racket", "bottle",
    "wine glass", "cup", "fork", "knife", "spoon", "bowl", "banana", "apple", "sandwich",
    "orange", "broccoli", "carrot", "hot dog", "pizza", "donut", "cake", "chair", "couch",
    "potted plant", "bed", "dining table", "toilet", "tv", "laptop", "mouse", "remote",
    "keyboard", "cell phone", "microwave", "oven", "toaster", "sink", "refrigerator", "book",
    "clock", "vase", "scissors", "teddy bear", "hair drier", "toothbrush",
)


class MSightFlowSegmenter:
    """One remote call per image. A failure is returned to the caller and not retried."""

    def __init__(self, token=None, timeout=45, poster=None):
        self._token = token
        self.timeout = timeout
        self._poster = poster

    def instances(self, raw):
        if not isinstance(raw, (bytes, bytearray)) or not raw:
            raise RuntimeError("invalid image")
        token = self._token if self._token is not None else os.environ.get("MSIGHTFLOW_API_KEY", "")
        token = token.strip()
        if not token:
            raise RuntimeError("segmentation model is unavailable")
        image = _open_image(raw)
        poster = self._poster or requests.post
        try:
            response = poster(
                ENDPOINT,
                headers={"Authorization": "Bearer " + token},
                files={"file": ("image" + _suffix(raw), bytes(raw), _media_type(raw))},
                data={"model": MODEL},
                timeout=self.timeout,
                allow_redirects=False,
            )
        except requests.Timeout as exc:
            raise RuntimeError("segmentation timed out") from exc
        except requests.RequestException as exc:
            raise RuntimeError("segmentation inference failed") from exc
        return instances_from_response(response, image.size)


def instances_from_response(response, size):
    """Turn one API response into local instance records. Invalid masks are dropped."""
    status = getattr(response, "status_code", None)
    if status in {301, 302, 303, 307, 308}:
        raise RuntimeError("segmentation inference failed")
    if status in {401, 403}:
        raise RuntimeError("segmentation authentication failed")
    if status == 429:
        raise RuntimeError("segmentation quota exhausted")
    if status != 200:
        raise RuntimeError("segmentation inference failed")
    try:
        payload = response.json()
    except ValueError as exc:
        raise RuntimeError("segmentation inference failed") from exc
    if not isinstance(payload, dict) or payload.get("model") != MODEL or not isinstance(payload.get("objects"), list):
        raise RuntimeError("segmentation inference failed")
    width, height = size
    found = []
    for item in payload["objects"]:
        instance = _instance(item, width, height)
        if instance is not None:
            found.append(instance)
    return found


def _instance(item, width, height):
    if not isinstance(item, dict):
        return None
    identified = _class_id(item.get("label"))
    confidence = _confidence(item.get("confidence"))
    mask = _mask(item.get("mask"), width, height)
    if identified is None or confidence is None or mask is None:
        return None
    class_id, class_name = identified
    area = float(mask.sum()) / float(width * height)
    if area < MIN_AREA or area > MAX_AREA:
        return None
    return {
        "class_id": class_id,
        "class_name": class_name,
        "confidence": confidence,
        "area_fraction": area,
        "bbox": _bbox(item.get("bbox")),
        "mask": mask,
    }


def _class_id(label):
    if not isinstance(label, str):
        return None
    name = " ".join(label.strip().lower().split())
    try:
        return COCO_NAMES.index(name), name
    except ValueError:
        return None


def _confidence(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    number = float(value)
    if not math.isfinite(number) or number < MIN_CONFIDENCE or number > 1:
        return None
    return number


def _bbox(value):
    if not isinstance(value, (list, tuple)) or len(value) != 4:
        return None
    numbers = []
    for item in value:
        if isinstance(item, bool) or not isinstance(item, (int, float)):
            return None
        number = float(item)
        if not math.isfinite(number):
            return None
        numbers.append(number)
    return numbers


def _mask(encoded, width, height):
    if not isinstance(encoded, str) or not encoded:
        return None
    try:
        decoded = base64.b64decode(encoded, validate=True)
        image = Image.open(BytesIO(decoded))
        image.load()
    except (ValueError, UnidentifiedImageError, OSError):
        return None
    if image.format != "PNG" or image.mode != "L" or image.size != (width, height):
        return None
    values = np.asarray(image)
    if values.ndim != 2 or values.shape != (height, width):
        return None
    present = {int(value) for value in np.unique(values)}
    if not present or not present.issubset({0, 255}) or 255 not in present:
        return None
    return values == 255


def _open_image(raw):
    try:
        image = Image.open(BytesIO(bytes(raw)))
        image.load()
        return image.convert("RGB")
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise RuntimeError("invalid image") from exc


def _media_type(raw):
    if raw.startswith(b"\xff\xd8"):
        return "image/jpeg"
    if raw.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if raw.startswith(b"RIFF") and raw[8:12] == b"WEBP":
        return "image/webp"
    return "application/octet-stream"


def _suffix(raw):
    if raw.startswith(b"\xff\xd8"):
        return ".jpg"
    if raw.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if raw.startswith(b"RIFF") and raw[8:12] == b"WEBP":
        return ".webp"
    return ".bin"
