import json
import unittest
from pathlib import Path


class TestHost(unittest.TestCase):
    def test_scoped_focus_permissions(self):
        base = Path(__file__).resolve().parents[1] / "host"
        service = (base / "plasma-bigscreen-proxy.service").read_text().split()
        self.assertEqual(
            [arg for arg in service if "org.kde.KWin" in arg], ["--see=org.kde.KWin"]
        )
        self.assertEqual(
            [arg for arg in service if arg.startswith("--own=")],
            ["--own=org.homeassistant.PlasmaBigscreen.Focus"],
        )
        self.assertFalse(any(arg.startswith("--talk=") for arg in service))
        package = base / "ha-bigscreen-focus"
        self.assertFalse(
            json.loads((package / "metadata.json").read_text())["KPlugin"][
                "EnabledByDefault"
            ]
        )
        qml = (package / "contents/ui/main.qml").read_text()
        self.assertIn('watchedService: "org.homeassistant.PlasmaBigscreen.Focus"', qml)
        for private in (
            ".caption",
            ".windowList",
            ".stackingOrder",
            ".title",
            "console.log",
        ):
            self.assertNotIn(private, qml)
