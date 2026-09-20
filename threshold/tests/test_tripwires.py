import unittest
from datetime import date, timedelta

from threshold import indicators as ind
from threshold.exposure import HouseholdExposure, Match, PersonExposure
from threshold.tripwires import Condition, Tripwire, default_tripwires, evaluate

AS_OF = date(2026, 9, 20)


def match(indicator, severity=2, relevance=1.0, days_ago=0, fid=None, title="t"):
    return Match(finding_id=fid, indicator=indicator, severity=severity,
                 relevance=relevance, reason="", title=title,
                 published=AS_OF - timedelta(days=days_ago))


def exposure(*matches):
    return HouseholdExposure(people=[
        PersonExposure(label="p", status="permanent_resident", matches=list(matches))])


def wire(condition, tid="t", lead=30):
    return Tripwire(id=tid, description="d", action="a", condition=condition,
                    lead_time_days=lead)


class IndicatorCondition(unittest.TestCase):
    def test_fires_at_or_above_the_threshold(self):
        c = Condition("indicator", indicator="exit_restriction",
                      min_severity=ind.SEV_ENACTED)
        self.assertTrue(c.evaluate([match("exit_restriction", severity=2)], AS_OF)[0])
        self.assertTrue(c.evaluate([match("exit_restriction", severity=4)], AS_OF)[0])

    def test_does_not_fire_below_the_threshold(self):
        c = Condition("indicator", indicator="exit_restriction",
                      min_severity=ind.SEV_ENACTED)
        self.assertFalse(c.evaluate([match("exit_restriction", severity=1)], AS_OF)[0])

    def test_relevance_floor_is_enforced(self):
        c = Condition("indicator", indicator="exit_restriction", min_severity=1,
                      min_relevance=0.8)
        self.assertFalse(c.evaluate([match("exit_restriction", relevance=0.6)], AS_OF)[0])
        self.assertTrue(c.evaluate([match("exit_restriction", relevance=0.9)], AS_OF)[0])

    def test_a_different_indicator_does_not_fire_it(self):
        c = Condition("indicator", indicator="exit_restriction", min_severity=1)
        self.assertFalse(c.evaluate([match("official_rhetoric", severity=4)], AS_OF)[0])


class CountCondition(unittest.TestCase):
    def setUp(self):
        self.c = Condition("count", indicator="local_enforcement",
                           min_severity=ind.SEV_OPERATING, window_days=60, min_count=3)

    def test_needs_the_full_count(self):
        two = [match("local_enforcement", 3, days_ago=d, fid=i)
               for i, d in enumerate((5, 20))]
        self.assertFalse(self.c.evaluate(two, AS_OF)[0])

    def test_fires_on_the_third(self):
        three = [match("local_enforcement", 3, days_ago=d, fid=i)
                 for i, d in enumerate((5, 20, 50))]
        self.assertTrue(self.c.evaluate(three, AS_OF)[0])

    def test_events_outside_the_window_do_not_count(self):
        stale = [match("local_enforcement", 3, days_ago=d, fid=i)
                 for i, d in enumerate((5, 200, 300))]
        self.assertFalse(self.c.evaluate(stale, AS_OF)[0])


class Combinations(unittest.TestCase):
    def setUp(self):
        self.a = Condition("indicator", indicator="non_state_violence", min_severity=3)
        self.b = Condition("indicator", indicator="guardrail_erosion", min_severity=2)

    def test_all_of_needs_both(self):
        c = Condition("all_of", conditions=(self.a, self.b))
        self.assertFalse(c.evaluate([match("non_state_violence", 3)], AS_OF)[0])
        self.assertTrue(c.evaluate(
            [match("non_state_violence", 3), match("guardrail_erosion", 2)], AS_OF)[0])

    def test_any_of_needs_one(self):
        c = Condition("any_of", conditions=(self.a, self.b))
        self.assertTrue(c.evaluate([match("guardrail_erosion", 2)], AS_OF)[0])
        self.assertFalse(c.evaluate([match("official_rhetoric", 4)], AS_OF)[0])

    def test_unknown_kind_is_an_error(self):
        with self.assertRaises(ValueError):
            Condition("sometimes").evaluate([], AS_OF)

    def test_conditions_describe_themselves_in_words(self):
        c = Condition("all_of", conditions=(self.a, self.b))
        text = c.describe()
        self.assertIn("AND", text)
        self.assertIn("Organized non-state violence", text)


class Evaluation(unittest.TestCase):
    def test_disarmed_tripwires_never_fire(self):
        tw = wire(Condition("indicator", indicator="exit_restriction", min_severity=1))
        tw.armed = False
        [status] = evaluate([tw], exposure(match("exit_restriction", 4)), AS_OF)
        self.assertEqual(status.state, "DISARMED")
        self.assertFalse(status.fired)

    def test_evidence_is_deduplicated_across_household_members(self):
        """One document touching three people is one event, not three."""
        e = HouseholdExposure(people=[
            PersonExposure(label=name, status="permanent_resident",
                           matches=[match("exit_restriction", 3, fid=7, title="same doc")])
            for name in ("a", "b", "c")])
        [status] = evaluate(
            [wire(Condition("indicator", indicator="exit_restriction", min_severity=1))],
            e, AS_OF)
        self.assertEqual(len(status.evidence), 1)

    def test_fired_first_then_longest_lead_time(self):
        held = wire(Condition("indicator", indicator="nonexistent_ok", min_severity=9),
                    tid="held", lead=5)
        held.condition = Condition("indicator", indicator="official_rhetoric",
                                   min_severity=4)
        short = wire(Condition("indicator", indicator="exit_restriction", min_severity=1),
                     tid="short", lead=10)
        long = wire(Condition("indicator", indicator="exit_restriction", min_severity=1),
                    tid="long", lead=200)
        order = [s.tripwire.id for s in
                 evaluate([held, short, long], exposure(match("exit_restriction", 2)), AS_OF)]
        self.assertEqual(order, ["long", "short", "held"])


class Defaults(unittest.TestCase):
    def setUp(self):
        self.wires = default_tripwires()

    def test_all_reference_real_indicators_and_round_trip(self):
        for tw in self.wires:
            restored = Tripwire.from_dict(tw.to_dict())
            self.assertEqual(restored.to_dict(), tw.to_dict())

    def test_the_exit_tripwire_fires_at_proposal_stage(self):
        exit_wire = next(t for t in self.wires if t.id == "exit-window")
        self.assertEqual(exit_wire.condition.min_severity, ind.SEV_PROPOSED)

    def test_the_exit_tripwire_has_the_longest_lead_time(self):
        exit_wire = next(t for t in self.wires if t.id == "exit-window")
        self.assertEqual(max(t.lead_time_days for t in self.wires),
                         exit_wire.lead_time_days)

    def test_every_default_has_an_action_not_just_a_warning(self):
        for tw in self.wires:
            self.assertTrue(tw.action.strip(), f"{tw.id} has no decided action")


if __name__ == "__main__":
    unittest.main()
