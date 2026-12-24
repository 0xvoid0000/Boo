"""Pixel shortcut ring and a copy-only parcel of local file references."""

import math
import os
from pathlib import Path

from PyQt6.QtCore import (
    Qt,
    QPoint,
    QRect,
    QUrl,
    QMimeData,
    QFileInfo,
    QStandardPaths,
    QVariantAnimation,
    QEasingCurve,
    pyqtSignal,
)
from PyQt6.QtGui import (
    QColor,
    QPainter,
    QPolygon,
    QFont,
    QDrag,
    QDesktopServices,
    QPixmap,
)
from PyQt6.QtWidgets import (
    QWidget,
    QMenu,
    QFileDialog,
    QApplication,
    QMessageBox,
    QFileIconProvider,
)

COPY = Qt.DropAction.CopyAction
CENTER = Qt.AlignmentFlag.AlignCenter
BG, WHITE = "#211d23", "#fff1cd"
ACCENTS = ("#ffb263", "#71ebad")

# Pixel drawings are rendered at integer multiples, without font or image downloads.
ART = {
    "folder": (
        "............",
        ".####.......",
        ".#++##......",
        ".#+++######.",
        ".#++++++++#.",
        ".###########",
        ".#@@@@@@@@@#",
        ".#+++++++++#",
        ".#+++++++++#",
        ".#+++++++++#",
        ".###########",
        "............",
    ),
    "download": (
        ".....##.....",
        ".....##.....",
        ".....##.....",
        ".....##.....",
        "..#..##..#..",
        "..########..",
        "...######...",
        "....####....",
        ".....##.....",
        ".@........@.",
        ".@@@@@@@@@@.",
        "............",
    ),
    "note": (
        "..@@@@@@@@..",
        "..@++++++#..",
        "..@++++++#..",
        "..@+....+#..",
        "..@++++++#..",
        "..@+....+#..",
        "..@++++++#..",
        "..@+..+++#..",
        "..@++++###..",
        "..@++++##...",
        "..@####....",
        "............",
    ),
    "calc": (
        "..########..",
        ".#++++++++#.",
        ".#........#.",
        ".#.....@@.#.",
        ".#++++++++#.",
        ".#.++..++.#.",
        ".#++++++++#.",
        ".#.++..++.#.",
        ".#++++++++#.",
        ".#.++..++@#.",
        ".#++++++++#.",
        "..########..",
    ),
    "picture": (
        "............",
        ".@@@@@@@@@@.",
        ".@........@.",
        ".@.##.....@.",
        ".@.##..#..@.",
        ".@....###.@.",
        ".@..#..###@.",
        ".@.###..##@.",
        ".@#####..#@.",
        ".@@@@@@@@@@.",
        "............",
        "............",
    ),
    "paint": (
        "........###.",
        ".......####.",
        "......####..",
        ".....####...",
        "....####....",
        "...####.....",
        "...@@#......",
        "..@@@.......",
        ".##@........",
        ".###........",
        "####........",
        "............",
    ),
    "box": (
        "....####....",
        "..##++++##..",
        "##+++@@+++##",
        "#++@@+++##+#",
        "###+++##+++#",
        "#++###+++++#",
        "#++@+#+++++#",
        "#++@+#+++++#",
        "#++++#+++++#",
        "..##+#++##..",
        "....####....",
        "............",
    ),
}

PANELS = ("#322831",) * 6 + ("#50302a",)
INK = "#130f16"
STEP = math.tau / 7
ORIGIN = QPoint(96, 96)


def sector(x, y):
    return (math.floor((math.atan2(y, x) - math.pi / 2) / STEP + 0.5) - 1) % 7


def wedges():
    """Cache the pixel staircase and inset bevels once, independently of hover."""
    cells = [set() for _ in PANELS]
    for y in range(-43, 43):
        for x in range(-43, 43):
            if 42 <= math.hypot(x * 2 + 1, y * 2 + 1) < 86:
                cells[sector(x + 0.5, y + 0.5)].add((x, y))
    parts = []
    for fill, points in zip(PANELS, cells):
        pix = QPixmap(192, 192)
        pix.fill(Qt.GlobalColor.transparent)
        color = QColor(fill)
        dark, shade, light = QColor(INK), color.darker(145), QColor("#65433b")
        copper = QColor("#de874b")
        with QPainter(pix) as p:
            for x, y in points:
                if any(
                    n not in points
                    for n in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1))
                ):
                    c = dark
                elif math.hypot(x*2+1, y*2+1) < 46 or math.hypot(x*2+1, y*2+1) > 82:
                    c = copper
                elif (x, y - 2) not in points or (x - 2, y) not in points:
                    c = light
                elif (x, y + 3) not in points or (x + 2, y) not in points:
                    c = shade
                else:
                    c = color
                p.fillRect(96 + x * 2, 96 + y * 2, 2, 2, c)
        parts.append(pix)
    return parts


