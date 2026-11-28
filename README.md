# MacTube Pro

A local macOS app for downloading YouTube videos, audio and playlists. The interface is built with Qt (PySide6) and uses `yt-dlp` and FFmpeg to do the downloading. Only download media you have permission to download, and follow the platform's terms.

## Install

```bash
brew install python@3.13 yt-dlp ffmpeg
```

Then double-click **`run.command`** in Finder. The first time, it creates `.venv` and installs the Python packages from `requirements.txt` (PySide6 and qtawesome, about 150 MB). After that it starts immediately.

To do the same thing from a terminal:

```bash
python3.13 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python mactube.py
```

This folder is shared between two macOS accounts. `run.command` creates files with group write permission, and `FixMacTube.command` fixes the permissions if a file ever becomes unwritable for the other account.

## Using it

1. Paste a link. MacTube loads the preview automatically. If the box is empty when you switch to MacTube, a YouTube link on the clipboard is pasted in for you.
2. The title and thumbnail appear almost immediately. The available qualities and their file sizes appear a few seconds later.
3. Choose **Video** or **Audio only**, a format, and a quality. Each quality shows the real size of the file you'll get. **All streams…** lets you pick an exact codec or bitrate.
4. Leave **Play in QuickTime & Finder** on to get H.264/AAC MP4 files that play in macOS without extra software. Above 1080p, YouTube only offers VP9 or AV1. For those files, use IINA or VLC.
5. Music (Audio only: MP3, M4A or Original) **always** gets album art embedded. The video thumbnail is centre-cropped to a square, which suits Apple Music and Finder. After each download MacTube checks the file and shows "album art ✓", or a warning if the art couldn't be added. "Original" keeps the source audio without re-encoding, saved as `.opus` or `.m4a`, because the `.webm` format YouTube uses can't hold album art.
6. For playlists, tick the videos you want. For a link to a video inside a playlist, you can choose to download just that video or the whole playlist.
7. Press **Download** (⌘↩). Downloads run in parallel (1–4, set at the bottom of the panel). Each one has its own progress bar, which covers video, audio, merging and playlist items as a single percentage, plus a cancel button.
8. When a download finishes, you can open the file, show it in Finder, or retry it if it failed. Retrying continues a partial download. If MacTube is in the background, you get a macOS notification.

## Saved data

Each Mac account has its own data:
- **`~/.mactube-pro/`** holds `settings.json` (saved as soon as you change a setting), `queue.json` (the downloads list), and `download-archive.txt` (used by "Skip videos I already downloaded").
- Window size and position are stored by Qt, in the account's Library/Preferences folder.

If you quit with downloads still running, they're kept in the list and paused. Press ▶ to resume them.

## Size accuracy

Sizes come from YouTube through yt-dlp. A size with `~` in front is YouTube's estimate. Video sizes include the audio track. The final file can be slightly bigger because of embedded cover art, tags and subtitles. MP3 files are converted from the original audio, so their final size differs from the size of the source stream.

## Files

- `mactube.py`: main window, preview flow, download queue
- `widgets.py`: reusable widgets (download cards, quality options, streams dialog, playlist picker)
- `theme.py`: dark theme colours, stylesheet, icons
- `preview.py`: metadata, per-resolution quality choices, sizes, thumbnails
- `downloader.py`: yt-dlp command builder, overall progress tracking, cancel
- `config.py`: settings, saved queue, URL helpers

If the app fails to start, the error is written to `~/mactube-startup-error.log`.
