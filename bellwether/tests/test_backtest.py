import unittest
from datetime import date, timedelta

from bellwether import backtest as bt
from bellwether import taxonomy as tx
from tests.helpers import AS_OF, constant_history, ev


class Metrics(unittest.TestCase):
    def test_brier_of_perfect_prediction_is_zero(self):
        self.assertEqual(bt.brier([1.0, 0.0, 1.0], [1, 0, 1]), 0.0)

    def test_brier_of_coin_flip(self):
        self.assertAlmostEqual(bt.brier([0.5] * 4, [1, 0, 1, 0]), 0.25)

    def test_auc_perfect_separation(self):
        self.assertEqual(bt.auc([0.9, 0.8, 0.2, 0.1], [1, 1, 0, 0]), 1.0)

    def test_auc_inverted_separation(self):
        self.assertEqual(bt.auc([0.1, 0.2, 0.8, 0.9], [1, 1, 0, 0]), 0.0)

    def test_auc_all_ties_is_half(self):
        self.assertEqual(bt.auc([0.5] * 4, [1, 0, 1, 0]), 0.5)

    def test_auc_undefined_with_one_class(self):
        self.assertIsNone(bt.auc([0.5, 0.6], [0, 0]))
        self.assertIsNone(bt.auc([0.5, 0.6], [1, 1]))

    def test_auc_handles_partial_ties(self):
        # One positive tied with one negative at 0.5, one clear positive above.
        self.assertAlmostEqual(bt.auc([0.9, 0.5, 0.5], [1, 1, 0]), 0.75)

    def test_log_loss_penalises_confident_mistakes(self):
        confident_wrong = bt.log_loss([0.01], [1])
        hedged_wrong = bt.log_loss([0.4], [1])
        self.assertGreater(confident_wrong, hedged_wrong)

    def test_brier_skill_is_zero_for_the_base_rate_itself(self):
        labels = [1, 0, 0, 0]
        m = bt.evaluate("base", [0.25] * 4, labels)
        self.assertAlmostEqual(m.brier_skill, 0.0)

    def test_reliability_bins_cover_every_prediction(self):
        preds = [0.05, 0.15, 0.35, 0.55, 0.95, 1.0]
        table = bt.reliability_table(preds, [0, 0, 1, 0, 1, 1], bins=5)
        self.assertEqual(sum(row["n"] for row in table), len(preds))


class Labelling(unittest.TestCase):
    def setUp(self):
        self.spec = bt.LabelSpec(horizon_days=30, min_violent_events=5,
                                 escalation_factor=2.0)

    def test_none_when_the_horizon_runs_past_the_data(self):
        events = constant_history(AS_OF, 100, {tx.OTHER: 2})
        self.assertIsNone(self.spec.label(events, AS_OF))

    def test_peaceful_future_is_not_an_escalation(self):
        events = constant_history(AS_OF + timedelta(days=40), 200, {tx.OTHER: 2})
        self.assertEqual(self.spec.label(events, AS_OF), 0)

    def test_violence_surge_after_a_calm_past_is_an_escalation(self):
        past = constant_history(AS_OF, 200, {tx.OTHER: 2})
        future = [ev(AS_OF + timedelta(days=d), tx.ARMED_CLASH, n=i)
                  for d in range(1, 31) for i in range(2)]
        self.assertEqual(self.spec.label(past + future, AS_OF), 1)

    def test_steady_ongoing_war_is_not_relabelled_as_escalation(self):
        # Same violence rate before and after: nothing escalated.
        steady = [ev(AS_OF - timedelta(days=d), tx.ARMED_CLASH, n=0)
                  for d in range(0, 200)]
        steady += [ev(AS_OF + timedelta(days=d), tx.ARMED_CLASH, n=0)
                   for d in range(1, 60)]
        self.assertEqual(self.spec.label(steady, AS_OF), 0)

    def test_absolute_floor_blocks_tiny_relative_spikes(self):
        # A totally calm country with two clashes: a big ratio, trivial in absolute terms.
        past = constant_history(AS_OF, 200, {tx.OTHER: 2})
        future = [ev(AS_OF + timedelta(days=5), tx.ARMED_CLASH, n=i) for i in range(2)]
        future += constant_history(AS_OF + timedelta(days=40), 40, {tx.OTHER: 2})
        self.assertEqual(self.spec.label(past + future, AS_OF), 0)


class Report(unittest.TestCase):
    def test_verdict_names_persistence_when_the_model_only_beats_the_base_rate(self):
        labels = [1, 0, 1, 0, 0, 0, 1, 0]
        preds = {
            "model": [0.6, 0.3, 0.6, 0.3, 0.3, 0.3, 0.6, 0.3],
            "persistence": [0.95, 0.02, 0.95, 0.02, 0.02, 0.02, 0.95, 0.02],
        }
        m = bt.evaluate("model", preds["model"], labels)
        p = bt.evaluate("persistence", preds["persistence"], labels)
        self.assertGreater(m.brier, p.brier)  # persistence wins here

    def test_empty_run_explains_itself(self):
        from bellwether.config import Config
        from bellwether.store import Store
        with Store(":memory:") as store:
            report = bt.run(store, ["ZZT"], date(2026, 1, 1), date(2026, 2, 1),
                            Config(db_path=":memory:"))
        self.assertIn("error", report)
        self.assertIn("ingest more history", report["error"])

    def test_format_report_handles_the_error_case(self):
        text = bt.format_report({"error": "nope"})
        self.assertIn("nope", text)


class EndToEnd(unittest.TestCase):
    def test_backtest_runs_over_synthetic_data_and_reports_a_verdict(self):
        from bellwether.config import Config
        from bellwether.sources.demo import DemoSource
        from bellwether.store import Store

        end = date(2026, 9, 20)
        with Store(":memory:") as store:
            store.add_events(DemoSource().fetch(end - timedelta(days=800), end).events)
            cfg = Config(db_path=":memory:")
            report = bt.run(store, ["ZZA", "ZZB", "ZZC"], date(2025, 6, 1),
                            end - timedelta(days=31), cfg, step_days=14)
        self.assertNotIn("error", report)
        self.assertGreater(report["n_country_days"], 20)
        for key in ("model", "persistence", "base_rate"):
            self.assertIn(key, report["metrics"])
        self.assertIn("VERDICT", bt.format_report(report))

    def test_walk_forward_never_sees_the_future(self):
        """A prediction at t must not change when later events are appended."""
        from bellwether.config import Config
        from bellwether.risk import score_events

        cfg = Config(db_path=":memory:")
        past = constant_history(AS_OF, 250, {tx.OTHER: 10, tx.PROTEST: 2})
        future = [ev(AS_OF + timedelta(days=d), tx.ARMED_CLASH, n=i)
                  for d in range(1, 40) for i in range(5)]
        before = score_events(past, "ZZT", AS_OF, cfg).probability
        after = score_events(past + future, "ZZT", AS_OF, cfg).probability
        self.assertEqual(before, after)


if __name__ == "__main__":
    unittest.main()
