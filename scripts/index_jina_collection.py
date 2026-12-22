"""Index a small set of real photographs into the separate jina-clip-v2 collection.

Photographs come from the project's existing Google Images providers. The
script does not replace browser color features or any other embedding store.
"""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location('echo_server', ROOT / 'scripts' / 'server.py')
server = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(server)

TOPICS = [
    'red running shoes with white soles product photo',
    'white leather sneakers product photo',
    'blue sports car on a road photo',
    'ceramic coffee cup on a wooden table photo',
    'alpine lake and mountains landscape photo',
    'astronaut in a white space suit photo',
    'yellow bicycle on a city street photo',
    'close up of a red rose flower photo',
    'golden retriever dog portrait photo',
    'vintage film camera on a desk photo',
]


def index_topic(topic):
    try:
        matches, provider = server.google_images_with_fallback(topic, 'serpapi')
    except (OSError, ValueError, server.requests.RequestException):
        print(topic + ': image search unavailable', flush=True)
        return False
    for match in matches[:8]:
        thumbnail = match.get('thumbnail') if isinstance(match, dict) else ''
        try:
            image = server.download_gstatic_jpeg(thumbnail)
        except (OSError, ValueError, server.requests.RequestException):
            continue
        saved = server.jina.index_image(
            image,
            title=match.get('title') or topic,
            source_name=match.get('source') or '',
            source_page=match.get('link') or '',
        )
        print(f'{topic}: {"added" if saved["indexed"] else "already stored"} via {provider}', flush=True)
        return True
    print(f'{topic}: no usable photograph', flush=True)
    return False


def main():
    added = 0
    for topic in TOPICS:
        if index_topic(topic):
            added += 1
    status = server.jina.collection_status()
    print(f'Collection {status["collection"]}: {status["compatible"]} compatible images, {added} topics stored this run.', flush=True)


if __name__ == '__main__':
    main()