def icon(p, name, x, y, color, size=3, inner=None):
    palette = {
        "#": QColor(color),
        "+": QColor(inner) if inner else QColor(color).darker(145),
        "@": QColor(WHITE),
    }
    for row, line in enumerate(ART[name]):
        for col, symbol in enumerate(line):
            if symbol in palette:
                p.fillRect(x + col * size, y + row * size, size, size, palette[symbol])


def pixel_box(p, rect, fill, border, cut=5):
    x, y, w, h = rect.x(), rect.y(), rect.width(), rect.height()
    p.setPen(Qt.PenStyle.NoPen)
    for inset, color in [(0, border), (2, fill)]:
        a, b = x + inset, y + inset
        c, d = x + w - inset, y + h - inset
        p.setBrush(QColor(color))
        p.drawPolygon(
            QPolygon(
                [
                    QPoint(i, j)
                    for i, j in (
                        (a + cut, b),
                        (c - cut, b),
                        (c - cut, b + cut),
                        (c, b + cut),
                        (c, d - cut),
                        (c - cut, d - cut),
                        (c - cut, d),
                        (a + cut, d),
                        (a + cut, d - cut),
                        (a, d - cut),
                        (a, b + cut),
                        (a + cut, b + cut),
                    )
                ]
            )
        )


def label(p, rect, text, color=WHITE, size=12, align=CENTER):
    font = QFont("Consolas")
    font.setPixelSize(size)
    font.setBold(True)
    p.setFont(font)
    p.setPen(QColor(color))
    text = p.fontMetrics().elidedText(text, Qt.TextElideMode.ElideMiddle, rect.width())
    p.drawText(rect, align, text)


def defaults():
    loc = QStandardPaths.StandardLocation

    def folder(which):
        return QStandardPaths.writableLocation(which)

    system = Path(os.environ["SystemRoot"]) / "System32"
    return [
        ("Files", str(Path.home()), "folder"),
        ("Downloads", folder(loc.DownloadLocation), "download"),
        ("Notepad", str(system / "notepad.exe"), "note"),
        ("Calculator", str(system / "calc.exe"), "calc"),
        ("Pictures", folder(loc.PicturesLocation), "picture"),
        ("Paint", str(system / "mspaint.exe"), "paint"),
    ]


def local_paths(mime):
    if not mime.hasUrls():
        return []
    urls = mime.urls()
    if not all(url.isLocalFile() and not url.host() for url in urls):
        return []
    return [os.path.normpath(url.toLocalFile()) for url in urls if url.toLocalFile()]


class Cargo:
    """Keep references in RAM. Never move, open, or delete incoming files."""

    def __init__(self):
        self.paths = []
        self.dragging = False

    def add(self, paths):
        seen = {os.path.normcase(path) for path in self.paths}
        for path in paths:
            key = os.path.normcase(path)
            if key not in seen and os.path.exists(path):
                self.paths.append(path)
                seen.add(key)

    def mime(self):
        mime = QMimeData()
        mime.setUrls([QUrl.fromLocalFile(path) for path in self.paths])
        return mime

    def deliver(self, owner):
        if self.dragging or not self.paths:
            return
        if not all(os.path.exists(path) for path in self.paths):
            QMessageBox.information(
                owner,
                "File carrier",
                "Some items are missing. Clear the bundle and add the files again.",
            )
            return
        drag = QDrag(owner)
        drag.setMimeData(self.mime())
        thumb = QPixmap(52, 46)
        thumb.fill(Qt.GlobalColor.transparent)
        with QPainter(thumb) as p:
            pixel_box(p, thumb.rect(), BG, ACCENTS[0])
            icon(p, "box", 8, 5, ACCENTS[0])
        drag.setPixmap(thumb)
        drag.setHotSpot(QPoint(14, 18))
        self.dragging = True
        try:
            if drag.exec(COPY, COPY) == COPY:
                self.paths.clear()
        finally:
            self.dragging = False
            drag.deleteLater()


