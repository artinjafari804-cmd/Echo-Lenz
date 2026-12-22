"""Experimental visual similarity for image search results.

Color tries Imagga first, then the Oanor Color Palette API when that key is set.
Shape and size come
from local YOLO26n-seg masks unless the experimental request explicitly
selects mSightFlow. An overall percentage is not calculated.
"""
import base64
import hashlib
import ipaddress
import os
import socket
import threading
from io import BytesIO
from pathlib import Path
from urllib.parse import urljoin, urlsplit

import requests
from PIL import Image, UnidentifiedImageError

COLORS_URL = "https://api.imagga.com/v2/colors"
USAGE_URL = "https://api.imagga.com/v2/usage"
OANOR_PALETTE_URL = "https://api.oanor.com/palette-api/v1/palette"
COLOR_FALLBACK_REASONS = {
    "quota",
    "timeout",
    "authentication",
    "unavailable",
    "subscription_required",
    "rate_limited_or_quota",
    "invalid_response",
}
_OANOR_STATUS = {
    401: "authentication",
    403: "authentication",
    402: "subscription_required",
    429: "rate_limited_or_quota",
}
_OANOR_LATCH = {"authentication", "subscription_required", "rate_limited_or_quota"}
_PUBLIC_COLOR_REASONS = {
    "subscription_required": "quota",
    "rate_limited_or_quota": "quota",
    "invalid_response": "unavailable",
}
DEFAULT_COLOR_ORDER = "imagga,oanor"
MAX_TARGETS = 12
MAX_DOWNLOAD = 8_000_000
MAX_URLS = 3
_GENERIC_TYPES = {"", "application/octet-stream", "binary/octet-stream", "application/binary"}
_LOCK = threading.Lock()
_CLIENT = None
_DOWNLOAD = threading.local()


class AnalysisError(Exception):
    def __init__(self, reason, http_status=None, detail=None):
        super().__init__(reason)
        self.reason = reason
        self.http_status = http_status
        self.detail = detail


def _public_color_reason(reason):
    """Existing page reasons. The specific Oanor status stays on the exception."""
    return _PUBLIC_COLOR_REASONS.get(reason, reason)


def _json_object(response):
    try:
        body = response.json()
    except ValueError:
        return None
    return body if isinstance(body, dict) else None


def _sanitized_provider_detail(body, secret):
    """A short provider sentence, with credentials and headers removed."""
    if not isinstance(body, dict):
        return None
    text = body.get("message")
    if not isinstance(text, str):
        text = body.get("error") if isinstance(body.get("error"), str) else None
    if not isinstance(text, str):
        return None
    text = " ".join(text.split())
    if not text or len(text) > 180:
        return None
    lowered = text.lower()
    if secret and secret in text:
        return None
    if any(marker in lowered for marker in ("x-oanor-key", "authorization", "bearer ", "oanor_")):
        return None
    return text


def _channel(value):
    channel = max(0.0, min(255.0, float(value))) / 255.0
    if channel <= 0.04045:
        return channel / 12.92
    return ((channel + 0.055) / 1.055) ** 2.4


def _lab(red, green, blue):
    """sRGB to CIE Lab (D65). The result is the color used for the distance."""
    r, g, b = _channel(red), _channel(green), _channel(blue)
    x = (0.4124564 * r + 0.3575761 * g + 0.1804375 * b) / 0.95047
    y = 0.2126729 * r + 0.7151522 * g + 0.0721750 * b
    z = (0.0193339 * r + 0.1191920 * g + 0.9503041 * b) / 1.08883

    def cube(value):
        return value ** (1.0 / 3.0) if value > 0.008856 else (7.787037 * value) + (16.0 / 116.0)

    fx, fy, fz = cube(x), cube(y), cube(z)
    return (116.0 * fy) - 16.0, 500.0 * (fx - fy), 200.0 * (fy - fz)


def _distance(left, right):
    return sum((a - b) ** 2 for a, b in zip(left, right)) ** 0.5


def _distribution(colors):
    parsed = []
    for item in colors or []:
        if not isinstance(item, dict):
            continue
        values = [item.get("r"), item.get("g"), item.get("b"), item.get("percent")]
        if any(isinstance(value, bool) or not isinstance(value, (int, float)) for value in values):
            continue
        if values[3] <= 0:
            continue
        parsed.append((_lab(values[0], values[1], values[2]), float(values[3])))
    total = sum(weight for _, weight in parsed)
    if total <= 0:
        return []
    return [(color, weight / total) for color, weight in parsed]


