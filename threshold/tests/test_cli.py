"""End-to-end through the commands a household would actually run."""

import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import date
from pathlib import Path

from threshold.cli import main
from threshold.store import CANDIDATE, CONFIRMED, Store

AS_OF = date(2026, 9, 20)


class Workflow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.vault = str(Path(cls.tmp.name) / "h.vault")
        cls.db = str(Path(cls.tmp.name) / "t.db")
        os.environ["THRESHOLD_PASSPHRASE"] = "a-test-passphrase"

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()
        os.environ.pop("THRESHOLD_PASSPHRASE", None)

    def run_cli(self, argv):
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(out):
            code = main(["--vault", self.vault, "--db", self.db] + argv)
        return code, out.getvalue()

    def test_01_ladder_needs_no_vault(self):
        out = io.StringIO()
        with redirect_stdout(out):
            code = main(["ladder"])
        self.assertEqual(code, 0)
        self.assertIn("EXIT-CRITICAL", out.getvalue())

    def test_02_ladder_detail_cites_history(self):
        out = io.StringIO()
        with redirect_stdout(out):
            main(["ladder", "exit_restriction"])
        text = out.getvalue()
        self.assertIn("Historical precedent", text)
        self.assertIn("1938", text)

    def test_03_sources_states_what_is_disclosed(self):
        code, text = self.run_cli(["sources"])
        self.assertEqual(code, 0)
        self.assertIn("date range only", text)

    def test_04_status_without_a_vault_is_refused(self):
        missing = str(Path(self.tmp.name) / "absent.vault")
        with redirect_stderr(io.StringIO()), redirect_stdout(io.StringIO()):
            with self.assertRaises(SystemExit) as ctx:
                main(["--vault", missing, "--db", self.db, "status"])
        self.assertIn("threshold init", str(ctx.exception))

    def test_05_demo_sets_everything_up(self):
        code, text = self.run_cli(["demo", "--as-of", AS_OF.isoformat()])
        self.assertEqual(code, 0)
        self.assertIn("SYNTHETIC DEMO", text)
        self.assertIn("TRIPWIRE(S) FIRED", text)
        self.assertTrue(Path(self.vault).exists())

    def test_06_profile_names_the_binding_constraint(self):
        code, text = self.run_cli(["profile", "--as-of", AS_OF.isoformat()])
        self.assertEqual(code, 0)
        self.assertIn("mixed status: yes", text)
        self.assertIn("NONE", text)   # no shared destination

    def test_07_status_reports_the_lead_time_squeeze(self):
        code, text = self.run_cli(["status", "--as-of", AS_OF.isoformat()])
        self.assertEqual(code, 0)
        self.assertIn("SHORT BY", text)
        self.assertIn("cannot tell you to stay", text)

    def test_07b_a_fired_tripwire_suppresses_the_margin_headline(self):
        """With a tripwire fired, the brief must not lead with reassurance.

        The notional window still has slack here; the fired tripwire does not.
        Printing 'Margin: 74 days' above four fired tripwires is precisely the
        false comfort this tool exists to avoid.
        """
        _, text = self.run_cli(["status", "--as-of", AS_OF.isoformat()])
        self.assertIn("TRIPWIRE(S) FIRED", text)
        self.assertNotIn("Margin:", text)
        self.assertIn("there is none", text)

    def test_08_readiness_names_the_person_on_the_path(self):
        code, text = self.run_cli(["readiness", "--as-of", AS_OF.isoformat()])
        self.assertEqual(code, 0)
        self.assertIn("critical path", text.lower())
        self.assertIn("adult-3", text)

    def test_09_marking_a_step_done_shortens_the_path(self):
        _, before = self.run_cli(["readiness", "--as-of", AS_OF.isoformat()])
        self.run_cli(["step", "lawyer"])
        _, after = self.run_cli(["readiness", "--as-of", AS_OF.isoformat()])

        def days(text):
            return int(next(l for l in text.splitlines()
                            if "days to ready" in l).split(":")[1].split()[0])
        self.assertLess(days(after), days(before))
        self.run_cli(["step", "lawyer", "--undo"])

    def test_10_unknown_step_is_reported(self):
        with redirect_stderr(io.StringIO()), redirect_stdout(io.StringIO()):
            with self.assertRaises(SystemExit):
                main(["--vault", self.vault, "--db", self.db, "step", "nonexistent"])

    def test_11_export_refuses_without_acknowledgement(self):
        out = str(Path(self.tmp.name) / "data.json")
        with redirect_stderr(io.StringIO()), redirect_stdout(io.StringIO()):
            with self.assertRaises(SystemExit) as ctx:
                main(["--vault", self.vault, "--db", self.db, "export", "--out", out])
        self.assertIn("PLAINTEXT", str(ctx.exception))
        self.assertFalse(Path(out).exists())

    def test_12_export_writes_a_loadable_payload(self):
        out = str(Path(self.tmp.name) / "data.json")
        code, _ = self.run_cli(["export", "--out", out, "--i-understand",
                                "--as-of", AS_OF.isoformat()])
        self.assertEqual(code, 0)
        payload = json.loads(Path(out).read_text())
        self.assertEqual(payload["as_of"], AS_OF.isoformat())
        self.assertEqual(len(payload["indicators"]), 9)
        self.assertTrue(any(t["state"] == "FIRED" for t in payload["tripwires"]))
        self.assertEqual(os.stat(out).st_mode & 0o077, 0)

    def test_13_review_and_dismiss_changes_the_brief(self):
        with Store(self.db) as store:
            confirmed = store.findings(state=CONFIRMED)
            exit_findings = [f for f in confirmed if f["indicator"] == "exit_restriction"]
            self.assertTrue(exit_findings)
            ids = [str(f["id"]) for f in exit_findings]

        _, before = self.run_cli(["status", "--as-of", AS_OF.isoformat()])
        self.assertIn("[exit-window]", before)
        self.run_cli(["dismiss"] + ids)
        _, after = self.run_cli(["status", "--as-of", AS_OF.isoformat()])
        self.assertNotIn("[exit-window]", after)
        self.run_cli(["confirm"] + ids)

    def test_14_unreviewed_findings_cannot_fire_a_tripwire(self):
        """The human gate: a candidate finding must not move the household."""
        from threshold.session import Session, ingest
        from threshold.sources.demo import demo_household
        from threshold.vault import Vault

        tmp_db = str(Path(self.tmp.name) / "gate.db")
        session = Session.load(Vault(self.vault), os.environ["THRESHOLD_PASSPHRASE"])
        with Store(tmp_db) as store:
            ingest(store, "demo", date(2024, 1, 1), AS_OF, demo_household())
            self.assertTrue(store.findings(state=CANDIDATE))
            brief = session.assess(store, AS_OF)
            self.assertEqual(brief.fired, [])
            self.assertGreater(brief.pending_review, 0)

    def test_15_bad_date_is_rejected_clearly(self):
        err = io.StringIO()
        with redirect_stderr(err), self.assertRaises(SystemExit):
            main(["--vault", self.vault, "status", "--as-of", "soon"])
        self.assertIn("expected YYYY-MM-DD", err.getvalue())

    def test_16_ingest_rejects_a_reversed_date_range(self):
        code, text = self.run_cli(["ingest", "--source", "demo",
                                   "--since", "2026-09-10", "--until", "2026-09-01"])
        self.assertEqual(code, 2)
        self.assertIn("is after", text)

    def test_17_reingesting_does_not_duplicate(self):
        code, text = self.run_cli(["ingest", "--source", "demo",
                                   "--since", "2024-10-21", "--until", AS_OF.isoformat()])
        self.assertEqual(code, 0)
        stats = json.loads(text.split("\n\n")[0])
        self.assertEqual(stats["documents_new"], 0)
        self.assertEqual(stats["findings_new"], 0)

    def test_18_vault_is_unreadable_without_the_passphrase(self):
        from threshold.vault import Vault, WrongPassphrase
        with self.assertRaises(WrongPassphrase):
            Vault(self.vault).load("not-the-passphrase")


if __name__ == "__main__":
    unittest.main()
