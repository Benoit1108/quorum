import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import metrics  # noqa: E402
from archive import Archive  # noqa: E402


class MetricsTest(unittest.TestCase):
    def test_a_ticket_reads_as_checks_sent_back_loops_and_answers(self):
        with tempfile.TemporaryDirectory() as tmp:
            archive = Archive(Path(tmp))
            archive.new("ACME-1", "Upload limit", None, None, False)
            archive.event("ACME-1", "refine", "you", "done", "go on C1-C2")
            archive.event("ACME-1", "dev", "lead", "start", "tester first")
            for who, verdict in (("tester", "red"), ("backend", "done")):
                archive.append("ACME-1", {"ts": "2026-12-16T10:00:00+01:00", "key": "ACME-1", "phase": "dev", "who": who, "state": "start", "note": "x"})
                archive.append("ACME-1", {"ts": "2026-12-16T10:30:00+01:00", "key": "ACME-1", "phase": "dev", "who": who, "state": "done", "note": "x", "verdict": verdict})
            archive.check("ACME-1", "unit", "2 failed", False)
            archive.append("ACME-1", {"ts": "2026-12-16T11:00:00+01:00", "key": "ACME-1", "phase": "dev", "who": "backend", "state": "start", "note": "fix"})
            archive.append("ACME-1", {"ts": "2026-12-16T11:20:00+01:00", "key": "ACME-1", "phase": "dev", "who": "backend", "state": "done", "note": "x", "verdict": "done"})
            archive.check("ACME-1", "unit", "7/7", True)
            [row] = metrics.collect(Path(tmp) / "subjects", [])
            self.assertEqual((row["checks"], row["checks_failed"], row["sent_back"]), (2, 1, 1))
            self.assertEqual(row["runs"], {"tester": 1, "backend": 2})
            self.assertEqual(row["asked"], 1)
            self.assertIn("1 tickets · checks failed 1/2", metrics.table([row]))


if __name__ == "__main__":
    unittest.main()
