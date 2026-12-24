import unittest

from dispatchbridge.guard import check_relative_path, validate_task
from dispatchbridge.schema import TaskParseError, parse_task_text

from tests.helpers import make_task


class GuardTests(unittest.TestCase):
    def test_valid_task_is_runnable(self):
        result = validate_task(make_task(), allowed_assignees={"assistant"})
        self.assertTrue(result.runnable, result.errors)

    def test_missing_field_is_invalid(self):
        result = validate_task(make_task(acceptance=""), allowed_assignees={"assistant"})
        self.assertFalse(result.valid)
        self.assertTrue(any("acceptance" in e for e in result.errors))

    def test_assignee_allowlist(self):
        result = validate_task(make_task(assignee="stranger"),
                               allowed_assignees={"assistant"})
        self.assertFalse(result.valid)

    def test_dangerous_actions_need_approval(self):
        for action in ("delete", "send", "payment", "system"):
            with self.subTest(action=action):
                result = validate_task(make_task(action=action),
                                       allowed_assignees={"assistant"})
                self.assertTrue(result.valid)
                self.assertTrue(result.needs_approval)
                self.assertFalse(result.runnable)

    def test_task_cannot_approve_itself(self):
        result = validate_task(make_task(action="delete", approval="approved"),
                               allowed_assignees={"assistant"})
        self.assertFalse(result.valid)

    def test_human_approval_by_hash_unlocks(self):
        task = make_task(action="delete")
        task.raw = "---\nid: task-1\n---\nbody"
        result = validate_task(task, allowed_assignees={"assistant"},
                               approved_hashes={task.content_hash})
        self.assertTrue(result.runnable, result.errors)

    def test_path_escape_rejected(self):
        for bad in ("../secret.txt", "a/../../secret.txt", "/etc/passwd",
                    "~/notes.txt", "C:\\Windows\\system32", "..\\secret.txt"):
            with self.subTest(path=bad):
                self.assertIsNotNone(check_relative_path(bad))
        self.assertIsNone(check_relative_path("notes/meeting.md"))

    def test_attachment_escape_is_invalid(self):
        result = validate_task(make_task(attachments=["../outside.md"]),
                               allowed_assignees={"assistant"})
        self.assertFalse(result.valid)

    def test_bad_timeout_and_action(self):
        self.assertFalse(validate_task(make_task(timeout=0)).valid)
        self.assertFalse(validate_task(make_task(action="explode")).valid)

    def test_parse_requires_frontmatter(self):
        with self.assertRaises(TaskParseError):
            parse_task_text("no frontmatter here")


if __name__ == "__main__":
    unittest.main()
