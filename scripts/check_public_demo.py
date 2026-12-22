"""Validate the public demo's real-vector export and local asset links."""
from __future__ import annotations

import json
import math
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]


def unit_vector(values):
    if len(values) != 512 or not all(isinstance(x, (float, int)) and math.isfinite(x) for x in values):
        raise ValueError("Invalid 512-dimensional vector")
    length = math.sqrt(sum(x * x for x in values))
    if abs(length - 1) > 1e-5:
        raise ValueError("The published vector is not L2-normalized")
    return [x / length for x in values]


def main():
    docs = ROOT / "docs"
    data = json.loads((docs / "assets/demo-vectors.json").read_text(encoding="utf-8"))
    assert data["dimensions"] == 512
    assert data["checkpoint"] == "laion2b_s34b_b79k"
    assert len(data["images"]) == 4 and len(data["queries"]) == 3
    images = data["images"]
    vectors = [unit_vector(image["vector"]) for image in images]
    for image in images:
        path = (docs / image["src"]).resolve()
        assert path.is_relative_to(docs.resolve()) and path.is_file()
    for query in data["queries"]:
        vector = unit_vector(query["vector"])
        scores = [sum(a * b for a, b in zip(vector, other)) for other in vectors]
        assert all(-1.00001 <= score <= 1.00001 for score in scores)
        best = images[max(range(len(scores)), key=scores.__getitem__)]
        assert best["id"] == query["id"], (query["text"], best["title"])
    for name in ("index.html", "demo.html"):
        text = (docs / name).read_text(encoding="utf-8")
        for attribute in re.findall(r'(?:src|href)="([^"#]+)"', text):
            if ":" in attribute or attribute.startswith("#"):
                continue
            target = (docs / attribute.split("#")[0]).resolve()
            assert target.is_relative_to(docs.resolve()) and target.exists(), (name, attribute)
    for name in ("site/index.html", "site/echo-orbit.css"):
        text = (ROOT / name).read_text(encoding="utf-8")
        assert ";base64," not in text or not re.search(r'data:image/[\w.+-]+;base64,[A-Za-z0-9+/=]{100}', text)
        for filename in re.findall(r'assets/embedded/(image-[0-9a-f]{16}\.[a-z]+)', text):
            assert (ROOT / "site/assets/embedded" / filename).is_file()
    print("PASS: normalized real vectors, expected semantic examples, local documentation links and extracted artwork.")


if __name__ == "__main__":
    main()
