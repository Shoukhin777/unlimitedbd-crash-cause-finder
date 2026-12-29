import contextlib, datetime, io, json, tempfile, unittest
from pathlib import Path
from unittest import mock
import core, tool

UTC = datetime.timezone.utc
H = 3600


def boots(*parts):
    """(start hour, stop hour, ending) ..."""
    return [{"first": a * H, "last": b * H, "ending": e} for a, b, e in parts]


def verdicts(b, logs):
    return [i["verdict"] for i in core.diagnose(b, logs)]


class CoreTest(unittest.TestCase):
    def test_smartd_line(self):
        line = "2026-01-02 03:04:05;\t5;100;1016;\t9;100;983;\t12;100;580;\t190;32;55838310432;"
        t = datetime.datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC).timestamp()
        self.assertEqual(core.attribute_log(line + "\nbroken\n" + line.replace("\t12;100;580;", ""), UTC), [(t, 580)])

    def test_endings(self):
        self.assertEqual(core.ending("Reached target poweroff.target - System Power Off.\nJournal stopped"), "off")
        self.assertEqual(core.ending("Reached target reboot.target - System Reboot.\nJournal stopped"), "clean")
        self.assertEqual(core.ending("CRON[7]: session opened\nusb 1-2: new device"), "sudden")

    def test_power_loss_and_freeze(self):
        b = boots((0, 5, "sudden"), (6, 10, "running"))
        self.assertEqual(verdicts(b, {"d1": [(4 * H, 7), (7 * H, 8)], "d2": [(4 * H, 90), (7 * H, 91)]}), ["power_lost"])
        self.assertEqual(verdicts(b, {"d1": [(4 * H, 7), (7 * H, 7)]}), ["no_power_loss"])
        self.assertEqual(verdicts(b, {"d1": [(4 * H, 7), (7 * H, 8)], "d2": [(4 * H, 5), (7 * H, 5)]}), ["unclear"])
        self.assertEqual(verdicts(b, {}), ["no_disk_evidence"])
        self.assertEqual(verdicts(b, {"d1": [(7 * H, 8)]}), ["no_disk_evidence"])

    def test_several_restarts_between_two_samples(self):
        b = boots((0, 5, "sudden"), (5.1, 5.2, "sudden"), (5.3, 5.4, "sudden"), (5.5, 9, "running"))
        self.assertEqual(verdicts(b, {"d": [(4 * H, 10), (6 * H, 13)]}), ["power_lost"] * 3)
        self.assertEqual(verdicts(b, {"d": [(4 * H, 10), (6 * H, 11)]}), ["unclear"] * 3)
        self.assertEqual(verdicts(b, {"d": [(4 * H, 10), (6 * H, 10)]}), ["no_power_loss"] * 3)

    def test_planned_shutdown_between_samples_is_not_blamed_on_a_crash(self):
        """One planned power-off and one freeze give one count. That must not be called a power loss."""
        b = boots((0, 5, "off"), (5.1, 5.4, "sudden"), (5.5, 9, "running"))
        self.assertEqual(verdicts(b, {"d": [(4 * H, 10), (6 * H, 11)]}), ["planned", "unclear"])
        self.assertEqual(verdicts(b, {"d": [(4 * H, 10), (6 * H, 12)]}), ["planned", "power_lost"])

    def test_replaced_disk_is_ignored(self):
        b = boots((0, 5, "sudden"), (6, 10, "running"))
        self.assertEqual(verdicts(b, {"d": [(4 * H, 700), (7 * H, 3)]}), ["no_disk_evidence"])

    def test_summary(self):
        self.assertEqual(core.summary([])["advice"], "No sudden restart found.")
        self.assertIn("power supply", core.summary([{"verdict": "power_lost"}, {"verdict": "planned"}])["advice"])


class CommandTest(unittest.TestCase):
    def run_tool(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            return tool.main(list(args)), out.getvalue()

    def test_example_file(self):
        code, text = self.run_tool("--file", str(Path(__file__).with_name("example.json")))
        self.assertEqual(code, 0)
        self.assertIn("power lost: 2", text)
        self.assertIn("no power loss: 1", text)

    def test_reading_a_computer(self):
        def fake(*args):
            if args[0] == "--list-boots":
                return json.dumps([{"boot_id": "x", "first_entry": 1e6, "last_entry": 5 * H * 1e6},
                                   {"boot_id": "y", "first_entry": 6 * H * 1e6, "last_entry": 9 * H * 1e6}])
            return "nothing special"
        with tempfile.TemporaryDirectory() as d, mock.patch.object(tool, "journal", fake):
            stamp = lambda h: datetime.datetime.fromtimestamp(h * H).strftime("%Y-%m-%d %H:%M:%S")
            Path(d, "attrlog.MODEL-SERIAL123.ata.csv").write_text(f"{stamp(4)};\t12;100;7;\n{stamp(7)};\t12;100;8;\n")
            code, text = self.run_tool("--attrlog", str(Path(d, "attrlog.*.csv")), "--save", str(Path(d, "s.json")), "--json")
            self.assertNotIn("SERIAL123", Path(d, "s.json").read_text())
        self.assertEqual((code, json.loads(text)["counts"]), (0, {"power_lost": 1}))

    def test_bad_input(self):
        with tempfile.TemporaryDirectory() as d:
            Path(d, "x.json").write_text("{}")
            self.assertEqual(self.run_tool("--file", str(Path(d, "x.json")))[0], 2)
            self.assertEqual(self.run_tool("--file", str(Path(d, "none.json")))[0], 2)


if __name__ == "__main__":
    unittest.main()