class Launcher(QWidget):
    changed = pyqtSignal()

    def __init__(self, settings, cargo):
        super().__init__(
            None,
            Qt.WindowType.Popup
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.NoDropShadowWindowHint
            | Qt.WindowType.WindowStaysOnTopHint,
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFixedSize(192, 192)
        self.setAcceptDrops(True)
        self.setMouseTracking(True)
        self.settings = settings
        self.cargo = cargo
        self.base = defaults()
        self.parts = wedges()
        self.clear = QRect(112, 164, 20, 20)
        self.directions = [
            (math.cos(a), math.sin(a))
            for a in (math.pi / 2 + (i + 1) * STEP for i in range(7))
        ]
        self.progress = 1.0
        self.hover = self.pressed = -1
        self.lift = QVariantAnimation(self)
        self.lift.setDuration(125)
        self.lift.setStartValue(0.0)
        self.lift.setEndValue(1.0)
        self.lift.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.lift.valueChanged.connect(self.animate_hover)
        self.levels = [0.0] * 7
        self.fade = QVariantAnimation(self)
        self.fade.setDuration(175)
        self.fade.setStartValue(0.0)
        self.fade.setEndValue(1.0)
        self.fade.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.fade.valueChanged.connect(self.reveal)
        self.reload()

    def reload(self):
        self.slots = []
        provider = QFileIconProvider()
        for i, item in enumerate(self.base):
            path = self.settings.value(f"launcher/{i}", "", type=str)
            if path:
                item = (Path(path).stem or path, path, provider.icon(QFileInfo(path)))
            self.slots.append(item)
        self.update()

    def animate_hover(self, progress):
        for i, initial in enumerate(self.before):
            self.levels[i] = initial + (float(i == self.hover) - initial) * progress
        self.update()

    def set_hover(self, index):
        self.lift.stop()
        self.before = self.levels.copy()
        self.hover = index
        self.lift.start()
        self.update()

    def reveal(self, v):
        self.progress = v
        self.move(self.origin + (self.destination - self.origin) * v)
        self.setWindowOpacity(v)
        self.update()

    def popup(self, anchor, work):
        self.fade.stop()
        self.lift.stop()
        self.levels = [0.0] * 7
        self.hover = self.pressed = -1
        self.origin = anchor - ORIGIN
        x, y = self.origin.x(), self.origin.y()
        self.unsetCursor()
        self.setToolTip("")
        self.destination = QPoint(
            max(work.left(), min(x, work.right() - self.width() + 1)),
            max(work.top(), min(y, work.bottom() - self.height() + 1)),
        )
        self.reveal(0.0)
        self.show()
        self.raise_()
        self.activateWindow()
        self.setFocus()
        self.fade.start()

    def hit(self, pos):
        if self.cargo.paths and self.clear.contains(pos):
            return 7
        d = pos - ORIGIN
        if 40 <= math.hypot(d.x(), d.y()) <= 94:
            return sector(d.x(), d.y())
        return -1

    def paintEvent(self, event):
        with QPainter(self) as p:
            p.translate(ORIGIN)
            scale = 0.76 + 0.24 * self.progress
            p.scale(scale, scale)
            for i, (dx, dy) in enumerate(self.directions):
                amount = self.levels[i]
                lift = -1 if self.pressed == i else 6 * amount
                p.save()
                p.translate(round(dx * lift), round(dy * lift))
                p.drawPixmap(-96, -96, self.parts[i])
                art = self.slots[i][2] if i < 6 else "box"
                x, y = round(dx * 64) - 12, round(dy * 64) - 12
                if isinstance(art, str):
                    icon(
                        p,
                        art,
                        x,
                        y,
                        ACCENTS[1] if self.hover == i else ACCENTS[0],
                        2,
                        "#319270" if self.hover == i else "#ac5733",
                    )
                else:
                    art.paint(p, QRect(x, y, 24, 24))
                if i == 6 and self.cargo.paths:
                    box = QRect(6, 48, 18, 15)
                    pixel_box(p, box, INK, INK, 2)
                    label(p, box, str(min(99, len(self.cargo.paths))), WHITE, 10)
                p.restore()
            if self.cargo.paths:
                box = self.clear.translated(-ORIGIN)
                pixel_box(p, box, WHITE if self.hover == 7 else "#ff9263", INK, 4)
                for i in range(-2, 3):
                    for sign in (-1, 1):
                        p.fillRect(
                            box.x() + 9 + i * 2,
                            box.y() + 9 + sign * i * 2,
                            2,
                            2,
                            QColor(INK),
                        )

    def open_slot(self, i):
        _, path, _ = self.slots[i]
        self.hide()
        if (
            not path
            or not os.path.exists(path)
            or not QDesktopServices.openUrl(QUrl.fromLocalFile(path))
        ):
            QMessageBox.warning(
                None,
                "Quick launch",
                "Could not open this shortcut. Right-click its icon to replace it.",
            )

    def edit(self, i, pos):
        menu = QMenu()
        app = menu.addAction("Choose app or file…")
        folder = menu.addAction("Choose folder…")
        reset = menu.addAction("Restore default")
        choice = menu.exec(pos)
        if not choice:
            return
        path = ""
        if choice != reset:
            if choice == folder:
                path = QFileDialog.getExistingDirectory(self, "Choose folder")
            elif choice == app:
                path = QFileDialog.getOpenFileName(
                    self,
                    "Choose app or file",
                    "",
                    "Apps and shortcuts (*.exe *.lnk);;All files (*)",
                    options=QFileDialog.Option.DontResolveSymlinks,
                )[0]
            if not path:
                return
        self.settings.setValue(f"launcher/{i}", path)
        self.reload()

    def leaveEvent(self, event):
        self.set_hover(-1)

    def mousePressEvent(self, event):
        if not self.rect().contains(event.position().toPoint()):
            self.hide()
            return
        self.start = event.position().toPoint()
        self.pressed = self.hit(self.start)
        if self.pressed == -1:
            self.hide()
            return
        if event.button() == Qt.MouseButton.RightButton and 0 <= self.pressed < 6:
            i = self.pressed
            self.pressed = -1
            self.edit(i, event.globalPosition().toPoint())
        self.update()

    def mouseMoveEvent(self, event):
        pos = event.position().toPoint()
        hover = self.hit(pos)
        if hover != self.hover:
            self.set_hover(hover)
            self.setCursor(
                Qt.CursorShape.PointingHandCursor
                if hover >= 0
                else Qt.CursorShape.ArrowCursor
            )
            self.setToolTip(
                f"{hover+1}  {self.slots[hover][0]}  |  Right-click to edit"
                if 0 <= hover < 6
                else (
                    "Clear parcel"
                    if hover == 7
                    else (
                        ("Drag out to copy" if self.cargo.paths else "Pick up files")
                        if hover == 6
                        else ""
                    )
                )
            )
            self.update()
        if (
            self.pressed == 6
            and self.cargo.paths
            and event.buttons() & Qt.MouseButton.LeftButton
            and (pos - self.start).manhattanLength() >= QApplication.startDragDistance()
        ):
            self.pressed = -1
            self.hide()
            self.cargo.deliver(self)
            self.changed.emit()

    def mouseReleaseEvent(self, event):
        i = self.pressed
        self.pressed = -1
        self.update()
        if (
            event.button() != Qt.MouseButton.LeftButton
            or self.hit(event.position().toPoint()) != i
        ):
            return
        if 0 <= i < 6:
            self.open_slot(i)
        elif i == 7:
            self.cargo.paths.clear()
            self.changed.emit()
        elif i == 6:
            self.hide()
            self.cargo.add(QFileDialog.getOpenFileNames(None, "Pick up files")[0])
            self.changed.emit()
            self.update()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.hide()
        elif Qt.Key.Key_1 <= event.key() <= Qt.Key.Key_6:
            self.open_slot(event.key() - Qt.Key.Key_1)
        else:
            super().keyPressEvent(event)

    def dragEnterEvent(self, event):
        if (
            not self.cargo.dragging
            and local_paths(event.mimeData())
            and event.possibleActions() & COPY
        ):
            event.setDropAction(COPY)
            event.accept()

    def dropEvent(self, event):
        if self.cargo.dragging or not event.possibleActions() & COPY:
            return
        paths = local_paths(event.mimeData())
        if not paths:
            return
        self.cargo.add(paths)
        self.hide()
        event.setDropAction(COPY)
        event.accept()
        self.changed.emit()
        self.update()


class Parcel(QWidget):
    """Small temporary handle for dragging the carried URLs into another app."""

    def __init__(self, parent, cargo):
        super().__init__(parent)
        self.cargo = cargo
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setFixedSize(42, 34)
        self.hide()
        self.bounce = QVariantAnimation(self)
        self.bounce.setDuration(370)
        self.bounce.setEasingCurve(QEasingCurve.Type.OutBack)
        self.bounce.setStartValue(0.0)
        self.bounce.setEndValue(1.0)
        self.bounce.valueChanged.connect(self.slide)
        self.anchor = QPoint(125, 111)

    def slide(self, v):
        self.move(self.anchor + QPoint(0, round((1 - v) * -12)))

    def refresh(self):
        if not self.cargo.paths:
            self.hide()
            self.bounce.stop()
            return
        self.move(self.anchor)
        self.show()
        self.raise_()
        self.update()
        self.bounce.stop()
        self.bounce.start()

    def paintEvent(self, event):
        if not self.cargo.paths:
            return
        with QPainter(self) as p:
            pixel_box(p, QRect(0, 4, 30, 30), BG, ACCENTS[0], 3)
            icon(p, "box", 3, 7, ACCENTS[0], 2)
            pixel_box(p, QRect(22, 0, 20, 17), BG, ACCENTS[1], 2)
            label(
                p, QRect(22, 0, 20, 17), str(min(99, len(self.cargo.paths))), WHITE, 10
            )
