"""Build yt-dlp commands, track overall progress, and run/cancel downloads.

Nothing here touches the UI: DownloadRunner reports through an ``emit``
callback, which the UI turns into a thread-safe Qt signal.
"""
from __future__ import annotations

import os
import re
import shutil
import signal
import subprocess
import threading
import time
from pathlib import Path
from typing import Callable

from config import APP_DIR, ARCHIVE_PATH, PATHS_DIR

# The progress templates below and the parsers in ProgressTracker must stay in sync.
PROGRESS = re.compile(r'^MACTUBE_PROGRESS\|(.*)$')
POSTPROCESS = re.compile(r'^MACTUBE_PP\|([^|]*)\|([^|]*)$')
FORMATS_LINE = re.compile(r'^\[info\] .*: Downloading \d+ format\(s\): (\S+)')
ITEM_LINE = re.compile(r'^\[download\] Downloading item (\d+) of (\d+)')
ANSI = re.compile(r'\x1b\[[0-9;]*m')

STAGES = {'Merger': 'Merging video and audio', 'ExtractAudio': 'Converting audio',
          'FFmpegExtractAudio': 'Converting audio', 'VideoRemuxer': 'Remuxing video',
          'FFmpegVideoRemuxer': 'Remuxing video', 'EmbedSubtitle': 'Embedding subtitles',
          'FFmpegEmbedSubtitle': 'Embedding subtitles', 'EmbedThumbnail': 'Embedding cover art',
          'Metadata': 'Writing metadata', 'FFmpegMetadata': 'Writing metadata',
          'MoveFiles': 'Finishing', 'FixupM4a': 'Fixing container', 'FixupM3u8': 'Fixing container',
          'ThumbnailsConvertor': 'Preparing cover art', 'FFmpegThumbnailsConvertor': 'Preparing cover art'}


def missing_dependencies() -> list[str]:
    return [p for p in ('yt-dlp', 'ffmpeg') if not shutil.which(p)]


def subtitle_failure(job: dict) -> str | None:
    """Recognize subtitle download errors, including jobs restored from disk."""
    options = job.get('options') or {}
    if job.get('status') != 'failed' or options.get('direct') or not options.get('subtitles'):
        return None
    error = job.get('error') or ''
    match = re.search(r"unable to download (?:video )?subtitles(?: for ['\"]([^'\"]+)['\"])?",
                      error, re.IGNORECASE)
    if not match:
        return None
    language = match[1] or options.get('language')
    label = f'Subtitles ({language})' if language else 'Subtitles'
    reason = 'Too many requests (429)' if '429' in error else 'Download failed'
    return f'{label} · {reason}'


def clean_language(lang: str | None) -> str:
    lang = (lang or 'en').strip()
    return lang if re.fullmatch(r'[A-Za-z]{2,3}(?:-[A-Za-z0-9]{2,8})*', lang) else 'en'


# ffmpeg args for yt-dlp's thumbnail converter: centre-crop to a square, high-quality JPEG.
SQUARE_ART = ("ThumbnailsConvertor+FFmpeg_o:-c:v mjpeg -qmin 1 -q:v 2 "
              "-vf crop=\"'if(gt(ih,iw),iw,ih)':'if(gt(iw,ih),ih,iw)'\"")


def _audio_extract(afmt: str) -> list[str]:
    """Always run ExtractAudio: even 'Original' must leave the .webm container, which can't hold
    cover art. Without --audio-format yt-dlp keeps the codec and remuxes (Opus -> .opus)."""
    if afmt == 'MP3':
        return ['-x', '--audio-format', 'mp3', '--audio-quality', '0']
    if afmt == 'M4A':
        return ['-x', '--audio-format', 'm4a']
    return ['-x']


def is_audio_job(options: dict) -> bool:
    selected = None if options.get('playlist') else options.get('selected_format')
    return (selected['kind'] == 'audio') if selected else options.get('mode') == 'audio'


def has_cover_art(path: str) -> bool:
    """True if the file has an embedded picture stream (checked with ffprobe)."""
    ffprobe = shutil.which('ffprobe')
    if not ffprobe:
        return True  # can't check; don't raise a false alarm
    try:
        done = subprocess.run([ffprobe, '-v', 'error', '-show_entries', 'stream_disposition=attached_pic',
                               '-of', 'csv=p=0', path], capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.TimeoutExpired):
        return True
    return '1' in done.stdout.split()


