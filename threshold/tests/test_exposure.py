import unittest
from datetime import date

from threshold.exposure import (
    REL_ABOVE, REL_AXIS, REL_BELOW, REL_DIRECT, REL_NONE, REL_UNIVERSAL,
    assess, relevance,
)
from threshold.profile import (
    ATTR_RELIGION, STATUS_CITIZEN_BIRTH, STATUS_CITIZEN_NATURALIZED,
    STATUS_PERMANENT_RESIDENT, STATUS_UNDOCUMENTED, Household, Person,
)

CITIZEN = Person(label="c", status=STATUS_CITIZEN_BIRTH)
PR = Person(label="pr", status=STATUS_PERMANENT_RESIDENT)


def finding(indicator="status_revocation", severity=3, categories=("*",), fid=1):
    return {"id": fid, "indicator": indicator, "severity": severity,
            "categories": list(categories), "title": "t", "published": date(2026, 9, 1)}


class Relevance(unittest.TestCase):
    def test_direct_match_on_own_status(self):
        score, _ = relevance(["status:permanent_resident"], PR)
        self.assertEqual(score, REL_DIRECT)

    def test_targeting_a_more_protected_status_scores_high(self):
        """If they are stripping citizens, a permanent resident is already inside it."""
        score, reason = relevance(["status:citizen_birth"], PR)
        self.assertEqual(score, REL_ABOVE)
        self.assertIn("already exposed", reason)

    def test_targeting_a_less_protected_status_scores_low(self):
        score, reason = relevance(["status:undocumented"], PR)
        self.assertEqual(score, REL_BELOW)
        self.assertIn("precedent", reason)

    def test_the_two_directions_are_not_symmetric(self):
        up, _ = relevance(["status:citizen_naturalized"], PR)
        down, _ = relevance(["status:undocumented"], CITIZEN)
        self.assertGreater(up, down)

    def test_universal_findings_apply_to_everyone_but_are_not_targeted(self):
        score, _ = relevance(["*"], CITIZEN)
        self.assertEqual(score, REL_UNIVERSAL)
        self.assertLess(score, REL_DIRECT)

    def test_axis_wildcard_matches_someone_with_that_axis(self):
        person = Person(label="p", attributes={ATTR_RELIGION: ["northern"]})
        score, reason = relevance(["religion:*"], person)
        self.assertEqual(score, REL_AXIS)
        self.assertIn("religion", reason)

    def test_axis_wildcard_does_not_match_someone_without_that_axis(self):
        score, _ = relevance(["religion:*"], CITIZEN)
        self.assertEqual(score, REL_NONE)

    def test_unrelated_token_scores_zero(self):
        score, _ = relevance(["ethnicity:someone-else"], CITIZEN)
        self.assertEqual(score, REL_NONE)

    def test_the_strongest_token_wins(self):
        score, _ = relevance(["status:undocumented", "status:permanent_resident"], PR)
        self.assertEqual(score, REL_DIRECT)


class HouseholdAssessment(unittest.TestCase):
    def setUp(self):
        self.household = Household(people=[
            Person(label="citizen", status=STATUS_CITIZEN_BIRTH),
            Person(label="naturalized", status=STATUS_CITIZEN_NATURALIZED),
            Person(label="resident", status=STATUS_PERMANENT_RESIDENT),
        ])

    def test_same_finding_lands_differently_on_each_member(self):
        e = assess(self.household, [finding(categories=["status:citizen_naturalized"])])
        self.assertEqual(e.by_label("naturalized").matches[0].relevance, REL_DIRECT)
        self.assertEqual(e.by_label("resident").matches[0].relevance, REL_ABOVE)
        self.assertEqual(e.by_label("citizen").matches[0].relevance, REL_BELOW)

    def test_household_exit_pressure_is_the_worst_member_not_the_average(self):
        e = assess(self.household, [
            finding(indicator="exit_restriction", severity=4,
                    categories=["status:permanent_resident"])])
        self.assertAlmostEqual(e.exit_pressure, 4 * REL_DIRECT)

    def test_findings_that_touch_nobody_are_counted_separately(self):
        e = assess(self.household, [finding(categories=["religion:northern"])])
        self.assertEqual(e.unmatched, 1)
        self.assertTrue(all(not p.matches for p in e.people))

    def test_non_exit_indicators_do_not_raise_exit_pressure(self):
        e = assess(self.household, [
            finding(indicator="official_rhetoric", severity=4, categories=["*"])])
        self.assertEqual(e.exit_pressure, 0.0)
        self.assertGreater(e.by_label("citizen").peak, 0.0)

    def test_ties_name_the_least_protected_member(self):
        # A universal finding weighs identically for everyone; the label shown
        # must be the person the household's timeline belongs to.
        e = assess(self.household, [finding(indicator="exit_restriction",
                                            severity=3, categories=["*"])])
        weight, who = e.indicator_peaks()["exit_restriction"]
        self.assertEqual(who, "resident")
        self.assertEqual(e.most_exposed.label, "resident")

    def test_empty_findings_produce_a_zero_reading(self):
        e = assess(self.household, [])
        self.assertEqual(e.exit_pressure, 0.0)
        self.assertEqual(e.indicator_peaks(), {})


if __name__ == "__main__":
    unittest.main()
