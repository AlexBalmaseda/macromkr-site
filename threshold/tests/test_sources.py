import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

from threshold.models import KIND_ENACTED, KIND_OPERATION, KIND_PROPOSAL
from threshold.sources import available_sources, registry
from threshold.sources.base import register
from threshold.sources.federal_register import parse_payload, to_document
from threshold.sources.local import parse_csv, parse_lines


class PrivacyContract(unittest.TestCase):
    def test_no_shipped_connector_sends_queries_upstream(self):
        for name, source in registry.items():
            self.assertFalse(source.leaks_query, f"{name} would disclose the query")

    def test_registering_a_leaky_source_is_refused(self):
        class Leaky:
            name = "leaky"
            requires_key = False
            leaks_query = True

            def fetch(self, start, end, **kwargs):
                return None

        with self.assertRaises(ValueError) as ctx:
            register(Leaky())
        self.assertIn("user-specific queries", str(ctx.exception))
        self.assertNotIn("leaky", available_sources())


class FederalRegister(unittest.TestCase):
    def test_parses_a_documented_payload(self):
        payload = {"count": 1, "total_pages": 1, "results": [{
            "document_number": "2026-12345",
            "title": "Revocation of Passports for Certain Individuals",
            "abstract": "The Department will revoke passports.",
            "action": "Final rule.", "type": "Rule",
            "publication_date": "2026-09-15",
            "agencies": [{"name": "State Department"}],
            "html_url": "https://federalregister.gov/d/2026-12345"}]}
        docs, n, warnings = parse_payload(payload)
        self.assertEqual((len(docs), n, warnings), (1, 1, []))
        d = docs[0]
        self.assertEqual(d.kind, KIND_ENACTED)
        self.assertEqual(d.jurisdiction, "USA")
        self.assertEqual(d.issuer, "State Department")
        self.assertIn("Final rule.", d.summary)

    def test_type_maps_onto_the_ladder(self):
        def kind_for(t):
            return to_document({"document_number": "1", "title": "t", "type": t,
                                "publication_date": "2026-09-15"}).kind
        self.assertEqual(kind_for("Proposed Rule"), KIND_PROPOSAL)
        self.assertEqual(kind_for("Rule"), KIND_ENACTED)
        self.assertEqual(kind_for("Presidential Document"), KIND_ENACTED)

    def test_unusable_records_are_reported_not_dropped_silently(self):
        payload = {"results": [{"title": "no number", "publication_date": "2026-09-15"},
                               {"document_number": "1", "title": "no date"}]}
        docs, n, warnings = parse_payload(payload)
        self.assertEqual((docs, n), ([], 2))
        self.assertEqual(len(warnings), 2)

    def test_empty_payload_is_not_an_error(self):
        self.assertEqual(parse_payload({}), ([], 0, []))

    def test_agencies_given_as_strings_still_parse(self):
        d = to_document({"document_number": "1", "title": "t", "type": "Rule",
                         "publication_date": "2026-09-15", "agencies": ["DHS"]})
        self.assertEqual(d.issuer, "DHS")


class LocalObservations(unittest.TestCase):
    def test_parses_jsonl(self):
        docs, seen, warnings = parse_lines([
            '{"date":"2026-09-14","title":"Checkpoint on the county road",'
            '"summary":"Documents checked.","kind":"operation","jurisdiction":"USA/TX"}'])
        self.assertEqual((len(docs), seen, warnings), (1, 1, []))
        self.assertEqual(docs[0].kind, KIND_OPERATION)
        self.assertEqual(docs[0].jurisdiction, "USA/TX")

    def test_comments_and_blank_lines_are_skipped(self):
        docs, seen, _ = parse_lines(["", "# a note", ""])
        self.assertEqual((docs, seen), ([], 0))

    def test_bad_rows_produce_readable_warnings(self):
        docs, _, warnings = parse_lines(['{"title":"no date"}', "not json",
                                         '{"date":"nope","title":"bad date"}'])
        self.assertEqual(docs, [])
        self.assertEqual(len(warnings), 3)
        self.assertTrue(any("YYYY-MM-DD" in w for w in warnings))

    def test_unknown_kind_is_rejected(self):
        _, _, warnings = parse_lines(
            ['{"date":"2026-09-14","title":"x","kind":"vibes"}'])
        self.assertIn("kind", warnings[0])

    def test_csv_works_too(self):
        docs, _, warnings = parse_csv(
            "date,title,kind\n2026-09-14,Checkpoint,operation\n")
        self.assertEqual((len(docs), warnings), (1, []))

    def test_ids_are_stable_across_reimport(self):
        line = '{"date":"2026-09-14","title":"Checkpoint"}'
        first, _, _ = parse_lines([line])
        second, _, _ = parse_lines([line])
        self.assertEqual(first[0].uid, second[0].uid)

    def test_missing_file_explains_the_format(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = registry["local"].fetch(
                date(2026, 1, 1), date(2026, 12, 31), path=Path(tmp) / "nope.jsonl")
            self.assertEqual(result.documents, [])
            self.assertIn("--path", result.note)

    def test_out_of_range_entries_are_excluded(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "obs.jsonl"
            p.write_text('{"date":"2020-01-01","title":"old"}\n'
                         '{"date":"2026-09-14","title":"recent"}\n')
            result = registry["local"].fetch(date(2026, 1, 1), date(2026, 12, 31), path=p)
            self.assertEqual([d.title for d in result.documents], ["recent"])


class Demo(unittest.TestCase):
    def setUp(self):
        self.end = date(2026, 9, 20)
        self.result = registry["demo"].fetch(self.end - timedelta(days=700), self.end)

    def test_is_deterministic(self):
        again = registry["demo"].fetch(self.end - timedelta(days=700), self.end)
        self.assertEqual([d.uid for d in self.result.documents],
                         [d.uid for d in again.documents])

    def test_only_fictional_jurisdictions(self):
        countries = {d.jurisdiction.split("/")[0] for d in self.result.documents}
        self.assertEqual(countries, {"ZZA", "ZZB"})

    def test_every_document_is_labelled_synthetic(self):
        for d in self.result.documents:
            self.assertTrue(d.title.startswith("[SYNTHETIC]"), d.title)
        self.assertIn("SYNTHETIC", self.result.note)

    def test_the_exit_rungs_appear_before_the_violence(self):
        """The scenario must reproduce the historical ordering, or it teaches nothing."""
        from threshold.classify import RuleSet, classify_all
        findings = classify_all(self.result.documents, RuleSet.load(),
                                home="ZZA", destination="ZZB")
        by_uid = {d.uid: d.published for d in self.result.documents}
        first = {}
        for f in findings:
            day = by_uid[f.doc_uid]
            if f.indicator not in first or day < first[f.indicator]:
                first[f.indicator] = day
        self.assertLess(first["categorization"], first["non_state_violence"])
        self.assertLess(first["exit_restriction"], first["non_state_violence"])


if __name__ == "__main__":
    unittest.main()
