import sys
import unittest
from pathlib import Path

from dispatchbridge.runner import complete_manual, run_workspace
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
        self.assertEqual([o.status for o in outcomes], ["awaiting-result"])
        self.assertTrue((ws.state_dir("awaiting-result") / "task-1.md").exists())
        self.assertTrue((ws.prompts_dir / "task-1.prompt.md").exists())
        artifact = ws.results_dir / "task-1.md"
        self.assertFalse(artifact.exists())
        self.assertFalse((ws.results_dir / "receipts/task-1.md").exists())
        audit = (ws.root / "audit.jsonl").read_text(encoding="utf-8")
        self.assertIn('"event": "awaiting-result"', audit)
        self.assertNotIn('"event": "done"', audit)
        self.assertEqual(complete_manual(ws, "task-1").status, "awaiting-result")
        artifact.write_text("   \n", encoding="utf-8")
        self.assertEqual(complete_manual(ws, "task-1").status, "awaiting-result")
        artifact.write_text("Fictional summary", encoding="utf-8")
        self.assertEqual(complete_manual(ws, "task-1").status, "done")
        self.assertTrue((ws.state_dir("done") / "task-1.md").exists())
        self.assertFalse((ws.state_dir("awaiting-result") / "task-1.md").exists())
        self.assertTrue((ws.results_dir / "receipts/task-1.md").exists())
        self.assertEqual(artifact.read_text(), "Fictional summary")
        audit = (ws.root / "audit.jsonl").read_text(encoding="utf-8")
        self.assertIn('"event": "done"', audit)
        before = snapshot(ws.root)
        self.assertEqual(complete_manual(ws, "task-1").status, "invalid")
        self.assertEqual(snapshot(ws.root), before)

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
        self.assertEqual([o.status for o in outcomes], ["awaiting-result"])

    def test_duplicate_content_is_rejected(self):
        tmp, ws = make_workspace()
        self.addCleanup(tmp.cleanup)
        first = make_task(id="task-1")
        drop_task(ws, first, state="done")
        # copy the exact file: identical content means identical hash
        text = (ws.state_dir("done") / "task-1.md").read_text(encoding="utf-8")
        (ws.state_dir("inbox") / "task-1.md").write_text(text, encoding="utf-8")
        outcomes = run_workspace(ws)
        self.assertEqual([o.status for o in outcomes], ["duplicate"])
        self.assertTrue((ws.state_dir("failed") / "task-1.md").exists())
        self.assertEqual((ws.state_dir("done") / "task-1.md").read_text(), text)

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

    def test_manual_verify_waits_for_return_and_must_pass(self):
        agents = {"assistant": {
            "adapter": "manual",
            "verify_argv": [sys.executable, "-c",
                            "from pathlib import Path; import sys; "
                            "sys.exit(0 if Path(sys.argv[1]).is_file() and "
                            "Path(sys.argv[2]).read_text() == 'accepted' else 1)",
                            "{task_file}", "{result_file}"],
        }}
        tmp, ws = make_workspace(agents)
        self.addCleanup(tmp.cleanup)
        drop_task(ws, make_task())
        self.assertEqual(run_workspace(ws)[0].status, "awaiting-result")
        self.assertEqual(complete_manual(ws, "task-1").status, "awaiting-result")
        artifact = ws.results_dir / "task-1.md"
        artifact.write_text("incomplete", encoding="utf-8")
        outcome = complete_manual(ws, "task-1")
        self.assertEqual(outcome.status, "awaiting-result")
        self.assertIn("verify command exited", outcome.detail)
        self.assertEqual(artifact.read_text(), "incomplete")
        self.assertFalse((ws.results_dir / "receipts/task-1.md").exists())
        audit = (ws.root / "audit.jsonl").read_text()
        self.assertIn('"event": "verification-failed"', audit)
        self.assertNotIn('"event": "done"', audit)
        artifact.write_text("accepted", encoding="utf-8")
        self.assertEqual(complete_manual(ws, "task-1").status, "done")
        self.assertEqual(artifact.read_text(), "accepted")
        self.assertIn("verify passed", (ws.results_dir / "receipts/task-1.md").read_text())

    def test_manual_result_symlink_is_not_accepted(self):
        tmp, ws = make_workspace()
        self.addCleanup(tmp.cleanup)
        drop_task(ws, make_task())
        self.assertEqual(run_workspace(ws)[0].status, "awaiting-result")
        outside = Path(tmp.name) / "fictional.md"
        outside.write_text("fictional content")
        (ws.results_dir / "task-1.md").symlink_to(outside)
        self.assertEqual(complete_manual(ws, "task-1").status, "invalid")
        self.assertTrue((ws.state_dir("awaiting-result") / "task-1.md").exists())
        self.assertEqual(outside.read_text(), "fictional content")

    def test_command_artifact_retained_after_verification(self):
        agents = {"runner": {"adapter": "command",
                             "argv": [sys.executable, "-c",
                                      "from pathlib import Path; import sys; "
                                      "Path(sys.argv[1]).write_text('verified artifact'); "
                                      "print('diagnostic')", "{result_file}"],
                             "verify_argv": [sys.executable, "-c",
                                             "from pathlib import Path; import sys; "
                                             "sys.exit(0 if Path(sys.argv[1]).read_text() "
                                             "== 'verified artifact' else 1)", "{result_file}"]}}
        tmp, ws = make_workspace(agents)
        self.addCleanup(tmp.cleanup)
        task = make_task(assignee="runner", action="code")
        drop_task(ws, task)
        self.assertEqual(run_workspace(ws)[0].status, "done")
        artifact = ws.results_dir / "task-1.md"
        receipt = ws.results_dir / "receipts/task-1.md"
        self.assertEqual(artifact.read_text(), "verified artifact")
        receipt_before = receipt.read_bytes()
        self.assertIn(b"verify passed", receipt_before)
        self.assertIn(b"diagnostic", receipt_before)
        drop_task(ws, task)
        self.assertEqual(run_workspace(ws)[0].status, "duplicate")
        drop_task(ws, make_task(assignee="runner", action="code", body="Different fictional task."))
        self.assertEqual(run_workspace(ws)[0].status, "duplicate")
        self.assertEqual(artifact.read_text(), "verified artifact")
        self.assertEqual(receipt.read_bytes(), receipt_before)
        self.assertEqual(len(ws.list_tasks("failed")), 2)
        self.assertEqual(len(list((ws.results_dir / "receipts/rejected").glob("*.md"))), 2)

    def test_command_failed_verification_retains_artifact(self):
        agents = {"runner": {"adapter": "command",
                             "argv": [sys.executable, "-c",
                                      "from pathlib import Path; import sys; "
                                      "Path(sys.argv[1]).write_text('partial artifact')", "{result_file}"],
                             "verify_argv": [sys.executable, "-c", "raise SystemExit(1)"]}}
        tmp, ws = make_workspace(agents)
        self.addCleanup(tmp.cleanup)
        drop_task(ws, make_task(assignee="runner"))
        self.assertEqual(run_workspace(ws)[0].status, "failed")
        self.assertEqual((ws.results_dir / "task-1.md").read_text(), "partial artifact")
        self.assertIn("verify command exited", (ws.results_dir / "receipts/task-1.md").read_text())

    def test_command_nonzero_retains_artifact(self):
        agents = {"runner": {"adapter": "command",
                             "argv": [sys.executable, "-c",
                                      "from pathlib import Path; import sys; "
                                      "Path(sys.argv[1]).write_text('partial artifact'); "
                                      "raise SystemExit(1)", "{result_file}"]}}
        tmp, ws = make_workspace(agents)
        self.addCleanup(tmp.cleanup)
        drop_task(ws, make_task(assignee="runner"))
        self.assertEqual(run_workspace(ws)[0].status, "failed")
        self.assertEqual((ws.results_dir / "task-1.md").read_text(), "partial artifact")
        self.assertIn("Status: failed", (ws.results_dir / "receipts/task-1.md").read_text())

    def test_existing_artifact_without_state_blocks_dispatch(self):
        tmp, ws = make_workspace()
        self.addCleanup(tmp.cleanup)
        artifact = ws.results_dir / "task-1.md"
        artifact.write_text("prior fictional result")
        drop_task(ws, make_task())
        self.assertEqual(run_workspace(ws)[0].status, "duplicate")
        self.assertEqual(artifact.read_text(), "prior fictional result")
        self.assertFalse((ws.prompts_dir / "task-1.prompt.md").exists())

    def test_invalid_identifiers_use_unique_receipts_within_results(self):
        tmp, ws = make_workspace()
        self.addCleanup(tmp.cleanup)
        original = ws.root / "fictional.md"
        original.write_text("original")
        existing = ws.results_dir / "task-1.md"
        existing.write_text("prior result")
        for bad in ("../fictional", str(Path(tmp.name) / "fictional"), "other-id"):
            path = drop_task(ws, make_task())
            text = path.read_text().replace("id: task-1", f"id: {bad}", 1)
            path.write_text(text)
            self.assertEqual(run_workspace(ws)[0].status, "invalid")
        self.assertEqual(original.read_text(), "original")
        self.assertFalse((Path(tmp.name) / "fictional.md").exists())
        self.assertEqual(existing.read_text(), "prior result")
        receipts = list((ws.results_dir / "receipts/rejected").glob("*.md"))
        self.assertEqual(len(receipts), 3)
        self.assertTrue(all("Status: invalid" in p.read_text() for p in receipts))
        self.assertEqual(len(ws.list_tasks("failed")), 3)

    def test_bad_encoding_becomes_rejection_receipt(self):
        tmp, ws = make_workspace()
        self.addCleanup(tmp.cleanup)
        (ws.state_dir("inbox") / "bad.md").write_bytes(b"\xff")
        self.assertEqual(run_workspace(ws)[0].status, "invalid")
        receipts = list((ws.results_dir / "receipts/rejected").glob("*.md"))
        self.assertEqual(len(receipts), 1)

    def test_symlinked_receipt_directory_fails_closed(self):
        tmp, ws = make_workspace()
        self.addCleanup(tmp.cleanup)
        outside = Path(tmp.name) / "elsewhere"
        outside.mkdir()
        (ws.results_dir / "receipts").symlink_to(outside, target_is_directory=True)
        path = drop_task(ws, make_task(assignee="stranger"))
        with self.assertRaises(StateError):
            run_workspace(ws)
        self.assertTrue(path.exists())
        self.assertEqual(list(outside.iterdir()), [])

    def test_pending_manual_duplicate_does_not_replace_prompt_or_artifact(self):
        tmp, ws = make_workspace()
        self.addCleanup(tmp.cleanup)
        drop_task(ws, make_task())
        self.assertEqual(run_workspace(ws)[0].status, "awaiting-result")
        prompt = ws.prompts_dir / "task-1.prompt.md"
        prompt_bytes = prompt.read_bytes()
        artifact = ws.results_dir / "task-1.md"
        artifact.write_text("returned work")
        drop_task(ws, make_task(body="Another fictional request"))
        self.assertEqual(run_workspace(ws)[0].status, "duplicate")
        self.assertEqual(prompt.read_bytes(), prompt_bytes)
        self.assertEqual(artifact.read_text(), "returned work")
        self.assertEqual(complete_manual(ws, "task-1").status, "done")

    def test_existing_receipt_without_state_blocks_dispatch(self):
        tmp, ws = make_workspace()
        self.addCleanup(tmp.cleanup)
        receipt = ws.results_dir / "receipts/task-1.md"
        receipt.parent.mkdir()
        receipt.write_text("prior receipt")
        drop_task(ws, make_task())
        self.assertEqual(run_workspace(ws)[0].status, "duplicate")
        self.assertEqual(receipt.read_text(), "prior receipt")
        self.assertFalse((ws.prompts_dir / "task-1.prompt.md").exists())

    def test_stdout_artifact_exists_before_verification(self):
        agents = {"runner": {"adapter": "command",
                             "argv": [sys.executable, "-c", "print('fictional result')"],
                             "verify_argv": [sys.executable, "-c",
                                             "from pathlib import Path; import sys; "
                                             "sys.exit(0 if Path(sys.argv[1]).read_text().strip() "
                                             "== 'fictional result' else 1)", "{result_file}"]}}
        tmp, ws = make_workspace(agents)
        self.addCleanup(tmp.cleanup)
        drop_task(ws, make_task(assignee="runner"))
        self.assertEqual(run_workspace(ws)[0].status, "done")
        self.assertEqual((ws.results_dir / "task-1.md").read_text().strip(), "fictional result")
        self.assertIn("verify passed", (ws.results_dir / "receipts/task-1.md").read_text())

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
