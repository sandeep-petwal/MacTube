"""Reusable Qt widgets for MacTube Pro."""
from __future__ import annotations

from PySide6.QtCore import QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QButtonGroup, QCheckBox, QDialog,
                               QDialogButtonBox, QFrame, QHBoxLayout, QHeaderView, QLabel,
                               QListWidget, QListWidgetItem, QProgressBar, QPushButton,
                               QSizePolicy, QTableWidget, QTableWidgetItem, QToolButton,
                               QVBoxLayout, QWidget)

import theme
from downloader import subtitle_failure
from preview import human_bytes, human_duration, size_text


def card(object_name: str = 'card') -> QFrame:
    frame = QFrame()
    frame.setObjectName(object_name)
    return frame


def label(text: str = '', name: str | None = None, wrap: bool = False) -> QLabel:
    widget = QLabel(text)
    if name:
        widget.setObjectName(name)
    widget.setWordWrap(wrap)
    return widget


def button(text: str, slot=None, name: str | None = None, icon_name: str | None = None,
           icon_color: str = theme.TEXT, tooltip: str = '') -> QPushButton:
    widget = QPushButton(text)
    if name:
        widget.setObjectName(name)
    if icon_name:
        widget.setIcon(theme.icon(icon_name, icon_color))
        widget.setIconSize(QSize(16, 16))
    if slot:
        widget.clicked.connect(slot)
    if tooltip:
        widget.setToolTip(tooltip)
    widget.setCursor(Qt.PointingHandCursor)
    widget.setFocusPolicy(Qt.NoFocus)  # mac-like: clicking a button never steals focus/scrolls
    return widget


def tool(icon_name: str, tooltip: str, slot, color: str = theme.MUTED) -> QToolButton:
    widget = QToolButton()
    widget.setIcon(theme.icon(icon_name, color))
    widget.setIconSize(QSize(17, 17))
    widget.setToolTip(tooltip)
    widget.setCursor(Qt.PointingHandCursor)
    widget.clicked.connect(slot)
    widget.setFocusPolicy(Qt.NoFocus)
    return widget


def repolish(widget: QWidget) -> None:
    widget.style().unpolish(widget)
    widget.style().polish(widget)


