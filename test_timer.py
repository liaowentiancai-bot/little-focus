"""Tests for deadlines, pause/resume, transitions and saved settings."""
import importlib.machinery
import importlib.util
from pathlib import Path
from datetime import datetime, timedelta
import tempfile
import unittest
from unittest.mock import patch

loader = importlib.machinery.SourceFileLoader("pomodoro", str(Path(__file__).with_name("pomodoro.pyw")))
spec = importlib.util.spec_from_loader(loader.name, loader)
app = importlib.util.module_from_spec(spec)
loader.exec_module(app)


class TimerTests(unittest.TestCase):
    def setUp(self):
        self.now = 0
        self.t = app.Timer(1, 1, clock=lambda: self.now)

    def test_pause_resume_preserves_remaining(self):
        self.t.start()
        self.now = 20
        self.t.pause()
        self.now = 500
        self.assertEqual(self.t.seconds(), 40)
        self.t.start()
        self.now = 539
        self.assertEqual(self.t.seconds(), 1)
        self.assertIsNone(self.t.poll())

    def test_finish_focus_starts_break_once(self):
        self.t.start()
        self.now = 61
        self.assertEqual(self.t.poll(), "focus")
        self.assertEqual(self.t.phase, "rest")
        self.assertEqual(self.t.completed, 1)
        self.assertTrue(self.t.running)
        self.assertIsNone(self.t.poll())
        self.now = 121
        self.assertEqual(self.t.poll(), "rest")
        self.assertEqual(self.t.phase, "focus")
        self.assertFalse(self.t.running)
        self.assertEqual(self.t.seconds(), 60)

    def test_no_auto_rest_and_manual_reset(self):
        self.t.start()
        self.now = 60
        self.t.poll(auto_rest=False)
        self.assertFalse(self.t.running)
        self.t.reset("focus")
        self.assertEqual(self.t.completed, 1)
        self.assertEqual(self.t.seconds(), 60)

    def test_long_callback_gap_does_not_create_phantom_rounds(self):
        self.t.start()
        self.now = 9000
        self.assertEqual(self.t.seconds(), 0)
        self.t.poll()
        self.assertEqual(self.t.completed, 1)
        self.assertEqual(self.t.seconds(), 60)

    def test_corrupt_settings_fall_back(self):
        with tempfile.TemporaryDirectory() as directory:
            p = Path(directory) / "settings.json"
            p.write_text('{"focus": -2, "rest": true, "sound": "yes"}', encoding="utf-8")
            self.assertEqual(app.load_settings(p)["focus"], 25)
            self.assertEqual(app.load_settings(p)["rest"], 5)
            p.write_text("[1,2]", encoding="utf-8")
            self.assertEqual(app.load_settings(p)["focus"], 25)

    def test_whole_minute_split_at_limits(self):
        for total in range(2, app.MAX_TOTAL + 1):
            for ratio in (0, 0.01, 0.5, 5/6, 1):
                focus, rest = app.split_minutes(total, ratio)
                self.assertEqual(focus + rest, total)
                self.assertGreaterEqual(min(focus, rest), 1)


class DailyFocusTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "focus-history.json"
        self.now = 0
        self.base = datetime(2026, 12, 12, 20, 30)
        self.wall = lambda: self.base + timedelta(seconds=self.now)
        self.daily = app.DailyFocus(self.path, self.wall)
        self.timer = app.Timer(1, 1, clock=lambda: self.now, daily=self.daily)

    def test_only_elapsed_focus_survives_pause_reset_and_restart(self):
        self.timer.start()
        self.now = 3
        self.timer.poll()
        self.now = 13
        self.timer.pause()
        self.now = 90
        self.timer.start()
        self.now = 101
        self.timer.reset()
        self.assertEqual(app.DailyFocus(self.path, self.wall).today(), 24)
        self.timer.start()
        self.now = 162
        self.assertEqual(self.timer.poll(), "focus")
        self.now = 224
        self.assertEqual(self.timer.poll(), "rest")
        self.assertEqual(app.DailyFocus(self.path, self.wall).today(), 84)

    def test_midnight_with_late_callback(self):
        self.base = datetime(2026, 12, 12, 23, 59, 20)
        self.timer.start()
        self.now = 10
        self.timer.poll()
        self.now = 100
        self.timer.poll()
        self.assertEqual(self.daily.today(), 20)
        self.assertEqual(self.daily.totals["2026-12-12"], 40)
        self.now += 86400
        self.assertEqual(self.daily.today(), 0)


class DurationPanelTests(unittest.TestCase):
    def test_preset_mouse_click_and_early_close(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "settings.json"
            root = app.tk.Tk()
            window = app.App(root, path)
            window.toggle_compact()
            for pair in [(45, 15), (50, 10), (25, 5)]:
                window.duration_btn.invoke()
                root.update()
                btn = window.presets[pair]
                btn.event_generate("<ButtonPress-1>", x=12, y=9)
                btn.event_generate("<ButtonRelease-1>", x=12, y=9)
                self.assertFalse(window.editing_time)
                saved = app.load_settings(path)
                self.assertEqual((saved["focus"], saved["rest"]), pair)
            window.timer.clock = lambda: 0
            window.start_btn.invoke()
            window.timer.clock = lambda: 74
            with patch.object(app.messagebox, "askyesno", return_value=True):
                window.close()
            again = app.App(app.tk.Tk(), path)
            self.assertEqual(again.today_clock["text"], "00:01:14")
            again.close()

    def test_drag_preview_apply_cancel_and_reload(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "settings.json"
            root = app.tk.Tk()
            window = app.App(root, path)
            self.addCleanup(window.close)
            window.toggle_compact()
            window.duration_btn.invoke()
            root.update()
            self.assertTrue(window.split_bar.winfo_ismapped())
            for invalid in ("", "0", "-1", "1", "241", "3.5", "abc"):
                window.total_input.set(invalid)
                self.assertEqual(str(window.apply_btn["state"]), "disabled")
            window.total_input.set("60")
            bar = window.split_bar
            bar.event_generate("<Button-1>", x=12, y=15)
            bar.event_generate("<B1-Motion>", x=12 + round((bar.winfo_width()-24)*0.75), y=15)
            bar.event_generate("<ButtonRelease-1>", y=15)
            self.assertEqual(window.focus_label["text"], "专注 45 分钟")
            self.assertEqual(window.rest_label["text"], "休息 15 分钟")
            self.assertEqual(window.timer.seconds(), 1500)
            window.apply_btn.invoke()
            self.assertFalse(window.editing_time)
            self.assertEqual(window.timer.seconds(), 2700)
            saved = app.load_settings(path)
            self.assertEqual((saved["focus"], saved["rest"]), (45, 15))
            window.timer.clock = lambda: 0
            window.toggle()
            window.timer.clock = lambda: 20
            window.duration_btn.invoke()
            window.total_input.set("30")
            with patch.object(app.messagebox, "askyesno", return_value=False):
                window.apply_btn.invoke()
            self.assertTrue(window.timer.running)
            window.hide_duration()
            self.assertEqual(window.timer.seconds(), 2680)
            self.assertEqual(app.load_settings(path), saved)
            window.timer.pause()


if __name__ == "__main__":
    unittest.main()
