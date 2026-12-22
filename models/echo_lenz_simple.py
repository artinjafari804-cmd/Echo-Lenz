import os
import json
import re
import sys
import tempfile
import threading
import webbrowser
from pathlib import Path
from tkinter import Tk, TclError, filedialog, messagebox
from urllib.parse import urlparse, urlsplit, parse_qs, quote
import requests

# Load the same private settings when this model is run directly as a desktop app.
_settings_file = Path(__file__).resolve().parents[1] / ".env"
if _settings_file.exists():
    for _line in _settings_file.read_text(encoding="utf-8-sig").splitlines():
        if "=" in _line and not _line.lstrip().startswith("#"):
            _key, _value = _line.split("=", 1)
            os.environ.setdefault(_key.strip(), _value.strip().strip('"').strip("'"))

api1 = os.environ.get("SEARCHAPI_API_KEY", "")
api2 = os.environ.get("FREEIMAGE_HOST_API_KEY", "")
_temporary_uploads = {}
_temporary_lock = threading.Lock()


def delete_uploaded_image(url):
    """Delete a temporary query image after the search provider has fetched it."""
    with _temporary_lock:
        delete_api = _temporary_uploads.pop(url, None)
    if delete_api:
        try:
            requests.delete(delete_api, timeout=(4, 8), allow_redirects=False)
        except requests.RequestException:
            pass  # The host also expires anonymous uploads automatically.


def image_source(value):
    if not isinstance(value, str):
        return None
    value = value.strip()
    if value.startswith(("data:image/png;base64,", "data:image/jpeg;base64,",
                         "data:image/gif;base64,", "data:image/webp;base64,")):
        return value if len(value) <= 8 * 1024 * 1024 else None
    try:
        url = urlparse(value)
        if (url.scheme in ("https", "http") and url.hostname
                and url.username is None and url.password is None
                and not any(char.isspace() for char in value)
                and (url.port is None or 1 <= url.port <= 65535)):
            return value
    except ValueError:
        pass
    return None


def collect_photos(matches):
    photos, seen = [], set()
    for result in matches:
        if not isinstance(result, dict):
            continue
        original = result.get("image")
        original = image_source(original.get("link")) if isinstance(original, dict) else None
        thumbnail = image_source(result.get("thumbnail"))
        identity = original or thumbnail
        if not identity or identity in seen:
            continue
        seen.add(identity)
        photos.append(list(dict.fromkeys(url for url in (thumbnail, original) if url)))
    return photos


def select_images():
    filenames = []
    window = Tk()
    window.withdraw()
    try:
        while len(filenames) < 5:
            filename = filedialog.askopenfilename(
                parent=window,
                title="Echo Lenz - " + str(len(filenames) + 1) + "/5",
                filetypes=[("Images", "*.jpg *.jpeg *.png *.webp *.gif *.bmp")]
            )
            if not filename:
                break
            filename = Path(filename).resolve()
            if filename in filenames:
                messagebox.showinfo("Echo Lenz", "This photo is already selected. Choose a different photo.", parent=window)
                continue
            filenames.append(filename)
            if len(filenames) == 5:
                break
            more = messagebox.askyesno(
                "Echo Lenz",
                "Would you like to upload another photo?\n"
                + str(len(filenames)) + " of 5 photos selected.",
                parent=window
            )
            if not more:
                break
    finally:
        window.destroy()
    return filenames


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if not api1.strip() or not api2.strip() or api1.startswith("YOUR_") or api2.startswith("YOUR_"):
        print("Enter your SearchAPI and Freeimage.host keys at the top of the file.")
        return
    try:
        filenames = select_images()
    except TclError:
        print("The file picker could not open. Run this file on your desktop Python.")
        return
    for number, filename in enumerate(filenames, start=1):
        print("Photo", number, "of", len(filenames))
        search_photo(filename)


