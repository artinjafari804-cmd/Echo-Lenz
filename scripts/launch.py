"""Start API independently, check readiness, then open website."""
import argparse
import json
import socket
import os
from pathlib import Path
import subprocess
import sys
import time
import threading
import urllib.request
import webbrowser

ROOT = Path(__file__).resolve().parents[1]
BUILD = 'echo-lenz-idea-restored-2026-12-01-face-v65'

def open_site(url):
    address = url + '/?v=restored-face-v65#home'
    print('Opening:', address, flush=True)
    try:
        if os.name == 'nt':
            os.startfile(address)
            return
    except OSError:
        pass
    if not webbrowser.open(address):
        print('Browser did not open automatically. Paste the address above into your browser.', flush=True)

def open_when_ready(url):
    for _ in range(120):
        state = health(url)
        if state and state.get('build') == BUILD:
            open_site(url)
            return
        time.sleep(0.25)
    print('Server did not respond; the browser was not opened.', flush=True)

def configured_port():
    port = os.environ.get('API_PORT', '8767')
    path = ROOT / '.env'
    if path.exists() and 'API_PORT' not in os.environ:
        for line in path.read_text(encoding='utf-8-sig').splitlines():
            if line.strip().startswith('API_PORT='):
                port = line.split('=', 1)[1].strip()
    return int(port)

def health(url):
    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(url + '/health', timeout=3) as response:
            return json.load(response)
    except (OSError, ValueError):
        return None


def stop_older_project_server(port):
    """Stop only this project's own server when it still occupies our port."""
    try:
        import psutil
        expected = {(ROOT / 'scripts' / 'server.py').resolve(),
                    (ROOT / 'scripts' / 'launch.py').resolve()}
        for connection in psutil.net_connections(kind='tcp'):
            if not connection.laddr or connection.laddr.port != port or not connection.pid:
                continue
            process = psutil.Process(connection.pid)
            if any(Path(arg).resolve() in expected for arg in process.cmdline()):
                process.terminate()
                process.wait(timeout=8)
                return True
    except Exception:
        pass
    return False

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--no-browser', action='store_true')
    parser.add_argument('--foreground', action='store_true')
    args = parser.parse_args()
    preferred = configured_port()
    if preferred != 8767:
        raise SystemExit('Set API_PORT=8767 in .env; the launcher chooses a fallback port automatically.')
    port = None
    # Never open a stale build. Try the next free local port if a prior process
    # or another application owns the preferred address.
    for candidate in range(preferred, preferred + 8):
        candidate_url = f'http://127.0.0.1:{candidate}'
        with socket.socket() as sock:
            try:
                sock.bind(('127.0.0.1', candidate))
                port = candidate
                break
            except OSError:
                existing = health(candidate_url)
                if existing and existing.get('build') == BUILD:
                    print('Echo Lenz is already running.', flush=True)
                    if not args.no_browser:
                        open_site(candidate_url)
                    return
                if existing and existing.get('service') == 'echo-lenz-original-model' and stop_older_project_server(candidate):
                    port = candidate
                    break
    if port is None:
        raise SystemExit('No free local port from 8767 to 8774. Close another local service and retry.')
    os.environ['API_PORT'] = str(port)
    url = f'http://127.0.0.1:{port}'
    print('Using local port:', port, flush=True)
    if args.foreground:
        from server import create_server
        with create_server() as httpd:
            print('Echo Lenz is running. Keep this window open while using the site.', flush=True)
            if not args.no_browser:
                threading.Thread(target=open_when_ready, args=(url,), daemon=True).start()
            try:
                httpd.serve_forever()
            except KeyboardInterrupt:
                print('Echo Lenz stopped.', flush=True)
        return
    token = os.environ.get('CLOUDFLARE_API_TOKEN', '').strip()
    if not token and (ROOT / '.env').exists():
        for line in (ROOT / '.env').read_text(encoding='utf-8-sig').splitlines():
            if line.strip().startswith('CLOUDFLARE_API_TOKEN='):
                token = line.split('=', 1)[1].strip().strip('"').strip("'")
    state = None
    if True:
        logs = ROOT / 'logs'
        logs.mkdir(exist_ok=True)
        log_path = logs / 'server.log'
        options = {'cwd': str(ROOT), 'stdin': subprocess.DEVNULL,
                   'env': {**os.environ, 'API_PORT': str(port), 'PYTHONUNBUFFERED': '1',
                           'CLOUDFLARE_API_TOKEN': token},
                   'close_fds': True}
        if os.name == 'nt':
            options['creationflags'] = subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP
        else:
            options['start_new_session'] = True
        with log_path.open('ab') as output:
            process = subprocess.Popen([sys.executable, str(ROOT / 'scripts/server.py')],
                                       stdout=output, stderr=output, **options)
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            state = health(url)
            if state and state.get('build') == BUILD:
                break
            if process.poll() is not None:
                raise SystemExit(f'Server exited. See {log_path}')
            time.sleep(0.2)
        else:
            raise SystemExit(f'Server did not become ready. See {log_path}')
    print('Echo Lenz is ready.', flush=True)
    print('Search key present (provider status not checked):', bool(state.get('search_configured')), flush=True)
    print('Remote chat key present (provider status not checked):', bool(state.get('chat_remote_configured')), flush=True)
    if not args.no_browser:
        open_site(url)

if __name__ == '__main__':
    main()
