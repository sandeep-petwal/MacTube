"""Video metadata, quality choices and size estimates from yt-dlp's JSON."""
from __future__ import annotations

import json
import subprocess
from urllib.parse import quote
from urllib.request import Request, urlopen

USER_AGENT = 'Mozilla/5.0 (Macintosh) MacTube-Pro/3'


def inspect_video(url: str, playlist: bool = False) -> dict:
    """Full metadata via yt-dlp (slow: several seconds)."""
    cmd = ['yt-dlp', '--dump-single-json', '--skip-download', '--no-warnings',
           '--flat-playlist' if playlist else '--no-playlist', url]
    done = subprocess.run(cmd, text=True, capture_output=True, timeout=90,
                          encoding='utf-8', errors='replace')
    if done.returncode:
        message = (done.stderr or done.stdout).strip()
        errors = [line for line in message.splitlines() if line.startswith('ERROR')]
        raise RuntimeError((errors[-1] if errors else message[-400:]) or 'Metadata request failed')
    return json.loads(done.stdout)


def quick_info(url: str) -> dict | None:
    """Title/channel/thumbnail from YouTube's oEmbed endpoint (~0.2 s), shown while yt-dlp works."""
    request = Request('https://www.youtube.com/oembed?format=json&url=' + quote(url, safe=''),
                      headers={'User-Agent': USER_AGENT})
    try:
        with urlopen(request, timeout=6) as response:
            data = json.loads(response.read(256 * 1024))
    except Exception:
        return None
    return data if isinstance(data, dict) else None


def size_of(fmt: dict | None) -> tuple[int | None, bool]:
    """Bytes and whether yt-dlp provided an actual content length."""
    if not fmt:
        return None, False
    if isinstance(fmt.get('filesize'), (int, float)) and fmt['filesize'] > 0:
        return int(fmt['filesize']), True
    if isinstance(fmt.get('filesize_approx'), (int, float)) and fmt['filesize_approx'] > 0:
        return int(fmt['filesize_approx']), False
    return None, False


def human_bytes(size: int | float | None) -> str:
    if size is None:
        return 'Unknown'
    num = float(size)
    for suffix in ('B', 'KB', 'MB', 'GB', 'TB'):
        if num < 1024 or suffix == 'TB':
            return f'{num:.0f} {suffix}' if suffix in ('B', 'KB') else f'{num:.1f} {suffix}'
        num /= 1024
    return 'Unknown'


def size_text(size: int | None, exact: bool) -> str:
    if size is None:
        return 'Size unknown'
    return ('' if exact else '~') + human_bytes(size)


def human_duration(seconds) -> str:
    if not isinstance(seconds, (int, float)):
        return ''
    seconds = int(seconds)
    h, m, s = seconds // 3600, seconds % 3600 // 60, seconds % 60
    return f'{h}:{m:02}:{s:02}' if h else f'{m}:{s:02}'


def human_count(value) -> str:
    if not isinstance(value, (int, float)):
        return ''
    for limit, suffix in ((1e9, 'B'), (1e6, 'M'), (1e3, 'K')):
        if value >= limit:
            return f'{value / limit:.1f}'.rstrip('0').rstrip('.') + suffix
    return str(int(value))


# ---------------------------------------------------------------- formats

def _is_video(f: dict) -> bool:
    return f.get('vcodec') not in (None, 'none') and bool(f.get('format_id'))


def _is_audio_only(f: dict) -> bool:
    return f.get('acodec') not in (None, 'none') and f.get('vcodec') == 'none' and bool(f.get('format_id'))


def _number(value) -> float:
    return float(value) if isinstance(value, (int, float)) else 0.0


def _plain(f: dict) -> tuple[bool, bool]:
    """yt-dlp prefers direct https streams over HLS (m3u8) and normal audio over '-drc' variants."""
    return (str(f.get('protocol') or 'https').startswith('http') and 'm3u8' not in str(f.get('protocol')),
            'drc' not in str(f.get('format_id')))


def _audio_rank(f: dict, compatible: bool):
    aac = str(f.get('acodec') or '').startswith('mp4a') or f.get('ext') == 'm4a'
    return (_number(f.get('language_preference')), aac if compatible else 0, *_plain(f),
            _number(f.get('abr') or f.get('tbr')))


CLASSES = (144, 240, 360, 480, 720, 1080, 1440, 2160, 4320)


def short_side(f: dict) -> int:
    """yt-dlp's 'res' sort field: the smaller of width and height."""
    w, h = int(_number(f.get('width'))), int(_number(f.get('height')))
    return min(w, h) if w and h else h or w


def quality_class(f: dict) -> int:
    """YouTube's quality label (1080, 720, …) for a stream.

    Uses the short side, but also the long side for wide frames, so a 2048×858
    film counts as 1080p and a 1080×1920 Short as 1080p, like YouTube labels them.
    """
    w, h = int(_number(f.get('width'))), int(_number(f.get('height')))
    basis = max(min(w, h), max(w, h) * 9 / 16) if w and h else (h or w)
    return max((c for c in CLASSES if c <= basis * 1.1), default=CLASSES[0])


def _video_rank(f: dict, compatible: bool):
    # Same order as downloader.build_command's  -S res:N,fps,vcodec:h264,acodec:aac
    h264 = str(f.get('vcodec') or '').startswith('avc')
    return (short_side(f), _number(f.get('fps')), h264 if compatible else 0, *_plain(f),
            _number(f.get('tbr')))


def best_audio(info: dict, compatible: bool = True) -> dict | None:
    audio = [f for f in info.get('formats') or [] if _is_audio_only(f)]
    return max(audio, key=lambda f: _audio_rank(f, compatible), default=None)


