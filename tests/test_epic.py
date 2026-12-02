import io
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import archive as A  # noqa: E402


class EpicTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.archive = A.Archive(self.root)
        self.archive.new("ACME-100", "Sharing", None, None, False, kind="epic")

    def tearDown(self):
        self.tmp.cleanup()

    def cli(self, *argv):
        out = io.StringIO()
        with redirect_stdout(out):
            code = A.main(["--archive", str(self.root), *argv])
        return code, out.getvalue().strip()

    def test_an_epic_holds_its_tickets_in_order_and_stays_valid(self):
        self.archive.child("ACME-100", "ACME-103", order=2)
        self.archive.child("ACME-100", "ACME-101", order=1)
        self.archive.new("ACME-101", None, None, None, False)
        self.archive.child("ACME-100", "ACME-101", status="running", branch="feature/ACME-101", session="quorum ACME-101")
        epic = self.archive.load("ACME-100")
        self.assertEqual([c["key"] for c in epic["children"]], ["ACME-101", "ACME-103"])
        self.assertEqual(epic["children"][0]["session"], "quorum ACME-101")
        self.assertEqual(self.archive.load("ACME-101")["epic"], "ACME-100")
        self.assertEqual(self.archive.validate(), [])

    def test_next_resumes_the_ticket_in_progress_first(self):
        self.archive.child("ACME-100", "ACME-101", order=1, status="delivered")
        self.archive.child("ACME-100", "ACME-102", order=2, status="waiting")
        self.archive.child("ACME-100", "ACME-103", order=3)
        self.assertEqual(self.archive.next("ACME-100")[0], "ACME-102")

    def test_next_skips_a_ticket_whose_dependency_is_not_delivered(self):
        self.archive.child("ACME-100", "ACME-101", order=1, status="blocked")
        self.archive.child("ACME-100", "ACME-102", order=2, depends=["ACME-101"])
        self.archive.child("ACME-100", "ACME-103", order=3)
        self.archive.child("ACME-100", "ACME-101", status="skipped")
        self.assertEqual(self.archive.next("ACME-100")[0], "ACME-102")
        self.archive.child("ACME-100", "ACME-101", status="pending")
        self.assertEqual(self.archive.next("ACME-100")[0], "ACME-101")

    def test_next_says_why_nothing_can_run(self):
        self.archive.child("ACME-100", "ACME-101", order=1, status="skipped")
        self.archive.child("ACME-100", "ACME-102", order=2, depends=["ACME-109"])
        key, why = self.archive.next("ACME-100")
        self.assertIsNone(key)
        self.assertIn("ACME-102 waits for ACME-109", why)
        self.archive.child("ACME-100", "ACME-102", status="delivered")
        self.assertEqual(self.archive.next("ACME-100"), (None, "every ticket is delivered or skipped"))

    def test_a_ticket_is_not_an_epic(self):
        self.archive.new("ACME-1", None, None, None, False)
        with self.assertRaises(SystemExit):
            self.archive.child("ACME-1", "ACME-2")
        with self.assertRaises(SystemExit):
            self.archive.child("ACME-100", "ACME-2", status="finished")

    def test_command_line(self):
        self.assertEqual(self.cli("new", "ACME-101", "--epic", "ACME-100")[0], 0)
        self.assertEqual(self.cli("child", "ACME-100", "ACME-101", "--order", "1", "--depends", "")[0], 0)
        self.assertEqual(self.cli("child", "ACME-100", "ACME-102", "--depends", "ACME-101")[0], 0)
        self.assertEqual(self.cli("next", "ACME-100"), (0, "ACME-101\tnext pending ticket"))
        self.assertEqual(self.cli("path", "ACME-101"), (0, str(self.root / "subjects" / "ACME-101")))
        self.cli("child", "ACME-100", "ACME-101", "--status", "delivered", "--mr", "!12")
        self.cli("child", "ACME-100", "ACME-102", "--status", "delivered")
        self.assertEqual(self.cli("next", "ACME-100")[0], 1)
        self.assertEqual(self.archive.load("ACME-100")["children"][0]["mr"], "!12")
        self.cli("event", "ACME-100", "run", "lead", "start", "tickets run one after the other")
        self.assertEqual(self.archive.load("ACME-100")["phase"], "run")


if __name__ == "__main__":
    unittest.main()
