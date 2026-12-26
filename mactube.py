"""MacTube Pro — desktop YouTube downloader for macOS (PySide6 UI over yt-dlp + ffmpeg).

Run with:  .venv/bin/python mactube.py   (or double-click run.command)
"""
from __future__ import annotations

import sys
import traceback
from pathlib import Path

try:
    from PySide6.QtCore import QEvent, QObject, QSettings, QSize, Qt, QTimer, Signal
    from PySide6.QtGui import QColor, QGuiApplication, QIcon, QKeySequence, QPainter, QPixmap, QShortcut
    from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QFileDialog, QFrame,
                                   QGridLayout, QHBoxLayout, QLineEdit, QMainWindow, QMessageBox,
                                   QPlainTextEdit, QScrollArea, QSplitter,
                                   QStackedWidget, QVBoxLayout, QWidget)
except ImportError:  # pragma: no cover - friendly message for a missing dependency
    sys.exit('PySide6 is not installed for this Python.\n'
             'Run:  .venv/bin/python -m pip install -r requirements.txt')

import subprocess
import threading
import time
import uuid
from datetime import datetime

import theme
from config import (APP_DIR, AUDIO_FORMATS, HEIGHTS, SUB_LANGUAGES, VIDEO_FORMATS, load_queue,
                    load_settings, playlist_kind, save_queue, save_settings, valid_url, direct_url)
from direct_download import DirectRunner, file_name
from downloader import DownloadRunner, is_audio_job, missing_dependencies, subtitle_failure
from preview import (best_audio, describe_formats, format_sizes, human_bytes, human_count,
                     human_duration, inspect_video, load_image, playlist_entries, quality_choices,
                     quick_info, size_text, thumbnail_url)
from widgets import (Chip, ElidedLabel, EmptyState, JobCard, PlaylistPicker, Segmented,
                     StreamsDialog, Thumbnail, button, card, label, pixmap_from_bytes, tool)

HISTORY_LIMIT = 150


class Bus(QObject):
    """Worker threads emit here; Qt delivers the signal on the UI thread."""
    event = Signal(object)


def section(text: str):
    return label(text.upper(), 'sectionTitle')


def open_path(path: str, reveal: bool = False):
    subprocess.Popen(['open', '-R', path] if reveal else ['open', path])


