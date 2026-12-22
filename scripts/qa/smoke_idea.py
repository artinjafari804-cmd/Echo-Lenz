"""Live smoke test for the assembled local Echo Lenz project."""
import base64
from pathlib import Path
import requests

ROOT = Path(__file__).resolve().parents[2]
BASE = "http://127.0.0.1:8767"
SESSION = requests.Session()
SESSION.trust_env = False


def get(path):
    response = SESSION.get(BASE + path, timeout=30)
    response.raise_for_status()
    return response


def search(payload):
    response = SESSION.post(BASE + "/local-search", json=payload, timeout=180)
    response.raise_for_status()
    result = response.json()
    for row in result["results"]:
        image = get(row["image_url"])
        assert image.headers["Content-Type"].startswith("image/jpeg")
        assert len(image.content) > 1000
    return result


def main():
    health = get("/health").json()
    assert health["build"] == "echo-lenz-idea-2026-11-19", health["build"]
    assert health["openclip_ready"] and health["openclip_indexed"] == 7750, health
    site = get("/")
    assert "Find Similar Images" in site.text
    assert "127.0.0.1:8767" in site.text
    assert get("/assets/studio-transparent-art.png").headers["Content-Type"] == "image/png"
    assert get("/assets/search-soft-calm-v7.mp3").headers["Content-Type"] == "audio/mpeg"
    text = search({"mode": "text", "query": "cat", "top_k": 3})
    assert text["count"] > 0, text
    photo = next((ROOT / "data/open_images/images/validation").glob("*.jpg"))
    image = search({"mode": "image", "image": "data:image/jpeg;base64," +
                    base64.b64encode(photo.read_bytes()).decode(), "top_k": 3})
    print({"build": health["build"], "indexed": health["openclip_indexed"],
           "text_results": text["count"], "image_results": image["count"],
           "tested_photo": photo.name})


if __name__ == "__main__":
    main()
