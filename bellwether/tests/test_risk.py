import unittest
from datetime import timedelta

from bellwether import taxonomy as tx
from bellwether.config import Config
from bellwether.risk import band_for, logit, score_events, sigmoid
from tests.helpers import AS_OF, constant_history

CFG = Config()
W, B = CFG.window_days, CFG.baseline_days


def calm_then(window_mix: dict[str, int]) -> list:
    baseline = constant_history(AS_OF - timedelta(days=W), B, {tx.OTHER: 20})
    return baseline + constant_history(AS_OF, W, window_mix)


class Maths(unittest.TestCase):
    def test_sigmoid_is_stable_at_extremes(self):
        self.assertAlmostEqual(sigmoid(0), 0.5)
        self.assertAlmostEqual(sigmoid(-800), 0.0)
        self.assertAlmostEqual(sigmoid(800), 1.0)

    def test_logit_round_trips(self):
        for p in (0.01, 0.25, 0.5, 0.99):
            self.assertAlmostEqual(sigmoid(logit(p)), p, places=9)


class Scoring(unittest.TestCase):
    def test_quiet_country_scores_near_the_base_rate(self):
        a = score_events(calm_then({tx.OTHER: 20}), "ZZT", AS_OF, CFG)
        self.assertLess(a.probability, 0.10)
        self.assertEqual(a.band, "LOW")

    def test_repression_raises_risk_above_calm(self):
        calm = score_events(calm_then({tx.OTHER: 20}), "ZZT", AS_OF, CFG)
        tense = score_events(
            calm_then({tx.OTHER: 10, tx.STATE_REPRESSION: 6, tx.PROTEST: 4}),
            "ZZT", AS_OF, CFG)
        self.assertGreater(tense.probability, calm.probability)

    def test_more_signals_means_more_risk(self):
        one = score_events(calm_then({tx.OTHER: 16, tx.STATE_REPRESSION: 4}),
                           "ZZT", AS_OF, CFG)
        many = score_events(
            calm_then({tx.OTHER: 4, tx.STATE_REPRESSION: 4, tx.EMERGENCY_MEASURE: 4,
                       tx.ARMED_CLASH: 4, tx.MILITARY_MOVEMENT: 4}),
            "ZZT", AS_OF, CFG)
        self.assertGreater(many.probability, one.probability)

    def test_probability_stays_in_range_under_extreme_input(self):
        a = score_events(
            calm_then({tx.ARMED_CLASH: 50, tx.STATE_REPRESSION: 50,
                       tx.EMERGENCY_MEASURE: 50, tx.COUP_MUTINY: 50}),
            "ZZT", AS_OF, CFG)
        self.assertTrue(0.0 < a.probability < 1.0)

    def test_scoring_is_deterministic(self):
        events = calm_then({tx.OTHER: 10, tx.PROTEST: 10})
        first = score_events(events, "ZZT", AS_OF, CFG)
        second = score_events(list(reversed(events)), "ZZT", AS_OF, CFG)
        self.assertEqual(first.probability, second.probability)


class Coverage(unittest.TestCase):
    def test_sparse_country_is_marked_insufficient_not_low(self):
        a = score_events(constant_history(AS_OF, 30, {tx.OTHER: 1}), "ZZT", AS_OF, CFG)
        self.assertEqual(a.band, "INSUFFICIENT_DATA")
        self.assertFalse(a.coverage.sufficient)
        self.assertIn("INSUFFICIENT DATA", a.caveat)

    def test_no_events_at_all_is_insufficient(self):
        a = score_events([], "ZZT", AS_OF, CFG)
        self.assertEqual(a.band, "INSUFFICIENT_DATA")
        self.assertEqual(a.coverage.events_in_window, 0)


class Explainability(unittest.TestCase):
    def test_drivers_are_sorted_by_absolute_contribution(self):
        a = score_events(
            calm_then({tx.OTHER: 8, tx.STATE_REPRESSION: 6, tx.ARMED_CLASH: 6}),
            "ZZT", AS_OF, CFG)
        magnitudes = [abs(d.contribution) for d in a.drivers]
        self.assertEqual(magnitudes, sorted(magnitudes, reverse=True))

    def test_contributions_reconstruct_the_probability(self):
        events = calm_then({tx.OTHER: 10, tx.STATE_REPRESSION: 5, tx.PROTEST: 5})
        a = score_events(events, "ZZT", AS_OF, CFG)
        # Recompute the full log-odds from the published parts. `drivers` is
        # truncated for display, so sum over every signal instead.
        from bellwether.features import conflict_persistence
        import math
        total = CFG.intercept + CFG.model["persistence_weight"] * conflict_persistence(
            events, AS_OF)
        for name, sv in a.signals.items():
            w = CFG.weights.get(name, 0.0)
            reliability = 1.0 if sv.reliable else CFG.model["unreliable_signal_discount"]
            total += w * math.tanh(sv.z / CFG.model["squash_scale"]) * reliability
        self.assertAlmostEqual(sigmoid(total), a.probability, places=9)

    def test_serialisation_round_trips_to_json(self):
        import json
        a = score_events(calm_then({tx.OTHER: 20}), "ZZT", AS_OF, CFG)
        payload = json.loads(json.dumps(a.to_dict()))
        self.assertEqual(payload["country"], "ZZT")
        self.assertEqual(payload["as_of"], AS_OF.isoformat())
        self.assertIn("armed_violence", payload["signals"])


class Bands(unittest.TestCase):
    def test_cut_points(self):
        self.assertEqual(band_for(0.02, CFG), "LOW")
        self.assertEqual(band_for(0.15, CFG), "ELEVATED")
        self.assertEqual(band_for(0.30, CFG), "HIGH")
        self.assertEqual(band_for(0.80, CFG), "SEVERE")

    def test_boundaries_are_inclusive_upward(self):
        self.assertEqual(band_for(CFG.bands["HIGH"], CFG), "HIGH")
        self.assertEqual(band_for(CFG.bands["SEVERE"], CFG), "SEVERE")


if __name__ == "__main__":
    unittest.main()
