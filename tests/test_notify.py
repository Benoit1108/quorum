import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import notify  # noqa: E402
import open_session  # noqa: E402


class NotifyTest(unittest.TestCase):
    def test_the_kind_of_wait_is_named(self):
        with tempfile.TemporaryDirectory() as d:
            question = Path(d) / "question.md"
            self.assertEqual(notify.kind_of("Claude needs your permission to use Bash", question), "permission")
            self.assertEqual(notify.kind_of("Claude is waiting for your input", question), "waiting")
            question.write_text("\n# Which label after a failure?\n\nContext…\n")
            self.assertEqual(notify.kind_of("Claude is waiting for your input", question), "question")
            self.assertEqual(notify.question_line(question), "Which label after a failure?")

    def test_labels_follow_the_owner_language(self):
        self.assertEqual(notify.labels("fr")["question"], "question pour toi")
        self.assertEqual(notify.labels("fr-FR")["open"], "Ouvrir la session")
        self.assertEqual(notify.labels(None)["waiting"], "waiting for you")
        self.assertEqual(notify.labels("de")["blocked"], "blocked")


class OpenSessionTest(unittest.TestCase):
    def test_a_link_round_trips_to_the_session_name(self):
        url = open_session.link("quorum ACME-12")
        self.assertEqual(url, "quorum-session://quorum%20ACME-12")
        self.assertEqual(open_session.target_of(url), "quorum ACME-12")
        self.assertEqual(open_session.target_of("quorum-session:quorum%20ACME-12/"), "quorum ACME-12")
        self.assertEqual(open_session.target_of("57d26b97"), "57d26b97")

    def test_the_configured_command_wins_over_the_terminals_found(self):
        configured = ["my-term", "-e", "claude", "attach", "{session}"]
        self.assertEqual(open_session.command("abc", configured, which=lambda n: True),
                         ["my-term", "-e", "claude", "attach", "abc"])

    def test_the_first_terminal_found_opens_a_tab(self):
        found = {"ptyxis", "konsole"}
        self.assertEqual(open_session.command("abc", None, which=lambda n: n in found),
                         ["ptyxis", "--tab", "--", "claude", "attach", "abc"])
        self.assertIsNone(open_session.command("abc", None, which=lambda n: False))


if __name__ == "__main__":
    unittest.main()