def upload_image(filename, timeout=None):
    """Upload an image publicly for Google Lens. Freeimage or optional ImgBB."""
    photo = Path(filename)
    if not photo.is_file():
        raise ValueError("The selected file no longer exists.")
    if not 0 < photo.stat().st_size <= 15 * 1024 * 1024:
        raise ValueError("Choose a photo up to 15 MB.")
    with photo.open("rb") as image:
        header = image.read(16)
    if not (header.startswith((b"\xff\xd8\xff", b"\x89PNG\r\n\x1a\n", b"GIF87a", b"GIF89a", b"BM"))
            or (header.startswith(b"RIFF") and header[8:12] == b"WEBP")):
        raise ValueError("Unsupported image format")

    fallback_key = os.environ.get("IMGBB_API_KEY", "").strip()
    preferred = os.environ.get("UPLOAD_PROVIDER", "ephemeral").strip().lower()
    providers = list(dict.fromkeys([preferred, "ephemeral", "freeimage", "imgbb"]))
    errors = []
    for provider in providers:
        if provider not in ("ephemeral", "freeimage", "imgbb"):
            continue
        if provider == "imgbb" and not fallback_key:
            continue
        if provider == "freeimage" and not api2.strip():
            continue
        print(f"Uploading photo via {provider}...", flush=True)
        try:
            with photo.open("rb") as image:
                if provider == "ephemeral":
                    mime = {'.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg',
                            '.webp': 'image/webp', '.gif': 'image/gif'}.get(photo.suffix.lower(), 'application/octet-stream')
                    response = requests.post(
                        "https://die.wtf/api/upload",
                        params={'filename': 'echo-lenz-query' + photo.suffix.lower(),
                                'ttl': '3600', 'visibility': 'private'},
                        data=image.read(), headers={'Content-Type': mime},
                        timeout=timeout or (7, 20), allow_redirects=False)
                elif provider == "freeimage":
                    response = requests.post(
                        "https://freeimage.host/api/1/upload",
                        data={"key": api2.strip(), "action": "upload", "format": "json"},
                        files={"source": ("query" + photo.suffix, image)},
                        timeout=timeout or (7, 25), allow_redirects=False)
                else:
                    response = requests.post(
                        "https://api.imgbb.com/1/upload",
                        data={"key": fallback_key},
                        files={"image": ("query" + photo.suffix, image)},
                        timeout=timeout or (7, 25), allow_redirects=False)
            response.raise_for_status()
            result = response.json()
            if provider == "ephemeral":
                if result.get('success') is not True:
                    raise ValueError('Temporary upload rejected')
                url = result.get('url', '')
                key = result.get('key', '')
                delete = urlsplit(result.get('deleteUrl', ''))
                token = parse_qs(delete.query).get('t', [''])[0]
                if (urlsplit(url).hostname != 'f.die.wtf' or delete.hostname != 'die.wtf'
                        or not re.fullmatch(r'[A-Za-z0-9._-]+', key) or not token):
                    raise ValueError('Temporary upload response invalid')
                delete_api = 'https://die.wtf/api/files/' + key + '?t=' + quote(token, safe='')
                with _temporary_lock:
                    _temporary_uploads[url] = delete_api
            elif provider == "freeimage":
                if result.get("status_code") != 200:
                    raise ValueError("Freeimage.host rejected upload")
                url = result.get("image", {}).get("url", "")
            else:
                if not result.get("success"):
                    raise ValueError("ImgBB rejected upload")
                url = result.get("data", {}).get("url", "")
            if not image_source(url) or url.startswith("data:"):
                raise ValueError("Invalid public image URL")
            print(f"Image uploaded via {provider}.", flush=True)
            return url
        except (requests.RequestException, ValueError, KeyError, TypeError) as exc:
            errors.append(f"{provider}: {type(exc).__name__}")
            print(f"Upload failed: {provider} ({type(exc).__name__})", flush=True)
    raise RuntimeError("upload_failed: " + ", ".join(errors) +
                       ". Check network, API keys or temporary upload service.")


def search_matches(filename):
    """Original upload and Lens workflow, reusable by the website and desktop UI."""
    url = upload_image(filename)
    try:
        return search_matches_url(url)
    finally:
        delete_uploaded_image(url)


