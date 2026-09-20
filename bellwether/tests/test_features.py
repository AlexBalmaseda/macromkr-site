import unittest
from datetime import timedelta

from bellwether import taxonomy as tx
from bellwether.features import (
    DEFAULT_BASELINE_DAYS, DEFAULT_WINDOW_DAYS, compute_signals_from_events,
    conflict_persistence, representative_headlines,
)
from tests.helpers import AS_OF, constant_history, ev

W, B = DEFAULT_WINDOW_DAYS, DEFAULT_BASELINE_DAYS


class CoverageNormalisation(unittest.TestCase):
    """The headline property: signals must track behaviour, not press attention."""

    def test_uniform_volume_surge_does_not_move_the_signal(self):
        # Baseline: 2 protests among 20 events/day. Window: 10 among 100/day.
        # Five times the coverage, identical political content.
        baseline = constant_history(
            AS_OF - timedelta(days=W), B,
            {tx.PROTEST: 2, tx.OTHER: 18})
        window = constant_history(
            AS_OF, W, {tx.PROTEST: 10, tx.OTHER: 90})
        signals = compute_signals_from_events(baseline + window, AS_OF)
        mob = signals["mass_mobilization"]

        self.assertLess(abs(mob.z), 1.0,
                        f"coverage surge leaked into the z-score (z={mob.z})")
        # Sanity check that the test is actually testing something: the raw
        # per-day count really did jump fivefold.
        self.assertAlmostEqual(mob.per_day, 10.0, places=3)

    def test_real_shift_in_composition_does_move_the_signal(self):
        baseline = constant_history(
            AS_OF - timedelta(days=W), B, {tx.PROTEST: 2, tx.OTHER: 18})
        window = constant_history(
            AS_OF, W, {tx.PROTEST: 12, tx.OTHER: 8})
        signals = compute_signals_from_events(baseline + window, AS_OF)
        self.assertGreater(signals["mass_mobilization"].z, 3.0)


class BaselineIsolation(unittest.TestCase):
    def test_spike_does_not_inflate_its_own_baseline(self):
        calm = constant_history(AS_OF - timedelta(days=W), B,
                                {tx.OTHER: 20})
        spike = constant_history(AS_OF, W, {tx.ARMED_CLASH: 10, tx.OTHER: 10})
        signals = compute_signals_from_events(calm + spike, AS_OF)
        # Baseline saw zero clashes, so the window must look extreme.
        self.assertGreater(signals["armed_violence"].z, 5.0)

    def test_baseline_window_count_is_deterministic(self):
        events = constant_history(AS_OF, W + B, {tx.OTHER: 5})
        signals = compute_signals_from_events(events, AS_OF)
        # Baseline windows end strictly before the scoring window starts.
        self.assertEqual(signals["armed_violence"].n_baseline_days, B - W + 1)

    def test_thin_baseline_is_flagged_unreliable(self):
        events = constant_history(AS_OF, 40, {tx.OTHER: 5})
        signals = compute_signals_from_events(events, AS_OF, W, 20)
        self.assertFalse(signals["mass_mobilization"].reliable)


class ZeroBaselineHandling(unittest.TestCase):
    def test_never_absent_signal_yields_finite_z(self):
        calm = constant_history(AS_OF - timedelta(days=W), B, {tx.OTHER: 20})
        window = constant_history(AS_OF, W, {tx.OTHER: 20})
        window.append(ev(AS_OF, tx.COUP_MUTINY))
        z = compute_signals_from_events(calm + window, AS_OF)["institutional_stress"].z
        self.assertTrue(0 < z < 11, f"z was {z}")

    def test_empty_history_is_all_zero(self):
        signals = compute_signals_from_events([], AS_OF)
        self.assertTrue(all(s.z == 0.0 for s in signals.values()))
        self.assertTrue(all(not s.reliable for s in signals.values()))


class Spread(unittest.TestCase):
    def test_spread_counts_distinct_areas(self):
        calm = constant_history(AS_OF - timedelta(days=W), B, {tx.OTHER: 20})
        window = [ev(AS_OF, tx.PROTEST, admin1=f"region{i}", n=i) for i in range(9)]
        signals = compute_signals_from_events(calm + window, AS_OF)
        self.assertGreater(signals["mobilization_spread"].z, 2.0)


class Persistence(unittest.TestCase):
    def test_fraction_of_violent_days(self):
        events = [ev(AS_OF - timedelta(days=i), tx.ARMED_CLASH) for i in range(73)]
        self.assertAlmostEqual(conflict_persistence(events, AS_OF, 365), 0.2, places=3)

    def test_peaceful_history_is_zero(self):
        events = constant_history(AS_OF, 365, {tx.OTHER: 3})
        self.assertEqual(conflict_persistence(events, AS_OF, 365), 0.0)


class Evidence(unittest.TestCase):
    def test_lethality_evidence_only_cites_fatal_events(self):
        events = [
            ev(AS_OF, tx.ARMED_CLASH, fatalities=4, headline="Clash kills four"),
            ev(AS_OF, tx.PROTEST, fatalities=0, headline="Peaceful march", n=1),
        ]
        out = representative_headlines(events, "lethality", AS_OF, W)
        self.assertEqual(len(out), 1)
        self.assertIn("Clash kills four", out[0])

    def test_evidence_respects_the_window(self):
        old = ev(AS_OF - timedelta(days=60), tx.PROTEST, headline="Old march")
        new = ev(AS_OF, tx.PROTEST, headline="Todays march", n=1)
        out = representative_headlines([old, new], "mass_mobilization", AS_OF, W)
        self.assertEqual([h.split("— ")[1] for h in out], ["Todays march"])


if __name__ == "__main__":
    unittest.main()