def rounded(pixmap: QPixmap, size: QSize, radius: float) -> QPixmap:
    """Scale-to-fill and clip to a rounded rectangle, at Retina resolution."""
    ratio = 2.0
    out = QPixmap(size * ratio)
    out.setDevicePixelRatio(ratio)
    out.fill(Qt.transparent)
    scaled = pixmap.scaled(size * ratio, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
    scaled.setDevicePixelRatio(ratio)
    painter = QPainter(out)
    painter.setRenderHint(QPainter.Antialiasing)
    path = QPainterPath()
    path.addRoundedRect(QRectF(0, 0, size.width(), size.height()), radius, radius)
    painter.setClipPath(path)
    dx = (scaled.width() / ratio - size.width()) / 2
    dy = (scaled.height() / ratio - size.height()) / 2
    painter.drawPixmap(int(-dx), int(-dy), scaled)
    painter.end()
    return out


def pixmap_from_bytes(data: bytes) -> QPixmap | None:
    image = QImage.fromData(data)
    return None if image.isNull() else QPixmap.fromImage(image)


class ElidedLabel(QLabel):
    """Single-line label that shows '…' instead of stretching its parent."""

    def __init__(self, text: str = '', name: str | None = None):
        super().__init__()
        self._full = text
        if name:
            self.setObjectName(name)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.setText(text)

    def setText(self, text: str) -> None:  # noqa: N802 (Qt naming)
        self._full = text or ''
        self.setToolTip(self._full if len(self._full) > 40 else '')
        self._elide()

    def fullText(self) -> str:  # noqa: N802
        return self._full

    def resizeEvent(self, event):  # noqa: N802
        super().resizeEvent(event)
        self._elide()

    def _elide(self):
        width = max(20, self.width())
        super().setText(self.fontMetrics().elidedText(self._full, Qt.ElideRight, width))


class Spinner(QWidget):
    def __init__(self, size: int = 34, color: str = theme.ACCENT):
        super().__init__()
        self.setFixedSize(size, size)
        self._angle = 0
        self._color = QColor(color)
        self._timer = QTimer(self, interval=16, timeout=self._tick)

    def start(self):
        self._timer.start()
        self.show()

    def stop(self):
        self._timer.stop()
        self.hide()

    def _tick(self):
        self._angle = (self._angle - 6) % 360
        self.update()

    def paintEvent(self, _event):  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(3, 3, self.width() - 6, self.height() - 6)
        painter.setPen(QPen(QColor(theme.BORDER_HI), 3))
        painter.drawEllipse(rect)
        pen = QPen(self._color, 3)
        pen.setCapStyle(Qt.RoundCap)
        painter.setPen(pen)
        painter.drawArc(rect, self._angle * 16, 100 * 16)


class Thumbnail(QLabel):
    """16:9 rounded thumbnail with optional duration badge and loading spinner."""

    def __init__(self, width: int, radius: float = 10, placeholder: str = ''):
        super().__init__()
        self.setObjectName('thumb')
        self._size = QSize(width, round(width * 9 / 16))
        self._radius = radius
        self.setFixedSize(self._size)
        self.setAlignment(Qt.AlignCenter)
        self._placeholder_icon = placeholder
        self.badge = QLabel(self)
        self.badge.setObjectName('durationBadge')
        self.badge.hide()
        self.spinner = Spinner(max(22, width // 9))
        self.spinner.setParent(self)
        self.spinner.move((self._size.width() - self.spinner.width()) // 2,
                          (self._size.height() - self.spinner.height()) // 2)
        self.spinner.hide()
        self.clear_image()

    def clear_image(self):
        self.setPixmap(QPixmap())
        if self._placeholder_icon:
            size = max(18, self._size.height() // 3)
            self.setPixmap(theme.icon(self._placeholder_icon, theme.FAINT).pixmap(size, size))
        self.set_badge('')

    def set_image(self, pixmap: QPixmap | None):
        if pixmap is None or pixmap.isNull():
            self.clear_image()
        else:
            self.setPixmap(rounded(pixmap, self._size, self._radius))

    def set_badge(self, text: str):
        self.badge.setText(text)
        self.badge.setVisible(bool(text))
        if text:
            self.badge.adjustSize()
            self.badge.move(self._size.width() - self.badge.width() - 6,
                            self._size.height() - self.badge.height() - 6)
            self.badge.raise_()

    def set_loading(self, loading: bool):
        if loading:
            self.setPixmap(QPixmap())
            self.spinner.start()
        else:
            self.spinner.stop()


class Segmented(QFrame):
    """macOS-style segmented control."""
    changed = Signal(str)

    def __init__(self, options: list[tuple[str, str, str]]):  # (key, text, icon)
        super().__init__()
        self.setObjectName('segmented')
        layout = QHBoxLayout(self)
        layout.setContentsMargins(3, 3, 3, 3)
        layout.setSpacing(2)
        self.group = QButtonGroup(self)
        self.buttons: dict[str, QPushButton] = {}
        for key, text, icon_name in options:
            btn = button(text, name='segment', icon_name=icon_name, icon_color=theme.MUTED)
            btn.setCheckable(True)
            btn.clicked.connect(lambda _=False, k=key: self.changed.emit(k))
            self.group.addButton(btn)
            layout.addWidget(btn)
            self.buttons[key] = btn

    def set_value(self, key: str):
        if key in self.buttons:
            self.buttons[key].setChecked(True)

    def value(self) -> str:
        for key, btn in self.buttons.items():
            if btn.isChecked():
                return key
        return ''


class Chip(QPushButton):
    def __init__(self, title: str, subtitle: str = '', badge: str = ''):
        super().__init__()
        self.setObjectName('chip')
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.NoFocus)
        self.setMinimumHeight(52)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 7, 10, 7)
        layout.setSpacing(1)
        top = QHBoxLayout()
        top.setSpacing(6)
        self.title = QLabel(title)
        self.title.setStyleSheet('font-weight: 700; font-size: 14px;')
        top.addWidget(self.title)
        if badge:
            tag = QLabel(badge)
            tag.setStyleSheet(f'color: {theme.ACCENT}; font-size: 10px; font-weight: 800;')
            top.addWidget(tag)
        top.addStretch()
        layout.addLayout(top)
        self.subtitle = QLabel(subtitle)
        self.subtitle.setStyleSheet(f'color: {theme.MUTED}; font-size: 11px;')
        layout.addWidget(self.subtitle)
        for child in (self.title, self.subtitle):
            child.setAttribute(Qt.WA_TransparentForMouseEvents)


STATUS_TEXT = {'waiting': 'Waiting', 'downloading': 'Downloading', 'done': 'Completed',
               'paused': 'Paused', 'pausing': 'Pausing…', 'failed': 'Failed', 'cancelled': 'Cancelled'}


def eta_text(seconds) -> str:
    if not isinstance(seconds, (int, float)) or seconds <= 0:
        return ''
    return human_duration(seconds) + ' left'


class JobCard(QFrame):
    """One row in the Downloads panel."""
    action = Signal(str, str)  # (action, job_id)

    def __init__(self, job: dict):
        super().__init__()
        self.setObjectName('jobCard')
        self.job_id = job['id']
        outer = QHBoxLayout(self)
        outer.setContentsMargins(10, 10, 8, 10)
        outer.setSpacing(12)
        self.thumb = Thumbnail(104, 7, 'mdi6.playlist-play' if job['options'].get('playlist')
                               else 'mdi6.file-outline' if job['options'].get('direct') else 'mdi6.play-box-outline')
        outer.addWidget(self.thumb, 0, Qt.AlignTop)

        body = QVBoxLayout()
        body.setSpacing(4)
        self.title = ElidedLabel('', None)
        self.title.setStyleSheet('font-weight: 650; font-size: 13px;')
        body.addWidget(self.title)
        self.meta = ElidedLabel('', 'faint')
        body.addWidget(self.meta)
        body.addSpacing(2)
        self.bar = QProgressBar()
        self.bar.setRange(0, 1000)
        self.bar.setTextVisible(False)
        body.addWidget(self.bar)
        self.status = ElidedLabel('', None)
        self.status.setStyleSheet('font-size: 12px;')
        body.addWidget(self.status)
        self.skip_subtitles = button('Continue without subtitles', lambda: self._act('skip_subtitles'))
        body.addWidget(self.skip_subtitles, 0, Qt.AlignLeft)
        outer.addLayout(body, 1)

        self.actions = QHBoxLayout()
        self.actions.setSpacing(0)
        outer.addLayout(self.actions)
        self._buttons = {
            'open': tool('mdi6.play-circle-outline', 'Open file', lambda: self._act('open'), theme.TEXT),
            'reveal': tool('mdi6.folder-search-outline', 'Show in Finder', lambda: self._act('reveal')),
            'retry': tool('mdi6.refresh', 'Retry', lambda: self._act('retry'), theme.TEXT),
            'start': tool('mdi6.play', 'Start now', lambda: self._act('start'), theme.TEXT),
            'pause': tool('mdi6.pause', 'Pause download', lambda: self._act('pause'), theme.TEXT),
            'resume': tool('mdi6.play', 'Resume download', lambda: self._act('resume'), theme.TEXT),
            'cancel': tool('mdi6.stop-circle-outline', 'Cancel download', lambda: self._act('cancel'), theme.RED),
            'remove': tool('mdi6.close', 'Remove from list', lambda: self._act('remove')),
        }
        for btn in self._buttons.values():
            self.actions.addWidget(btn, 0, Qt.AlignVCenter)
        self._status = None
        self.update_job(job)

    def _act(self, name: str):
        self.action.emit(name, self.job_id)

    def update_job(self, job: dict):
        status = job['status']
        self.title.setText(job.get('title') or job['url'])
        self.meta.setText(job.get('summary') or '')
        busy = status == 'downloading' and job.get('stage') not in (None, 'Downloading', 'Starting')
        self.bar.setRange(0, 0 if busy else 1000)
        self.bar.setValue(round(job.get('percent', 0) * 10))
        if status != self._status:
            self._status = status
            for widget in (self, self.bar):
                widget.setProperty('status', status)
                repolish(widget)
            visible = {'waiting': ('start', 'remove'), 'downloading': ('pause', 'cancel'),
                       'paused': ('resume', 'remove') if job['options'].get('direct') else ('resume', 'cancel'), 'pausing': (),
                       'done': ('open', 'reveal', 'remove'), 'failed': ('retry', 'remove'),
                       'cancelled': ('retry', 'remove')}[status]
            for name, btn in self._buttons.items():
                btn.setVisible(name in visible)
            if status == 'done' and not job.get('paths'):
                self._buttons['open'].hide()
        color = theme.STATUS_COLORS.get(status, theme.MUTED)
        self.status.setStyleSheet(f'font-size: 12px; color: {color};')
        subtitle_error = subtitle_failure(job)
        self.skip_subtitles.setVisible(bool(subtitle_error))
        self.status.setText(subtitle_error or job.get('detail') or STATUS_TEXT[status])
        self.bar.setVisible(status in ('downloading', 'waiting') or job.get('percent', 0) > 0)

    @staticmethod
    def progress_detail(p: dict) -> str:
        parts = []
        if p.get('items', 1) > 1:
            parts.append(f'Video {p["item"]} of {p["items"]}')
        if p['stage'] not in ('Downloading', 'Starting'):
            parts.append(p['stage'] + '…')
            return '  ·  '.join(parts)
        if p['stage'] == 'Starting':
            parts.append('Preparing…')
            return '  ·  '.join(parts)
        parts.append(f'{p["percent"]:.0f}%')
        if p.get('part'):
            stream = p['part'] + ' ' + human_bytes(p['downloaded'])
            if p.get('total'):
                stream += ' of ' + ('~' if p['estimated'] else '') + human_bytes(p['total'])
            parts.append(stream)
        elif p.get('downloaded') is not None and p.get('total'):
            parts.append(f'{human_bytes(p["downloaded"])} of {"~" if p["estimated"] else ""}'
                         f'{human_bytes(p["total"])}')
        if p.get('speed'):
            parts.append(human_bytes(p['speed']) + '/s')
        if eta_text(p.get('eta')):
            parts.append(eta_text(p['eta']))
        return '  ·  '.join(parts)


class StreamsDialog(QDialog):
    """Advanced: every stream yt-dlp offers, sortable, for picking an exact one."""

    def __init__(self, rows: list[dict], parent=None):
        super().__init__(parent)
        self.setWindowTitle('All available streams')
        self.resize(760, 520)
        self.rows = rows
        self.choice: dict | None = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(10)
        layout.addWidget(label('All available streams', 'panelTitle'))
        layout.addWidget(label('Pick an exact stream. Video-only streams are paired with the best '
                               'audio automatically. Sizes marked ~ are estimates.', 'muted', True))
        self.table = QTableWidget(len(rows), 7)
        self.table.setHorizontalHeaderLabels(['Type', 'Resolution', 'FPS', 'Codec', 'File',
                                              'Bitrate', 'Size'])
        self.table.verticalHeader().hide()
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        self.table.verticalHeader().setDefaultSectionSize(30)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeToContents)
        header.setSectionResizeMode(0, QHeaderView.Stretch)
        for r, row in enumerate(rows):
            values = [row['note'], row['label'], row['fps'], row['codec'], row['ext'],
                      f'{row["bitrate"]} kbps' if row['bitrate'] else '—',
                      size_text(row['size'], row['exact'])]
            sort_keys = [row['note'], row['height'], row['fps'], row['codec'], row['ext'],
                         row['bitrate'] or 0, row['size'] or 0]
            for c, (value, key) in enumerate(zip(values, sort_keys)):
                item = _SortItem(str(value), key)
                item.setData(Qt.UserRole, r)
                if c >= 1:
                    item.setTextAlignment(Qt.AlignVCenter | (Qt.AlignRight if c >= 5 else Qt.AlignLeft))
                self.table.setItem(r, c, item)
        self.table.setSortingEnabled(True)
        self.table.doubleClicked.connect(self.accept)
        layout.addWidget(self.table, 1)
        buttons = QDialogButtonBox()
        self.use_button = button('Use this stream', name='primary')
        buttons.addButton(self.use_button, QDialogButtonBox.AcceptRole)
        buttons.addButton(button('Cancel'), QDialogButtonBox.RejectRole)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.table.selectRow(0)

    def accept(self):
        selected = self.table.selectionModel().selectedRows()
        if selected:
            self.choice = self.rows[self.table.item(selected[0].row(), 0).data(Qt.UserRole)]
        super().accept()


class _SortItem(QTableWidgetItem):
    def __init__(self, text: str, key):
        super().__init__(text)
        self._key = key

    def __lt__(self, other):
        try:
            return self._key < other._key
        except TypeError:
            return str(self._key) < str(other._key)


class PlaylistPicker(QWidget):
    """Checkable list of playlist entries."""
    changed = Signal()

    def __init__(self):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        head = QHBoxLayout()
        self.caption = label('', 'muted')
        head.addWidget(self.caption)
        head.addStretch()
        head.addWidget(button('Select all', lambda: self._set_all(True), 'link'))
        head.addWidget(label('·', 'faint'))
        head.addWidget(button('None', lambda: self._set_all(False), 'link'))
        layout.addLayout(head)
        self.list = QListWidget()
        self.list.setObjectName('playlistList')
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.list.setTextElideMode(Qt.ElideRight)
        self.list.setMinimumHeight(180)
        self.list.setMaximumHeight(260)
        self.list.itemChanged.connect(lambda _item: self._changed())
        layout.addWidget(self.list)

    def set_entries(self, entries: list[dict]):
        self.list.blockSignals(True)
        self.list.clear()
        for entry in entries:
            text = f'{entry["index"]:>3}.  {entry["title"]}'
            if entry.get('duration'):
                text += f'   ·  {human_duration(entry["duration"])}'
            item = QListWidgetItem(text)
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setCheckState(Qt.Checked)
            item.setData(Qt.UserRole, entry['index'])
            self.list.addItem(item)
        self.list.blockSignals(False)
        self._changed()

    def _set_all(self, checked: bool):
        self.list.blockSignals(True)
        for i in range(self.list.count()):
            self.list.item(i).setCheckState(Qt.Checked if checked else Qt.Unchecked)
        self.list.blockSignals(False)
        self._changed()

    def selected(self) -> list[int]:
        return [self.list.item(i).data(Qt.UserRole) for i in range(self.list.count())
                if self.list.item(i).checkState() == Qt.Checked]

    def _changed(self):
        self.caption.setText(f'{len(self.selected())} of {self.list.count()} videos selected')
        self.changed.emit()


class EmptyState(QWidget):
    def __init__(self, icon_name: str, title: str, text: str):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setAlignment(Qt.AlignCenter)
        layout.setSpacing(8)
        art = QLabel()
        art.setPixmap(theme.icon(icon_name, theme.BORDER_HI).pixmap(54, 54))
        art.setAlignment(Qt.AlignCenter)
        layout.addWidget(art)
        heading = label(title, 'emptyTitle')
        heading.setAlignment(Qt.AlignCenter)
        layout.addWidget(heading)
        body = label(text, 'faint', True)
        body.setAlignment(Qt.AlignCenter)
        body.setMaximumWidth(260)
        layout.addWidget(body, 0, Qt.AlignCenter)


__all__ = ['card', 'label', 'button', 'tool', 'repolish', 'ElidedLabel', 'Spinner', 'Thumbnail',
           'Segmented', 'Chip', 'JobCard', 'StreamsDialog', 'PlaylistPicker', 'EmptyState',
           'pixmap_from_bytes', 'QCheckBox']
