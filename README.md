<div align="center">

# MacTube Pro

**A fast, good-looking YouTube downloader for macOS: videos, music and playlists.**

Paste a link and see every quality with its real file size, then download several at once.
Music files get album art automatically, and MP4s play in QuickTime.

[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
![Platform: macOS](https://img.shields.io/badge/platform-macOS-lightgrey.svg)
![Python 3.13](https://img.shields.io/badge/python-3.13-blue.svg)
![Built with Qt](https://img.shields.io/badge/UI-PySide6%20(Qt)-41cd52.svg)

**[Download for macOS](https://github.com/sandeep-petwal/MacTube/releases/latest)** · [Installation instructions](#download-for-mac)

<img src="docs/screenshots/main.png" alt="MacTube Pro main window: video preview, quality options with file sizes, and a list of parallel downloads" width="900">

</div>

---

## Download for Mac

1. Open the [latest release](https://github.com/sandeep-petwal/MacTube/releases/latest). Under **Assets**, choose the DMG ending in `arm64.dmg` for Apple silicon or `x86_64.dmg` for Intel. You can check your chip in **Apple menu → About This Mac**.
2. Open the DMG, drag **MacTube Pro** into **Applications**, and launch it. Python and the download tools are included.

MacTube uses an ad-hoc signature. On first launch, macOS may ask you to approve the app in **System Settings → Privacy & Security**.

## Features

**Preview before you download**
- The title, channel and thumbnail appear instantly. Qualities and sizes load a few seconds later.
- There's one option per quality (4K, 1440p, 1080p60 …), and each shows the **real size of the file you'll get**, video and audio combined.
- Widescreen films and vertical Shorts get the labels YouTube uses (1080p, 720p …), not raw pixel heights.
- **All streams…** shows every codec, frame rate and bitrate if you want an exact stream.

**Video**
- MP4, MKV or WebM.
- The **Play in QuickTime & Finder** option prefers H.264/AAC streams, so files play in macOS without extra software.
- Optional subtitles in any language, embedded or saved as separate files, plus cover art and tags (title, channel, date).

**Music**
- MP3 (highest quality), M4A (AAC) or Original (no re-encoding).
- **Album art is always embedded**: the thumbnail is cropped to a square, and every file is checked afterwards.

**Playlists**
- Shows every video in the playlist with its length, so you can tick only the ones you want.
- For a link to a video inside a playlist, choose "just this video" or "the whole playlist".

**Downloads**
- 1–4 downloads run in parallel, each with a single progress bar that never jumps backwards, plus speed and time left.
- Pause and resume individual downloads from their queue cards. Pause the queue to hold back new jobs.
- Paste a direct HTTP or HTTPS file link and click **Download**. If the server supports resuming and can confirm the file is unchanged, MacTube continues from the saved bytes. Otherwise it starts the file again.
- The list is saved when you quit, and unfinished downloads continue next time.
- macOS notifications when a download finishes while MacTube is in the background.
- Optional download history, so you don't download the same video twice.

**Mac-friendly**
- Dark theme that's sharp on Retina displays, with smooth trackpad scrolling and keyboard shortcuts.
- If a YouTube link is on your clipboard when you switch to MacTube, it's pasted in for you.

## Screenshots

| Music with album art | Playlist picker | All streams |
| :---: | :---: | :---: |
| <img src="docs/screenshots/audio.png" alt="Audio-only mode with MP3 format and album art" width="300"> | <img src="docs/screenshots/playlist.png" alt="Playlist with checkboxes to choose videos" width="300"> | <img src="docs/screenshots/streams.png" alt="Table of every available stream with codec, bitrate and size" width="300"> |

## Requirements

- macOS on Apple Silicon or Intel.
- [Homebrew](https://brew.sh).
- Python 3.13, [yt-dlp](https://github.com/yt-dlp/yt-dlp) and [FFmpeg](https://ffmpeg.org), installed with Homebrew in the next section.

## Installation

```bash
# 1. Install the tools MacTube uses
brew install python@3.13 yt-dlp ffmpeg

# 2. Get MacTube
git clone https://github.com/sandeep-petwal/MacTube.git
cd MacTube

# 3. Start it
./run.command
```

The first time, `run.command` creates a virtual environment in `.venv` and installs the Python packages from [`requirements.txt`](requirements.txt): PySide6 and QtAwesome, about 150 MB. Later launches start immediately.

You can also **double-click `run.command` in Finder**. If macOS blocks it the first time, right-click it, choose **Open**, then confirm.

<details>
<summary>Setting up by hand instead</summary>

```bash
python3.13 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python mactube.py
```
</details>

## How to use it

1. **Paste a YouTube link** into the box at the top: a video, a Short, a playlist, or a `music.youtube.com` link. The preview loads automatically.
2. Choose **Video** or **Audio only**, then a **format** (MP4, MKV, WebM, or MP3, M4A, Original).
3. Choose a **quality**. Each option shows the size of the file you'll get. "Best" picks the highest quality available.
4. Optionally change where files are saved, and the extras: subtitles, cover art, tags, skipping videos you already have.
5. Press **Download** (or <kbd>⌘</kbd> <kbd>↩</kbd>). Downloads appear on the right; add as many as you like.

### Keyboard shortcuts

| Shortcut | Action |
| --- | --- |
| <kbd>↩</kbd> in the link box | Preview the link |
| <kbd>⌘</kbd> <kbd>↩</kbd> | Download with the current settings |
| <kbd>⌘</kbd> <kbd>L</kbd> | Jump to the link box |

### Good to know

- **QuickTime and high resolutions:** YouTube only offers 1440p and 4K as VP9 or AV1, which QuickTime can't always play. Those files play in [IINA](https://iina.io) or [VLC](https://www.videolan.org). Up to 1080p, MacTube picks H.264 when it can.
- **File sizes:** sizes come from YouTube; a `~` means YouTube only gave an estimate. The final file can be slightly bigger because of embedded art, tags and subtitles. MP3 files are converted from the source audio, so their size differs from the source stream's.
- **"Original" audio** keeps YouTube's audio exactly as it is (usually Opus, saved as `.opus`). The Music app can't play `.opus` files, so choose **MP3** or **M4A** for your Music library.
- **Your data:** settings, the downloads list and your download history are stored in `~/.mactube-pro/`, separately for each macOS user account. Nothing is sent anywhere except to YouTube.

## Troubleshooting

| Problem | Fix |
| --- | --- |
| Downloads are slow, fail with **403**, or some qualities are missing | YouTube changes often. Update yt-dlp with `brew upgrade yt-dlp`. |
| An orange banner says **yt-dlp / ffmpeg not found** | Run `brew install yt-dlp ffmpeg`, then restart MacTube. |
| `run.command` says **Python 3.13 is required** | Run `brew install python@3.13`. |
| The window doesn't open | Read `~/mactube-startup-error.log`. Deleting `.venv` and running `./run.command` again reinstalls the packages. |
| A video is **skipped** | "Skip videos I already downloaded" is on. Turn it off, or remove the video's line from `~/.mactube-pro/download-archive.txt`. |

## Project structure

```
mactube.py      Main window: preview flow, quality selection, download queue
widgets.py      Reusable widgets: download cards, quality options, dialogs, playlist picker
theme.py        Dark theme colours, Qt stylesheet and icons
preview.py      Video metadata, quality choices and size estimates
downloader.py   yt-dlp command builder, progress tracking, cancel
config.py       Settings, saved queue, URL helpers
run.command     Launcher that sets up .venv on first run
```

The app is a [PySide6](https://doc.qt.io/qtforpython-6/) interface around the `yt-dlp` and `ffmpeg` command-line tools. Background work (previews, downloads) runs in worker threads, which send events to the interface through a Qt signal. See [CONTRIBUTING.md](CONTRIBUTING.md) for details.

## Contributing

Bug reports, ideas and pull requests are welcome. Please read [CONTRIBUTING.md](CONTRIBUTING.md) first.

## Legal

MacTube is a personal tool for downloading media **you have the right to download**, such as your own uploads, Creative Commons or public-domain works, or content whose owner allows downloads. You're responsible for respecting copyright and [YouTube's Terms of Service](https://www.youtube.com/t/terms). MacTube isn't affiliated with, endorsed by, or sponsored by YouTube or Google.

## License

[MIT](LICENSE) © 2026 Sandeep Prasad

## Acknowledgements

- [yt-dlp](https://github.com/yt-dlp/yt-dlp) and [FFmpeg](https://ffmpeg.org), which do the downloading and conversion.
- [Qt for Python (PySide6)](https://doc.qt.io/qtforpython-6/) for the interface, and [QtAwesome](https://github.com/spyder-ide/qtawesome) with [Material Design Icons](https://pictogrammers.com/library/mdi/) for the icons.
- The screenshots show [Blender Studio](https://studio.blender.org) open movies (*Sprite Fright*, *Spring*, *Coffee Run*, *Caminandes 3*, *The Daily Dweebs*), licensed under [Creative Commons Attribution](https://creativecommons.org/licenses/by/4.0/) © Blender Foundation.

## Publishing updates

From the tested commit, run `git tag v1.0.1 && git push origin v1.0.1`, replacing the example version with a new version. Follow **Actions → Release MacTube**. Once both Mac builds succeed, the workflow publishes both disk images on GitHub Releases. Failed jobs can be rerun from the Actions run.
