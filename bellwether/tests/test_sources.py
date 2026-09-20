import unittest
from datetime import date

from bellwether import taxonomy as tx
from bellwether.sources import available_sources, registry
from bellwether.sources.acled import parse_payload as acled_parse
from bellwether.sources.gdelt import headline_from_url, parse_rows
from bellwether.sources.reliefweb import classify
from bellwether.sources.reliefweb import parse_payload as rw_parse
from tests.helpers import gdelt_row


class Registry(unittest.TestCase):
    def test_every_source_declares_its_contract(self):
        self.assertEqual(available_sources(), ["acled", "demo", "gdelt", "reliefweb"])
        for name, source in registry.items():
            self.assertIsInstance(source.requires_key, bool, name)
            self.assertIsInstance(source.reports_fatalities, bool, name)
            self.assertTrue(hasattr(source, "fetch"), name)


class GdeltParsing(unittest.TestCase):
    def test_parses_a_v1_row(self):
        events, seen, _ = parse_rows(gdelt_row(version=1))
        self.assertEqual(seen, 1)
        self.assertEqual(len(events), 1)
        e = events[0]
        self.assertEqual(e.day, date(2026, 9, 1))
        self.assertEqual(e.country, "UKR")        # FIPS "UP" normalised
        self.assertEqual(e.category, tx.RIOT)     # CAMEO 145
        self.assertEqual(e.actor, tx.OPPOSITION)
        self.assertEqual(e.target, tx.STATE_SECURITY)
        self.assertEqual(e.intensity, -7.5)
        self.assertEqual(e.mentions, 12)
        self.assertEqual(e.fatalities, 0)         # GDELT never reports deaths

    def test_parses_a_v2_row_with_the_shifted_geo_columns(self):
        events, _, _ = parse_rows(gdelt_row(version=2))
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0].country, "UKR")
        self.assertEqual(events[0].lat, 50.45)

    def test_both_schema_widths_agree_on_the_content(self):
        v1, _, _ = parse_rows(gdelt_row(version=1))
        v2, _, _ = parse_rows(gdelt_row(version=2))
        self.assertEqual(
            (v1[0].country, v1[0].category, v1[0].actor, v1[0].intensity),
            (v2[0].country, v2[0].category, v2[0].actor, v2[0].intensity))

    def test_foreign_military_actor_becomes_external_state(self):
        row = gdelt_row(a1_type="MIL", a1_country="RUS", geo_country="UP")
        events, _, _ = parse_rows(row)
        self.assertEqual(events[0].actor, tx.EXTERNAL_STATE)

    def test_ungeocoded_rows_are_dropped(self):
        events, seen, _ = parse_rows(gdelt_row(geo_country=""))
        self.assertEqual(seen, 1)
        self.assertEqual(events, [])

    def test_min_articles_filters_thinly_sourced_events(self):
        rows = "\n".join([gdelt_row(event_id="1", articles="1"),
                          gdelt_row(event_id="2", articles="9")])
        events, _, _ = parse_rows(rows, min_articles=5)
        self.assertEqual([e.event_id for e in events], ["2"])

    def test_date_range_filter(self):
        rows = "\n".join([gdelt_row(event_id="1", day="20260901"),
                          gdelt_row(event_id="2", day="20260910")])
        events, _, _ = parse_rows(rows, date(2026, 9, 5), date(2026, 9, 30))
        self.assertEqual([e.event_id for e in events], ["2"])

    def test_short_rows_are_skipped_not_fatal(self):
        events, seen, _ = parse_rows("too\tshort\trow")
        self.assertEqual((events, seen), ([], 0))

    def test_malformed_date_is_skipped(self):
        events, _, _ = parse_rows(gdelt_row(day="notadate"))
        self.assertEqual(events, [])


class HeadlineDerivation(unittest.TestCase):
    def test_slug_becomes_readable_text(self):
        self.assertEqual(
            headline_from_url("https://x.invalid/2026/09/army-deploys-to-northern-region.html"),
            "Army deploys to northern region")

    def test_numeric_and_short_slugs_yield_nothing(self):
        self.assertEqual(headline_from_url("https://x.invalid/12345"), "")
        self.assertEqual(headline_from_url("https://x.invalid/news"), "")
        self.assertEqual(headline_from_url(""), "")

    def test_derived_headline_feeds_the_keyword_override(self):
        row = gdelt_row(event_code="0110",
                        url="https://x.invalid/soldiers-announce-military-takeover-in-capital")
        events, _, _ = parse_rows(row)
        self.assertEqual(events[0].category, tx.COUP_MUTINY)


