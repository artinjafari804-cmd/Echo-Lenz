"""Enter a Cloudflare token once, without echoing it to the terminal."""
import getpass
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    if not sys.stdin.isatty():
        raise SystemExit('Run START WITH CHAT.cmd in a terminal to enter the token.')
    path = ROOT / '.env'
    if not path.exists():
        path.write_bytes((ROOT / '.env.example').read_bytes())
    api_token = getpass.getpass('Enter your Cloudflare API Token: ').strip()
    if not api_token:
        print('No token entered. The website will still open; chat remains unavailable.')
        return
    if '\n' in api_token or '\r' in api_token:
        raise SystemExit('Invalid token.')
    lines = path.read_text(encoding='utf-8-sig').splitlines()
    changed = False
    for index, line in enumerate(lines):
        if line.startswith('CLOUDFLARE_API_TOKEN='):
            lines[index] = 'CLOUDFLARE_API_TOKEN=' + api_token
            changed = True
            break
    if not changed:
        lines.append('CLOUDFLARE_API_TOKEN=' + api_token)
    path.write_text('\n'.join(lines) + '\n', encoding='utf-8')
    print('Cloudflare chat is configured locally. The token is not added to the ZIP.')


if __name__ == '__main__':
    main()
