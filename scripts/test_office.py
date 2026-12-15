"""Поиск конвертера в окружении без системной установки LibreOffice."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import common


class OfficeTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        env = patch.dict(os.environ, HOME=tmp.name, PATH=str(self.home / "bin"), SOFFICE="")
        env.start()
        self.addCleanup(env.stop)

    def executable(self, relative):
        path = self.home / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch(mode=0o755)
        return str(path)

    @patch("sys.platform", "darwin")
    def test_mac_without_office_in_path(self):
        apps = patch.object(common, "MAC_APPLICATIONS", self.home / "system/Applications")
        apps.start()
        self.addCleanup(apps.stop)
        bundled = self.executable(".cache/codex-runtimes/codex-primary-runtime/dependencies/bin/override/soffice")
        self.assertEqual(common.find_office(), bundled)
        app = self.executable("Applications/LibreOffice.app/Contents/MacOS/soffice")
        self.assertEqual(common.find_office(), app)
        installed = self.executable("system/Applications/LibreOffice.app/Contents/MacOS/soffice")
        self.assertEqual(common.find_office(), installed)
        system = self.executable("bin/libreoffice")
        self.assertEqual(common.find_office(), system)

    def test_explicit_path_has_priority_and_cannot_silently_fail(self):
        self.executable("bin/soffice")
        custom = self.executable("My Office/soffice")
        os.environ["SOFFICE"] = custom
        self.assertEqual(common.find_office(), custom)
        Path(custom).chmod(0o644)
        with self.assertRaisesRegex(SystemExit, "SOFFICE"):
            common.find_office()

    @patch("sys.platform", "linux")
    def test_missing_converter(self):
        self.assertIsNone(common.find_office())
        with self.assertRaisesRegex(SystemExit, "LibreOffice"):
            common.require_office()
