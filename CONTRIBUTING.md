# Contributing to MacTube Pro

Thanks for helping! This guide covers how to report problems, set up the project, how it works, and what a pull request should include.

## Reporting bugs and ideas

Open an issue on GitHub and include:
- your macOS version, `yt-dlp --version` and `python3.13 --version`;
- the link you used, if it's public, and what you expected to happen;
- the relevant lines from the **Activity log** tab. Its **Copy** button copies everything.

Many download failures come from YouTube changes, and `brew upgrade yt-dlp` fixes them. Please try that before reporting a download problem.

## Development setup

```bash
brew install python@3.13 yt-dlp ffmpeg
git clone https://github.com/sandeep-petwal/MacTube.git && cd MacTube
./run.command                         # creates .venv and starts the app
.venv/bin/python -m py_compile *.py   # quick syntax check
```

There's no build step. Edit the `.py` files and run `.venv/bin/python mactube.py`.

## How the code fits together

```
mactube.py  ──▶  widgets.py / theme.py  ──▶  preview.py / downloader.py  ──▶  config.py
```

- **Threads.** Never touch widgets from a worker thread. Worker threads call `self.emit(kind, ...)`, which sends a Qt signal that is delivered on the UI thread to `MacTube.on_event`. To add a new background event, emit it and handle it in `on_event`.
- **Quality choices match the download.** `preview.quality_choices` predicts the stream yt-dlp will choose, using the same order as the `-S res:N,fps,vcodec:h264,acodec:aac` sort in `downloader.build_command`. That's why the displayed sizes are accurate. If you change one, change the other.
- **Progress.** yt-dlp prints custom `MACTUBE_PROGRESS|…` and `MACTUBE_PP|…` lines, set by `--progress-template`. `downloader.ProgressTracker` turns them into one overall percentage. The template and the parser must stay in sync.
- **Styling.** All colours and styles live in `theme.STYLESHEET`. Widgets pick up styles through `objectName` (`card`, `primary`, `chip`, …) and dynamic properties such as `status`.

## Testing your change

There's no automated test suite yet; adding one is a welcome contribution. Before opening a pull request:
- run `py_compile` on every file;
- test the affected flow in the app with a short, freely licensed video. The [Blender Studio open movies](https://www.youtube.com/playlist?list=PLav47HAVZMjnTFVZL-aImCQIC0uLZtNCz) are good for this.
- Most non-UI logic can be checked without opening a window: `build_command`, `ProgressTracker`, `quality_choices` and `parse_progress` are all plain functions.

## Pull requests

- Keep each pull request focused on one change, and describe what changed and why.
- Include a screenshot for UI changes.
- Follow the style already in the code: type hints, short docstrings that explain *why*, and no new dependencies unless they're really needed.
- By contributing, you agree that your work is licensed under the project's [MIT License](LICENSE).