def quality_choices(info: dict, compatible: bool = True) -> list[dict]:
    """One choice per quality class (1080p, 720p, …), mirroring what yt-dlp will pick.

    A choice's ``height`` is the class, which downloader.build_command passes as
    ``-S res:<class>``: yt-dlp then takes the best stream whose short side is at
    most the class. The same rule picks the stream here, so the size shown is
    the size of the file you get.
    """
    videos = [f for f in info.get('formats') or [] if _is_video(f) and (f.get('height') or f.get('width'))]
    audio = best_audio(info, compatible)
    choices, seen = [], set()
    for cls in sorted({quality_class(f) for f in videos}, reverse=True):
        eligible = [f for f in videos if short_side(f) <= cls]
        if not eligible:
            continue
        f = max(eligible, key=lambda v: _video_rank(v, compatible))
        if f['format_id'] in seen:        # e.g. a 2560×1072 stream fits both 1440p and 1080p
            continue
        seen.add(f['format_id'])
        h = cls
        size, exact = size_of(f)
        if f.get('acodec') in (None, 'none'):
            a_size, a_exact = size_of(audio)
            size = size + a_size if size is not None and a_size is not None else None
            exact = exact and a_exact
        fps = round(_number(f.get('fps')))
        badge = '8K' if h >= 4320 else '4K' if h >= 2160 else '2K' if h >= 1440 else \
            'HD' if h >= 720 else ''
        choices.append({'height': h, 'short': short_side(f), 'label': f'{h}p' + (str(fps) if fps > 30 else ''),
                        'badge': badge, 'size': size, 'exact': exact,
                        'codec': str(f.get('vcodec') or '').split('.')[0]})
    return choices


def describe_formats(info: dict, compatible: bool = True) -> list[dict]:
    """Every downloadable stream, for the advanced 'All streams' table.

    Video-only streams are paired with the best audio stream. Unknown sizes stay
    unknown; they are never guessed from bitrate.
    """
    raw = info.get('formats') or []
    # HLS (m3u8) copies duplicate the direct streams without sizes; hide them when direct ones exist.
    direct = [f for f in raw if _plain(f)[0]]
    if any(_is_video(f) for f in direct):
        raw = direct
    audio = best_audio(info, compatible)
    rows = []
    for f in raw:
        if not _is_video(f):
            continue
        has_audio = f.get('acodec') not in (None, 'none')
        extra = None if has_audio else audio
        if not has_audio and extra is None:
            continue
        size, exact = size_of(f)
        if extra:
            a_size, a_exact = size_of(extra)
            size = size + a_size if size is not None and a_size is not None else None
            exact = exact and a_exact
        height = f.get('height')
        fps = f.get('fps')
        rows.append({'kind': 'video', 'id': str(f['format_id']),
                     'selector': str(f['format_id']) + ('+' + str(extra['format_id']) if extra else ''),
                     'label': f'{height}p' if height else (f.get('resolution') or 'Video'),
                     'ext': (f.get('ext') or '').upper(),
                     'fps': str(round(fps)) if fps else '—',
                     'codec': str(f.get('vcodec') or 'video').split('.')[0][:12],
                     'bitrate': round(_number(f.get('tbr'))) or None,
                     'size': size, 'exact': exact, 'height': height or 0,
                     'note': 'Video + best audio' if extra else 'Video with audio'})
    for f in raw:
        if not _is_audio_only(f):
            continue
        size, exact = size_of(f)
        note = 'Audio only'
        if f.get('language'):
            note += f' · {f["language"]}'
        rows.append({'kind': 'audio', 'id': str(f['format_id']), 'selector': str(f['format_id']),
                     'label': 'Audio', 'ext': (f.get('ext') or '').upper(), 'fps': '—',
                     'codec': str(f.get('acodec') or 'audio').split('.')[0][:12],
                     'bitrate': round(_number(f.get('abr') or f.get('tbr'))) or None,
                     'size': size, 'exact': exact, 'height': 0, 'note': note})
    rows.sort(key=lambda r: (r['kind'] == 'audio', -r['height'], -(r['bitrate'] or 0)))
    return rows


def format_sizes(info: dict) -> dict[str, int]:
    """format_id -> bytes, used to weight overall progress across video+audio streams."""
    sizes = {}
    for f in info.get('formats') or []:
        size, _ = size_of(f)
        if size and f.get('format_id'):
            sizes[str(f['format_id'])] = size
    return sizes


def playlist_entries(info: dict) -> list[dict]:
    entries = []
    for index, entry in enumerate(info.get('entries') or [], start=1):
        if not isinstance(entry, dict):
            continue
        entries.append({'index': index, 'title': entry.get('title') or entry.get('id') or f'Video {index}',
                        'duration': entry.get('duration'), 'id': entry.get('id')})
    return entries


# ---------------------------------------------------------------- thumbnails

def thumbnail_url(info: dict) -> str | None:
    thumbs = [t for t in info.get('thumbnails') or [] if isinstance(t, dict) and
              str(t.get('url', '')).startswith('https://')]
    # Prefer JPEGs around 640-1280 wide: crisp on Retina without fetching huge files.
    def rank(t):
        width = t.get('width') or 0
        return (str(t['url']).split('?')[0].endswith('.jpg'), min(width, 1280), -width)
    if thumbs:
        return max(thumbs, key=rank)['url']
    url = info.get('thumbnail')
    return url if isinstance(url, str) and url.startswith('https://') else None


def load_image(url: str, limit: int = 4 * 1024 * 1024) -> bytes:
    """Bounded download of a thumbnail; decoded later on the UI thread."""
    request = Request(url, headers={'User-Agent': USER_AGENT})
    with urlopen(request, timeout=12) as response:
        data = response.read(limit + 1)
    if len(data) > limit:
        raise ValueError('Thumbnail exceeds 4 MB')
    return data
