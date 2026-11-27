#!/usr/bin/env python3
"""Record into a folder and play it all back in the browser.

    openaudio               # this folder
    openaudio ~/study/talk  # that folder (created if missing)

Same shape as openflashcards: one detached server on 127.0.0.1:PORT (fixed, so
Chrome remembers the mic permission), reused by later runs, exits after
IDLE_SECONDS with no requests. Folders must be under your home folder.
"""

import argparse
from datetime import datetime
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import subprocess
import sys
import threading
import time
from urllib.parse import parse_qs, quote, urlsplit
from urllib.request import urlopen

PAGE = Path(__file__).resolve().parent / 'index.html'
HOME = Path.home().resolve()
PORT = int(os.environ.get('OPENAUDIO_PORT', '8790'))
IDLE_SECONDS = 3 * 60 * 60
MAX_BYTES = 200 * 1024 * 1024
SIGNATURE = b'openaudio'
AUDIO = {'.webm': 'audio/webm', '.m4a': 'audio/mp4', '.mp4': 'audio/mp4', '.mp3': 'audio/mpeg',
         '.wav': 'audio/wav', '.ogg': 'audio/ogg', '.aac': 'audio/aac', '.flac': 'audio/flac'}
RECORD_TYPES = {'audio/webm': '.webm', 'audio/mp4': '.m4a', 'audio/ogg': '.ogg'}


def folder_for(relative):
    """~/relative, refusing hidden folders and anything that resolves outside home."""
    if any(p.startswith('.') for p in Path(relative).parts):
        return None
    path = (HOME / relative).resolve()
    return path if path.is_relative_to(HOME) and path.is_dir() else None


def audio_file(folder, name):
    if not name or name.startswith('.') or Path(name).name != name:
        return None
    path = (folder / name).resolve()
    return path if path.is_relative_to(HOME) and path.is_file() and path.suffix.lower() in AUDIO else None


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_args):
        pass

    def reply(self, body, mime, status=200):
        self.send_response(status)
        self.send_header('Content-Type', mime)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(body)

    def reply_json(self, data, status=200):
        self.reply(json.dumps(data).encode(), 'application/json', status)

    def request_parts(self):
        """(route, query) for a request addressed to this machine, else None."""
        self.server.last_request = time.monotonic()
        if self.headers.get('Host', '') not in (f'127.0.0.1:{PORT}', f'localhost:{PORT}'):
            self.send_error(403)
            return None
        url = urlsplit(self.path)
        return url.path, {k: v[0] for k, v in parse_qs(url.query).items()}

    def do_GET(self):
        parts = self.request_parts()
        if not parts:
            return
        route, query = parts
        if route == '/_ping':
            return self.reply(SIGNATURE, 'text/plain')
        if route == '/':
            return self.reply(PAGE.read_bytes(), 'text/html; charset=utf-8')
        folder = folder_for(query.get('dir', ''))
        if folder and route == '/_list':
            names = sorted(p.name for p in folder.iterdir() if audio_file(folder, p.name))
            modified = {n: (folder / n).stat().st_mtime for n in names}  # renaming keeps this
            return self.reply_json({'folder': str(folder), 'files': names, 'modified': modified})
        if folder and route == '/_file':
            path = audio_file(folder, query.get('name', ''))
            if path:
                return self.reply(path.read_bytes(), AUDIO[path.suffix.lower()])
        self.send_error(404)

    def do_POST(self):
        parts = self.request_parts()
        if not parts:
            return
        route, query = parts
        # Only our own page may write: other sites send their own Origin.
        if self.headers.get('Origin') != 'http://' + self.headers['Host']:
            return self.send_error(403)
        folder = folder_for(query.get('dir', ''))
        if folder and route == '/_delete':
            return self.delete(folder, query.get('name', ''))
        if folder and route == '/_rename':
            return self.rename(folder, query.get('name', ''), query.get('to', ''))
        suffix = RECORD_TYPES.get(self.headers.get('Content-Type', '').split(';')[0])
        size = int(self.headers.get('Content-Length') or 0)
        if route != '/_record' or not folder or not suffix or not 0 < size <= MAX_BYTES:
            return self.send_error(400)
        data = self.rfile.read(size)
        stem = datetime.now().strftime('rec-%Y%m%d-%H%M%S-%f')[:-3]
        with open(folder / (stem + suffix), 'xb') as out:  # never overwrites
            out.write(data)
        self.reply_json({'name': stem + suffix})

    def rename(self, folder, name, stem):
        """Give a recording a new name, keeping its extension; never overwrites."""
        if not audio_file(folder, name):
            return self.send_error(404)
        stem = stem.strip()
        if not stem or stem.startswith('.') or any(c in stem for c in '/\\\0'):
            return self.send_error(400)
        old = folder / name
        new = folder / (stem + old.suffix)
        try:
            if new.exists() and not new.samefile(old):  # samefile: only the case changed
                return self.send_error(409)
            old.rename(new)
        except (OSError, ValueError):  # e.g. name too long
            return self.send_error(400)
        self.reply_json({'name': new.name})

    def delete(self, folder, name):
        """Move one recording to the macOS Trash, so it can be put back."""
        if not audio_file(folder, name):
            return self.send_error(404)
        if subprocess.run(['/usr/bin/trash', str(folder / name)], capture_output=True).returncode:
            return self.send_error(500)
        self.reply_json({'name': name})


