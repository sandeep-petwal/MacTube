"""Settings, persisted queue, and URL helpers for MacTube Pro.

Everything here is per macOS user (stored under ~/.mactube-pro), so the two
accounts sharing this project folder keep separate settings and queues.
"""
from __future__ import annotations

import json
from pathlib import Path
from urllib.parse import parse_qs, urlparse

APP_DIR = Path.home() / '.mactube-pro'
SETTINGS_PATH = APP_DIR / 'settings.json'
QUEUE_PATH = APP_DIR / 'queue.json'
ARCHIVE_PATH = APP_DIR / 'download-archive.txt'
PATHS_DIR = APP_DIR / 'paths'          # per-job files yt-dlp writes final file paths into

VIDEO_FORMATS = ('MP4', 'MKV', 'WEBM')
AUDIO_FORMATS = ('MP3', 'M4A', 'Original')
# Height caps offered before a preview tells us what really exists.
HEIGHTS = (2160, 1440, 1080, 720, 480, 360)
SUB_LANGUAGES = ('en', 'hi', 'es', 'fr', 'de', 'pt', 'ja', 'ko', 'zh-Hans', 'ar', 'ru', 'it')

DEFAULTS = {
    'folder': str(Path.home() / 'Downloads'),
    'mode': 'video',               # 'video' | 'audio'
    'video_format': 'MP4',
    'audio_format': 'MP3',
    'max_height': None,            # None = best available
    'compatible': True,            # prefer H.264/AAC so QuickTime/Finder can play the file
    'subtitles': False,
    'embed_subtitles': True,
    'language': 'en',
    'thumbnail': True,
    'metadata': True,
    'archive': True,
    'concurrency': 2,
}


def _migrate(data: dict) -> dict:
    """Translate settings written by the old Tk version."""
    old_format = data.pop('format', None)
    if old_format in VIDEO_FORMATS:
        data.setdefault('mode', 'video')
        data.setdefault('video_format', old_format)
    elif old_format in ('MP3', 'M4A', 'Original audio'):
        data.setdefault('mode', 'audio')
        data.setdefault('audio_format', 'Original' if old_format == 'Original audio' else old_format)
    old_quality = data.pop('quality', None)
    if isinstance(old_quality, str) and 'max_height' not in data:
        digits = ''.join(ch for ch in old_quality.split('(')[-1] if ch.isdigit())
        data['max_height'] = int(digits) if digits else None
    return data


def load_settings() -> dict:
    try:
        data = json.loads(SETTINGS_PATH.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        data = None
    if not isinstance(data, dict):
        return DEFAULTS.copy()
    data = _migrate(data)
    merged = {**DEFAULTS, **{k: v for k, v in data.items() if k in DEFAULTS}}
    if merged['mode'] not in ('video', 'audio'):
        merged['mode'] = 'video'
    if merged['video_format'] not in VIDEO_FORMATS:
        merged['video_format'] = 'MP4'
    if merged['audio_format'] not in AUDIO_FORMATS:
        merged['audio_format'] = 'MP3'
    if not (merged['max_height'] is None or isinstance(merged['max_height'], int)):
        merged['max_height'] = None
    if not isinstance(merged['concurrency'], int) or not 1 <= merged['concurrency'] <= 4:
        merged['concurrency'] = 2
    return merged


def _write_json(path: Path, value) -> None:
    APP_DIR.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix('.tmp')
    temp.write_text(json.dumps(value, indent=2), encoding='utf-8')
    temp.replace(path)


def save_settings(settings: dict) -> None:
    _write_json(SETTINGS_PATH, {k: settings[k] for k in DEFAULTS if k in settings})


def load_queue() -> list[dict]:
    try:
        data = json.loads(QUEUE_PATH.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return []
    return [job for job in data if isinstance(job, dict) and job.get('url')] if isinstance(data, list) else []


def save_queue(jobs: list[dict]) -> None:
    _write_json(QUEUE_PATH, jobs)


YOUTUBE_HOSTS = ('youtube.com', 'www.youtube.com', 'm.youtube.com',
                 'music.youtube.com', 'youtu.be', 'www.youtu.be')


def valid_url(url: str) -> bool:
    try:
        parsed = urlparse(url.strip())
        host = (parsed.hostname or '').lower()
        return (parsed.scheme in ('http', 'https') and host in YOUTUBE_HOSTS and
                bool(parsed.path and parsed.path != '/' or parsed.query))
    except ValueError:
        return False


def direct_url(url: str) -> bool:
    try:
        parsed = urlparse(url)
        return (parsed.scheme in ('http', 'https') and bool(parsed.hostname)
                and parsed.hostname.lower() not in YOUTUBE_HOSTS
                and parsed.username is None and not any(ch.isspace() for ch in url))
    except ValueError:
        return False


def playlist_kind(url: str) -> str:
    """'playlist' for a pure playlist link, 'both' for a video inside a playlist, else 'video'."""
    try:
        parsed = urlparse(url.strip())
    except ValueError:
        return 'video'
    query = parse_qs(parsed.query)
    has_list = bool(query.get('list'))
    has_video = bool(query.get('v')) or (parsed.hostname or '').endswith('youtu.be') or \
        parsed.path.startswith(('/shorts/', '/live/'))
    if has_list and not has_video:
        return 'playlist'
    return 'both' if has_list else 'video'