def build_command(url: str, options: dict, paths_file: Path | None = None) -> list[str]:
    playlist = bool(options.get('playlist'))
    audio_mode = options.get('mode') == 'audio'
    vfmt = options.get('video_format', 'MP4')
    afmt = options.get('audio_format', 'MP3')
    cmd = ['yt-dlp', '--newline', '--progress', '--color', 'never', '--continue', '--no-overwrites',
           '--windows-filenames', '--trim-filenames', '180',
           '--progress-template',
           'download:MACTUBE_PROGRESS|%(progress._percent_str)s|%(progress.downloaded_bytes)s|'
           '%(progress.total_bytes)s|%(progress.total_bytes_estimate)s|%(progress.speed)s|'
           '%(progress.eta)s|%(info.format_id)s|%(info.title)s',
           '--progress-template', 'postprocess:MACTUBE_PP|%(progress.postprocessor)s|%(progress.status)s',
           '--yes-playlist' if playlist else '--no-playlist',
           '-P', str(Path(options['folder']).expanduser()),
           '-o', '%(playlist_title,NA)s/%(playlist_index,NA)s - %(title)s [%(id)s].%(ext)s'
           if playlist else '%(title)s [%(id)s].%(ext)s']
    if paths_file is not None:
        cmd += ['--print-to-file', 'after_move:%(filepath)s', str(paths_file)]
    if playlist and options.get('playlist_items'):
        cmd += ['--playlist-items', ','.join(str(i) for i in options['playlist_items'])]
    if options.get('archive'):
        APP_DIR.mkdir(parents=True, exist_ok=True)
        cmd += ['--download-archive', str(ARCHIVE_PATH)]

    selected = None if playlist else options.get('selected_format')
    if selected:
        # A format ID is bound to the inspected URL; the UI only passes it when they match.
        cmd += ['-f', selected['selector']]
        audio_mode = selected['kind'] == 'audio'
        if audio_mode:
            cmd += _audio_extract(afmt)
        else:
            cmd += ['--merge-output-format', vfmt.lower()]
            if vfmt == 'MP4':
                cmd += ['--remux-video', 'mp4']
    elif audio_mode:
        cmd += ['-f', 'ba[ext=m4a]/ba/b' if afmt == 'M4A' else 'ba/b'] + _audio_extract(afmt)
    else:
        # The quality cap is a class (1080, 720, …). 'res:N' prefers the best stream whose SHORT side
        # is ≤ N, which handles widescreen films (2048×858) and vertical Shorts (1080×1920)
        # correctly, unlike a [height<=N] filter. preview._video_rank mirrors this order.
        cap = options.get('max_height')
        res = f'res:{int(cap)}' if cap else 'res'
        if vfmt == 'WEBM':
            cmd += ['-f', 'bv*[ext=webm]+ba[ext=webm]/bv*+ba/b', '-S', f'{res},fps,vcodec:vp9,acodec:opus']
        else:
            cmd += ['-f', 'bv*+ba/b']
            if vfmt == 'MP4' and options.get('compatible', True):
                # At equal resolution and frame rate prefer H.264/AAC (QuickTime-playable).
                cmd += ['-S', f'{res},fps,vcodec:h264,acodec:aac']
            else:
                cmd += ['-S', f'{res},fps']
        cmd += ['--merge-output-format', vfmt.lower()]
        if vfmt == 'MP4':
            cmd += ['--remux-video', 'mp4']

    is_video = not audio_mode
    if options.get('subtitles'):
        cmd += ['--write-subs', '--write-auto-subs', '--sub-langs', clean_language(options.get('language'))]
        if options.get('embed_subtitles') and is_video:
            cmd += ['--embed-subs']
    if not is_video:
        # Music always gets cover art: the thumbnail centre-cropped to a square, embedded as JPEG.
        cmd += ['--embed-thumbnail', '--convert-thumbnails', 'jpg', '--ppa', SQUARE_ART]
    elif options.get('thumbnail'):
        cmd += ['--embed-thumbnail', '--convert-thumbnails', 'jpg'] if vfmt in ('MP4', 'MKV') \
            else ['--write-thumbnail']
    if options.get('metadata'):
        cmd += ['--add-metadata']
    cmd += ['--', url]
    return cmd