def _masses(weights, total=1000):
    scaled = [weight * total for weight in weights]
    amounts = [int(value) for value in scaled]
    short = total - sum(amounts)
    order = sorted(range(len(scaled)), key=lambda index: scaled[index] - amounts[index], reverse=True)
    for index in order[:short]:
        amounts[index] += 1
    return amounts


def _transport(supply, demand, cost):
    """Earth mover's distance for two small weighted color sets."""
    count_a, count_b = len(supply), len(demand)
    source, sink = 0, count_a + count_b + 1
    graph = [[] for _ in range(sink + 1)]

    def add(origin, destination, capacity, weight):
        graph[origin].append([destination, len(graph[destination]), capacity, weight])
        graph[destination].append([origin, len(graph[origin]) - 1, 0, -weight])

    for index, amount in enumerate(supply):
        if amount:
            add(source, 1 + index, amount, 0.0)
    for index, amount in enumerate(demand):
        if amount:
            add(1 + count_a + index, sink, amount, 0.0)
    for left in range(count_a):
        for right in range(count_b):
            add(1 + left, 1 + count_a + right, 10**9, cost[left][right])
    moved = 0
    paid = 0.0
    needed = sum(supply)
    while moved < needed:
        distance = [float("inf")] * len(graph)
        parent = [None] * len(graph)
        distance[source] = 0.0
        for _ in range(len(graph)):
            changed = False
            for node, edges in enumerate(graph):
                if distance[node] == float("inf"):
                    continue
                for edge_index, (destination, _rev, capacity, weight) in enumerate(edges):
                    offer = distance[node] + weight
                    if capacity > 0 and offer < distance[destination] - 1e-9:
                        distance[destination] = offer
                        parent[destination] = (node, edge_index)
                        changed = True
            if not changed:
                break
        if parent[sink] is None:
            return None
        step = needed - moved
        node = sink
        while node != source:
            origin, edge_index = parent[node]
            step = min(step, graph[origin][edge_index][2])
            node = origin
        node = sink
        while node != source:
            origin, edge_index = parent[node]
            edge = graph[origin][edge_index]
            edge[2] -= step
            graph[node][edge[1]][2] += step
            node = origin
        moved += step
        paid += step * distance[sink]
    return paid / moved


def color_similarity(left_colors, right_colors):
    """Compare two Imagga color distributions.

    Each palette is a set of RGB colors with prominence percentages. The score
    is 100 times one minus the Earth mover's distance in CIE Lab, divided by
    100. A distance of 100 is the distance from black to white, so anything at
    least that far apart scores 0. The same distribution scores 100.
    """
    left = _distribution(left_colors)
    right = _distribution(right_colors)
    if not left or not right:
        return None
    supply = _masses([weight for _, weight in left])
    demand = _masses([weight for _, weight in right])
    cost = [[_distance(color, other) for other, _weight in right] for color, _weight in left]
    distance = _transport(supply, demand, cost)
    if distance is None:
        return None
    score = 100.0 * (1.0 - min(1.0, distance / 100.0))
    return round(max(0.0, min(100.0, score)), 1)


