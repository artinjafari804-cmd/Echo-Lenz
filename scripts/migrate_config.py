"""Prepare this copy's local settings without putting credentials in the ZIP."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
KEYS = ('SEARCHAPI_API_KEY', 'FREEIMAGE_HOST_API_KEY', 'IMGBB_API_KEY',
        'SERPAPI_API_KEY')


def values(path):
    if not path.is_file():
        return {}
    parsed = {}
    for line in path.read_text(encoding='utf-8-sig').splitlines():
        if '=' in line and not line.lstrip().startswith('#'):
            key, value = line.split('=', 1)
            parsed[key.strip()] = value.strip().strip('"').strip("'")
    return parsed


def main():
    target = ROOT / '.env'
    if not target.exists():
        target.write_bytes((ROOT / '.env.example').read_bytes())
    current = values(target)
    previous = ROOT.parent.parent / 'EchoLenz - Complete Project' / '.env'
    candidates = [previous]
    if os.environ.get('OneDrive'):
        candidates.append(Path(os.environ['OneDrive']) / 'Documents' /
                          'innovers challenge 5' / 'EchoLenz - Complete Project' / '.env')
    candidates.append(Path.home() / 'OneDrive' / 'Documents' /
                      'innovers challenge 5' / 'EchoLenz - Complete Project' / '.env')
    migrated = []
    for source in candidates:
        if source.resolve() == target.resolve() or not source.is_file():
            continue
        old = values(source)
        for key in KEYS:
            if not current.get(key) and old.get(key):
                current[key] = old[key]
                migrated.append(key)
        if migrated:
            break
    lines = target.read_text(encoding='utf-8-sig').splitlines()
    updated = []
    seen = set()
    for line in lines:
        if '=' in line and not line.lstrip().startswith('#'):
            key = line.split('=', 1)[0].strip()
            if key == 'API_PORT':
                line = 'API_PORT=8765'
            elif key in migrated:
                line = f'{key}={current[key]}'
            seen.add(key)
        updated.append(line)
    if 'API_PORT' not in seen:
        updated.append('API_PORT=8765')
    for key in migrated:
        if key not in seen:
            updated.append(f'{key}={current[key]}')
    target.write_text('\n'.join(updated) + '\n', encoding='utf-8')
    print('Local search settings ready.' if (current.get('SEARCHAPI_API_KEY') or current.get('SERPAPI_API_KEY'))
          else 'Search keys are missing. Add them to .env to use online search.')


if __name__ == '__main__':
    main()
