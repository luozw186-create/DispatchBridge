import io
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from dispatchbridge.cli import main


def run_cli(*argv):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = main(list(argv))
    return code, out.getvalue() + err.getvalue()


class CliTests(unittest.TestCase):
    def test_init_new_validate_run_status_doctor(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = str(Path(tmp) / "ws")
            code, _ = run_cli("init", ws)
            self.assertEqual(code, 0)
            code, _ = run_cli("new", "--workspace", ws, "--id", "hello-1",
                              "--assignee", "assistant", "--title", "Say hello",
                              "--acceptance", "A greeting exists",
                              "--body", "Write a friendly greeting.")
            self.assertEqual(code, 0)
            code, out = run_cli("validate", str(Path(ws) / "inbox" / "hello-1.md"),
                                "--workspace", ws)
            self.assertEqual(code, 0, out)
            code, out = run_cli("run", "--workspace", ws, "--dry-run")
            self.assertEqual(code, 0)
            self.assertIn("dry-run", out)
            code, out = run_cli("run", "--workspace", ws)
            self.assertEqual(code, 0, out)
            self.assertIn("done", out)
            code, out = run_cli("status", "--workspace", ws)
            self.assertIn("done: 1", out)
            code, out = run_cli("doctor", "--workspace", ws)
            self.assertEqual(code, 0, out)

    def test_validate_dangerous_exits_3(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = str(Path(tmp) / "ws")
            run_cli("init", ws)
            run_cli("new", "--workspace", ws, "--id", "wipe-1",
                    "--assignee", "assistant", "--title", "Delete old files",
                    "--acceptance", "Files are gone", "--action", "delete",
                    "--body", "Delete the fictional old files.")
            code, out = run_cli("validate", str(Path(ws) / "inbox" / "wipe-1.md"),
                                "--workspace", ws)
            self.assertEqual(code, 3)
            self.assertIn("needs-approval", out)
            code, out = run_cli("run", "--workspace", ws)
            self.assertIn("needs-approval", out)
            code, out = run_cli("approve", "--workspace", ws, "wipe-1")
            self.assertEqual(code, 0, out)
            code, out = run_cli("run", "--workspace", ws)
            self.assertIn("done", out)


if __name__ == "__main__":
    unittest.main()
