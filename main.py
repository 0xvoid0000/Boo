import json
import math
import sys
import time
from collections import deque
from pathlib import Path

import win32api
import win32con
import win32gui
from PyQt6.QtCore import QPoint, Qt, QTimer, QUrl, QSettings
from PyQt6.QtGui import QCursor, QColor, QIcon, QActionGroup
from PyQt6.QtWidgets import QApplication, QMenu, QSystemTrayIcon, QWidget

from PyQt6.QtWebEngineWidgets import QWebEngineView

from desktop import Desktop, caret_position
from launcher import Launcher, Cargo, Parcel, COPY, ORIGIN, local_paths
from motion import Burden, Motion, Shake, Suspension, clamp, edges_for, release_velocity

CENTER = 110
FEET = 128


CUSTOM = {
    "eyes": (
        "Eyes",
        {"Mint": 0x00FF80, "Ice blue": 0x48CEFF, "Lilac": 0xCD8AFF, "Gold": 0xFFBC36},
    ),
    "glow": ("Glow", {"Classic": 100, "Soft": 75, "Bright": 135}),
    "opacity": ("Opacity", {"100%": 100, "85%": 85, "70%": 70, "55%": 55}),
    "fps": ("Frame rate", {"Display rate": 0, "60 FPS": 60, "30 FPS": 30}),
}


