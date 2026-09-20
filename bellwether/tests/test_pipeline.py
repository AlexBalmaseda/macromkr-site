"""End-to-end: the commands a user actually runs."""

import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import date, timedelta
from pathlib import Path

from bellwether.cli import main

AS_OF = date(2026, 9, 20)


class CliEndToEnd(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.db = str(Path(cls.tmp.name) / "test.db")
        out = io.StringIO()
        with redirect_stdout(out):
            code = main(["--db", cls.db, "demo", "--days", "700",
                         "--as-of", AS_OF.isoformat()])
        cls.demo_output = out.getvalue()
        assert code == 0, cls.demo_output

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def _run(self, argv: list[str]) -> tuple[int, str]:
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(out):
            code = main(["--db", self.db] + argv)
        return code, out.getvalue()

    def test_demo_reports_what_it_inserted(self):
        stats = json.loads(self.demo_output.split("\n\n")[0])
        self.assertEqual(stats["source"], "demo")
        self.assertGreater(stats["inserted"], 1000)
        self.assertEqual(stats["duplicates_skipped"], 0)

    def test_watch_ranks_the_crisis_country_first(self):
        code, text = self._run(["watch", "--as-of", AS_OF.isoformat()])
        self.assertEqual(code, 0)
        rows = [l for l in text.splitlines() if l[:3] in ("ZZA", "ZZB", "ZZC")]
        self.assertEqual(rows[0][:3], "ZZB")

    def test_the_escalating_country_outranks_the_merely_noisy_one(self):
        _, text = self._run(["score", "ZZB", "--as-of", AS_OF.isoformat(), "--json"])
        zzb = json.loads(text)
        _, text = self._run(["score", "ZZC", "--as-of", AS_OF.isoformat(), "--json"])
        zzc = json.loads(text)
        self.assertGreater(zzb["probability"], zzc["probability"])
        self.assertIn(zzb["band"], ("HIGH", "SEVERE"))
        self.assertEqual(zzc["band"], "LOW")

    def test_scored_output_names_its_drivers_with_evidence(self):
        _, text = self._run(["score", "ZZB", "--as-of", AS_OF.isoformat(), "--json"])
        payload = json.loads(text)
        signals = {d["signal"] for d in payload["drivers"]}
        self.assertTrue({"state_repression", "institutional_stress"} & signals)
        self.assertTrue(any(d["evidence"] for d in payload["drivers"]))

    def test_human_readable_score_mentions_the_caveat(self):
        code, text = self._run(["score", "ZZA", "--as-of", AS_OF.isoformat()])
        self.assertEqual(code, 0)
        self.assertIn("Indicator, not a forecast", text)

    def test_sources_command_lists_credentials_needed(self):
        code, text = self._run(["sources"])
        self.assertEqual(code, 0)
        self.assertIn("acled", text)
        self.assertIn("gdelt", text)

    def test_export_writes_a_loadable_payload(self):
        out = Path(self.tmp.name) / "data.json"
        code, _ = self._run(["export", "--out", str(out),
                             "--as-of", AS_OF.isoformat(), "--history-weeks", "4"])
        self.assertEqual(code, 0)
        payload = json.loads(out.read_text())
        self.assertEqual(payload["as_of"], AS_OF.isoformat())
        self.assertEqual(len(payload["countries"]), 3)
        self.assertEqual(len(payload["countries"][0]["history"]), 4)
        self.assertIn("caveat", payload)

    def test_backtest_produces_all_three_predictors(self):
        code, text = self._run(["backtest", "--since", "2025-06-01",
                                "--until", "2026-08-01", "--step", "21", "--json"])
        self.assertEqual(code, 0)
        report = json.loads(text)
        self.assertEqual(set(report["metrics"]), {"model", "persistence", "base_rate"})
        self.assertIn("verdict", report)

    def test_unknown_country_is_reported_as_insufficient_data(self):
        code, text = self._run(["score", "QQQ", "--as-of", AS_OF.isoformat(), "--json"])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(text)["band"], "INSUFFICIENT_DATA")

    def test_bad_date_is_rejected_with_a_useful_message(self):
        err = io.StringIO()
        with redirect_stderr(err), self.assertRaises(SystemExit):
            main(["--db", self.db, "score", "ZZA", "--as-of", "yesterday"])
        self.assertIn("expected YYYY-MM-DD", err.getvalue())


class CliArguments(unittest.TestCase):
    def test_since_after_until_is_an_error(self):
        err = io.StringIO()
        with redirect_stderr(err), redirect_stdout(io.StringIO()):
            code = main(["ingest", "--source", "demo",
                         "--since", "2026-09-10", "--until", "2026-09-01"])
        self.assertEqual(code, 2)
        self.assertIn("is after", err.getvalue())


if __name__ == "__main__":
    unittest.main()
