import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pyvips
import wallpaper


class WallpaperLoggingTests(unittest.TestCase):
    def setUp(self):
        unlocked = patch.object(wallpaper, "session_unlocked", return_value=True)
        self.unlocked = unlocked.start()
        self.addCleanup(unlocked.stop)

    def test_locked_session_skips_generation(self):
        self.unlocked.return_value = False
        with tempfile.TemporaryDirectory() as directory:
            with patch.object(wallpaper, "list_monitors") as monitors, \
                 patch.object(wallpaper, "render") as render, \
                 patch.object(wallpaper, "desktop_invoke") as invoke, \
                 self.assertLogs(level="INFO") as logs:
                wallpaper.windows_apply([], Path(directory), 1)
            monitors.assert_not_called()
            render.assert_not_called()
            invoke.assert_not_called()
            self.assertEqual(list(Path(directory).iterdir()), [])
            self.assertIn("Skipping rotation", logs.output[-1])

    def test_lock_during_generation_prevents_application(self):
        self.unlocked.side_effect = [True, False]
        monitor = {"Id": "display-a", "Width": 10, "Height": 10}
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            existing = root / "existing.jpg"
            existing.write_bytes(b"existing wallpaper")
            with patch.object(wallpaper, "list_monitors", return_value=[monitor]), \
                 patch.object(wallpaper, "render", return_value=(Path("image.tif"), (0, 0, 10, 10))), \
                 patch.object(wallpaper, "desktop_invoke") as invoke, \
                 self.assertLogs(level="INFO") as logs:
                wallpaper.windows_apply([], root, 1)
            invoke.assert_not_called()
            self.assertEqual(list(root.iterdir()), [existing])
            self.assertEqual(existing.read_bytes(), b"existing wallpaper")
            self.assertIn("locked during generation", logs.output[-1])

    def test_session_check_error_does_not_allow_rotation(self):
        self.unlocked.side_effect = OSError("Unable to query input desktop")
        with tempfile.TemporaryDirectory() as directory:
            with patch.object(wallpaper, "render") as render, \
                 patch.object(wallpaper, "desktop_invoke") as invoke, \
                 self.assertRaisesRegex(OSError, "Unable to query input desktop"):
                wallpaper.windows_apply([], Path(directory), 1)
            render.assert_not_called()
            invoke.assert_not_called()

    def test_render_logs_source_and_output(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source.png"
            target = root / "preview.jpg"
            (pyvips.Image.black(20, 20, bands=3) + 20).pngsave(str(source))
            with self.assertLogs(level="INFO") as logs:
                used, box = wallpaper.render([source], target, 10, 10, 1)
            self.assertEqual(used, source)
            self.assertTrue(target.is_file())
            self.assertIn(str(source), logs.output[-1])
            self.assertIn(str(target), logs.output[-1])
            self.assertIn(str(box), logs.output[-1])

    def test_applied_logs_link_monitors_to_full_source_paths(self):
        monitors = [
            {"Id": "display-a", "Name": "DISPLAY1", "Number": 1, "Width": 10, "Height": 10},
            {"Id": "display-b", "Name": "DISPLAY2", "Number": 2, "Width": 10, "Height": 10},
        ]
        results = [(Path("one") / "image.tif", (0, 0, 10, 10)),
                   (Path("two") / "image.tif", (1, 2, 10, 10))]
        responses = [
            subprocess.CompletedProcess([], 0, json.dumps(monitors), ""),
            subprocess.CompletedProcess([], 0, "", ""),
        ]
        with tempfile.TemporaryDirectory() as directory:
            with patch("subprocess.run", side_effect=responses), \
                 patch.object(wallpaper, "render", side_effect=results), \
                 self.assertLogs(level="INFO") as logs:
                wallpaper.windows_apply([], Path(directory), 1)
            for index, (source, box) in enumerate(results):
                line = logs.output[index]
                self.assertIn(f"display DISPLAY{index + 1} (ID display-{'ab'[index]})", line)
                self.assertIn(f"monitor-{index}.jpg", line)
                self.assertIn(str(source), line)
                self.assertIn(str(box), line)

    def test_failed_apply_does_not_log_success(self):
        monitors = [{"Id": "display-a", "Name": "DISPLAY1", "Number": 1, "Width": 10, "Height": 10}]
        responses = [
            subprocess.CompletedProcess([], 0, json.dumps(monitors), ""),
            subprocess.CompletedProcess([], 1, "", "apply failed"),
        ]
        with tempfile.TemporaryDirectory() as directory:
            with patch("subprocess.run", side_effect=responses), \
                 patch.object(wallpaper, "render", return_value=(Path("image.tif"), (0, 0, 10, 10))), \
                 self.assertLogs(level="WARNING") as logs, \
                 self.assertRaises(RuntimeError):
                wallpaper.windows_apply([], Path(directory), 1)
            self.assertFalse(any("Applied display" in line for line in logs.output))

    def test_selective_rotation_preserves_other_generations_and_position(self):
        monitors = [
            {"Id": "display-b", "Name": "DISPLAY2", "Number": 2, "Width": 10, "Height": 10},
            {"Id": "display-a", "Name": "DISPLAY1", "Number": 1, "Width": 10, "Height": 10},
        ]
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name in ("a" * 32, "b" * 32):
                old = root / name
                old.mkdir()
                (old / "assignments.json").write_text("[]")
            responses = [
                subprocess.CompletedProcess([], 0, json.dumps(monitors), ""),
                subprocess.CompletedProcess([], 0, "", ""),
            ]
            with patch("subprocess.run", side_effect=responses) as run, \
                 patch.object(wallpaper, "render", return_value=(Path("image.tif"), (0, 0, 10, 10))) as render:
                wallpaper.windows_apply([], root, 1, 2)
            self.assertEqual(render.call_count, 1)
            command = run.call_args_list[1].args[0]
            self.assertIn("-PreservePosition", command)
            manifest = Path(command[command.index("-Manifest") + 1])
            assignments = json.loads(manifest.read_text())
            self.assertEqual(len(assignments), 1)
            self.assertEqual(assignments[0]["Id"], "display-b")
            self.assertTrue((root / ("a" * 32)).exists())
            self.assertTrue((root / ("b" * 32)).exists())

    def test_unavailable_or_ambiguous_monitor_does_not_render(self):
        monitor = {"Id": "display-a", "Name": "DISPLAY2", "Number": 2, "Width": 10, "Height": 10}
        for monitors in ([monitor], [monitor, dict(monitor, Id="display-b")]):
            number = 3 if len(monitors) == 1 else 2
            with self.subTest(monitors=monitors), tempfile.TemporaryDirectory() as directory:
                response = subprocess.CompletedProcess([], 0, json.dumps(monitors), "")
                with patch("subprocess.run", return_value=response) as run, \
                     patch.object(wallpaper, "render") as render, \
                     self.assertRaisesRegex(ValueError, "unavailable or ambiguous"):
                    wallpaper.windows_apply([], Path(directory), 1, number)
                render.assert_not_called()
                self.assertEqual(run.call_count, 1)
                self.assertEqual(list(Path(directory).iterdir()), [])


if __name__ == "__main__":
    unittest.main()