def search_matches_url(image_url, timeout=(10, 60)):
    """Search an already-public image without uploading it again."""
    if not image_source(image_url) or image_url.startswith("data:"):
        raise ValueError("invalid_image_url")
    stage = "searching Google Lens"
    print("Searching Google Lens...")
    response = requests.get(
        "https://www.searchapi.io/api/v1/search",
        headers={"Authorization": "Bearer " + api1.strip()},
        params={
            "engine": "google_lens",
            "search_type": "visual_matches",
            "url": image_url
        },
        timeout=timeout, allow_redirects=False
    )
    response.raise_for_status()
    data = response.json()
    if not isinstance(data, dict):
        raise ValueError("SearchAPI returned an invalid response.")
    if data.get("error"):
        raise ValueError("Search failed. Check your SearchAPI key and quota.")
    matches = data.get("visual_matches", [])
    if not isinstance(matches, list):
        raise ValueError("SearchAPI returned an invalid results list.")
    return matches



def search_photo(filename):
    stage = "reading the selected photo"
    try:
        matches = search_matches(filename)
        photos = collect_photos(matches)
        if not photos:
            print("No photos found.")
            return

        page = """<!doctype html>
        <html lang="en" dir="ltr"><meta charset="utf-8">
        <meta name="viewport" content="width=device-width,initial-scale=1">
        <meta name="referrer" content="no-referrer">
        <title>Echo Lenz</title><style>
        * {box-sizing:border-box}
        body {max-width:1200px;margin:30px auto;padding:16px;background:#f5f5f7}
        main {display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:16px}
        button {padding:0;border:1px solid #e5e5eb;border-radius:14px;background:white;cursor:zoom-in;overflow:hidden}
        button:hover,button:focus-visible {outline:2px solid #8163da;outline-offset:3px}
        main img {width:100%;aspect-ratio:1;object-fit:contain;padding:12px;display:block}
        dialog {border:0;border-radius:16px;padding:16px;max-width:95vw;background:white;cursor:zoom-out}
        dialog::backdrop {background:#171124bb} dialog img {max-width:85vw;max-height:85vh;display:block}
        @media(max-width:700px) {main {grid-template-columns:repeat(2,minmax(0,1fr))}}
        @media(max-width:360px) {main {grid-template-columns:1fr}}
        @media(prefers-color-scheme:dark) {
            body {background:#16141e} button,dialog {background:#24212e;border-color:#393342}
        }
        </style><main></main><dialog aria-label="Enlarged photo"><img alt="Similar photo"></dialog>
        <script type="application/json" id="photos">PHOTO_DATA</script><script>
        const candidates = JSON.parse(document.getElementById('photos').textContent);
        const grid = document.querySelector('main'), zoom = document.querySelector('dialog');
        const gallery = [], buttons = [], activeLoads = new Set(), shownUrls = new Set();
        let finished = false, selectedIndex = 0, zoomVersion = 0;
        document.title = 'Echo Lenz · Loading';
        grid.setAttribute('aria-busy', 'true');
        function loadImage(url) {
            return new Promise(resolve => {
                const image = new Image(); image.referrerPolicy = 'no-referrer';
                image.decoding = 'async';
                function settle(value) {
                    clearTimeout(timer); image.onload = image.onerror = null;
                    activeLoads.delete(cancel); resolve(value);
                }
                const cancel = () => { settle(null); image.removeAttribute('src'); };
                const timer = setTimeout(cancel, 8000);
                activeLoads.add(cancel);
                image.onload = () => settle(image.naturalWidth && image.naturalHeight ? image : null);
                image.onerror = () => settle(null); image.src = url;
            });
        }
        async function loadResult(urls) {
            for (const url of urls) {
                if (finished) return null;
                const image = await loadImage(url);
                if (image) { image.originalUrl = urls[urls.length - 1]; return image; }
            }
            return null;
        }
        async function openPhoto(index) {
            selectedIndex = (index + gallery.length) % gallery.length;
            const image = gallery[selectedIndex], version = ++zoomVersion;
            zoom.querySelector('img').src = image.src;
            if (!zoom.open) zoom.showModal();
            if (image.originalUrl !== image.src) {
                const original = await loadImage(image.originalUrl);
                if (original && version === zoomVersion && zoom.open) zoom.querySelector('img').src = original.src;
            }
        }
        async function showPhotos() {
            const pending = new Map(); let next = 0;
            function fillQueue() {
                while (next < candidates.length && pending.size < 5) {
                    pending.set(next, loadResult(candidates[next])); next++;
                }
            }
            fillQueue();
            for (let i = 0; i < candidates.length && gallery.length < 10; i++) {
                const image = await pending.get(i); pending.delete(i);
                if (image && !shownUrls.has(image.src)) {
                    shownUrls.add(image.src);
                    const index = gallery.length, button = document.createElement('button');
                    image.alt = 'Similar photo ' + (index + 1); button.type = 'button';
                    button.setAttribute('aria-label', 'Enlarge photo ' + (index + 1));
                    button.append(image); button.onclick = () => openPhoto(index);
                    gallery.push(image); buttons.push(button); grid.append(button);
                    document.title = 'Echo Lenz · ' + gallery.length + '/10';
                }
                if (gallery.length < 10) fillQueue();
            }
            finished = true;
            for (const cancel of [...activeLoads]) cancel();
            grid.setAttribute('aria-busy', 'false');
            document.title = 'Echo Lenz · ' + gallery.length + '/10';
            if (gallery.length < 10) console.warn('Only ' + gallery.length + ' photos could be loaded.');
        }
        zoom.onclick = event => { if (event.target === zoom) zoom.close(); };
        zoom.onclose = () => { zoomVersion++; zoom.querySelector('img').removeAttribute('src'); buttons[selectedIndex]?.focus(); };
        zoom.onkeydown = event => {
            if (event.key === 'ArrowLeft' || event.key === 'ArrowRight') {
                event.preventDefault(); openPhoto(selectedIndex + (event.key === 'ArrowRight' ? 1 : -1));
            }
        };
        window.addEventListener('pagehide', () => { finished = true; for (const cancel of [...activeLoads]) cancel(); });
        showPhotos();
        </script></html>"""
        page = page.replace("PHOTO_DATA", json.dumps(photos, ensure_ascii=True).replace("<", "\\u003c"))

        stage = "saving the results page"
        folder = Path(__file__).resolve().parent if "__file__" in globals() else Path.cwd()
        try:
            results_folder = folder / "EchoLenz_Results"
            results_folder.mkdir(exist_ok=True)
            run_folder = Path(tempfile.mkdtemp(prefix="search_", dir=results_folder))
            output = run_folder / "EchoLenz_Similar.html"
            output.write_text(page, encoding="utf-8")
        except OSError:
            output = Path(tempfile.mkdtemp(prefix="EchoLenz_")) / "EchoLenz_Similar.html"
            output.write_text(page, encoding="utf-8")
        print("Candidate results:", len(photos), "- the browser will display up to 10 working photos.")
        print("Saved:", str(output).encode("ascii", "backslashreplace").decode())
        try:
            if not webbrowser.open(output.as_uri()):
                print("Open the saved HTML file manually.")
        except (OSError, webbrowser.Error):
            print("Open the saved HTML file manually.")

    except requests.RequestException as error:
        status = error.response.status_code if error.response is not None else type(error).__name__
        print("Failed while", stage, "-", status)
        if status in (401, 403):
            print("The service rejected access. Check the key and account permissions.")
        elif status == 429:
            print("The service request limit was reached. Check your quota or try later.")
    except (ValueError, KeyError, TypeError, AttributeError):
        print("Unexpected API response while", stage, "- check your keys and account.")
    except OSError as error:
        print("File error while", stage, ":", error.errno, error.strerror)


if __name__ == "__main__":
    main()