class ReliefWebParsing(unittest.TestCase):
    def test_classification_prefers_the_most_specific_match(self):
        self.assertEqual(classify("Heavy shelling reported in the east"), tx.REMOTE_VIOLENCE)
        self.assertEqual(classify("Protest over fuel prices"), tx.PROTEST)
        self.assertEqual(classify("Monthly humanitarian situation report"),
                         tx.AID_HUMANITARIAN)
        self.assertEqual(classify("Quarterly budget note"), tx.OTHER)

    def test_parses_a_payload(self):
        payload = {"data": [{
            "id": 42,
            "fields": {"title": "Flash Update: armed clashes displace thousands",
                       "date": {"created": "2026-09-14T10:00:00+00:00"},
                       "primary_country": {"iso3": "SDN"},
                       "url": "https://reliefweb.invalid/42"},
        }]}
        events, n, warnings = rw_parse(payload)
        self.assertEqual((n, warnings), (1, []))
        self.assertEqual(events[0].country, "SDN")
        self.assertEqual(events[0].category, tx.ARMED_CLASH)
        self.assertEqual(events[0].day, date(2026, 9, 14))

    def test_rows_without_a_country_are_skipped(self):
        events, n, _ = rw_parse({"data": [{"id": 1, "fields": {"title": "x"}}]})
        self.assertEqual((events, n), ([], 1))

    def test_bad_date_is_warned_not_raised(self):
        payload = {"data": [{"id": 7, "fields": {
            "title": "x", "primary_country": {"iso3": "SDN"},
            "date": {"created": "not-a-date"}}}]}
        events, _, warnings = rw_parse(payload)
        self.assertEqual(events, [])
        self.assertEqual(len(warnings), 1)


class AcledParsing(unittest.TestCase):
    def test_parses_a_payload_with_fatalities(self):
        payload = {"data": [{
            "event_id_cnty": "SDN1234", "event_date": "2026-09-15",
            "event_type": "Battles", "sub_event_type": "Armed clash",
            "iso3": "SDN", "inter1": "1", "inter2": "2", "fatalities": "17",
            "admin1": "Khartoum", "latitude": "15.5", "longitude": "32.5",
            "notes": "Clashes between army and rebel units.",
        }]}
        events, n, warnings = acled_parse(payload)
        self.assertEqual((n, warnings), (1, []))
        e = events[0]
        self.assertEqual(e.category, tx.ARMED_CLASH)
        self.assertEqual(e.fatalities, 17)
        self.assertEqual(e.actor, tx.STATE_SECURITY)
        self.assertEqual(e.target, tx.REBEL)
        self.assertEqual(e.admin1, "Khartoum")

    def test_missing_credentials_is_a_clear_skip_not_a_crash(self):
        import os
        for var in ("ACLED_TOKEN", "ACLED_KEY", "ACLED_EMAIL"):
            os.environ.pop(var, None)
        result = registry["acled"].fetch(date(2026, 9, 1), date(2026, 9, 2))
        self.assertEqual(result.events, [])
        self.assertIn("ACLED_TOKEN", result.note)


class DemoSource(unittest.TestCase):
    def test_is_deterministic_for_a_given_seed(self):
        src = registry["demo"]
        a = src.fetch(date(2026, 1, 1), date(2026, 1, 20), seed=3).events
        b = src.fetch(date(2026, 1, 1), date(2026, 1, 20), seed=3).events
        self.assertEqual([e.uid for e in a], [e.uid for e in b])

    def test_only_generates_fictional_countries(self):
        events = registry["demo"].fetch(date(2026, 1, 1), date(2026, 1, 10)).events
        self.assertEqual({e.country for e in events}, {"ZZA", "ZZB", "ZZC"})

    def test_labels_itself_as_synthetic(self):
        result = registry["demo"].fetch(date(2026, 1, 1), date(2026, 1, 3))
        self.assertIn("SYNTHETIC", result.note)


if __name__ == "__main__":
    unittest.main()