def _number(text: str) -> float | None:
    text = text.strip()
    if text in ('NA', 'None', ''):
        return None
    try:
        return float(text)
    except ValueError:
        return None


def parse_progress(line: str) -> dict | None:
    match = PROGRESS.match(line)
    if not match:
        return None
    parts = match.group(1).split('|', 7)
    if len(parts) != 8:
        return None
    downloaded, total, estimate = (_number(p) for p in parts[1:4])
    if downloaded is not None and (total or estimate):
        percent = downloaded / (total or estimate) * 100
    else:
        try:
            percent = float(parts[0].strip().replace('%', ''))
        except ValueError:
            percent = 0.0
    return {'fraction': max(0., min(1., percent / 100)),
            'downloaded': int(downloaded) if downloaded is not None else None,
            'total': int(total or estimate) if (total or estimate) else None,
            'estimated': not total, 'speed': _number(parts[4]), 'eta': _number(parts[5]),
            'format_id': parts[6].strip(), 'title': parts[7].strip()}


class ProgressTracker:
    """Turns yt-dlp's per-stream output into one overall percentage.

    yt-dlp reports each stream (video, then audio) and each playlist item
    separately, so its raw percentage restarts several times. Streams are
    weighted by size (from the preview, or from what yt-dlp reports) so the
    bar never jumps backwards.
    """

    def __init__(self, sizes: dict[str, int] | None = None):
        self.sizes = dict(sizes or {})
        self.item, self.items = 1, 1
        self.streams: list[str] = []
        self.done: set[str] = set()
        self.current: str | None = None
        self.fraction = 0.0
        self.stage = 'Starting'
        self.title = ''
        self.speed = self.eta = None
        self.downloaded = self.total = None
        self.estimated = True
        self.note = ''
        self.error = ''

    def _item_fraction(self) -> float:
        streams = self.streams or ([self.current] if self.current else [])
        if not streams:
            return 0.0
        weights = [self.sizes.get(s) for s in streams]
        if not all(weights):
            weights = [1] * len(streams)
        total = sum(weights)
        done = sum(w for s, w in zip(streams, weights) if s in self.done)
        if self.current in streams and self.current not in self.done:
            done += weights[streams.index(self.current)] * self.fraction
        return min(1.0, done / total)

    @property
    def percent(self) -> float:
        # Post-processing (merge, convert…) means this item's streams are done, but some
        # processors (thumbnail conversion) run BEFORE any stream starts: those mustn't count.
        post = self.stage not in ('Starting', 'Downloading') and (self.current or self.done)
        item_fraction = 1.0 if post else self._item_fraction()
        return max(0.0, min(100.0, (self.item - 1 + item_fraction) / max(1, self.items) * 100))

    @property
    def part(self) -> str:
        if len(self.streams) == 2 and self.current in self.streams:
            return ('Video', 'Audio')[self.streams.index(self.current)]
        return ''

    def snapshot(self) -> dict:
        return {'percent': self.percent, 'stage': self.stage, 'part': self.part,
                'item': self.item, 'items': self.items, 'speed': self.speed, 'eta': self.eta,
                'downloaded': self.downloaded, 'total': self.total, 'estimated': self.estimated,
                'title': self.title}

    def feed(self, line: str) -> str:
        """Consume one output line. Returns 'progress', 'stage' or 'log'."""
        progress = parse_progress(line)
        if progress:
            fid = progress['format_id']
            if fid and fid != self.current:
                if self.current:
                    self.done.add(self.current)
                self.current = fid
            if progress['total'] and fid and fid not in self.sizes:
                self.sizes[fid] = progress['total']
            self.fraction = progress['fraction']
            self.stage = 'Downloading'
            self.speed, self.eta = progress['speed'], progress['eta']
            self.downloaded, self.total = progress['downloaded'], progress['total']
            self.estimated = progress['estimated']
            if progress['title'] and progress['title'] != 'NA':
                self.title = progress['title']
            return 'progress'
        match = POSTPROCESS.match(line)
        if match:
            name, status = match.groups()
            if status != 'finished':
                if self.current:
                    self.done.add(self.current)
                self.stage = STAGES.get(name, 'Processing')
                self.speed = self.eta = None
            return 'stage'
        match = ITEM_LINE.match(line)
        if match:
            self.item, self.items = int(match.group(1)), int(match.group(2))
            self.streams, self.done, self.current, self.fraction = [], set(), None, 0.0
            self.stage = 'Starting'
            return 'stage'
        match = FORMATS_LINE.match(line)
        if match:
            self.streams = match.group(1).split('+')
            return 'log'
        if 'has already been recorded in the archive' in line:
            self.note = 'Skipped — already in your download history'
        elif 'has already been downloaded' in line:
            self.note = 'Already downloaded'
        elif line.startswith('ERROR:'):
            self.error = line[6:].strip()
        return 'log'


