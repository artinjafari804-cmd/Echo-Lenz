"""One real search using a generated test image; never uploads personal files."""
import base64
import json
import math
import struct
import zlib
import requests
from server import search


def chunk(kind, data):
    return struct.pack('!I', len(data)) + kind + data + struct.pack('!I', zlib.crc32(kind + data) & 0xffffffff)


pixels = bytearray()
for y in range(256):
    pixels.append(0)
    for x in range(256):
        radius = math.hypot(x - 128, y - 128)
        if radius < 52:
            color = (25, 42, 67)
        elif radius < 67:
            color = (130, 135, 145)
        elif 30 < x < 225 and 65 < y < 195:
            color = (45, 45, 50)
        else:
            color = (235, 235, 240)
        pixels.extend(color)
image = b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('!IIBBBBB', 256, 256, 8, 2, 0, 0, 0)) + chunk(b'IDAT', zlib.compress(pixels)) + chunk(b'IEND', b'')
try:
    result = search({'image': 'data:image/png;base64,' + base64.b64encode(image).decode(), 'consent': True, 'mode': 'full'})
    print(json.dumps({'live_search': 'ok', 'results': len(result['results']), 'model': result['model']}))
except requests.HTTPError as exc:
    print(json.dumps({'live_search': 'provider_rejected', 'http_status': exc.response.status_code if exc.response is not None else None}))
    raise SystemExit(1)
except requests.RequestException as exc:
    print(json.dumps({'live_search': 'connection_failed', 'error_type': type(exc).__name__}))
    raise SystemExit(2)
except (ValueError, KeyError, OSError, RuntimeError) as exc:
    print(json.dumps({'live_search': 'invalid_response', 'error_type': type(exc).__name__}))
    raise SystemExit(3)
