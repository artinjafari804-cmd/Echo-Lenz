"""Syntax check every executable inline script in the bundled page."""
from html.parser import HTMLParser
from pathlib import Path
import subprocess


class ScriptReader(HTMLParser):
    def __init__(self):
        super().__init__()
        self.current = None
        self.scripts = []

    def handle_starttag(self, tag, attrs):
        if tag == 'script':
            attributes = dict(attrs)
            self.current = [] if not attributes.get('src') and attributes.get('type', 'text/javascript') in ('text/javascript', 'module') else None

    def handle_data(self, data):
        if self.current is not None:
            self.current.append(data)

    def handle_endtag(self, tag):
        if tag == 'script' and self.current is not None:
            self.scripts.append(''.join(self.current))
            self.current = None


page = Path(__file__).resolve().parents[2] / 'site/index.html'
reader = ScriptReader()
reader.feed(page.read_text(encoding='utf-8'))
for number, script in enumerate(reader.scripts, 1):
    process = subprocess.run(['node', '--check', '-'], input=script, text=True, encoding='utf-8', capture_output=True)
    if process.returncode:
        raise SystemExit(f'inline script {number}: {process.stderr}')
print(f'{len(reader.scripts)} inline scripts pass node --check')
