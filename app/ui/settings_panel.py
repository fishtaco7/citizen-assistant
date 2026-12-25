"""Settings window: scanner, voice, appearance, updates and support."""
from __future__ import annotations

from PySide6.QtCore import QRectF, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QGuiApplication, QImage, QPen, QPixmap
from PySide6.QtWidgets import (QHBoxLayout, QLabel, QPushButton, QSlider,
                               QVBoxLayout, QWidget)

from .. import updater
from ..version import label as build_label
from . import theme

WIDTH = 384
NAME_WIDTH = 72        # left-hand captions line up in one column
BUTTON_WIDTH = 82      # and the buttons in another

TEXT_CSS = "color: rgba(168,184,200,0.95); background: transparent;"
HINT_CSS = "color: rgba(130,148,166,0.9); background: transparent;"
WARN_CSS = "color: rgba(255,176,32,0.95); background: transparent;"

# Bitcoin donation address shown in the Support section.
BTC_ADDRESS = "bc1qnqpr04750zewr6fwvamjs875ex4he6755ukzkv"


def _section(text: str) -> QLabel:
    label = QLabel(text.upper())
    label.setFont(theme.font(8, QFont.Weight.Bold, spacing=1.4))
    label.setStyleSheet(theme.qss("color: rgba(136,152,170,0.98); background: transparent;"))
    return label


def _text(text: str, size: int = 8, css: str = TEXT_CSS) -> QLabel:
    label = QLabel(text)
    label.setFont(theme.font(size))
    label.setStyleSheet(theme.qss(css))
    return label


def _name(text: str) -> QLabel:
    label = _text(text)
    label.setFixedWidth(theme.px(NAME_WIDTH))
    return label


def _percent() -> QLabel:
    label = _text("100%")
    label.setFixedWidth(theme.px(34))
    label.setAlignment(Qt.AlignmentFlag.AlignRight
                       | Qt.AlignmentFlag.AlignVCenter)
    return label


def _row(*widgets: QWidget, stretch: int = 1) -> QHBoxLayout:
    """One line of the window; the widget at ``stretch`` takes the slack."""
    row = QHBoxLayout()
    row.setContentsMargins(0, 0, 0, 0)
    row.setSpacing(theme.px(8))
    for index, widget in enumerate(widgets):
        row.addWidget(widget, 1 if index == stretch else 0)
    return row


class _UpdateWorker(QThread):
    """Check or apply on a thread: both touch the network."""

    done = Signal(str, str)      # mode, version ("" when already current)
    failed = Signal(str)

    def __init__(self, mode: str, parent=None):
        super().__init__(parent)
        self._mode = mode

    def run(self) -> None:  # noqa: D102
        try:
            if self._mode == "check":
                _installed, published, _newer = updater.newest()
                self.done.emit("check", published)
            else:
                self.done.emit("apply", updater.apply())
        except Exception as exc:      # surface it, never take the app down
            self.failed.emit(str(exc))


def _slider() -> QSlider:
    slider = QSlider(Qt.Orientation.Horizontal)
    slider.setRange(0, 100)
    slider.setFixedHeight(theme.px(20))
    slider.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    slider.setCursor(Qt.CursorShape.PointingHandCursor)
    slider.setStyleSheet(theme.qss("""
        QSlider::groove:horizontal {
            height: 4px; background: rgba(79,209,224,0.18);
            border-radius: 2px;
        }
        QSlider::sub-page:horizontal {
            background: rgba(79,209,224,0.75); border-radius: 2px;
        }
        QSlider::handle:horizontal {
            width: 12px; margin: -5px 0; border-radius: 6px;
            background: #4fd1e0;
        }
        QSlider::handle:horizontal:disabled {
            background: rgba(130,148,166,0.5);
        }
        QSlider::sub-page:horizontal:disabled {
            background: rgba(79,209,224,0.20);
        }
    """))
    return slider