class DownloadRunner:
    """Runs a single yt-dlp job. One instance per job, so jobs cancel independently."""

    def __init__(self, job_id: str, emit: Callable):
        self.job_id = job_id
        self.emit = emit
        self.process: subprocess.Popen | None = None
        self.lock = threading.Lock()
        self.cancelled = threading.Event()
        self.paused = False

    def run(self, url: str, options: dict, sizes: dict | None = None) -> dict:
        tracker = ProgressTracker(sizes)
        paths_file = PATHS_DIR / f'{self.job_id}.txt'
        result = 'failed'
        try:
            PATHS_DIR.mkdir(parents=True, exist_ok=True)
            paths_file.unlink(missing_ok=True)
            Path(options['folder']).expanduser().mkdir(parents=True, exist_ok=True)
            cmd = build_command(url, options, paths_file)
            self.emit('log', self.job_id, '$ ' + ' '.join(cmd[:1] + ['…', cmd[-1]]))
            # Own process group so cancel also stops the ffmpeg children yt-dlp spawns.
            process = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                       text=True, encoding='utf-8', errors='replace', bufsize=1,
                                       start_new_session=True)
            with self.lock:
                self.process = process
                if self.cancelled.is_set():
                    self._terminate()
                elif self.paused:
                    self._signal_group(signal.SIGSTOP)
            assert process.stdout is not None
            last_emit = 0.0
            for raw in process.stdout:
                line = ANSI.sub('', raw).strip()
                if not line:
                    continue
                kind = tracker.feed(line)
                now = time.monotonic()
                if kind == 'stage' or (kind == 'progress' and now - last_emit > 0.15):
                    last_emit = now
                    self.emit('progress', self.job_id, tracker.snapshot())
                elif kind == 'log':
                    self.emit('log', self.job_id, line)
            code = process.wait()
            if self.cancelled.is_set():
                result = 'cancelled'
            elif code:
                result = 'failed'
                if not tracker.error:
                    tracker.error = f'yt-dlp exited with code {code}'
            else:
                result = 'done'
        except Exception as exc:  # noqa: BLE001 - report anything to the UI
            tracker.error = str(exc)
            result = 'failed'
        finally:
            with self.lock:
                self.process = None
        try:
            paths = [p for p in paths_file.read_text(encoding='utf-8').splitlines() if p.strip()]
            paths_file.unlink(missing_ok=True)
        except OSError:
            paths = []
        missing_art = []
        if result == 'done' and is_audio_job(options):
            missing_art = [p for p in paths if Path(p).exists() and not has_cover_art(p)]
            for p in missing_art:
                self.emit('log', self.job_id, f'WARNING: no cover art embedded in {Path(p).name}')
        retryable = bool(re.search(
            r'HTTP Error (?:408|429|500|502|503|504)\b|timed out|temporary failure|'
            r'connection (?:reset|refused|aborted)|remote end closed|network is unreachable',
            tracker.error or '', re.IGNORECASE))
        return {'result': result, 'paths': paths, 'error': tracker.error, 'note': tracker.note,
                'retryable': retryable,
                'title': tracker.title, 'missing_art': len(missing_art)}

    def _signal_group(self, sig):
        process = self.process
        if process and process.poll() is None:
            try:
                os.killpg(process.pid, sig)
            except ProcessLookupError:
                pass

    def _terminate(self):
        self._signal_group(signal.SIGTERM)
        if self.paused:
            self._signal_group(signal.SIGCONT)

    def pause(self):
        with self.lock:
            self.paused = True
            self._signal_group(signal.SIGSTOP)

    def resume(self):
        with self.lock:
            self.paused = False
            self._signal_group(signal.SIGCONT)

    def cancel(self):
        self.cancelled.set()
        with self.lock:
            self._terminate()
