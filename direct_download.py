"""Download a direct HTTP file and resume a verified partial response."""
from email.message import Message
import http.client
import json
import os
from pathlib import Path
import re
import threading
import time
from urllib.parse import unquote, urlsplit
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


def file_name(url, disposition=None):
    header = Message()
    if disposition:
        header['Content-Disposition'] = disposition
    name = header.get_filename() or unquote(urlsplit(url).path.rsplit('/', 1)[-1])
    name = re.split(r'[/\\]', name)[-1]
    name = ''.join(ch for ch in name if ch.isprintable()).strip().lstrip('.')
    return name or 'Download'


class DirectRunner:
    def __init__(self, job_id, emit):
        self.job_id = job_id
        self.emit = emit
        self.stopped = threading.Event()
        self.stop_result = 'cancelled'

    def pause(self):
        self.stop_result = 'paused'
        self.stopped.set()

    def cancel(self):
        self.stop_result = 'cancelled'
        self.stopped.set()

    def run(self, url, options, sizes=None):
        try:
            return self._download(url, Path(options['folder']).expanduser())
        except (OSError, ValueError, EOFError, http.client.HTTPException) as exc:
            if isinstance(exc, HTTPError):
                retryable = exc.code in (408, 429, 500, 502, 503, 504)
            else:
                retryable = isinstance(exc, (URLError, TimeoutError, ConnectionError, EOFError,
                                             http.client.IncompleteRead, http.client.RemoteDisconnected))
            return {'result': self.stop_result if self.stopped.is_set() else 'failed',
                    'paths': [], 'error': str(exc), 'retryable': retryable}

    def discard(self, folder):
        for suffix in ('part', 'json'):
            try:
                (Path(folder).expanduser() / f'.mactube-{self.job_id}.{suffix}').unlink(missing_ok=True)
            except OSError as exc:
                self.emit('log', self.job_id, f'Could not remove partial file: {exc}')

    def _download(self, url, folder):
        folder.mkdir(parents=True, exist_ok=True)
        partial = folder / f'.mactube-{self.job_id}.part'
        metadata = partial.with_suffix('.json')
        try:
            saved = json.loads(metadata.read_text())
            offset = partial.stat().st_size if saved.get('validator') else 0
        except (OSError, ValueError):
            saved, offset = {}, 0
        headers = {'Accept-Encoding': 'identity'}
        if offset:
            headers.update({'Range': f'bytes={offset}-', 'If-Range': saved['validator']})
        try:
            response = urlopen(Request(url, headers=headers), timeout=10)
        except HTTPError as exc:
            if exc.code != 416 or not offset:
                raise
            exc.close()
            offset = 0
            response = urlopen(Request(url, headers={'Accept-Encoding': 'identity'}), timeout=10)
        with response:
            validator = response.headers.get('ETag')
            if not validator or validator.startswith('W/'):
                validator = response.headers.get('Last-Modified')
            length = response.headers.get('Content-Length')
            total = int(length) if length is not None else None
            if response.status == 206:
                match = re.fullmatch(r'bytes (\d+)-(\d+)/(\d+)', response.headers.get('Content-Range', ''))
                if not offset or not match or response.geturl() != saved.get('url') or validator != saved['validator']:
                    raise ValueError('The server returned an unsafe partial response.')
                start, end, total = map(int, match.groups())
                if start != offset or end != total - 1:
                    raise ValueError('The server returned an unexpected byte range.')
            elif response.status == 200:
                offset = 0
            else:
                raise ValueError(f'Unexpected HTTP status {response.status}.')
            name = file_name(response.geturl(), response.headers.get('Content-Disposition'))
            downloaded = offset
            started = last_emit = time.monotonic()
            # Truncate first on full responses so stale bytes never get a new validator.
            with partial.open('ab' if offset else 'wb') as stream:
                metadata.write_text(json.dumps({'url': response.geturl(), 'validator': validator}))
                while not self.stopped.is_set():
                    chunk = response.read1(128 * 1024)
                    if not chunk:
                        break
                    stream.write(chunk)
                    downloaded += len(chunk)
                    now = time.monotonic()
                    if now - last_emit >= 0.15:
                        last_emit = now
                        speed = (downloaded - offset) / (now - started)
                        self.emit('progress', self.job_id, {
                            'stage': 'Downloading', 'percent': min(100, downloaded * 100 / total) if total else 0,
                            'downloaded': downloaded, 'total': total, 'estimated': False, 'title': name,
                            'speed': speed, 'eta': (total - downloaded) / speed if total and speed else None,
                        })
        if self.stopped.is_set() and (total is None or downloaded != total):
            return {'result': self.stop_result, 'paths': []}
        if total is not None and downloaded != total:
            raise EOFError('The connection closed before the file finished.')
        target = folder / name
        counter = 1
        while True:
            try:
                os.link(partial, target)
                break
            except FileExistsError:
                target = folder / f'{Path(name).stem} ({counter}){Path(name).suffix}'
                counter += 1
        partial.unlink()
        metadata.unlink(missing_ok=True)
        return {'result': 'done', 'paths': [str(target)], 'title': target.name, 'note': ''}