def _button(text: str, checkable: bool = False,
            tip: str = "") -> QPushButton:
    btn = QPushButton(text)
    btn.setFixedWidth(theme.px(BUTTON_WIDTH))
    btn.setToolTip(tip)
    btn.setCheckable(checkable)
    btn.setCursor(Qt.CursorShape.PointingHandCursor)
    btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    btn.setFixedHeight(theme.px(28))
    btn.setStyleSheet(theme.qss("""
        QPushButton {
            color: rgba(168,184,200,0.95); background: rgba(79,209,224,0.06);
            border: 1px solid rgba(79,209,224,0.18); border-radius: 7px;
            font-size: 8px; font-weight: 600;
            letter-spacing: 1.0px; padding: 0 10px;
        }
        QPushButton:hover { background: rgba(79,209,224,0.14); color: #e6f7fa; }
        QPushButton:checked {
            background: rgba(79,209,224,0.22); color: #4fd1e0;
            border-color: rgba(79,209,224,0.55);
        }
        QPushButton:disabled {
            color: rgba(130,148,166,0.55); background: rgba(79,209,224,0.03);
            border-color: rgba(79,209,224,0.10);
        }
    """))
    return btn


class SettingsPanel(QWidget):
    region_requested = Signal()
    pause_toggled = Signal(bool)
    debug_toggled = Signal(bool)
    reload_requested = Signal()
    close_requested = Signal()
    voice_toggled = Signal(bool)
    volume_changed = Signal(int)
    opacity_changed = Signal(int)
    capture_toggled = Signal(bool)
    ui_scale_changed = Signal(int)
    restart_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(None, Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.WindowStaysOnTopHint
                         | Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setFixedWidth(theme.px(WIDTH))

        self._drag_from = None
        self._pending_version = ""
        self._update_worker: _UpdateWorker | None = None
        self._build()
        self.adjustSize()

    # ------------------------------------------------------------------
    def _build(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(theme.px(18), theme.px(14), theme.px(18), theme.px(16))
        root.setSpacing(theme.px(8))

        head = QHBoxLayout()
        head.setContentsMargins(theme.px(0), theme.px(0), theme.px(0), theme.px(0))
        head.setSpacing(theme.px(8))
        title = QLabel("SETTINGS")
        title.setFont(theme.font(9, QFont.Weight.Bold, spacing=1.8))
        title.setStyleSheet(theme.qss("color: rgba(168,184,200,0.95); background: transparent;"))
        head.addWidget(title)
        head.addStretch(1)

        build = QLabel(build_label())
        build.setFont(theme.font(7))
        build.setStyleSheet(theme.qss(
            "color: rgba(130,148,166,0.85); background: transparent;"))
        build.setToolTip(
            "Build of this folder. If it is older than the copy you just "
            "downloaded, an earlier install is still being launched.")
        head.addWidget(build)

        close = QPushButton("✕")
        close.setCursor(Qt.CursorShape.PointingHandCursor)
        close.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        close.setFixedSize(theme.px(20), theme.px(20))
        close.setStyleSheet(theme.qss("""
            QPushButton { color: rgba(150,164,180,0.8); background: transparent;
                          border: none; font-size: 12px; }
            QPushButton:hover { color: #ffd9d9; }
        """))
        close.clicked.connect(self.close_requested.emit)
        head.addWidget(close)
        root.addLayout(head)
        root.addSpacing(theme.px(4))

        self._build_scanner(root)
        self._build_voice(root)
        self._build_appearance(root)
        self._build_updates(root)
        self._build_support(root)

    def _build_scanner(self, root: QVBoxLayout) -> None:
        root.addWidget(_section("Scanner"))
        self.region_label = _text("Not set")
        self.region_btn = _button(
            "SELECT", tip="Draw a box around the signature number")
        self.region_btn.clicked.connect(self.region_requested.emit)
        root.addLayout(_row(_name("Scan box"), self.region_label,
                            self.region_btn))

        self.version_label = _text("—")
        self.reload_btn = _button("RELOAD", tip="Read the ore list again")
        self.reload_btn.clicked.connect(self.reload_requested.emit)
        root.addLayout(_row(_name("Ore data"), self.version_label,
                            self.reload_btn))

        self.pause_btn = _button("PAUSE", checkable=True,
                                 tip="Stop reading the screen")
        self.debug_btn = _button("SHOW PREVIEW", checkable=True,
                                 tip="Show exactly what the scanner sees")
        self.pause_btn.toggled.connect(self._on_pause)
        self.debug_btn.toggled.connect(self._on_debug)
        buttons = _row(self.pause_btn, self.debug_btn)
        buttons.setStretch(0, 1)
        for button in (self.pause_btn, self.debug_btn):
            button.setMinimumWidth(0)
            button.setMaximumWidth(16777215)      # Qt's "no limit"
        root.addLayout(buttons)

        self.preview = QLabel("Waiting for a picture of the scan box…")
        self.preview.setFixedHeight(theme.px(78))
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setStyleSheet(theme.qss(
            "background: rgba(0,0,0,0.35); border: 1px dashed rgba(79,209,224,0.25);"
            "border-radius: 6px; color: rgba(130,148,166,0.7); font-size: 9px;"))
        self.preview.hide()
        root.addWidget(self.preview)
        root.addSpacing(theme.px(10))

    def _build_voice(self, root: QVBoxLayout) -> None:
        root.addWidget(_section("Voice"))
        self.volume_slider = _slider()
        self.volume_slider.setValue(80)
        self.volume_slider.setToolTip("Announcement volume")
        self.volume_slider.valueChanged.connect(self._on_volume)
        self.volume_label = _percent()
        self.volume_label.setText("80%")
        self.voice_btn = _button(
            "ON", checkable=True,
            tip="Speak the ore name when a signature locks")
        self.voice_btn.setChecked(True)
        self.voice_btn.toggled.connect(self._on_voice)
        root.addLayout(_row(_name("Volume"), self.volume_slider,
                            self.volume_label, self.voice_btn))
        root.addSpacing(theme.px(10))

    def _build_appearance(self, root: QVBoxLayout) -> None:
        root.addWidget(_section("Appearance"))
        self.ui_scale_slider = _slider()
        self.ui_scale_slider.setRange(75, 150)
        self.ui_scale_slider.setSingleStep(5)
        self.ui_scale_slider.setPageStep(10)
        self.ui_scale_slider.setValue(100)
        self.ui_scale_slider.setToolTip(
            "Size of the whole overlay; takes effect after a restart")
        self.ui_scale_slider.valueChanged.connect(self._on_ui_scale)
        self.ui_scale_label = _percent()
        root.addLayout(_row(_name("Size"), self.ui_scale_slider,
                            self.ui_scale_label))

        # Only on screen while the chosen size is not the active one.
        self.ui_scale_restart = _button(
            "RESTART", tip="Restart the overlay now to apply the new size")
        self.ui_scale_restart.clicked.connect(self.restart_requested.emit)
        self.ui_scale_pending = QWidget()
        self.ui_scale_pending.setLayout(_row(
            _name(""), _text("Restart to apply the new size", css=WARN_CSS),
            self.ui_scale_restart))
        self.ui_scale_pending.hide()
        root.addWidget(self.ui_scale_pending)

        self.opacity_slider = _slider()
        self.opacity_slider.setRange(30, 100)
        self.opacity_slider.setValue(100)
        self.opacity_slider.setToolTip(
            "Opacity of the tool panels (nav bar and settings stay solid)")
        self.opacity_slider.valueChanged.connect(self._on_opacity)
        self.opacity_label = _percent()
        root.addLayout(_row(_name("Opacity"), self.opacity_slider,
                            self.opacity_label))

        self.capture_hint = _text("Shown in screenshots and streams")
        self.capture_btn = _button(
            "VISIBLE", checkable=True,
            tip="Include the overlay in screenshots and screen shares")
        self.capture_btn.setChecked(True)
        self.capture_btn.toggled.connect(self._on_capture)
        root.addLayout(_row(self.capture_hint, self.capture_btn, stretch=0))
        root.addSpacing(theme.px(10))

    def _build_updates(self, root: QVBoxLayout) -> None:
        root.addWidget(_section("Updates"))
        self.update_hint = _text("Look for a newer version on GitHub")
        self.update_hint.setWordWrap(True)
        self.update_btn = _button(
            "CHECK",
            tip="Compare this install with GitHub, then copy the newest files")
        self.update_btn.clicked.connect(self._on_update_clicked)
        root.addLayout(_row(self.update_hint, self.update_btn, stretch=0))
        root.addSpacing(theme.px(10))

    def _build_support(self, root: QVBoxLayout) -> None:
        root.addWidget(_section("Support"))
        coffee = _text("Like my overlay? Buy me a coffee (or a ship)!")
        self.btc_copy = _button("COPY BTC",
                                tip="Copy the Bitcoin donation address")
        self.btc_copy.clicked.connect(self._copy_btc)
        root.addLayout(_row(coffee, self.btc_copy, stretch=0))
        self.btc_label = _text(BTC_ADDRESS, size=7, css=HINT_CSS)
        self.btc_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse)
        root.addWidget(self.btc_label)

    # ------------------------------------------------------------------
    def _on_pause(self, checked: bool) -> None:
        self.pause_btn.setText("RESUME" if checked else "PAUSE")
        self.pause_toggled.emit(checked)

    def _on_debug(self, checked: bool) -> None:
        self.preview.setVisible(checked)
        self.debug_toggled.emit(checked)
        self.adjustSize()

    def _on_voice(self, checked: bool) -> None:
        self.voice_btn.setText("ON" if checked else "OFF")
        self.volume_slider.setEnabled(checked)
        self.voice_toggled.emit(checked)

    def _on_volume(self, value: int) -> None:
        self.volume_label.setText(f"{value}%")
        self.volume_changed.emit(int(value))

    def _on_ui_scale(self, value: int) -> None:
        value = max(75, min(150, int(value)))
        self.ui_scale_label.setText(f"{value}%")
        self._refresh_scale_hint(value)
        self.ui_scale_changed.emit(value)

    def _refresh_scale_hint(self, value: int) -> None:
        """Offer the restart while the chosen size is not the active one."""
        pending = abs(value - round(theme.scale() * 100)) >= 1
        self.ui_scale_pending.setVisible(pending)
        self.adjustSize()

    def _on_opacity(self, value: int) -> None:
        value = max(30, min(100, int(value)))
        self.opacity_label.setText(f"{value}%")
        self.opacity_changed.emit(value)

    def _on_capture(self, checked: bool) -> None:
        self.capture_btn.setText("VISIBLE" if checked else "HIDDEN")
        self.capture_hint.setText(
            "Shown in screenshots and streams" if checked
            else "Hidden from screenshots and streams")
        self.capture_toggled.emit(checked)

    # -- update --------------------------------------------------------
    def _on_update_clicked(self) -> None:
        if self._update_worker is not None and self._update_worker.isRunning():
            return
        if updater.is_frozen():
            self.update_hint.setText(
                "EXE build: download a new copy to update")
            return

        mode = "apply" if self._pending_version else "check"
        self.update_btn.setEnabled(False)
        self.update_btn.setText("…")
        self.update_hint.setText(
            "Copying the newest files…" if mode == "apply" else "Checking GitHub…")

        worker = _UpdateWorker(mode, self)
        worker.done.connect(self._on_update_done)
        worker.failed.connect(self._on_update_failed)
        worker.finished.connect(self._on_update_finished)
        self._update_worker = worker
        worker.start()

    def _on_update_done(self, mode: str, value: str) -> None:
        if mode == "check":
            if value and updater.is_newer(value):
                self._pending_version = value
                self.update_hint.setText(f"v{value} available")
                self.update_btn.setText("UPDATE")
            else:
                # Name both numbers: "nothing happened" usually just means the
                # installed and published versions are the same build.
                self.update_hint.setText(
                    f"Up to date · GitHub has v{value or '?'}")
                self.update_btn.setText("CHECK")
            return

        self._pending_version = ""
        self.update_hint.setText(f"Updated to v{value} · restarting…")
        self.update_btn.setText("CHECK")
        # The new files are already on disk; only a restart loads them.
        self.restart_requested.emit()

    def _on_update_failed(self, message: str) -> None:
        self.update_hint.setText(f"Update failed: {message}")
        self.update_btn.setText("UPDATE" if self._pending_version else "CHECK")

    def _on_update_finished(self) -> None:
        self.update_btn.setEnabled(True)
        self._update_worker = None

    def _copy_btc(self) -> None:
        QGuiApplication.clipboard().setText(BTC_ADDRESS)
        self.btc_copy.setText("COPIED")
        QTimer.singleShot(1400, lambda: self.btc_copy.setText("COPY BTC"))

    # ------------------------------------------------------------------
    def set_region(self, region: dict | None) -> None:
        if region:
            self.region_label.setText(
                f"{region['width']} × {region['height']} px")
            self.region_label.setToolTip(
                f"At {region['left']}, {region['top']} on your screen")
            self.region_btn.setText("CHANGE")
        else:
            self.region_label.setText("Not set")
            self.region_btn.setText("SELECT")

    def set_paused(self, paused: bool) -> None:
        if self.pause_btn.isChecked() != paused:
            self.pause_btn.setChecked(paused)
        self.pause_btn.setText("RESUME" if paused else "PAUSE")

    def set_debug(self, enabled: bool) -> None:
        if self.debug_btn.isChecked() != enabled:
            self.debug_btn.setChecked(enabled)
        self.preview.setVisible(enabled)

    def set_voice(self, enabled: bool) -> None:
        if self.voice_btn.isChecked() != enabled:
            self.voice_btn.setChecked(enabled)
        self.voice_btn.setText("ON" if enabled else "OFF")
        self.volume_slider.setEnabled(enabled)

    def set_volume(self, percent: int) -> None:
        value = max(0, min(100, int(percent)))
        if self.volume_slider.value() != value:
            self.volume_slider.blockSignals(True)
            self.volume_slider.setValue(value)
            self.volume_slider.blockSignals(False)
        self.volume_label.setText(f"{value}%")

    def set_opacity(self, percent: int) -> None:
        value = max(30, min(100, int(percent)))
        if self.opacity_slider.value() != value:
            self.opacity_slider.blockSignals(True)
            self.opacity_slider.setValue(value)
            self.opacity_slider.blockSignals(False)
        self.opacity_label.setText(f"{value}%")

    def set_capture_visible(self, visible: bool, locked: bool = False) -> None:
        if self.capture_btn.isChecked() != bool(visible):
            self.capture_btn.blockSignals(True)
            self.capture_btn.setChecked(bool(visible))
            self.capture_btn.blockSignals(False)
        self.capture_btn.setText("VISIBLE" if visible else "HIDDEN")
        self.capture_btn.setEnabled(not locked)
        if locked:
            self.capture_hint.setText("Forced by --capture-visible")
        else:
            self.capture_hint.setText(
                "Shown in screenshots and streams" if visible
                else "Hidden from screenshots and streams")

    def set_ui_scale(self, percent: int) -> None:
        value = max(75, min(150, int(percent)))
        if self.ui_scale_slider.value() != value:
            self.ui_scale_slider.blockSignals(True)
            self.ui_scale_slider.setValue(value)
            self.ui_scale_slider.blockSignals(False)
        self.ui_scale_label.setText(f"{value}%")
        self._refresh_scale_hint(value)

    def set_voice_hint(self, text: str) -> None:
        self.voice_btn.setToolTip(
            text or "Speak the ore name when a signature locks")

    def set_version(self, version: str, count: int) -> None:
        self.version_label.setText(f"Game {version}  ·  {count} ores")

    def set_preview(self, crop) -> None:
        if crop is None or not self.preview.isVisible():
            return
        try:
            rgb = crop[:, :, ::-1].copy()
            h, w = rgb.shape[:2]
            image = QImage(rgb.data, w, h, 3 * w, QImage.Format.Format_RGB888).copy()
            pix = QPixmap.fromImage(image).scaledToHeight(
                self.preview.height() - 10,
                Qt.TransformationMode.SmoothTransformation)
            self.preview.setPixmap(pix)
        except Exception:
            self.preview.setText("preview unavailable")

    # ------------------------------------------------------------------
    def place_default(self, anchor: QWidget | None = None) -> None:
        geo = QGuiApplication.primaryScreen().availableGeometry()
        if anchor is not None and anchor.isVisible():
            a = anchor.geometry()
            self.move(a.x(), a.bottom() + 12)
        else:
            self.move(geo.center().x() - self.width() // 2, geo.top() + 110)

    def clamp_to_screen(self) -> None:
        screen = QGuiApplication.screenAt(self.geometry().center()) \
            or QGuiApplication.primaryScreen()
        geo = screen.availableGeometry()
        x = min(max(self.x(), geo.left() - 20), geo.right() - self.width() + 20)
        y = min(max(self.y(), geo.top()), geo.bottom() - 60)
        self.move(x, y)

    # ------------------------------------------------------------------
    def mousePressEvent(self, event):  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and event.position().y() < 40:
            self._drag_from = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event):  # noqa: N802
        if self._drag_from is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_from)
            event.accept()

    def mouseReleaseEvent(self, event):  # noqa: N802
        if self._drag_from is not None:
            self._drag_from = None
            self.clamp_to_screen()

    # ------------------------------------------------------------------
    def paintEvent(self, event):  # noqa: N802
        p, w, h = theme.paint(self)
        theme.paint_card(p, QRectF(0, 0, w, h), radius=14,
                         fill=QColor(10, 14, 20, 250))
        p.setPen(QPen(QColor(79, 209, 224, 90), 1.0))
        p.drawLine(18, 1, w - 18, 1)