def serve():
    server = ThreadingHTTPServer(('127.0.0.1', PORT), Handler)
    server.last_request = time.monotonic()

    def watchdog():
        while time.monotonic() - server.last_request < IDLE_SECONDS:
            time.sleep(60)
        server.shutdown()
    threading.Thread(target=watchdog, daemon=True).start()
    server.serve_forever(poll_interval=0.5)


def ping():
    try:
        with urlopen(f'http://127.0.0.1:{PORT}/_ping', timeout=0.5) as r:
            return 'up' if r.read() == SIGNATURE else 'other'
    except OSError as e:
        return 'other' if hasattr(e, 'code') else 'down'


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('folder', type=Path, nargs='?', default=Path('.'), help='where recordings live (default: current folder)')
    parser.add_argument('--no-open', action='store_true', help='print the URL only')
    parser.add_argument('--_serve', action='store_true', help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args._serve:
        return serve()

    folder = args.folder.expanduser().resolve()
    if not folder.is_relative_to(HOME) or any(p.startswith('.') for p in folder.relative_to(HOME).parts):
        parser.error(f'the folder must be under {HOME} and not hidden')
    if folder.is_file():
        parser.error(f'that is a file, give a folder: {folder}')
    folder.mkdir(parents=True, exist_ok=True)

    state = ping()
    if state == 'other':
        raise SystemExit(f'Port {PORT} is used by another program; set OPENAUDIO_PORT to a free port.')
    if state == 'down':
        log = HOME / '.cache' / 'openaudio.log'
        log.parent.mkdir(parents=True, exist_ok=True)
        with log.open('ab') as out:
            subprocess.Popen([sys.executable, str(Path(__file__).resolve()), '--_serve'],
                             stdin=subprocess.DEVNULL, stdout=out, stderr=out, start_new_session=True)
        for _ in range(100):
            if ping() == 'up':
                break
            time.sleep(0.05)
        else:
            raise SystemExit(f'Server did not start; see {log}')

    relative = folder.relative_to(HOME).as_posix()
    url = f'http://127.0.0.1:{PORT}/?dir=' + quote('' if relative == '.' else relative)
    print(url)
    if not args.no_open:
        if subprocess.run(['open', '-a', 'Google Chrome', url], capture_output=True).returncode:
            subprocess.run(['open', url])


if __name__ == '__main__':
    main()