class LocalColorClient:
    """Fast, offline palette extraction for the default local analysis path."""
    calls = 0
    last_provider = "local"

    def palette(self, raw):
        from io import BytesIO
        from PIL import Image
        with Image.open(BytesIO(raw)) as image:
            sample = image.convert("RGB").resize((64, 64))
            colors = sample.quantize(colors=6).convert("RGB").getcolors(4096) or []
        total = sum(count for count, _rgb in colors) or 1
        self.calls += 1
        return [{"r": rgb[0], "g": rgb[1], "b": rgb[2], "percent": 100 * count / total}
                for count, rgb in sorted(colors, reverse=True)[:6]]

    def subject_palette(self,raw,mask):
        import numpy as np
        from PIL import Image
        with Image.open(BytesIO(raw)) as image:rgb=np.asarray(image.convert('RGB'))
        mask=np.asarray(mask,dtype=bool)
        if mask.shape!=rgb.shape[:2] or mask.sum()<64:raise AnalysisError('invalid_mask')
        pixels=rgb[mask];step=max(1,len(pixels)//4096);pixels=pixels[::step][:4096]
        sample=Image.fromarray(pixels.reshape(1,len(pixels),3)).quantize(colors=6).convert('RGB')
        colors=sample.getcolors(len(pixels)) or [];total=sum(count for count,_ in colors) or 1
        return [{'r':rgb[0],'g':rgb[1],'b':rgb[2],'percent':100*count/total} for count,rgb in sorted(colors,reverse=True)]


def _metric(color=None, color_reason=None, shape=None, shape_reason="segmentation_unavailable", size=None, size_reason="object_not_detected", object_class=None):
    available = [(value, weight) for value, weight in ((color, 0.3), (shape, 0.5), (size, 0.2))
                 if isinstance(value, (int, float)) and not isinstance(value, bool)]
    overall = round(sum(value * weight for value, weight in available) /
                    sum(weight for _value, weight in available), 1) if len(available) >= 2 else None
    return {
        "color": color,
        "shape": shape,
        "size": size,
        "overall": overall,
        "metric_count": len(available),
        "color_reason": color_reason,
        "shape_reason": None if shape is not None else shape_reason,
        "size_reason": None if size is not None else size_reason,
        "overall_reason": None if len(available) >= 2 else "not_enough_metrics",
        "object_class": object_class,
    }


def _default_segmenter():
    return _segmentation_module().LocalSegmenter()


def _compare_instances(query_instances, result_instances):
    return _segmentation_module().compare_instances(query_instances, result_instances)


def _segmentation_module():
    import importlib
    import sys

    folder = str(Path(__file__).resolve().parent)
    if folder not in sys.path:
        sys.path.insert(0, folder)
    return importlib.import_module("local_segmentation")


def _public_host(hostname):
    try:
        addresses = socket.getaddrinfo(hostname, None)
    except socket.gaierror:
        return False
    seen = False
    for info in addresses:
        try:
            address = ipaddress.ip_address(info[4][0])
        except ValueError:
            return False
        seen = True
        if not address.is_global:
            return False
    return seen


def accepted_content_type(content_type):
    """Allow a real image type, or a generic type whose bytes are checked next."""
    value = (content_type or "").split(";", 1)[0].strip().lower()
    if value in _GENERIC_TYPES:
        return True
    return value.startswith("image/")


def recognized_image(raw):
    """JPEG, PNG, GIF, WebP, and BMP. Other RIFF files, including audio, are not images."""
    if not isinstance(raw, (bytes, bytearray)) or len(raw) < 12:
        return False
    if raw.startswith(b"\xff\xd8"):
        return True
    if raw.startswith(b"\x89PNG\r\n\x1a\n"):
        return True
    if raw.startswith((b"GIF87a", b"GIF89a")):
        return True
    if raw.startswith(b"BM"):
        return True
    return raw.startswith(b"RIFF") and raw[8:12] == b"WEBP"


def usable_image(raw):
    """True when the bytes decode as an image. RGB, RGBA, grayscale, JPEG, PNG, and WebP are accepted."""
    if not isinstance(raw, (bytes, bytearray)) or not recognized_image(raw):
        return False
    try:
        image = Image.open(BytesIO(bytes(raw)))
        image.load()
        image.convert("RGB")
    except (UnidentifiedImageError, OSError, ValueError):
        return False
    return True


def public_exception(exc):
    """Exception class and a short message, with paths and URLs removed."""
    import re
    text = re.sub(r"[A-Za-z]:\\[^\s]+", "[path]", str(exc))
    text = re.sub(r"https?://\S+", "[url]", text)
    return type(exc).__name__ + ": " + " ".join(text.split())[:180]


def segment_failure(exc, query=False):
    """Name the segmentation failure. A memory or decode error is not an inference error."""
    text = str(exc).lower()
    if "not enough free memory" in text or "not enough memory" in text or "cpuallocator" in text:
        reason = "low_memory"
    elif "invalid image" in text or "cannot identify" in text:
        reason = "invalid_image"
    elif "timed out" in text:
        reason = "segmentation_timeout"
    elif "quota" in text:
        reason = "segmentation_quota"
    elif "authentication" in text:
        reason = "segmentation_authentication"
    elif "unknown segmentation provider" in text:
        reason = "unknown_provider"
    elif "weights" in text or "model is unavailable" in text:
        reason = "model_unavailable"
    else:
        reason = "inference_failed"
    if query and reason != "model_unavailable":
        return "query_" + reason
    return reason


def _provider_name(value):
    """Local YOLO is the only default. Any other name must be explicit and known."""
    if value is None or (isinstance(value, str) and not value.strip()):
        return "local"
    if not isinstance(value, str):
        return "unknown"
    cleaned = value.strip().lower()
    if cleaned in {"local", "yolo", "yolo26n", "yolo26n-seg"}:
        return "local"
    if cleaned == "msightflow":
        return "msightflow"
    return "unknown"


class _RejectedSegmenter:
    def __init__(self, message):
        self._message = message

    def instances(self, _raw):
        raise RuntimeError(self._message)


def _named_module(name):
    import importlib
    import sys

    folder = str(Path(__file__).resolve().parent)
    if folder not in sys.path:
        sys.path.insert(0, folder)
    return importlib.import_module(name)


def _msightflow_segmenter():
    return _named_module("msightflow_segmentation").MSightFlowSegmenter()


def segmenter_for(name):
    """Build the segmenter named by an experimental request. Unknown names are not switched."""
    provider = _provider_name(name)
    if provider == "local":
        return _default_segmenter()
    if provider == "msightflow":
        return _msightflow_segmenter()
    return _RejectedSegmenter("unknown segmentation provider")


def _http_reason(status):
    if status == 404:
        return "image_not_found"
    if status == 403:
        return "image_forbidden"
    return "image_unavailable"


def download_public_image(url, timeout=(4, 8)):
    """Download one remote result image into memory. Each redirect is checked again."""
    current = url
    for _ in range(4):
        parts = urlsplit(current)
        if parts.scheme not in {"http", "https"} or not parts.hostname or not _public_host(parts.hostname):
            raise AnalysisError("image_unavailable")
        try:
            response = requests.get(
                current,
                timeout=timeout,
                stream=True,
                allow_redirects=False,
                headers={"User-Agent": "EchoLenz/1.0"},
            )
        except requests.Timeout as exc:
            raise AnalysisError("image_timeout") from exc
        except requests.RequestException as exc:
            raise AnalysisError("image_unavailable") from exc
        try:
            if response.status_code in {301, 302, 303, 307, 308}:
                location = response.headers.get("Location", "")
                if not location:
                    raise AnalysisError("image_unavailable")
                current = urljoin(current, location)
                continue
            if response.status_code != 200:
                raise AnalysisError(_http_reason(response.status_code))
            content_type = response.headers.get("Content-Type") or ""
            if not accepted_content_type(content_type):
                raise AnalysisError("image_not_image")
            chunks = []
            size = 0
            for chunk in response.iter_content(65536):
                if not chunk:
                    continue
                size += len(chunk)
                if size > MAX_DOWNLOAD:
                    raise AnalysisError("image_unavailable")
                chunks.append(chunk)
        finally:
            response.close()
        raw = b"".join(chunks)
        if not recognized_image(raw):
            raise AnalysisError("image_not_image")
        if not usable_image(raw):
            raise AnalysisError("invalid_image")
        _DOWNLOAD.info = {
            "host": parts.hostname,
            "status": response.status_code,
            "content_type": content_type.split(";", 1)[0].strip().lower(),
            "bytes": len(raw),
        }
        return raw
    raise AnalysisError("image_unavailable")


def _candidate_urls(item):
    """Thumbnail first when the caller lists it first, then the original, at most three."""
    ordered = []
    supplied = item.get("image_urls")
    if isinstance(supplied, list):
        ordered.extend(supplied)
    if isinstance(item.get("image_url"), str):
        ordered.append(item["image_url"])
    chosen = []
    for url in ordered:
        if isinstance(url, str) and url not in chosen:
            chosen.append(url)
        if len(chosen) == MAX_URLS:
            break
    return chosen


def download_first_available(urls, fetcher, minimum_bytes=40_000):
    """Try each public URL once. A tiny thumbnail does not block a larger image behind it."""
    best = None
    chosen = None
    _DOWNLOAD.info = None
    _DOWNLOAD.chosen = None
    last = AnalysisError("image_unavailable")
    for url in urls:
        try:
            raw = fetcher(url)
        except AnalysisError as exc:
            last = exc
            continue
        except Exception as exc:
            last = AnalysisError("image_unavailable")
            last.__cause__ = exc
            continue
        if not isinstance(raw, (bytes, bytearray)) or not raw:
            last = AnalysisError("image_unavailable")
            continue
        info = dict(getattr(_DOWNLOAD, "info", None) or {})
        if best is None or len(raw) > len(best):
            best = bytes(raw)
            chosen = info
        if len(raw) >= minimum_bytes:
            _DOWNLOAD.chosen = chosen
            return best
    if best is None:
        raise last
    _DOWNLOAD.chosen = chosen
    return best


def image_facts(raw):
    """Dimensions of an in-memory image. Nothing is written to disk."""
    facts = {"bytes": len(raw) if isinstance(raw, (bytes, bytearray)) else 0, "decoded": False}
    if not facts["bytes"]:
        return facts
    try:
        image = Image.open(BytesIO(bytes(raw)))
        image.load()
        facts.update({"decoded": True, "format": image.format, "width": image.size[0], "height": image.size[1]})
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        facts["decode_error"] = public_exception(exc)
    return facts


class ImaggaClient:
    """POST /v2/colors with HTTP Basic authentication. Palettes are cached by hash."""

    def __init__(self, key, secret, timeout=25, poster=None):
        self.name = "imagga"
        self.primary_name = "imagga"
        self.key = key
        self.secret = secret
        self.timeout = timeout
        self.calls = 0
        self.last_provider = None
        self._poster = poster
        self._cache = {}
        self._remaining = None
        self._checked = False
        self._block_reason = None

    def _service_reason(self, response):
        try:
            text = str(((response.json() or {}).get("status") or {}).get("text") or "").lower()
        except ValueError:
            text = ""
        if response.status_code == 401 or "credential" in text or "unauthor" in text or "api key" in text:
            return "authentication"
        if response.status_code in {403, 429} or "monthly" in text or "limit" in text:
            return "quota"
        return "unavailable"

    def _budget(self):
        if self._block_reason:
            raise AnalysisError(self._block_reason)
        if not self._checked:
            self._checked = True
            self.calls += 1
            try:
                response = requests.get(USAGE_URL, auth=(self.key, self.secret), timeout=self.timeout)
            except requests.Timeout as exc:
                raise AnalysisError("timeout") from exc
            except requests.RequestException as exc:
                raise AnalysisError("unavailable") from exc
            if response.status_code != 200:
                reason = self._service_reason(response)
                if reason in {"quota", "authentication"}:
                    self._remaining = 0
                    self._block_reason = reason
                raise AnalysisError(reason)
            result = (response.json() or {}).get("result") or {}
            limit, used = result.get("monthly_limit"), result.get("monthly_requests")
            if isinstance(limit, int) and isinstance(used, int):
                self._remaining = max(0, limit - used)
        if self._remaining == 0:
            self._block_reason = "quota"
            raise AnalysisError("quota")

    def palette(self, raw):
        if not isinstance(raw, (bytes, bytearray)) or not raw:
            raise AnalysisError("invalid_image")
        digest = hashlib.sha256(raw).hexdigest()
        cached = self._cache.get(digest)
        if cached is not None:
            self.last_provider = self.name
            return cached
        with _LOCK:
            cached = self._cache.get(digest)
            if cached is not None:
                self.last_provider = self.name
                return cached
            self._budget()
            if self._remaining is not None:
                self._remaining -= 1
            self.calls += 1
            try:
                response = (self._poster or requests.post)(
                    COLORS_URL,
                    auth=(self.key, self.secret),
                    files={"image": ("image.jpg", bytes(raw), "application/octet-stream")},
                    data={
                        "extract_overall_colors": "1",
                        "extract_object_colors": "0",
                        "overall_count": "5",
                        "deterministic": "1",
                    },
                    timeout=self.timeout,
                )
            except requests.Timeout as exc:
                raise AnalysisError("timeout") from exc
            except requests.RequestException as exc:
                raise AnalysisError("unavailable") from exc
        if response.status_code in {401, 403, 429}:
            reason = self._service_reason(response)
            self._remaining = 0
            self._block_reason = reason
            raise AnalysisError(reason)
        if response.status_code == 400:
            raise AnalysisError("invalid_image")
        if response.status_code != 200:
            raise AnalysisError("unavailable")
        try:
            body = response.json()
        except ValueError as exc:
            raise AnalysisError("unavailable") from exc
        result = body.get("result") if isinstance(body, dict) else None
        status = body.get("status") if isinstance(body, dict) else None
        colors = ((result or {}).get("colors") or {}).get("image_colors") or []
        if not isinstance(status, dict) or status.get("type") != "success" or not colors:
            raise AnalysisError("unavailable")
        with _LOCK:
            self._cache[digest] = colors
        self.last_provider = self.name
        return colors


def _oanor_image(raw):
    """JPEG thumbnail for the documented GET image parameter.

    The Color Palette API accepts the image in the query string and lists JPEG
    among its formats. A short edge keeps that request within a normal URL.
    """
    try:
        image = Image.open(BytesIO(bytes(raw)))
        image.load()
        image = image.convert("RGB")
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise AnalysisError("invalid_image") from exc
    image.thumbnail((128, 128))
    buffer = BytesIO()
    image.save(buffer, format="JPEG", quality=70)
    return base64.b64encode(buffer.getvalue()).decode("ascii")


def _palette_entry(item):
    if not isinstance(item, dict):
        return None
    rgb = item.get("rgb")
    if not isinstance(rgb, dict):
        return None
    values = [rgb.get("r"), rgb.get("g"), rgb.get("b"), item.get("percentage")]
    if any(isinstance(value, bool) or not isinstance(value, (int, float)) for value in values):
        return None
    red, green, blue, percent = (float(value) for value in values)
    if not all(0 <= channel <= 255 for channel in (red, green, blue)):
        return None
    if not 0 < percent <= 100:
        return None
    return {"r": red, "g": green, "b": blue, "percent": percent}


def palette_from_oanor(body):
    """Normalize one documented Color Palette API body. Incomplete colors are dropped."""
    if not isinstance(body, dict) or body.get("success") is not True or body.get("status") != "ok":
        raise AnalysisError("invalid_response")
    data = body.get("data")
    palette = data.get("palette") if isinstance(data, dict) else None
    if not isinstance(palette, list):
        raise AnalysisError("invalid_response")
    colors = [entry for item in palette if (entry := _palette_entry(item))]
    if not colors:
        raise AnalysisError("invalid_response")
    return colors


class OanorPaletteClient:
    """GET /v1/palette. The key is the x-oanor-key header. One attempt, no retry."""

    def __init__(self, key, timeout=25, getter=None):
        self.name = "oanor"
        self.primary_name = "oanor"
        self.key = key
        self.timeout = timeout
        self.calls = 0
        self.last_provider = None
        self._cache = {}
        self._getter = getter or requests.get
        self._block_reason = None
        self._block_status = None
        self._block_detail = None
        self.last_http_status = None
        self.last_diagnostic = None

    def _fail(self, reason, status, detail, latch):
        self.last_http_status = status
        self.last_diagnostic = detail
        if latch:
            self._block_reason = reason
            self._block_status = status
            self._block_detail = detail
        raise AnalysisError(reason, http_status=status, detail=detail)

    def palette(self, raw):
        if not isinstance(raw, (bytes, bytearray)) or not raw:
            raise AnalysisError("invalid_image")
        encoded = _oanor_image(raw)
        digest = hashlib.sha256(encoded.encode("ascii")).hexdigest()
        cached = self._cache.get(digest)
        if cached is not None:
            self.last_provider = self.name
            return cached
        if self._block_reason:
            raise AnalysisError(self._block_reason, http_status=self._block_status, detail=self._block_detail)
        self.calls += 1
        try:
            response = self._getter(
                OANOR_PALETTE_URL,
                headers={"x-oanor-key": self.key},
                params={"image": encoded, "count": "5"},
                timeout=self.timeout,
            )
        except requests.Timeout as exc:
            raise AnalysisError("timeout") from exc
        except requests.RequestException as exc:
            raise AnalysisError("unavailable") from exc
        status = getattr(response, "status_code", None)
        if status != 200:
            detail = _sanitized_provider_detail(_json_object(response), self.key)
            reason = _OANOR_STATUS.get(status, "unavailable")
            self._fail(reason, status, detail, reason in _OANOR_LATCH)
        try:
            body = response.json()
        except ValueError as exc:
            self.last_http_status = status
            self.last_diagnostic = None
            raise AnalysisError("invalid_response", http_status=status) from exc
        try:
            colors = palette_from_oanor(body)
        except AnalysisError as exc:
            detail = _sanitized_provider_detail(body, self.key)
            self.last_http_status = status
            self.last_diagnostic = detail
            raise AnalysisError("invalid_response", http_status=status, detail=detail) from exc
        self.last_http_status = status
        self.last_diagnostic = None
        self._cache[digest] = colors
        self.last_provider = self.name
        return colors


class ColorProviderChain:
    """Try color providers in order. A success ends the chain."""

    def __init__(self, providers):
        self.providers = list(providers)
        self.last_provider = None
        self.last_http_status = None
        self.last_diagnostic = None
        self.primary_name = getattr(self.providers[0], "name", None) if self.providers else None
        self.name = self.primary_name

    @property
    def calls(self):
        return sum(getattr(provider, "calls", 0) for provider in self.providers)

    def palette(self, raw):
        if not usable_image(raw):
            raise AnalysisError("invalid_image")
        failures = []
        for provider in self.providers:
            try:
                colors = provider.palette(raw)
            except AnalysisError as exc:
                if exc.reason == "invalid_image" or exc.reason not in COLOR_FALLBACK_REASONS:
                    raise
                self.last_http_status = getattr(provider, "last_http_status", exc.http_status)
                self.last_diagnostic = getattr(provider, "last_diagnostic", exc.detail)
                failures.append(exc)
                continue
            if not _distribution(colors):
                failures.append(AnalysisError("unavailable"))
                continue
            self.last_provider = getattr(provider, "name", None)
            self.last_http_status = getattr(provider, "last_http_status", None)
            self.last_diagnostic = None
            return colors
        if len(self.providers) == 1 and failures:
            raise failures[-1]
        raise AnalysisError("unavailable")


def _color_source(client, *used):
    """Primary when every palette came from the first provider. Otherwise fallback."""
    if client is None:
        return None
    primary = getattr(client, "primary_name", None) or getattr(client, "name", None)
    names = [name for name in used if name]
    if not names or not primary:
        return None
    return "primary" if all(name == primary for name in names) else "fallback"


def _color_signature():
    return (
        os.environ.get("COLOR_PROVIDER_ORDER", DEFAULT_COLOR_ORDER).strip().lower(),
        os.environ.get("IMAGGA_API_KEY", "").strip(),
        os.environ.get("IMAGGA_API_SECRET", "").strip(),
        os.environ.get("OANOR_API_KEY", "").strip(),
    )


def _build_color_client(signature):
    order, imagga_key, imagga_secret, oanor_key = signature
    names = [part.strip() for part in order.split(",") if part.strip()]
    if not names:
        names = DEFAULT_COLOR_ORDER.split(",")
    providers = []
    seen = set()
    for name in names:
        if name in seen:
            continue
        seen.add(name)
        if name == "imagga" and imagga_key and imagga_secret:
            providers.append(ImaggaClient(imagga_key, imagga_secret))
        elif name == "oanor" and oanor_key:
            providers.append(OanorPaletteClient(oanor_key))
    if not providers:
        return None
    client = providers[0] if len(providers) == 1 else ColorProviderChain(providers)
    client._signature = signature
    return client


def client_from_env():
    signature = _color_signature()
    global _CLIENT
    with _LOCK:
        if _CLIENT is not None and getattr(_CLIENT, "_signature", None) == signature:
            return _CLIENT
        _CLIENT = _build_color_client(signature)
        return _CLIENT


def analyze_images(query, targets, client, segmenter=None, foreground=None):
    """Compare one query image with each target. A failure does not drop the others."""
    results = []
    query_palette = None
    query_reason = None
    query_color_provider = None
    query_open = usable_image(query)
    if not query_open:
        query_reason = "invalid_image"
    elif client is None:
        query_reason = "missing_credentials"
    else:
        try:
            query_palette = client.palette(query)
            query_color_provider = getattr(client, "last_provider", None)
        except AnalysisError as exc:
            query_reason = _public_color_reason(exc.reason)
    if segmenter is None:
        segmenter = _default_segmenter()
    query_instances = None
    segment_reason = "query_invalid_image" if not query_open else None
    segment_detail = None
    if query_open and any(isinstance(item.get("raw"), (bytes, bytearray)) and not item.get("error") and usable_image(item.get("raw")) for item in targets):
        try:
            query_instances = segmenter.instances(query)
        except Exception as exc:
            segment_reason = segment_failure(exc, query=True)
            segment_detail = public_exception(exc)
    stopped = query_reason in {"quota", "timeout", "authentication", "missing_credentials"}
    for target in targets:
        key = target.get("key")
        raw = target.get("raw")
        reason = target.get("error")
        if reason is None and isinstance(raw, (bytes, bytearray)) and not usable_image(raw):
            reason = "invalid_image"
        if reason is None:
            reason = query_reason
        color = None
        target_color_provider = None
        if reason is None and not stopped:
            try:
                color = color_similarity(query_palette, client.palette(raw))
                target_color_provider = getattr(client, "last_provider", None)
                if color is None:
                    reason = "unavailable"
            except AnalysisError as exc:
                reason = _public_color_reason(exc.reason)
                if reason in {"quota", "timeout", "authentication"}:
                    stopped = True
        elif reason is None and stopped:
            reason = query_reason or "quota"
        shape = size = object_class = None
        comparison_method = None
        color_scope = "full_image"
        if target.get("error"):
            shape_reason = size_reason = target["error"]
        elif not isinstance(raw, (bytes, bytearray)) or not usable_image(raw):
            shape_reason = size_reason = "invalid_image" if isinstance(raw, (bytes, bytearray)) else "image_unavailable"
        elif segment_reason:
            shape_reason = size_reason = segment_reason
        else:
            shape_reason = size_reason = None
        detail = segment_detail
        if query_instances is not None and isinstance(raw, (bytes, bytearray)) and not target.get("error") and usable_image(raw):
            try:
                result_instances = segmenter.instances(raw)
                compared = _compare_instances(query_instances, result_instances)
                if compared.get("object_class") and hasattr(client,"subject_palette"):
                    pair = _segmentation_module().select_pair(query_instances,result_instances)
                    if pair:
                        try:
                            measured_color = color_similarity(client.subject_palette(query,pair[0]["mask"]),client.subject_palette(raw,pair[1]["mask"]))
                        except (AnalysisError,OSError,ValueError):
                            pass
                        else:
                            if measured_color is not None:
                                color = measured_color
                                color_scope = "subject"
                                reason = None
            except Exception as exc:
                compared = None
                failure = segment_failure(exc)
                detail = public_exception(exc)
            else:
                failure = None
            if compared is None:
                shape_reason = size_reason = failure or "inference_failed"
            else:
                if foreground is not None and compared['shape_reason'] in {'no_shared_object', 'object_not_detected'}:
                    try:
                        alternative = foreground(query, raw)
                    except Exception:
                        alternative = None
                    if alternative is not None:
                        compared = alternative
                comparison_method = compared.get('comparison_method')
                shape = compared["shape"]
                size = compared["size"]
                shape_reason = compared["shape_reason"]
                size_reason = compared["size_reason"]
                object_class = compared["object_class"]
                detail = None
        row = {"key": key, **_metric(color, reason, shape, shape_reason or "segmentation_unavailable", size, size_reason or "object_not_detected", object_class)}
        row["color_scope"] = color_scope
        if comparison_method:
            row['comparison_method'] = comparison_method
        source = _color_source(client, query_color_provider, target_color_provider)
        if source and color is not None:
            row["color_provider"] = source
        if detail and row["shape"] is None:
            row["shape_detail"] = detail
            row["size_detail"] = detail
        results.append(row)
    return results


def empty(reason):
    return {"analyzed": False, "reason": reason, "provider_calls": 0, "results": []}


def handle(payload, decode, dataset_bytes, client=None, download=None, segmenter=None, foreground=None):
    """Analyze an image search. Text search returns before any provider call."""
    if not isinstance(payload, dict):
        return empty("invalid_request")
    mode = payload.get("mode", "image")
    if mode == "full":
        mode = "image"
    if mode == "text":
        return empty("text_search")
    if mode not in {"image", "region"}:
        return empty("invalid_mode")
    try:
        query = decode(payload.get("image", ""))
    except Exception:
        return empty("invalid_image")
    supplied = payload.get("targets")
    if not isinstance(supplied, list):
        supplied = []
    prepared = []
    fetcher = download or download_public_image
    for item in supplied[:MAX_TARGETS]:
        if not isinstance(item, dict) or not isinstance(item.get("key"), str):
            continue
        entry = {"key": item["key"], "raw": None, "error": None}
        if item.get("source") == "internal":
            try:
                entry["raw"] = dataset_bytes(item.get("image_id"))
            except Exception:
                entry["raw"] = None
            if not entry["raw"]:
                entry["error"] = "image_unavailable"
        elif item.get("source") == "internet":
            try:
                entry["raw"] = download_first_available(_candidate_urls(item), fetcher)
                entry["trace"] = dict(getattr(_DOWNLOAD, "chosen", None) or {})
            except AnalysisError as exc:
                entry["error"] = exc.reason
                entry["trace"] = {"error": exc.reason}
            except Exception as exc:
                entry["error"] = "image_unavailable"
                entry["trace"] = {"error": "image_unavailable", "detail": public_exception(exc)}
        else:
            entry["error"] = "image_unavailable"
        if entry.get("raw"):
            entry["trace"] = {**(entry.get("trace") or {}), **image_facts(entry["raw"])}
        prepared.append(entry)
    if client is None:
        client = LocalColorClient() if payload.get("segmentation_provider", "local") == "local" else client_from_env()
    if segmenter is None:
        provider = _provider_name(payload.get("segmentation_provider"))
        segmenter = segmenter_for(payload.get("segmentation_provider"))
    else:
        provider = "local"
    before = getattr(client, "calls", 0)
    results = analyze_images(query, prepared, client, segmenter=segmenter, foreground=foreground if provider == "local" else None)
    traces = {entry["key"]: entry.get("trace") for entry in prepared if entry.get("trace")}
    for row in results:
        if row.get("key") in traces:
            row["image_trace"] = traces[row["key"]]
    return {
        "analyzed": client is not None,
        "reason": None if client is not None else "missing_credentials",
        "segmentation_provider": provider,
        "segmentation_model": getattr(segmenter,"model_name",None),
        "provider_calls": getattr(client, "calls", 0) - before,
        "results": results,
    }
