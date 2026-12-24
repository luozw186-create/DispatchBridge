import sys
import unittest
from pathlib import Path

from dispatchbridge.runner import run_workspace
from dispatchbridge.state import StateError

from tests.helpers import drop_task, make_task, make_workspace, snapshot


class StateMachineTests(unittest.TestCase):
    def test_legal_and_illegal_transitions(self):
        tmp, ws = make_workspace()
        self.addCleanup(tmp.cleanup)
        path = drop_task(ws, make_task())
        claimed = ws.move(path, "claimed")
        self.assertTrue(claimed.exists())
        with self.assertRaises(StateError):
            ws.move(claimed, "done")  # claimed -> done skips running

    def test_claim_is_exclusive(self):
        tmp, ws = make_workspace()
        self.addCleanup(tmp.cleanup)
        path = drop_task(ws, make_task())
        ws.move(path, "claimed")
        with self.assertRaises((StateError, FileNotFoundError, OSError)):
            ws.move(path, "claimed")  # source already gone


class RunnerTests(unittest.TestCase):
    def test_manual_adapter_end_to_end(self):
        tmp, ws = make_workspace()
        self.addCleanup(tmp.cleanup)
        drop_task(ws, make_task())
        outcomes = run_workspace(ws)
        self.assertEqual([o.status for o in outcomes], ["done"])
        self.assertTrue((ws.state_dir("done") / "task-1.md").exists())
        self.assertTrue((ws.prompts_dir / "task-1.prompt.md").exists())
        self.assertTrue((ws.results_dir / "task-1.md").exists())
        audit = (ws.root / "audit.jsonl").read_text(encoding="utf-8")
        self.assertIn('"event": "done"', audit)

    def test_dangerous_task_waits_for_approval_then_runs(self):
        tmp, ws = make_workspace()
        self.addCleanup(tmp.cleanup)
        drop_task(ws, make_task(action="send"))
        outcomes = run_workspace(ws)
        self.assertEqual([o.status for o in outcomes], ["needs-approval"])
        self.assertTrue((ws.state_dir("needs-approval") / "task-1.md").exists())
        # human approves out-of-band, then it runs
        from dispatchbridge.schema import parse_task_file
        task = parse_task_file(ws.state_dir("needs-approval") / "task-1.md")
        ws.record_approval(task.content_hash)
        ws.move(ws.state_dir("needs-approval") / "task-1.md", "inbox")
        outcomes = run_workspace(ws)
        self.assertEqual([o.status for o in outcomes], ["done"])

    def test_duplicate_content_is_rejected(self):
        tmp, ws = make_workspace()
        self.addCleanup(tmp.cleanup)
        first = make_task(id="task-1")
        drop_task(ws, first, state="done")
        # copy the exact file: identical content means identical hash
        text = (ws.state_dir("done") / "task-1.md").read_text(encoding="utf-8")
        (ws.state_dir("inbox") / "task-2.md").write_text(text, encoding="utf-8")
        outcomes = run_workspace(ws)
        self.assertEqual([o.status for o in outcomes], ["duplicate"])
        self.assertTrue((ws.state_dir("failed") / "task-2.md").exists())

    def test_dry_run_has_no_side_effects(self):
        tmp, ws = make_workspace()
        self.addCleanup(tmp.cleanup)
        drop_task(ws, make_task())
        drop_task(ws, make_task(id="task-2", action="delete"))
        before = snapshot(ws.root)
        outcomes = run_workspace(ws, dry_run=True)
        self.assertEqual({o.status for o in outcomes}, {"dry-run", "needs-approval"})
        self.assertEqual(snapshot(ws.root), before)

    def test_invalid_task_goes_to_failed(self):
        tmp, ws = make_workspace()
        self.addCleanup(tmp.cleanup)
        drop_task(ws, make_task(assignee="stranger"))
        outcomes = run_workspace(ws)
        self.assertEqual([o.status for o in outcomes], ["invalid"])
        self.assertTrue((ws.state_dir("failed") / "task-1.md").exists())

    def test_command_adapter_argv_no_shell(self):
        agents = {"runner": {"adapter": "command",
                             "argv": [sys.executable, "-c",
                                      "import sys; print(sys.argv[1])",
                                      "{title}; echo pwned"]}}
        tmp, ws = make_workspace(agents)
        self.addCleanup(tmp.cleanup)
        drop_task(ws, make_task(assignee="runner", action="code"))
        outcomes = run_workspace(ws)
        self.assertEqual([o.status for o in outcomes], ["done"])
        result = (ws.results_dir / "task-1.md").read_text(encoding="utf-8")
        # the semicolon payload arrived as one argv element, not a shell command
        self.assertIn("Summarize the notes; echo pwned", result)

    def test_verify_failure_marks_failed(self):
        agents = {"runner": {"adapter": "command",
                             "argv": [sys.executable, "-c", "pass"],
                             "verify_argv": [sys.executable, "-c",
                                             "raise SystemExit(1)"]}}
        tmp, ws = make_workspace(agents)
        self.addCleanup(tmp.cleanup)
        drop_task(ws, make_task(assignee="runner", action="code"))
        outcomes = run_workspace(ws)
        self.assertEqual([o.status for o in outcomes], ["failed"])
        self.assertIn("verify", outcomes[0].detail)


if __name__ == "__main__":
    unittest.main()