class DesktopPet(QWidget):
    def __init__(self):
        super().__init__(
            None,
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.NoDropShadowWindowHint
            | Qt.WindowType.WindowDoesNotAcceptFocus,
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setFixedSize(220, 220)
        self.browser = QWebEngineView(self)
        self.browser.setGeometry(self.rect())
        self.browser.setAcceptDrops(False)
        self.setAcceptDrops(True)
        self.browser.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.browser.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.browser.page().setBackgroundColor(QColor(0, 0, 0, 0))
        self.browser.setUrl(
            QUrl.fromLocalFile(str(Path(__file__).resolve().with_name("index.html")))
        )
        self.offset = QPoint()
        self.passthrough = True
        self.monitor = (
            QApplication.screenAt(QCursor.pos()) or QApplication.primaryScreen()
        )
        self.update_work()
        self.pet = Motion(self.work)
        self.memory = QSettings("DesktopSprite", "Ghost")
        self.pet.trust = clamp(self.memory.value("trust", 0.0, type=float), -1, 1)
        self.saved_trust = self.pet.trust
        mind = self.pet.mind
        zones = self.memory.value("perches", b"")
        if isinstance(zones, bytes) and len(zones) == len(mind.zones):
            mind.zones = list(zones)
        mind.pets = self.memory.value("pettings", 0, type=int)
        self.next_caret = 0.0
        self.caret = None
        self.cargo = Cargo()
        self.parcel = Parcel(self, self.cargo)
        self.launcher = None
        self.ring_shift = QPoint()
        self.burden = None
        self.bundle = ()
        self.incoming = False
        self.parcel_press = None
        self.pause_until = 0.0
        self.press_time = 0.0
        self.press_pos = QPoint()
        self.peak_drag = 0
        self.last_payload = None
        self.browser.loadFinished.connect(self.page_ready)
        self.edges_cache = None
        self.next_metrics = 0.0
        self.last_sleep_pose = None

        pos = QCursor.pos()
        self.pet.cursor = pos.x(), pos.y()
        self.samples = deque(maxlen=128)
        self.last = time.monotonic()
        self.down = False
        self.suspension = Suspension(0, 0)
        self.drag_velocity = (0.0, 0.0)
        self.drag_timer = QTimer(self)
        self.drag_timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.drag_timer.timeout.connect(self.track_pointer)
        self.place()
        self.desktop = Desktop(int(self.winId()))
        QApplication.instance().aboutToQuit.connect(self.desktop.stop.set)
        self.setup_tray()
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.timer.timeout.connect(self.tick)
        self.timer.start(16)

    def setup_tray(self):
        icon = QIcon(str(Path(__file__).with_name("boo.ico")))
        self.setWindowIcon(icon)
        QApplication.instance().setWindowIcon(icon)
        self.tray = QSystemTrayIcon(icon, self)
        self.tray.setToolTip("Boo")
        self.menu = QMenu(self)
        self.menu.addAction("Quick launch…").triggered.connect(self.open_launcher)
        self.menu.addSeparator()
        self.custom = {}
        self.choices = {}
        settings = self.menu.addMenu("Customize")
        for key, (title, options) in CUSTOM.items():
            menu = settings.addMenu(title)
            group = QActionGroup(menu)
            default = next(iter(options.values()))
            saved = self.memory.value("appearance/" + key, default, type=int)
            self.custom[key] = saved if saved in options.values() else default
            for label, value in options.items():
                action = menu.addAction(label)
                group.addAction(action)
                action.setCheckable(True)
                action.setChecked(value == self.custom[key])
                action.triggered.connect(
                    lambda checked, k=key, v=value: self.customize(k, v)
                )
                self.choices[key, value] = action
        settings.addSeparator()
        settings.addAction("Restore defaults").triggered.connect(self.reset_custom)
        self.setWindowOpacity(self.custom["opacity"] / 100)
        self.allow = self.menu.addAction("Allow grabbing")
        self.allow.setCheckable(True)
        self.allow.setChecked(True)
        self.allow.toggled.connect(self.input_mode)
        self.quiet = self.menu.addAction("Stay out of work areas")
        self.quiet.setCheckable(True)
        self.hunt_action = self.menu.addAction("Hunt cursor now")
        self.hunt_action.triggered.connect(lambda: self.pet.hunt(manual=True))
        self.tricks = self.menu.addMenu("Show a trick")
        for label, name in [
            ("Chase an ember", "spark"),
            ("Sneeze", "sneeze"),
            ("Wink", "wink"),
            ("Stretch", "stretch"),
        ]:
            self.tricks.addAction(label).triggered.connect(
                lambda checked=False, name=name: self.pet.mind.try_trick(self.pet, name)
            )
        self.menu.aboutToShow.connect(self.update_menu)
        automatic = self.menu.addAction("Allow automatic naps")
        automatic.setCheckable(True)
        self.pet.auto_naps = self.memory.value("autoNaps", True, type=bool)
        automatic.setChecked(self.pet.auto_naps)
        automatic.toggled.connect(self.set_auto_naps)
        self.nap_action = self.menu.addAction("Take a nap")
        self.nap_action.triggered.connect(self.pet.rest)
        self.menu.addAction("Tag / wake").triggered.connect(self.pet.tag)
        self.menu.addSeparator()
        self.menu.addAction("Quit").triggered.connect(QApplication.instance().quit)
        self.tray.setContextMenu(self.menu)
        self.tray.show()

    def customize(self, key, value):
        self.custom[key] = value
        self.memory.setValue("appearance/" + key, value)
        self.choices[key, value].setChecked(True)
        self.apply_custom()

    def reset_custom(self):
        for key, (_, options) in CUSTOM.items():
            self.custom[key] = next(iter(options.values()))
            self.choices[key, self.custom[key]].setChecked(True)
        self.memory.remove("appearance")
        self.apply_custom()

    def apply_custom(self):
        self.setWindowOpacity(self.custom["opacity"] / 100)
        self.browser.page().runJavaScript(
            f"window.setAppearance?.({json.dumps(self.custom)})"
        )

    def set_auto_naps(self, enabled):
        self.pet.auto_naps = enabled
        self.memory.setValue("autoNaps", enabled)

    def page_ready(self, ok):
        self.last_payload = None
        self.last_sleep_pose = None
        if ok:
            self.apply_custom()
            self.sync_sprite()

    def open_launcher(self):
        if self.pet.mode == "held" or self.cargo.dragging:
            return
        if self.launcher is None:
            self.launcher = Launcher(self.memory, self.cargo)
            self.launcher.changed.connect(self.cargo_changed)
        self.launcher.popup(
            QPoint(round(self.pet.x), round(self.pet.y) - 18),
            self.monitor.availableGeometry(),
        )

    def cargo_changed(self):
        self.parcel_press = None
        bundle = tuple(self.cargo.paths)
        if bundle == self.bundle:
            return
        self.bundle = bundle
        if bundle:
            # Read metadata only on pickup. Never traverse a dropped directory.
            size = 0
            for path in bundle:
                try:
                    size += Path(path).stat().st_size
                except OSError:
                    pass
            self.burden = Burden(len(bundle), size)
            self.pet.carry()
            self.position_parcel()
        else:
            self.burden = None
            self.pet.unload()
        self.parcel.refresh()
        self.tray.setToolTip(f"Boo · Carrying {len(bundle)}" if bundle else "Boo")
        self.sync_sprite()

    def dragEnterEvent(self, event):
        if (
            not self.cargo.dragging
            and event.possibleActions() & COPY
            and local_paths(event.mimeData())
        ):
            self.incoming = True
            event.setDropAction(COPY)
            event.accept()

    def dragMoveEvent(self, event):
        if self.incoming:
            event.setDropAction(COPY)
            event.accept()

    def dragLeaveEvent(self, event):
        self.incoming = False
        event.accept()

    def dropEvent(self, event):
        self.incoming = False
        if self.cargo.dragging or not event.possibleActions() & COPY:
            return
        paths = local_paths(event.mimeData())
        if not paths:
            return
        self.cargo.add(paths)
        event.setDropAction(COPY)
        event.accept()
        self.cargo_changed()

    def position_parcel(self):
        m = self.pet
        r, b = self.work[2:]
        # Keep the pickup handle still under the hand even during a fidget.
        load = self.burden
        shift = 0
        if load.stage == "pickup":
            shift = round(7 * math.sin(math.pi * load.age / 0.88))
        elif load.stage == "follow":
            shift = round(3 * math.sin(load.age * 8) + 2 * load.load)
        self.parcel.anchor = QPoint(
            125 if m.x < r - 60 else 53, (111 if m.y < b - 25 else 85) + shift
        )
        if self.parcel.bounce.state() == self.parcel.bounce.State.Stopped:
            self.parcel.move(self.parcel.anchor)

    def carry(self, dt, pos, down):
        m = self.pet
        if m.mode != "carry":
            m.carry()
        m.time += dt
        m.cursor = pos.x(), pos.y()
        dx, dy = pos.x() - m.x, pos.y() - m.y + 18
        load = self.burden
        vx, vy = load.step(dt, dx, dy, down)
        if load.stage == "follow" and not self.monitor.geometry().contains(pos):
            target = QApplication.screenAt(pos)
            if target:
                self.monitor = target
                self.update_work()
        blend = 1 - math.exp(-dt * (12 - 4 * load.load))
        m.vx += (vx - m.vx) * blend
        m.vy += (vy - m.vy) * blend
        if (
            down
            or math.hypot(dx, dy) < 68
            or (load.stage == "wait" and math.hypot(m.vx, m.vy) < 1)
        ):
            m.vx = m.vy = 0.0
        l, t, r, b = self.work
        m.x = clamp(m.x + m.vx * dt, l + 18, r - 18)
        margin = min(1, load.age / 0.6)
        m.y = clamp(m.y + m.vy * dt, t + 36 + 12 * margin, b - 6 * margin)
        self.position_parcel()

    def update_menu(self):
        self.tricks.setEnabled(self.pet.ready)
        self.nap_action.setEnabled(self.pet.ready)
        self.hunt_action.setEnabled(self.pet.ready)

    def input_mode(self):
        hwnd = int(self.winId())
        style = win32gui.GetWindowLong(hwnd, win32con.GWL_EXSTYLE)
        style |= win32con.WS_EX_LAYERED | win32con.WS_EX_NOACTIVATE
        if self.allow.isChecked() and not self.passthrough:
            style &= ~win32con.WS_EX_TRANSPARENT
        else:
            style |= win32con.WS_EX_TRANSPARENT
        win32gui.SetWindowLong(hwnd, win32con.GWL_EXSTYLE, style)

    def showEvent(self, event):
        super().showEvent(event)
        self.input_mode()

    def update_work(self):
        if self.monitor not in QApplication.screens():
            self.monitor = QApplication.primaryScreen()
        area = self.monitor.availableGeometry()
        self.work = area.left(), area.top(), area.right() + 1, area.bottom() + 1

    def place(self):
        x, y = round(self.pet.x) - CENTER, round(self.pet.y) - FEET
        if self.launcher and self.launcher.isVisible():
            self.ring_shift = (
                self.launcher.pos() + ORIGIN - QPoint(x + CENTER, y + CENTER)
            )
        elif not self.ring_shift.isNull():
            self.ring_shift = (
                self.ring_shift * 0.74
                if self.ring_shift.manhattanLength() > 3
                else QPoint()
            )
        x, y = x + self.ring_shift.x(), y + self.ring_shift.y()
        if self.x() != x or self.y() != y:
            self.move(x, y)

    def track_pointer(self):
        # Read the current OS pointer, even if Qt has older move events queued.
        pos = QCursor.pos()
        if not win32api.GetAsyncKeyState(win32con.VK_LBUTTON) & 0x8000:
            self.release(pos, time.monotonic())
        else:
            self.sample(pos, time.monotonic())

    def sync_sprite(self):
        m = self.pet
        if m.trust != self.saved_trust:
            self.memory.setValue("trust", m.trust)
            self.saved_trust = m.trust
        if m.mind.dirty:
            self.memory.setValue("perches", bytes(m.mind.zones))
            self.memory.setValue("pettings", m.mind.pets)
            m.mind.dirty = False
        # Sleep breathing and wisps run in the renderer without IPC.
        # Wake the bridge for dream events, impacts or state changes.
        if m.mode == "sleep" and m.time >= m.bump:
            if self.last_sleep_pose == m.dream_start and self.last_payload:
                return
            self.last_sleep_pose = m.dream_start
        else:
            self.last_sleep_pose = None
        # A single snapshot keeps WebGL in sync even if a frame was skipped.
        vx, vy = self.drag_velocity if m.mode == "held" else (m.vx, m.vy)
        data = dict(
            mode=m.mode,
            action=m.mind.action,
            actionTime=round(m.mind.elapsed, 3),
            side=m.mind.side,
            sparkX=round(m.mind.spark[0], 2),
            sparkY=round(m.mind.spark[1], 2),
            vx=round(vx, 2),
            vy=round(vy, 2),
            gazeX=round(m.gaze[0], 3),
            gazeY=round(m.gaze[1], 3),
            alert=m.attention > m.time,
            px=-self.offset.x(),
            py=18 - self.offset.y(),
            hangX=round(self.suspension.x, 3),
            hangY=round(self.suspension.y, 3),
            effort=round(self.suspension.effort, 3),
            heldFor=round(self.suspension.age, 3),
            angry=max(0, m.angry - m.time),
            dizzy=max(0, m.dizzy - m.time),
            surprise=max(0, m.surprise - m.time),
            bump=max(0, m.bump - m.time),
            phase=(
                m.time - m.started
                if m.mode in ("play", "settle", "peek", "hunt")
                else 0
            ),
            asleep=m.sleeping,
            dream=(
                round(m.time - m.dream_start, 3)
                if m.sleeping and 0 <= m.time - m.dream_start < 3.2
                else -1
            ),
            petting=m.time < m.content_until and m.mode in ("sit", "hover"),
            surf=round(m.surf, 3),
            heave=round(m.heave, 3),
            depth=m.y - m.edge.y if m.mode == "peek" else 0,
        )
        if m.mode == "carry":
            load = self.burden
            data.update(
                load=round(load.load, 2),
                stage=load.stage,
                phase=round(min(load.age, 1.4), 3),
                impatience=round(load.impatience, 2),
                fidget=round(load.fidget, 3),
            )
        if data != self.last_payload:
            self.last_payload = data
            self.browser.page().runJavaScript(f"window._syncPet?.({json.dumps(data)})")

    def tick(self):
        now = time.monotonic()
        dt = clamp(now - self.last, 0.001, 0.08)
        self.last = now
        m = self.pet
        pos = QCursor.pos()
        down = bool(win32api.GetAsyncKeyState(win32con.VK_LBUTTON) & 0x8000)
        clicked = down and not self.down
        self.down = down
        if m.mode == "held":
            self.desktop.suspended = True
            # The 4 ms drag timer owns position. Leave scanning and steering
            # off the drag path and send only one pose per animation tick.
            m.time += dt
            self.suspension.step(dt, self.drag_velocity, m.dizzy > m.time)
            m.cursor = pos.x(), pos.y()
            self.sync_sprite()
            return
        if now >= self.next_metrics:
            self.update_work()
            self.next_metrics = now + 0.75
        ring_open = self.launcher is not None and self.launcher.isVisible()
        if self.cargo.paths and self.parcel.isHidden() != ring_open:
            self.parcel.setVisible(not ring_open)
        paused = (
            self.incoming
            or self.parcel_press is not None
            or self.cargo.dragging
            or ring_open
            or now < self.pause_until
        )
        on_floor = m.mode == "sleep" and m.edge.key == "floor"
        interval = 50 if on_floor and not paused else 16
        if self.timer.interval() != interval:
            self.timer.setInterval(interval)
        self.desktop.suspended = bool(self.cargo.paths) or self.incoming or on_floor
        self.desktop.skip_controls = m.mode == "sleep" and not m.edge.key.startswith(
            "ui:"
        )
        if not paused and self.cargo.paths:
            self.carry(dt, pos, down)
        elif not paused and not (
            down
            and not m.sleeping
            and math.hypot(pos.x() - m.x, pos.y() - m.y + 18) < 45
            and not clicked
        ):
            if on_floor:
                windows, controls = (), ()
            else:
                geo = self.monitor.geometry()
                windows, controls = self.desktop.snapshot(
                    (geo.x(), geo.y()),
                    self.monitor.devicePixelRatio(),
                    (
                        m.edge.key
                        if m.edge and m.mode in ("sit", "peek", "sleep")
                        else None
                    ),
                )
            key = (self.work, windows, controls, self.quiet.isChecked())
            if key != self.edges_cache:
                self.edges_cache = key
                self.edges = edges_for(*key)
            buttons = (
                down
                or m.sleeping
                or any(
                    win32api.GetAsyncKeyState(key) & 0x8000
                    for key in (win32con.VK_RBUTTON, win32con.VK_MBUTTON)
                )
            )
            if now >= self.next_caret:
                self.next_caret = now + 0.28
                self.caret = None
                if m.mode in ("sit", "hover") and not buttons:
                    self.caret = caret_position(
                        (geo.x(), geo.y()), self.monitor.devicePixelRatio()
                    )
            m.step(
                dt,
                self.work,
                self.edges,
                (pos.x(), pos.y()),
                clicked,
                buttons,
                windows,
                down,
                self.caret,
            )
        dx, dy = pos.x() - m.x, pos.y() - m.y + 18
        hidden = m.mode == "peek" and pos.y() >= m.edge.y
        parcel_hit = self.parcel.isVisible() and self.parcel.geometry().contains(
            self.mapFromGlobal(pos)
        )
        passthrough = not parcel_hit and (
            hidden or math.hypot(dx, dy) > (44 if down else 21)
        )
        if self.cargo.dragging:
            passthrough = True
        if passthrough != self.passthrough:
            self.passthrough = passthrough
            self.input_mode()
        if m.sleeping:
            m.gaze = (0.0, 0.0)
            self.sync_sprite()
            self.place()
            return
        scale = max(65, math.hypot(dx, dy))
        gaze = (
            (dx / scale, dy / scale)
            if scale < 480
            else (
                clamp(m.vx / 175 + 0.42 * math.sin(m.time * 0.85), -1, 1),
                0.22 * math.cos(m.time),
            )
        )
        if m.mode in ("hunt", "carry"):
            gaze = (dx / scale, dy / scale)
        if m.mind.focus:
            ax, ay = m.mind.focus
            ux, uy = ax - m.x, ay - m.y + 18
            length = max(20, math.hypot(ux, uy))
            gaze = (ux / length, uy / length)
        m.gaze = tuple(
            a + (b - a) * (1 - math.exp(-9 * dt)) for a, b in zip(m.gaze, gaze)
        )
        self.sync_sprite()
        self.place()

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.allow.isChecked():
            self.open_launcher()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.RightButton and self.allow.isChecked():
            self.pet.tag()
            self.sync_sprite()
            return
        if event.button() == Qt.MouseButton.LeftButton and self.allow.isChecked():
            pos = event.globalPosition().toPoint()
            if self.parcel.isVisible() and self.parcel.geometry().contains(
                event.position().toPoint()
            ):
                self.parcel_press = pos
                return
            self.press_time = time.monotonic()
            self.press_pos = pos
            self.peak_drag = 0
            self.pause_until = 0
            self.pet.x += self.ring_shift.x()
            self.pet.y += self.ring_shift.y()
            self.ring_shift = QPoint()
            self.pet.grab()
            self.offset = QPoint(round(self.pet.x), round(self.pet.y)) - pos
            self.suspension = Suspension(self.offset.x(), self.offset.y() - 18)
            self.samples.clear()
            self.shake = Shake(pos.x(), pos.y(), time.monotonic())
            self.drag_velocity = (0.0, 0.0)
            self.sample(pos, time.monotonic())
            self.drag_timer.start(4)
            self.sync_sprite()

    def sample(self, pos, now):
        self.peak_drag = max(self.peak_drag, (pos - self.press_pos).manhattanLength())
        feet = pos + self.offset
        m = self.pet
        if (m.x, m.y) != (feet.x(), feet.y()):
            m.x, m.y = feet.x(), feet.y()
            self.place()
        # Coalesce duplicate event/timer samples. Retain stationary samples
        # so a pause before release still cancels a throw.
        if len(self.samples) >= 2 and now - self.samples[-2][0] < 0.003:
            self.samples[-1] = (now, m.x, m.y)
        else:
            self.samples.append((now, m.x, m.y))
        t, x, y = self.samples[-1]
        for item in reversed(self.samples):
            if now - item[0] > 0.022:
                break
            t, x, y = item
        dt = max(0.008, now - t)
        self.drag_velocity = ((m.x - x) / dt, (m.y - y) / dt)
        if self.shake.move(pos.x(), pos.y(), now):
            m.dizzy = m.time + 3.2

    def mouseMoveEvent(self, event):
        if (
            self.parcel_press is not None
            and event.buttons() & Qt.MouseButton.LeftButton
        ):
            if (
                event.globalPosition().toPoint() - self.parcel_press
            ).manhattanLength() >= QApplication.startDragDistance():
                self.parcel_press = None
                self.cargo.deliver(self)
                self.cargo_changed()
            return
        if self.pet.mode == "held":
            self.sample(QCursor.pos(), time.monotonic())

    def release(self, pos, now):
        self.drag_timer.stop()
        self.sample(pos, now)
        self.monitor = QApplication.screenAt(pos) or self.monitor
        self.update_work()
        m = self.pet
        # Transfer the hanging centre to the free-flight origin. Only the
        # actual pointer samples contribute to throwing or shaking.
        m.x = pos.x() + self.suspension.x
        m.y = pos.y() + self.suspension.y + 18
        if self.cargo.paths:
            m.carry()
        elif self.peak_drag < 5 and now - self.press_time < 0.25:
            self.pause_until = now + QApplication.doubleClickInterval() / 1000
            m.throw(0, 0)
            m.surprise = m.time + 0.5
        else:
            m.release(*release_velocity(self.samples, now))
        self.place()
        self.sync_sprite()

    def mouseReleaseEvent(self, event):
        if self.parcel_press is not None:
            self.parcel_press = None
            self.open_launcher()
            return
        if self.pet.mode == "held" and event.button() == Qt.MouseButton.LeftButton:
            self.release(event.globalPosition().toPoint(), time.monotonic())


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setApplicationName("Boo")
    app.setQuitOnLastWindowClosed(False)
    pet = DesktopPet()
    pet.show()
    if "--check" in sys.argv:

        def check_renderer():
            pet.browser.page().runJavaScript(
                "!!(window.setAppearance && document.querySelector('canvas.fade-in'))",
                lambda ok: app.exit(0 if ok else 1),
            )

        QTimer.singleShot(6500, check_renderer)
        QTimer.singleShot(15000, lambda: app.exit(2))
    sys.exit(app.exec())