def notify(title: str, message: str):
    def quote(s: str) -> str:
        return s.replace('\\', '\\\\').replace('"', '\\"')
    subprocess.Popen(['osascript', '-e',
                      f'display notification "{quote(message[:180])}" with title "{quote(title)}"'],
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def app_icon() -> QIcon:
    size = 256
    pix = QPixmap(size, size)
    pix.fill(Qt.transparent)
    painter = QPainter(pix)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setBrush(QColor(theme.ACCENT))
    painter.setPen(Qt.NoPen)
    painter.drawRoundedRect(16, 16, size - 32, size - 32, 52, 52)
    glyph = theme.icon('mdi6.tray-arrow-down', '#ffffff').pixmap(150, 150)
    painter.drawPixmap((size - 150) // 2, (size - 150) // 2 + 4, glyph)
    painter.end()
    return QIcon(pix)


class MacTube(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle('MacTube Pro')
        self.setMinimumSize(1040, 700)
        self.bus = Bus()
        self.bus.event.connect(self.on_event)
        self.settings = load_settings()
        self.qsettings = QSettings('MacTube', 'MacTube Pro')

        # Preview state. preview_gen is bumped on every new preview so late results are dropped.
        self.preview_gen = 0
        self.preview_url: str | None = None
        self.preview_playlist = False
        self.info: dict | None = None
        self.quick: dict | None = None
        self.preview_thumb: str | None = None
        self.custom: dict | None = None          # an exact stream picked in the All streams dialog
        self.chip_values: dict[Chip, object] = {}

        # Queue state.
        self.jobs: list[dict] = []
        self.cards: dict[str, JobCard] = {}
        self.runners: dict[str, DownloadRunner | DirectRunner] = {}
        self.images: dict[str, object] = {}       # thumbnail url -> QPixmap
        self.paused = False

        self.url_timer = QTimer(self, singleShot=True, interval=650, timeout=self._auto_preview)
        self.save_timer = QTimer(self, singleShot=True, interval=400, timeout=self._save_settings)
        self._build()
        self._load_settings_into_ui()
        self._restore_jobs()
        self._check_dependencies()
        geometry = self.qsettings.value('geometry')
        if geometry is not None:
            self.restoreGeometry(geometry)
        else:
            self.resize(1240, 820)
        QApplication.instance().applicationStateChanged.connect(self._app_state_changed)

    # ------------------------------------------------------------------ layout

    def _build(self):
        root = QWidget(objectName='root')
        self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(22, 16, 22, 14)
        outer.setSpacing(14)

        head = QHBoxLayout()
        logo = label()
        logo.setPixmap(app_icon().pixmap(30, 30))
        head.addWidget(logo)
        head.addSpacing(4)
        head.addWidget(label('MacTube', 'appName'))
        badge = label('PRO', 'proBadge')
        head.addWidget(badge, 0, Qt.AlignVCenter)
        head.addStretch()
        head.addWidget(label('Videos  ·  Audio  ·  Playlists', 'faint'))
        outer.addLayout(head)

        self.banner = card('banner')
        banner_layout = QHBoxLayout(self.banner)
        banner_layout.setContentsMargins(14, 10, 14, 10)
        warn = label()
        warn.setPixmap(theme.icon('mdi6.alert-outline', theme.AMBER).pixmap(18, 18))
        banner_layout.addWidget(warn)
        self.banner_text = label('', None, True)
        banner_layout.addWidget(self.banner_text, 1)
        self.banner.hide()
        outer.addWidget(self.banner)

        outer.addWidget(self._build_url_bar())

        splitter = QSplitter(Qt.Horizontal)
        splitter.setChildrenCollapsible(False)
        splitter.setHandleWidth(14)
        splitter.addWidget(self._build_left())
        splitter.addWidget(self._build_downloads())
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 2)
        splitter.setSizes([700, 480])
        outer.addWidget(splitter, 1)

        self.statusBar().setSizeGripEnabled(False)
        QShortcut(QKeySequence('Ctrl+L'), self, lambda: (self.url_edit.setFocus(), self.url_edit.selectAll()))
        QShortcut(QKeySequence('Ctrl+Return'), self, self.download)

    def _build_url_bar(self):
        self.url_bar = card('urlBar')
        row = QHBoxLayout(self.url_bar)
        row.setContentsMargins(14, 7, 7, 7)
        row.setSpacing(8)
        link_icon = label()
        link_icon.setPixmap(theme.icon('mdi6.link-variant', theme.MUTED).pixmap(20, 20))
        row.addWidget(link_icon)
        self.url_edit = QLineEdit(objectName='urlEdit')
        self.url_edit.setPlaceholderText('Paste a YouTube link or direct file URL…')
        self.url_edit.setClearButtonEnabled(True)
        self.url_edit.textChanged.connect(self._url_changed)
        self.url_edit.returnPressed.connect(self._submit_url)
        self.url_edit.installEventFilter(self)
        row.addWidget(self.url_edit, 1)
        row.addWidget(button('Paste', self.paste, icon_name='mdi6.content-paste',
                             tooltip='Paste link from clipboard'))
        self.preview_button = button('Preview', self.preview, 'primary', 'mdi6.magnify', '#ffffff')
        self.preview_button.setMinimumWidth(110)
        row.addWidget(self.preview_button)
        return self.url_bar

    def _build_left(self):
        column = QWidget()
        layout = QVBoxLayout(column)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)

        scroll = QScrollArea()
        self.left_scroll = scroll
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        content = QWidget()
        body = QVBoxLayout(content)
        body.setContentsMargins(0, 0, 6, 0)
        body.setSpacing(12)
        body.addWidget(self._build_preview_card())
        body.addWidget(self._build_playlist_card())
        self.format_card = self._build_format_card()
        body.addWidget(self.format_card)
        body.addWidget(self._build_options_card())
        body.addStretch()
        scroll.setWidget(content)
        layout.addWidget(scroll, 1)

        action = card()
        row = QHBoxLayout(action)
        row.setContentsMargins(16, 12, 12, 12)
        row.setSpacing(14)
        info = QVBoxLayout()
        info.setSpacing(2)
        self.summary_title = ElidedLabel('Nothing selected yet')
        self.summary_title.setStyleSheet('font-weight: 700; font-size: 14px;')
        self.summary_detail = ElidedLabel('', 'summary')
        info.addWidget(self.summary_title)
        info.addWidget(self.summary_detail)
        row.addLayout(info, 1)
        self.download_button = button('Download', self.download, 'primary', 'mdi6.tray-arrow-down',
                                      '#ffffff', 'Download now  (⌘↩)')
        self.download_button.setStyleSheet('padding: 11px 26px; font-size: 14px; border-radius: 11px;')
        self.download_button.setIconSize(QSize(18, 18))
        row.addWidget(self.download_button)
        layout.addWidget(action)
        return column

    def _build_preview_card(self):
        frame = card()
        row = QHBoxLayout(frame)
        row.setContentsMargins(16, 16, 16, 16)
        row.setSpacing(18)
        self.thumb = Thumbnail(304, 10, 'mdi6.play-box-outline')
        row.addWidget(self.thumb, 0, Qt.AlignTop)
        text = QVBoxLayout()
        text.setSpacing(6)
        self.kind_label = label('', 'sectionTitle')
        text.addWidget(self.kind_label)
        self.video_title = label('Paste a link to get started', 'videoTitle', True)
        self.video_title.setTextInteractionFlags(Qt.TextSelectableByMouse)
        text.addWidget(self.video_title)
        self.video_meta = label('MacTube shows the title, available qualities and their sizes '
                                'before you download anything.', 'muted', True)
        text.addWidget(self.video_meta)
        self.video_stats = label('', 'faint', True)
        text.addWidget(self.video_stats)
        text.addStretch()
        self.playlist_toggle = QCheckBox('Download the whole playlist instead')
        self.playlist_toggle.toggled.connect(self._playlist_toggled)
        self.playlist_toggle.hide()
        text.addWidget(self.playlist_toggle)
        row.addLayout(text, 1)
        return frame

    def _build_playlist_card(self):
        self.playlist_card = card()
        layout = QVBoxLayout(self.playlist_card)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(10)
        layout.addWidget(section('Playlist videos'))
        self.playlist_picker = PlaylistPicker()
        self.playlist_picker.changed.connect(self._update_summary)
        layout.addWidget(self.playlist_picker)
        self.playlist_card.hide()
        return self.playlist_card

    def _build_format_card(self):
        frame = card()
        layout = QVBoxLayout(frame)
        layout.setContentsMargins(16, 14, 16, 16)
        layout.setSpacing(12)

        top = QHBoxLayout()
        top.setSpacing(10)
        self.mode = Segmented([('video', 'Video', 'mdi6.movie-open-outline'),
                               ('audio', 'Audio only', 'mdi6.music-note')])
        self.mode.changed.connect(self._mode_changed)
        top.addWidget(self.mode)
        top.addStretch()
        top.addWidget(label('Format', 'muted'))
        self.format_box = QComboBox()
        self.format_box.setMinimumWidth(150)
        self.format_box.currentIndexChanged.connect(self._format_changed)
        top.addWidget(self.format_box)
        layout.addLayout(top)

        self.compat_box = QCheckBox('Play in QuickTime && Finder (prefer H.264 / AAC)')
        self.compat_box.setToolTip('YouTube’s VP9/AV1 video and Opus audio don’t play in QuickTime.\n'
                                   'When on, MacTube picks H.264/AAC whenever it exists at the chosen\n'
                                   'resolution. Above 1080p YouTube usually only offers VP9/AV1.')
        self.compat_box.toggled.connect(self._compat_changed)
        layout.addWidget(self.compat_box)

        quality_head = QHBoxLayout()
        quality_head.addWidget(section('Quality'))
        quality_head.addStretch()
        self.streams_button = button('All streams…', self.show_streams, 'link')
        self.streams_button.setToolTip('Pick an exact stream (codec, frame rate, bitrate)')
        quality_head.addWidget(self.streams_button)
        layout.addLayout(quality_head)

        self.chips_widget = QWidget()
        self.chips = QGridLayout(self.chips_widget)
        self.chips.setContentsMargins(0, 0, 0, 0)
        self.chips.setHorizontalSpacing(8)
        self.chips.setVerticalSpacing(8)
        layout.addWidget(self.chips_widget)
        self.quality_note = label('', 'faint', True)
        layout.addWidget(self.quality_note)
        return frame

    def _build_options_card(self):
        frame = card()
        layout = QVBoxLayout(frame)
        layout.setContentsMargins(16, 14, 16, 16)
        layout.setSpacing(10)
        layout.addWidget(section('Save to'))
        row = QHBoxLayout()
        row.setSpacing(8)
        self.folder_button = button('', self.choose_folder, icon_name='mdi6.folder-outline',
                                    icon_color=theme.BLUE, tooltip='Choose download folder')
        self.folder_button.setStyleSheet('text-align: left; padding-left: 12px; font-weight: 500;')
        row.addWidget(self.folder_button, 1)
        row.addWidget(button('Change…', self.choose_folder))
        row.addWidget(tool('mdi6.open-in-new', 'Open folder in Finder', self.open_folder))
        layout.addLayout(row)

        self.extras_panel = QWidget()
        extras_layout = QVBoxLayout(self.extras_panel)
        extras_layout.setContentsMargins(0, 0, 0, 0)
        extras_layout.addWidget(QFrame(objectName='divider'))
        extras_layout.addWidget(section('Extras'))
        grid = QGridLayout()
        grid.setHorizontalSpacing(24)
        grid.setVerticalSpacing(10)
        self.subs_box = QCheckBox('Subtitles')
        subs_row = QHBoxLayout()
        subs_row.setSpacing(8)
        subs_row.addWidget(self.subs_box)
        self.lang_box = QComboBox()
        self.lang_box.setEditable(True)
        self.lang_box.addItems(SUB_LANGUAGES)
        self.lang_box.setFixedWidth(96)
        self.lang_box.setToolTip('Subtitle language code, e.g. en, hi, es, pt-BR')
        subs_row.addWidget(self.lang_box)
        subs_row.addStretch()
        grid.addLayout(subs_row, 0, 0)
        self.embed_box = QCheckBox('Embed subtitles in video')
        grid.addWidget(self.embed_box, 0, 1)
        self.thumb_box = QCheckBox('Cover art / thumbnail')
        grid.addWidget(self.thumb_box, 1, 0)
        self.meta_box = QCheckBox('Title, channel && date tags')
        grid.addWidget(self.meta_box, 1, 1)
        self.archive_box = QCheckBox('Skip videos I already downloaded')
        self.archive_box.setToolTip('Remembers every downloaded video ID in ~/.mactube-pro/download-archive.txt')
        grid.addWidget(self.archive_box, 2, 0, 1, 2)
        extras_layout.addLayout(grid)
        layout.addWidget(self.extras_panel)
        for box in (self.subs_box, self.embed_box, self.thumb_box, self.meta_box, self.archive_box):
            box.toggled.connect(self._options_changed)
        self.lang_box.currentTextChanged.connect(self._options_changed)
        return frame

    def _build_downloads(self):
        frame = card()
        frame.setMinimumWidth(400)
        layout = QVBoxLayout(frame)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(10)
        head = QHBoxLayout()
        self.panel_tabs = Segmented([('downloads', 'Downloads', 'mdi6.tray-arrow-down'),
                                     ('activity', 'Activity log', 'mdi6.text-box-outline')])
        self.panel_tabs.set_value('downloads')
        self.panel_tabs.changed.connect(lambda key: self.panel_stack.setCurrentIndex(key == 'activity'))
        head.addWidget(self.panel_tabs)
        head.addStretch()
        self.count_label = label('0', 'countBadge')
        head.addWidget(self.count_label)
        self.pause_button = tool('mdi6.pause', 'Pause queue (running downloads finish)', self.toggle_pause,
                                 theme.TEXT)
        head.addWidget(self.pause_button)
        head.addWidget(tool('mdi6.broom', 'Clear completed downloads', self.clear_finished))
        layout.addLayout(head)

        self.panel_stack = QStackedWidget()
        downloads = QStackedWidget()
        self.downloads_stack = downloads
        downloads.addWidget(EmptyState('mdi6.tray-arrow-down', 'No downloads yet',
                                       'Preview a link and press Download. Several downloads run in parallel.'))
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        holder = QWidget()
        self.job_list = QVBoxLayout(holder)
        self.job_list.setContentsMargins(0, 0, 4, 0)
        self.job_list.setSpacing(8)
        self.job_list.addStretch()
        scroll.setWidget(holder)
        downloads.addWidget(scroll)
        self.panel_stack.addWidget(downloads)

        log_page = QWidget()
        log_layout = QVBoxLayout(log_page)
        log_layout.setContentsMargins(0, 0, 0, 0)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(3000)
        log_layout.addWidget(self.log, 1)
        log_buttons = QHBoxLayout()
        log_buttons.addStretch()
        log_buttons.addWidget(button('Copy', lambda: QGuiApplication.clipboard().setText(self.log.toPlainText()),
                                     'flat', 'mdi6.content-copy', theme.MUTED))
        log_buttons.addWidget(button('Clear', self.log.clear, 'flat', 'mdi6.delete-outline', theme.MUTED))
        log_layout.addLayout(log_buttons)
        self.panel_stack.addWidget(log_page)
        layout.addWidget(self.panel_stack, 1)

        foot = QHBoxLayout()
        foot.addWidget(label('Parallel downloads', 'faint'))
        self.concurrency_box = QComboBox()
        self.concurrency_box.addItems(['1', '2', '3', '4'])
        self.concurrency_box.setFixedWidth(70)
        self.concurrency_box.currentIndexChanged.connect(lambda i: self._concurrency_changed(i + 1))
        foot.addWidget(self.concurrency_box)
        foot.addStretch()
        self.queue_summary = label('', 'faint')
        foot.addWidget(self.queue_summary)
        layout.addLayout(foot)
        return frame

    # ------------------------------------------------------------------ settings

    def _load_settings_into_ui(self):
        s = self.settings
        widgets = (self.subs_box, self.embed_box, self.thumb_box, self.meta_box, self.archive_box,
                   self.lang_box, self.compat_box, self.concurrency_box)
        for w in widgets:
            w.blockSignals(True)
        self.subs_box.setChecked(s['subtitles'])
        self.embed_box.setChecked(s['embed_subtitles'])
        self.thumb_box.setChecked(s['thumbnail'])
        self.meta_box.setChecked(s['metadata'])
        self.archive_box.setChecked(s['archive'])
        self.lang_box.setCurrentText(s['language'])
        self.compat_box.setChecked(s['compatible'])
        self.concurrency_box.setCurrentIndex(s['concurrency'] - 1)
        for w in widgets:
            w.blockSignals(False)
        self._set_folder_label()
        self.mode.set_value(s['mode'])
        self._fill_formats()
        self._refresh_quality()

    def _collect_settings(self):
        s = self.settings
        s['subtitles'] = self.subs_box.isChecked()
        s['embed_subtitles'] = self.embed_box.isChecked()
        if self.thumb_box.isEnabled():  # disabled = audio mode, where art is forced on
            s['thumbnail'] = self.thumb_box.isChecked()
        s['metadata'] = self.meta_box.isChecked()
        s['archive'] = self.archive_box.isChecked()
        s['language'] = self.lang_box.currentText().strip() or 'en'
        s['compatible'] = self.compat_box.isChecked()
        s['concurrency'] = self.concurrency_box.currentIndex() + 1

    def _save_settings(self):
        self._collect_settings()
        try:
            save_settings(self.settings)
        except OSError as exc:
            self.write_log(f'Settings not saved: {exc}')

    def _options_changed(self, *_):
        self.lang_box.setEnabled(self.subs_box.isChecked())
        self.embed_box.setEnabled(self.subs_box.isChecked() and self.settings['mode'] == 'video')
        self.save_timer.start()
        self._update_summary()

    def _set_folder_label(self):
        folder = self.settings['folder']
        home = str(Path.home())
        shown = '~' + folder[len(home):] if folder.startswith(home) else folder
        self.folder_button.setText(shown)
        self.folder_button.setToolTip(folder)

    # ------------------------------------------------------------------ mode / format / quality

    def _mode_changed(self, mode: str):
        if mode == self.settings['mode']:
            return
        self.settings['mode'] = mode
        if self.custom and self.custom['kind'] != mode:
            self.custom = None
        self._fill_formats()
        self._refresh_quality()
        self._options_changed()

    def _fill_formats(self):
        audio = self.settings['mode'] == 'audio'
        names = AUDIO_FORMATS if audio else VIDEO_FORMATS
        labels = {'MP3': 'MP3', 'M4A': 'M4A (AAC)', 'Original': 'Original (no re-encode)',
                  'MP4': 'MP4', 'MKV': 'MKV', 'WEBM': 'WebM'}
        current = self.settings['audio_format' if audio else 'video_format']
        self.format_box.blockSignals(True)
        self.format_box.clear()
        for name in names:
            self.format_box.addItem(labels[name], name)
        self.format_box.setCurrentIndex(max(0, names.index(current) if current in names else 0))
        self.format_box.blockSignals(False)
        self._sync_controls()

    def _format_changed(self, *_):
        key = 'audio_format' if self.settings['mode'] == 'audio' else 'video_format'
        self.settings[key] = self.format_box.currentData()
        self._sync_controls()
        self._refresh_quality()
        self._options_changed()

    def _compat_changed(self, *_):
        self.settings['compatible'] = self.compat_box.isChecked()
        self._refresh_quality()
        self._options_changed()

    def _concurrency_changed(self, value: int):
        self.settings['concurrency'] = value
        self.save_timer.start()
        self.pump()

    def _sync_controls(self):
        video = self.settings['mode'] == 'video'
        self.compat_box.setVisible(video and self.settings['video_format'] == 'MP4')
        self.embed_box.setEnabled(video and self.subs_box.isChecked())
        self.lang_box.setEnabled(self.subs_box.isChecked())
        # Music always gets square cover art (see downloader.build_command); show it as locked on
        # without touching the saved video preference.
        self.thumb_box.blockSignals(True)
        self.thumb_box.setChecked(True if not video else self.settings['thumbnail'])
        self.thumb_box.setEnabled(video)
        self.thumb_box.setText('Cover art / thumbnail' if video else 'Album art (always added to music)')
        self.thumb_box.blockSignals(False)

    def _compatible_active(self) -> bool:
        return self.settings['video_format'] == 'MP4' and self.settings['compatible']

    def _refresh_quality(self):
        """Rebuild the quality chips for the current mode and preview."""
        while self.chips.count():
            widget = self.chips.takeAt(0).widget()
            if widget:
                widget.deleteLater()
        self.chip_values = {}
        self.chip_short = {}   # class -> short side of the stream yt-dlp will pick for it
        video = self.settings['mode'] == 'video'
        info = self.info if self.info and not self.preview_playlist else None
        chips: list[tuple[Chip, object]] = []

        if video:
            if info:
                choices = quality_choices(info, self._compatible_active())
                self.chip_short = {c['height']: c['short'] for c in choices}
                if choices:
                    top = choices[0]
                    chips.append((Chip('Best', f'{top["label"]} · {size_text(top["size"], top["exact"])}'), None))
                for c in choices:
                    chips.append((Chip(c['label'], size_text(c['size'], c['exact']), c['badge']), c['height']))
                if not choices:
                    chips.append((Chip('Best', 'Highest available'), None))
            else:
                chips.append((Chip('Best', 'Highest available'), None))
                for h in HEIGHTS:
                    badge = '4K' if h == 2160 else '2K' if h == 1440 else 'HD' if h >= 720 else ''
                    chips.append((Chip(f'{h}p', 'Up to ' + f'{h}p', badge), h))
        else:
            audio = best_audio(info, True) if info else None
            if audio:
                abr = round(audio.get('abr') or audio.get('tbr') or 0)
                codec = str(audio.get('acodec') or '').split('.')[0].replace('mp4a', 'AAC').replace('opus', 'Opus')
                size, exact = (audio.get('filesize') or audio.get('filesize_approx')), bool(audio.get('filesize'))
                sub = f'{abr} kbps {codec} · {size_text(size, exact)}' if abr else size_text(size, exact)
                chips.append((Chip('Best audio', sub), None))
            else:
                chips.append((Chip('Best audio', 'Highest bitrate available'), None))
        if self.custom and self.custom['kind'] == self.settings['mode']:
            chips.append((Chip('Custom', f'{self.custom["label"]} {self.custom["codec"]} · '
                                         f'{size_text(self.custom["size"], self.custom["exact"])}'), 'custom'))

        columns = 4
        for i, (chip, value) in enumerate(chips):
            chip.clicked.connect(lambda _=False, v=value: self._chip_clicked(v))
            self.chips.addWidget(chip, i // columns, i % columns)
            self.chip_values[chip] = value
        for col in range(columns):
            self.chips.setColumnStretch(col, 1)
        self._check_chip()

        notes = []
        if video and not info:
            notes.append('Preview a video to see exactly which qualities exist and how big each file is.')
        elif info and video:
            notes.append('Sizes include video + audio. ~ means YouTube only gave an estimate.')
        if not video and self.settings['audio_format'] == 'MP3':
            notes.append('MP3 is re-encoded at the highest quality, so the final size can differ.')
        if video and info and self._compatible_active() and \
                max((v for v in self.chip_values.values() if isinstance(v, int)), default=0) > 1080:
            notes.append('Above 1080p YouTube only offers VP9/AV1, which QuickTime may not play — use IINA or VLC.')
        self.quality_note.setText('  '.join(notes))
        self.streams_button.setVisible(bool(info))
        self._update_summary()

    def _target_value(self):
        """Which chip should be checked given saved settings."""
        if self.custom and self.custom['kind'] == self.settings['mode']:
            return 'custom'
        if self.settings['mode'] == 'audio':
            return None
        cap = self.settings['max_height']
        if cap is None:
            return None
        heights = sorted((v for v in self.chip_values.values() if isinstance(v, int)), reverse=True)
        for h in heights:   # the option whose stream `-S res:<cap>` would actually download
            if self.chip_short.get(h, h) <= cap:
                return h
        return heights[-1] if heights else None

    def _check_chip(self):
        target = self._target_value()
        for chip, value in self.chip_values.items():
            chip.setChecked(value == target)

    def _chip_clicked(self, value):
        if value != 'custom':
            self.custom = None
            if self.settings['mode'] == 'video':
                self.settings['max_height'] = value
            had_custom = any(v == 'custom' for v in self.chip_values.values())
            if had_custom:
                self._refresh_quality()
                self.save_timer.start()
                return
        self._check_chip()
        self.save_timer.start()
        self._update_summary()

    def show_streams(self):
        if not self.info:
            return
        rows = describe_formats(self.info, self._compatible_active())
        if not rows:
            QMessageBox.information(self, 'No streams', 'yt-dlp did not report individual streams for this link.')
            return
        dialog = StreamsDialog(rows, self)
        if dialog.exec() and dialog.choice:
            self.custom = dialog.choice
            if self.custom['kind'] != self.settings['mode']:
                self.settings['mode'] = self.custom['kind']
                self.mode.set_value(self.custom['kind'])
                self._fill_formats()
            self._refresh_quality()

    def _selected_size(self) -> tuple[int | None, bool, str]:
        """(size, exact, quality label) for the current selection, if a preview is loaded."""
        if self.custom and self.custom['kind'] == self.settings['mode']:
            return self.custom['size'], self.custom['exact'], f'{self.custom["label"]} ({self.custom["codec"]})'
        info = self.info if self.info and not self.preview_playlist else None
        if self.settings['mode'] == 'audio':
            audio = best_audio(info, True) if info else None
            if audio:
                return (audio.get('filesize') or audio.get('filesize_approx')), bool(audio.get('filesize')), 'Best audio'
            return None, False, 'Best audio'
        target = self._target_value()
        if info:
            choices = quality_choices(info, self._compatible_active())
            for c in choices:
                if target is None or c['height'] == target:
                    return c['size'], c['exact'], ('Best · ' if target is None else '') + c['label']
        return None, False, 'Best quality' if target is None else f'Up to {target}p'

    def _update_summary(self, *_):
        url = self.url_edit.text().strip()
        self.preview_button.setEnabled(valid_url(url) and self.preview_button.text() != 'Loading…')
        direct = direct_url(url)
        self.format_card.setVisible(not direct)
        self.extras_panel.setVisible(not direct)
        if direct:
            self.kind_label.setText('Direct file')
            self.video_title.setText(file_name(url))
            self.video_meta.setText('Downloads the file as provided by the server.')
            self.summary_title.setText('Direct download')
            self.summary_detail.setText('Saves to ' + self.settings['folder'])
            self.download_button.setEnabled(True)
            return
        mode = self.settings['mode']
        fmt = self.settings['audio_format' if mode == 'audio' else 'video_format']
        size, exact, quality = self._selected_size()
        playlist = self._playlist_mode()
        if playlist:
            count = len(self.playlist_picker.selected()) if self.info else 0
            what = f'{count} video{"s" if count != 1 else ""}' if self.info else 'Playlist'
            title = f'{what}  ·  {quality}  ·  {fmt}'
        else:
            title = f'{quality}  ·  {fmt}'
            if size and not (mode == 'audio' and fmt == 'MP3'):
                title += f'  ·  {size_text(size, exact)}'
        if mode == 'video' and fmt == 'MP4' and self.settings['compatible'] and not self.custom:
            title += '  ·  QuickTime-friendly'
        folder = Path(self.settings['folder']).name or self.settings['folder']
        extras = [name for box, name in ((self.subs_box, 'subtitles'), (self.thumb_box, 'cover art'),
                                         (self.meta_box, 'tags')) if box.isChecked()]
        self.summary_title.setText(title)
        self.summary_detail.setText(f'Saves to {folder}' + (f'  ·  with {", ".join(extras)}' if extras else ''))
        ok = valid_url(url) and not missing_dependencies_cached() and \
            not (playlist and self.info and not self.playlist_picker.selected())
        self.download_button.setEnabled(ok)

    # ------------------------------------------------------------------ preview

    def eventFilter(self, obj, event):  # noqa: N802
        if obj is self.url_edit and event.type() in (QEvent.FocusIn, QEvent.FocusOut):
            self.url_bar.setProperty('focused', event.type() == QEvent.FocusIn)
            self.url_bar.style().unpolish(self.url_bar)
            self.url_bar.style().polish(self.url_bar)
        return super().eventFilter(obj, event)

    def _url_changed(self, text: str):
        url = text.strip()
        if url != self.preview_url:
            self._reset_preview()
        self._update_summary()
        if valid_url(url) and url != self.preview_url:
            self.url_timer.start()

    def _auto_preview(self):
        url = self.url_edit.text().strip()
        if valid_url(url) and url != self.preview_url:
            self.preview()

    def _submit_url(self):
        if direct_url(self.url_edit.text().strip()):
            self.download()
        else:
            self.preview()

    def paste(self):
        text = QGuiApplication.clipboard().text().strip()
        if not text:
            self.statusBar().showMessage('The clipboard doesn’t contain a link.', 4000)
            return
        self.url_edit.setText(text)
        if valid_url(text):
            self.preview()

    def _app_state_changed(self, state):
        """When MacTube comes to the front with an empty URL field, offer the clipboard's YouTube link."""
        if state != Qt.ApplicationActive or self.url_edit.text().strip():
            return
        text = QGuiApplication.clipboard().text().strip()
        if valid_url(text) and text != getattr(self, '_last_clip', None):
            self._last_clip = text
            self.url_edit.setText(text)
            self.statusBar().showMessage('Link pasted from clipboard', 4000)

    def _playlist_mode(self) -> bool:
        kind = playlist_kind(self.url_edit.text())
        return kind == 'playlist' or (kind == 'both' and self.playlist_toggle.isChecked())

    def _playlist_toggled(self, _checked):
        self.preview_url = None
        self.preview(keep_toggle=True)

    def _reset_preview(self, keep_toggle: bool = False):
        self.preview_gen += 1
        self.preview_url = None
        self.info = self.quick = None
        self.custom = None
        self.preview_thumb = None
        self.thumb.set_loading(False)
        self.thumb.clear_image()
        self.kind_label.setText('')
        self.video_title.setText('Paste a link to get started')
        self.video_meta.setText('MacTube shows the title, available qualities and their sizes '
                                'before you download anything.')
        self.video_stats.setText('')
        self.playlist_card.hide()
        if not keep_toggle:
            self.playlist_toggle.blockSignals(True)
            self.playlist_toggle.setChecked(False)
            self.playlist_toggle.blockSignals(False)
        self.playlist_toggle.setVisible(playlist_kind(self.url_edit.text()) == 'both')
        self.preview_button.setEnabled(True)
        self.preview_button.setText('Preview')
        self._refresh_quality()

    def preview(self, keep_toggle: bool = False):
        url = self.url_edit.text().strip()
        if not valid_url(url):
            if url:
                self.statusBar().showMessage('That doesn’t look like a YouTube link.', 5000)
            return
        if 'yt-dlp' in missing_dependencies_cached(refresh=True):
            QMessageBox.critical(self, 'yt-dlp missing', 'Install yt-dlp first:\n\nbrew install yt-dlp ffmpeg')
            return
        self.url_timer.stop()
        self._reset_preview(keep_toggle=keep_toggle)
        self.preview_url = url
        self.preview_playlist = self._playlist_mode()
        gen = self.preview_gen
        self.thumb.set_loading(True)
        self.kind_label.setText('Playlist' if self.preview_playlist else 'Loading')
        self.video_title.setText('Loading…')
        self.video_meta.setText('Looking up the playlist…' if self.preview_playlist
                                else 'Fetching available qualities and sizes from YouTube…')
        self.preview_button.setEnabled(False)
        self.preview_button.setText('Loading…')
        self.left_scroll.verticalScrollBar().setValue(0)
        threading.Thread(target=self._preview_worker, args=(gen, url, self.preview_playlist),
                         daemon=True).start()

    def _preview_worker(self, gen: int, url: str, playlist: bool):
        emit = self.emit
        quick = quick_info(url)
        if quick:
            emit('quick', gen, quick)
            thumb = quick.get('thumbnail_url')
            if isinstance(thumb, str) and thumb.startswith('https://'):
                self._fetch_image(thumb, gen)
        try:
            info = inspect_video(url, playlist)
        except Exception as exc:  # noqa: BLE001
            emit('preview_error', gen, str(exc))
            return
        emit('info', gen, info)
        best = thumbnail_url(info)
        if best and (not quick or best != quick.get('thumbnail_url')):
            self._fetch_image(best, gen)

    def _fetch_image(self, url: str, gen: int | None = None):
        try:
            data = load_image(url)
        except Exception as exc:  # noqa: BLE001
            self.emit('log', None, f'Thumbnail unavailable: {exc}')
            return
        self.emit('image', gen, url, data)

    def _apply_quick(self, quick: dict):
        if self.info:
            return
        self.video_title.setText(quick.get('title') or 'Loading…')
        self.video_meta.setText(quick.get('author_name') or '')
        self.video_stats.setText('Fetching available qualities and sizes…')

    def _apply_info(self, info: dict):
        self.info = info
        self.thumb.set_loading(False)
        self.preview_button.setEnabled(True)
        self.preview_button.setText('Preview')
        is_playlist = self.preview_playlist or info.get('_type') in ('playlist', 'multi_video')
        self.preview_playlist = is_playlist
        title = info.get('title') or 'Untitled'
        channel = info.get('channel') or info.get('uploader') or ''
        self.video_title.setText(title)
        if is_playlist:
            entries = playlist_entries(info)
            count = info.get('playlist_count') or len(entries)
            self.kind_label.setText('Playlist')
            self.video_meta.setText(' · '.join(x for x in (channel, f'{count} videos') if x))
            total = sum(e['duration'] or 0 for e in entries)
            self.video_stats.setText(f'Total length {human_duration(total)}' if total else '')
            self.playlist_picker.set_entries(entries)
            self.playlist_card.show()
        else:
            self.kind_label.setText('Short' if '/shorts/' in (self.preview_url or '') else 'Video')
            self.video_meta.setText(channel)
            stats = []
            if info.get('view_count') is not None:
                stats.append(f'{human_count(info["view_count"])} views')
            date = info.get('upload_date')
            if isinstance(date, str) and len(date) == 8:
                try:
                    stats.append(datetime.strptime(date, '%Y%m%d').strftime('%b %-d, %Y'))
                except ValueError:
                    pass
            if info.get('live_status') == 'is_live':
                stats.append('LIVE')
            self.video_stats.setText('  ·  '.join(stats))
            self.thumb.set_badge(human_duration(info.get('duration')))
        if self.preview_thumb in self.images:
            self.thumb.set_image(self.images[self.preview_thumb])
        self._refresh_quality()

    def _apply_preview_error(self, message: str):
        self.thumb.set_loading(False)
        self.preview_button.setEnabled(True)
        self.preview_button.setText('Retry')
        self.kind_label.setText('Preview failed')
        if not self.quick:
            self.video_title.setText('Couldn’t load this link')
        self.video_meta.setText(message.replace('ERROR: ', '')[:300])
        self.video_stats.setText('You can still download with the quality chosen below.')
        self.write_log('Preview failed: ' + message)

    # ------------------------------------------------------------------ queue

    def options_snapshot(self) -> dict:
        self._collect_settings()
        s = self.settings
        playlist = self._playlist_mode()
        options = {k: s[k] for k in ('folder', 'mode', 'video_format', 'audio_format', 'max_height',
                                     'compatible', 'subtitles', 'embed_subtitles', 'language',
                                     'thumbnail', 'metadata', 'archive')}
        options['playlist'] = playlist
        if self.custom and self.custom['kind'] == s['mode']:
            options['max_height'] = None
        if playlist and self.info and self.preview_playlist:
            chosen = self.playlist_picker.selected()
            if len(chosen) < self.playlist_picker.list.count():
                options['playlist_items'] = chosen
        url = self.url_edit.text().strip()
        if self.custom and self.preview_url == url and not playlist and self.custom['kind'] == s['mode']:
            options['selected_format'] = dict(self.custom)
        return options

    def download(self):
        url = self.url_edit.text().strip()
        direct = direct_url(url)
        if not self.download_button.isEnabled():
            return
        missing = [] if direct else missing_dependencies_cached(refresh=True)
        if missing:
            QMessageBox.critical(self, 'Missing tools', 'Install them with Homebrew:\n\nbrew install yt-dlp ffmpeg'
                                 f'\n\nMissing: {", ".join(missing)}')
            return
        options = {'direct': True, 'folder': self.settings['folder']} if direct else self.options_snapshot()
        for job in self.jobs:
            if job['url'] == url and job['status'] in ('waiting', 'downloading', 'paused', 'pausing') and job['options'] == options:
                self.statusBar().showMessage('That download is already in the list.', 4000)
                return
        if direct:
            same_preview = False
            title, summary = file_name(url), 'Direct file'
        else:
            same_preview = self.preview_url == url and self.info is not None
            title = (self.info or {}).get('title') if same_preview else None
            if not title and self.quick and self.preview_url == url:
                title = self.quick.get('title')
            size, exact, quality = self._selected_size()
            fmt = options['audio_format' if options['mode'] == 'audio' else 'video_format']
            if options['playlist']:
                n = len(options.get('playlist_items') or []) or (self.playlist_picker.list.count() if same_preview else 0)
                summary = f'Playlist{f" · {n} videos" if n else ""} · {quality} · {fmt}'
            else:
                summary = f'{quality} · {fmt}' + (f' · {size_text(size, exact)}' if size and same_preview else '')
        job = {'id': uuid.uuid4().hex[:12], 'url': url, 'title': title or url, 'thumb': self.preview_thumb,
               'options': options, 'sizes': format_sizes(self.info) if same_preview and not options['playlist'] else {},
               'status': 'waiting', 'percent': 0.0, 'detail': '', 'paths': [], 'summary': summary,
               'added': time.time()}
        self.jobs.append(job)
        self._add_card(job)
        self.save_jobs()
        self.panel_tabs.set_value('downloads')
        self.panel_stack.setCurrentIndex(0)
        if self.paused:
            self.statusBar().showMessage('Added — the queue is paused. Press ▶ to resume.', 5000)
        self.pump()

    def _restore_jobs(self):
        jobs = load_queue()
        interrupted = 0
        for job in jobs:
            job.setdefault('id', uuid.uuid4().hex[:12])
            job.setdefault('options', {})
            job.setdefault('paths', [])
            job.setdefault('percent', 0.0)
            if job.get('status') not in ('waiting', 'downloading', 'paused', 'done', 'failed', 'cancelled'):
                job['status'] = 'waiting'
            if job['status'] in ('downloading', 'waiting'):
                job['status'] = 'waiting'
                job['detail'] = 'Interrupted — will resume where it stopped'
                interrupted += 1
            self.jobs.append(job)
            self._add_card(job)
        if interrupted:
            self.paused = True
            self.statusBar().showMessage(f'{interrupted} unfinished download(s) restored. Press ▶ to resume.')
        self._update_queue_ui()

    def _add_card(self, job: dict):
        widget = JobCard(job)
        widget.action.connect(self.job_action)
        self.cards[job['id']] = widget
        self.job_list.insertWidget(0, widget)
        thumb = job.get('thumb')
        if thumb:
            if thumb in self.images:
                widget.thumb.set_image(self.images[thumb])
            else:
                threading.Thread(target=self._fetch_image, args=(thumb,), daemon=True).start()
        self._update_queue_ui()

    def _update_card(self, job: dict):
        widget = self.cards.get(job['id'])
        if widget:
            widget.update_job(job)

    def _update_queue_ui(self):
        counts = {s: sum(1 for j in self.jobs if j['status'] == s)
                  for s in ('waiting', 'downloading', 'paused', 'done', 'failed')}
        self.count_label.setText(str(len(self.jobs)))
        self.downloads_stack.setCurrentIndex(1 if self.jobs else 0)
        parts = []
        if counts['downloading']:
            parts.append(f'{counts["downloading"]} active')
        if counts['waiting']:
            parts.append(f'{counts["waiting"]} waiting' + (' (paused)' if self.paused else ''))
        if counts['paused']:
            parts.append(f'{counts["paused"]} paused')
        if counts['failed']:
            parts.append(f'{counts["failed"]} failed')
        self.queue_summary.setText('  ·  '.join(parts))
        self.pause_button.setIcon(theme.icon('mdi6.play' if self.paused else 'mdi6.pause',
                                             theme.ACCENT if self.paused else theme.TEXT))
        self.pause_button.setToolTip('Resume queue' if self.paused else 'Pause queue (running downloads finish)')

    def pump(self):
        """Start waiting jobs until the parallel-download limit is reached."""
        if self.paused:
            self._update_queue_ui()
            return
        limit = self.concurrency_box.currentIndex() + 1
        for job in self.jobs:
            if len(self.runners) >= limit:
                break
            if job['status'] == 'waiting':
                self._start_job(job)
        self._update_queue_ui()

    def _start_job(self, job: dict):
        runner_type = DirectRunner if job['options'].get('direct') else DownloadRunner
        runner = runner_type(job['id'], self.emit)
        self.runners[job['id']] = runner
        job.update(status='downloading', percent=0.0, detail='Preparing…', stage='Starting', error='')
        self._update_card(job)
        self.write_log(f'Starting: {job["title"]}')

        def work():
            stopped = runner.stopped if isinstance(runner, DirectRunner) else runner.cancelled
            retry_delays = (1, 3, 6)
            result = runner.run(job['url'], job['options'], job.get('sizes'))
            for retry, delay in enumerate(retry_delays, 1):
                if result['result'] != 'failed' or not result.get('retryable'):
                    break
                self.emit('retrying', job['id'], retry, len(retry_delays), delay)
                if stopped.wait(delay):
                    status = runner.stop_result if isinstance(runner, DirectRunner) else 'cancelled'
                    result = {'result': status, 'paths': []}
                    break
                result = runner.run(job['url'], job['options'], job.get('sizes'))
            self.emit('finished', job['id'], result)
        threading.Thread(target=work, daemon=True).start()
        self._update_queue_ui()

    def _job(self, job_id: str) -> dict | None:
        return next((j for j in self.jobs if j['id'] == job_id), None)

    def job_action(self, action: str, job_id: str):
        job = self._job(job_id)
        if not job:
            return
        if action == 'cancel' and job['status'] == 'paused' and job_id not in self.runners:
            job.update(status='cancelled', detail='Cancelled — Retry resumes the partial download')
            self._update_card(job)
            self.save_jobs()
            self._update_queue_ui()
        elif action == 'cancel' and job_id in self.runners:
            self.runners[job_id].cancel()
            job['detail'] = 'Stopping…'
            self._update_card(job)
        elif action == 'pause' and job['status'] == 'downloading' and job_id in self.runners:
            runner = self.runners[job_id]
            job.update(status='pausing' if isinstance(runner, DirectRunner) else 'paused', detail='')
            runner.pause()
            self._update_card(job)
            self.save_jobs()
            self._update_queue_ui()
        elif action == 'resume' and job['status'] == 'paused':
            if job_id in self.runners:
                self.runners[job_id].resume()
                job.update(status='downloading', detail='Resuming…')
            else:
                job.update(status='waiting', detail='Queued to resume')
            self._update_card(job)
            self.save_jobs()
            self.pump()
        elif action in ('retry', 'skip_subtitles') and job['status'] in ('failed', 'cancelled'):
            if action == 'skip_subtitles':
                if not subtitle_failure(job):
                    return
                job['options'] = dict(job['options'], subtitles=False, embed_subtitles=False)
            job.update(status='waiting', percent=0.0, detail='', error='')
            self._update_card(job)
            self.save_jobs()
            self.pump()
        elif action == 'start' and job['status'] == 'waiting':
            self._start_job(job)
        elif action == 'remove' and job_id not in self.runners:
            if job['options'].get('direct'):
                DirectRunner(job_id, self.emit).discard(job['options']['folder'])
            self.jobs.remove(job)
            widget = self.cards.pop(job_id, None)
            if widget:
                widget.deleteLater()
            self.save_jobs()
            self._update_queue_ui()
        elif action in ('open', 'reveal'):
            existing = [p for p in job.get('paths') or [] if Path(p).exists()]
            if existing:
                open_path(existing[0], reveal=action == 'reveal' or len(existing) > 1)
            else:
                folder = Path(job['options'].get('folder') or self.settings['folder']).expanduser()
                if folder.exists():
                    open_path(str(folder))
                self.statusBar().showMessage('The file was moved or deleted — opened the download folder.', 5000)

    def toggle_pause(self):
        self.paused = not self.paused
        if not self.paused:
            self.statusBar().clearMessage()
        self.pump()

    def clear_finished(self):
        for job in [j for j in self.jobs if j['status'] == 'done']:
            self.jobs.remove(job)
            widget = self.cards.pop(job['id'], None)
            if widget:
                widget.deleteLater()
        self.save_jobs()
        self._update_queue_ui()

    def save_jobs(self):
        keep = ('id', 'url', 'title', 'thumb', 'options', 'sizes', 'status', 'percent', 'detail',
                'paths', 'summary', 'added', 'error')
        out = []
        for job in self.jobs:
            item = {k: job.get(k) for k in keep}
            if item['status'] == 'pausing':
                item['status'] = 'paused'
            if item['status'] == 'downloading':
                item['status'] = 'waiting'
            out.append(item)
        finished = [j for j in out if j['status'] == 'done']
        if len(finished) > HISTORY_LIMIT:
            drop = {j['id'] for j in finished[:len(finished) - HISTORY_LIMIT]}
            out = [j for j in out if j['id'] not in drop]
        try:
            save_queue(out)
        except OSError as exc:
            self.write_log(f'Queue not saved: {exc}')

    def _finish_job(self, job_id: str, outcome: dict):
        self.runners.pop(job_id, None)
        job = self._job(job_id)
        if not job:
            self.pump()
            return
        result = outcome['result']
        job['status'] = result
        job['stage'] = None
        job['paths'] = outcome['paths']
        if outcome.get('title') and (job['options'].get('direct') or job['title'] == job['url']):
            job['title'] = outcome['title']
        if result == 'done':
            job['percent'] = 100.0
            sizes = [Path(p).stat().st_size for p in outcome['paths'] if Path(p).exists()]
            if outcome['note'] and not sizes:
                job['detail'] = outcome['note']
            elif len(sizes) > 1:
                job['detail'] = f'Completed  ·  {len(sizes)} files  ·  {human_bytes(sum(sizes))}'
            elif sizes:
                job['detail'] = f'Completed  ·  {human_bytes(sizes[0])}  ·  {Path(outcome["paths"][0]).suffix[1:].upper()}'
            else:
                job['detail'] = 'Completed'
            if is_audio_job(job['options']) and sizes:
                missing = outcome.get('missing_art', 0)
                job['detail'] += ('  ·  album art ✓' if not missing else
                                  f'  ·  ⚠ no album art in {missing} file{"s" if missing > 1 else ""}')
            self.write_log(f'Finished: {job["title"]}')
            if not self.isActiveWindow():
                notify('Download complete', job['title'])
        elif result == 'failed':
            error = (outcome.get('error') or 'Unknown error').replace('[youtube] ', '')
            job['error'] = error
            message = error[:160] if job['options'].get('direct') else friendly_error(error)
            job['detail'] = 'Failed — ' + message
            self.write_log(f'Failed: {job["title"]}: {error}')
            if not self.isActiveWindow():
                notify('Download failed', job['title'])
        elif result == 'paused':
            job['detail'] = 'Paused'
        else:
            job['detail'] = 'Cancelled — Retry resumes the partial download'
            self.write_log(f'Cancelled: {job["title"]}')
        self._update_card(job)
        self.save_jobs()
        self.pump()

    # ------------------------------------------------------------------ events

    def emit(self, *event):
        self.bus.event.emit(event)

    def on_event(self, event: tuple):
        kind = event[0]
        if kind == 'progress':
            job = self._job(event[1])
            if job and job['status'] == 'downloading':
                p = event[2]
                job['percent'] = p['percent']
                job['stage'] = p['stage']
                job['detail'] = JobCard.progress_detail(p)
                if p.get('title') and (job['options'].get('direct') or job['title'] == job['url']):
                    job['title'] = p['title']
                self._update_card(job)
        elif kind == 'log':
            job = self._job(event[1]) if event[1] else None
            prefix = f'[{job["title"][:28]}] ' if job else ''
            self.write_log(prefix + event[2])
        elif kind == 'retrying':
            job = self._job(event[1])
            if job and job['status'] == 'downloading':
                _, _, retry, limit, delay = event
                job.update(stage='Starting', detail=f'Retrying ({retry}/{limit}) in {delay}s…')
                self._update_card(job)
        elif kind == 'finished':
            self._finish_job(event[1], event[2])
        elif kind == 'image':
            gen, url, data = event[1:]
            pixmap = pixmap_from_bytes(data)
            if pixmap is None:
                return
            self.images[url] = pixmap
            if gen is not None and gen == self.preview_gen:
                self.preview_thumb = url
                self.thumb.set_loading(False)
                self.thumb.set_image(pixmap)
                if self.info and not self.preview_playlist:
                    self.thumb.set_badge(human_duration(self.info.get('duration')))
            for job in self.jobs:
                if job.get('thumb') == url and job['id'] in self.cards:
                    self.cards[job['id']].thumb.set_image(pixmap)
        elif kind in ('quick', 'info', 'preview_error'):
            if event[1] != self.preview_gen:
                return
            if kind == 'quick':
                self.quick = event[2]
                self._apply_quick(event[2])
            elif kind == 'info':
                self._apply_info(event[2])
            else:
                self._apply_preview_error(event[2])

    def write_log(self, message: str):
        stamp = datetime.now().strftime('%H:%M:%S')
        self.log.appendPlainText(f'{stamp}  {message}')

    # ------------------------------------------------------------------ misc actions

    def choose_folder(self):
        folder = QFileDialog.getExistingDirectory(self, 'Choose download folder', self.settings['folder'])
        if folder:
            self.settings['folder'] = folder
            self._set_folder_label()
            self.save_timer.start()
            self._update_summary()

    def open_folder(self):
        target = Path(self.settings['folder']).expanduser()
        target.mkdir(parents=True, exist_ok=True)
        open_path(str(target))

    def _check_dependencies(self):
        missing = missing_dependencies_cached(refresh=True)
        if missing:
            self.banner_text.setText(f'<b>{" and ".join(missing)} not found.</b> Install with Homebrew: '
                                     '<code>brew install yt-dlp ffmpeg</code> — then restart MacTube.')
            self.banner.show()
            self.write_log('Missing: ' + ', '.join(missing))

    def closeEvent(self, event):  # noqa: N802
        if self.runners:
            answer = QMessageBox.question(
                self, 'Quit MacTube?',
                f'{len(self.runners)} download(s) still running. Quit anyway?\n\n'
                'They’ll be kept in the list and resume next time.')
            if answer != QMessageBox.Yes:
                event.ignore()
                return
            for runner in list(self.runners.values()):
                runner.cancel()
        self._save_settings()
        self.save_jobs()
        self.qsettings.setValue('geometry', self.saveGeometry())
        event.accept()


_missing_cache: list[str] | None = None


def missing_dependencies_cached(refresh: bool = False) -> list[str]:
    global _missing_cache
    if refresh or _missing_cache is None:
        _missing_cache = missing_dependencies()
    return _missing_cache


def friendly_error(error: str) -> str:
    lower = error.lower()
    if 'sign in to confirm' in lower or 'bot' in lower:
        return 'YouTube asked for a sign-in check. Try again later or update yt-dlp.'
    if 'private video' in lower:
        return 'This video is private.'
    if 'video unavailable' in lower or 'not available' in lower:
        return 'This video is unavailable.'
    if 'requested format is not available' in lower:
        return 'That quality isn’t available — choose another one.'
    if 'http error 403' in lower or 'forbidden' in lower:
        return 'YouTube refused the request (403). Retry; if it keeps happening, run: brew upgrade yt-dlp'
    if 'no space left' in lower:
        return 'The disk is full.'
    if 'unable to download' in lower or 'timed out' in lower or 'connection' in lower:
        return 'Network problem — check your connection and retry.'
    return error[:160]


def main():
    if getattr(sys, 'frozen', False):
        import os
        tools = Path(sys.executable).parent / 'tools'
        os.environ['PATH'] = f"{tools}:{os.environ.get('PATH', '/usr/bin:/bin')}"
    QApplication.setApplicationName('MacTube Pro')
    QApplication.setOrganizationName('MacTube')
    app = QApplication(sys.argv)
    APP_DIR.mkdir(parents=True, exist_ok=True)
    theme.apply_theme(app, theme.write_assets(APP_DIR))
    app.setWindowIcon(app_icon())
    window = MacTube()
    window.show()
    window.raise_()
    return app.exec()


if __name__ == '__main__':
    try:
        sys.exit(main())
    except Exception:
        report = traceback.format_exc()
        (Path.home() / 'mactube-startup-error.log').write_text(report, encoding='utf-8')
        print(report, file=sys.stderr)
        raise
