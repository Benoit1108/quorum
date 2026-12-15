import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import archive as A  # noqa: E402
import quorum_config as C  # noqa: E402


class ArchiveTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.archive = A.Archive(self.root)

    def tearDown(self):
        self.tmp.cleanup()

    def test_new_subject_is_valid_and_open(self):
        self.archive.new("ACME-1", "Upload limit", None, {"branch": "main", "sha": "abc1234"}, False)
        self.assertEqual(self.archive.load("ACME-1")["status"], "open")
        self.assertEqual(self.archive.validate(), [])

    def test_event_moves_phase_status_and_current(self):
        self.archive.new("ACME-1", None, None, None, False)
        self.archive.event("ACME-1", "refine", "lead", "waiting", "checkpoint 1: your go")
        subject = self.archive.load("ACME-1")
        self.assertEqual((subject["phase"], subject["status"]), ("refine", "waiting"))
        current = json.loads((self.root / "current.json").read_text())
        self.assertEqual((current["key"], current["state"]), ("ACME-1", "waiting"))

    def test_a_checkpoint_keeps_what_it_asks_to_approve(self):
        self.archive.new("ACME-1", None, None, None, False)
        event = self.archive.event("ACME-1", "refine", "lead", "waiting", "Checkpoint 1: your go on C1-C2", items=["C1 export", "C2 order"])
        self.assertEqual(event["items"], ["C1 export", "C2 order"])
        self.assertNotIn("items", self.archive.event("ACME-1", "refine", "you", "done", "go", items=None))

    def test_an_abandoned_ticket_closes_with_its_reason(self):
        self.archive.new("ACME-1", None, None, None, False)
        self.archive.close("ACME-1", abandoned="duplicate of ACME-2")
        last = (self.archive.dir("ACME-1") / "journal.jsonl").read_text().splitlines()[-1]
        self.assertEqual(json.loads(last)["note"], "ticket abandoned: duplicate of ACME-2")
        self.assertEqual(self.archive.load("ACME-1")["status"], "done")

    def test_event_without_note_is_refused_unless_automatic(self):
        self.archive.new("ACME-1", None, None, None, False)
        with self.assertRaises(SystemExit):
            self.archive.event("ACME-1", "dev", "lead", "start", "  ")
        self.archive.event("ACME-1", "dev", "tester", "start", "", auto=True, agent_id="a1")

    def test_unknown_phase_is_refused(self):
        self.archive.new("ACME-1", None, None, None, False)
        with self.assertRaises(SystemExit):
            self.archive.event("ACME-1", "deploy", "lead", "start", "x")

    def test_check_keeps_the_latest_result_per_label(self):
        self.archive.new("ACME-1", None, None, None, False)
        self.archive.check("ACME-1", "types", "3 errors", False)
        self.archive.check("ACME-1", "types", "0 errors", True)
        self.assertEqual(self.archive.load("ACME-1")["checks"]["types"]["ok"], True)
        self.assertEqual(self.archive.validate(), [])

    def test_close_clears_current_and_stays_done(self):
        self.archive.new("ACME-1", None, None, None, False)
        self.archive.event("ACME-1", "ship", "lead", "start", "commits")
        self.archive.close("ACME-1")
        self.assertFalse((self.root / "current.json").exists())
        self.assertEqual(self.archive.load("ACME-1")["status"], "done")

    def test_rework_reopens_a_delivered_ticket_and_counts_rounds(self):
        self.archive.new("ACME-1", None, None, None, False)
        self.archive.event("ACME-1", "ship", "lead", "start", "commits")
        self.archive.close("ACME-1")
        self.archive.event("ACME-1", "rework", "lead", "start", "two remarks")
        subject = self.archive.load("ACME-1")
        self.assertEqual(subject["status"], "active")
        self.assertNotIn("closedAt", subject)
        self.assertEqual(subject["reworkRounds"], 1)
        self.archive.event("ACME-1", "rework", "lead", "start", "resumed")
        self.assertEqual(self.archive.load("ACME-1")["reworkRounds"], 1)
        self.archive.close("ACME-1")
        self.archive.event("ACME-1", "rework", "lead", "start", "second review")
        self.assertEqual(self.archive.load("ACME-1")["reworkRounds"], 2)
        self.assertEqual(self.archive.validate(), [])

    def test_rework_moves_the_ticket_line_of_its_epic(self):
        self.archive.new("EPIC-1", None, None, None, False, kind="epic")
        self.archive.new("ACME-1", None, None, None, False, epic="EPIC-1")
        self.archive.child("EPIC-1", "ACME-1", status="delivered")
        self.archive.close("ACME-1")
        status = lambda: self.archive.load("EPIC-1")["children"][0]["status"]
        self.archive.event("ACME-1", "rework", "lead", "start", "remarks")
        self.assertEqual(status(), "running")
        self.archive.close("ACME-1")
        self.assertEqual(status(), "delivered")

    def test_validate_reports_a_broken_journal_line(self):
        self.archive.new("ACME-1", None, None, None, False)
        with open(self.archive.dir("ACME-1") / "journal.jsonl", "a") as handle:
            handle.write("{not json\n")
        self.assertEqual(len(self.archive.validate()), 1)

    def test_set_records_the_merge_request_and_refuses_it_as_a_link(self):
        self.archive.new("ACME-1", None, None, None, False)
        base = ["--archive", str(self.root), "set", "ACME-1"]
        self.assertEqual(A.main(base + ["--mr", "https://forge.example/acme/-/merge_requests/7"]), 0)
        self.assertEqual(A.main(base + ["--link", "https://forge.example/acme/-/merge_requests/7"]), 2)
        self.assertEqual(A.main(base + ["--link", "blocks:ACME-2"]), 0)
        subject = self.archive.load("ACME-1")
        self.assertEqual(subject["mr"], "https://forge.example/acme/-/merge_requests/7")
        self.assertEqual(subject["links"], [{"type": "blocks", "key": "ACME-2"}])
        self.assertEqual(self.archive.validate(), [])

    def test_key_cannot_escape_the_archive(self):
        with self.assertRaises(SystemExit):
            self.archive.dir("../etc")


class ConfigLookupTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_env_wins(self):
        self.assertEqual(C.find(self.base, {"QUORUM_CONFIG": "/x/config.yaml"}, self.base / "none"), Path("/x/config.yaml"))

    def test_project_file_in_a_parent(self):
        (self.base / ".quorum").mkdir()
        (self.base / ".quorum" / "config.yaml").write_text("name: acme\n")
        (self.base / "a" / "b").mkdir(parents=True)
        self.assertEqual(C.find(self.base / "a" / "b", {}, self.base / "none"), self.base / ".quorum" / "config.yaml")

    def test_projects_map_longest_prefix(self):
        (self.base / "repo" / "api").mkdir(parents=True)
        mapping = self.base / "projects.yaml"
        mapping.write_text(f"{self.base / 'repo'}: /packs/repo.yaml\n{self.base / 'repo' / 'api'}: /packs/api.yaml\n")
        self.assertEqual(C.find(self.base / "repo" / "api", {}, mapping), Path("/packs/api.yaml"))
        self.assertEqual(C.find(self.base / "repo", {}, mapping), Path("/packs/repo.yaml"))

    def test_archive_defaults_under_the_project_name(self):
        config = C.Config(Path("/x"), {"name": "acme"})
        self.assertEqual(config.archive, C.DEFAULT_ARCHIVE_ROOT / "acme")
        self.assertEqual(C.Config(Path("/x"), {"name": "acme", "checks": {"back": {"types": "t"}}}).get("checks.back.types"), "t")


if __name__ == "__main__":
    unittest.main()
