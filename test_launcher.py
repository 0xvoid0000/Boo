import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from PyQt6.QtCore import QPoint, QRect, QMimeData, QSettings, QUrl, Qt
from PyQt6.QtWidgets import QApplication
from PyQt6.QtTest import QTest
from launcher import Cargo, Launcher, COPY, local_paths


class LauncherTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["sprite-tests"])

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.file = Path(folder.name) / "a b.txt"
        self.file.write_text("original")
        self.settings = QSettings(folder.name + "/test.ini", QSettings.Format.IniFormat)
        self.cargo = Cargo()
        self.panel = Launcher(self.settings, self.cargo)
        self.addCleanup(self.panel.close)

    def test_shortcuts(self):
        self.settings.setValue("launcher/2", str(self.file))
        self.settings.sync()
        panel = Launcher(
            QSettings(self.settings.fileName(), QSettings.Format.IniFormat), self.cargo
        )
        self.assertEqual(panel.slots[2][1], str(self.file))
        with patch("launcher.QDesktopServices.openUrl", return_value=True) as run:
            QTest.keyClick(panel, Qt.Key.Key_3)
            run.assert_called_once_with(QUrl.fromLocalFile(str(self.file)))
        panel.close()

    def test_menu_placement_and_escape(self):
        work = QRect(0, 0, 1200, 750)
        self.panel.popup(QPoint(1190, 740), work)
        QTest.qWait(230)
        self.assertTrue(work.contains(self.panel.geometry()))
        QTest.keyClick(self.panel, Qt.Key.Key_Escape)
        self.assertFalse(self.panel.isVisible())

    def test_ring_targets_and_transparent_center(self):
        panel = self.panel
        center = QPoint(96, 96)
        panel.popup(QPoint(320, 280), QRect(0, 0, 800, 600))
        QTest.qWait(220)
        self.assertEqual(panel.pos() + center, QPoint(320, 280))
        self.assertEqual(panel.hit(center), -1)
        self.assertEqual(panel.hit(QPoint(0, 0)), -1)
        image = panel.grab().toImage()
        self.assertEqual(image.pixelColor(center * image.devicePixelRatio()).alpha(), 0)
        for i, (dx, dy) in enumerate(panel.directions):
            pos = center + QPoint(round(64 * dx), round(64 * dy))
            self.assertEqual(panel.hit(pos), i)
            self.assertTrue(image.pixelColor(pos * image.devicePixelRatio()).alpha())

    def test_local_multi_file_payload(self):
        paths = [str(self.file), str(self.file.parent)]
        self.cargo.add(paths + paths)
        self.assertEqual(local_paths(self.cargo.mime()), paths)
        mime = QMimeData()
        mime.setUrls([QUrl("https://example.org/example.txt")])
        self.assertEqual(local_paths(mime), [])

    def test_cancel_then_copy(self):
        self.cargo.add([str(self.file)])
        with patch("launcher.QDrag") as drag:
            drag.return_value.exec.side_effect = [Qt.DropAction.IgnoreAction, COPY]
            self.cargo.deliver(self.panel)
            self.assertEqual(self.cargo.paths, [str(self.file)])
            drag.return_value.exec.assert_called_once_with(COPY, COPY)
            self.cargo.deliver(self.panel)
            self.assertFalse(self.cargo.paths)
        self.assertEqual(self.file.read_text(), "original")

    def test_clear(self):
        self.cargo.add([str(self.file)])
        QTest.mouseClick(
            self.panel, Qt.MouseButton.LeftButton, pos=self.panel.clear.center()
        )
        self.assertFalse(self.cargo.paths)
        self.assertTrue(self.file.exists())


if __name__ == "__main__":
    unittest.main()
