import unittest

from threshold.readiness import (
    DEFAULT_WINDOW_DAYS, STAGE_BASELINE, STAGE_MOVE, STAGE_PREPARE, ExitPlan,
    PlanError, Step, assess, critical_path, default_plan, stage_reached,
)


class CriticalPath(unittest.TestCase):
    def test_independent_steps_run_in_parallel(self):
        """The answer is the longest chain, not the sum — work happens at once."""
        steps = [Step("a", "a", 30), Step("b", "b", 45), Step("c", "c", 10)]
        days, path = critical_path(steps)
        self.assertEqual(days, 45)
        self.assertEqual([s.id for s in path], ["b"])

    def test_dependencies_add_up(self):
        steps = [Step("a", "a", 30), Step("b", "b", 45, depends_on=["a"])]
        days, path = critical_path(steps)
        self.assertEqual(days, 75)
        self.assertEqual([s.id for s in path], ["a", "b"])

    def test_completed_steps_cost_nothing_but_still_satisfy_dependencies(self):
        steps = [Step("a", "a", 30, done=True), Step("b", "b", 45, depends_on=["a"])]
        days, path = critical_path(steps)
        self.assertEqual(days, 45)
        self.assertEqual([s.id for s in path], ["b"])

    def test_finishing_the_bottleneck_shortens_the_path(self):
        steps = [Step("a", "a", 200), Step("b", "b", 30)]
        before, _ = critical_path(steps)
        steps[0].done = True
        after, _ = critical_path(steps)
        self.assertEqual((before, after), (200, 30))

    def test_diamond_dependencies_take_the_longer_branch(self):
        steps = [
            Step("start", "s", 10),
            Step("left", "l", 20, depends_on=["start"]),
            Step("right", "r", 60, depends_on=["start"]),
            Step("end", "e", 5, depends_on=["left", "right"]),
        ]
        days, path = critical_path(steps)
        self.assertEqual(days, 75)
        self.assertEqual([s.id for s in path], ["start", "right", "end"])

    def test_circular_dependencies_are_reported(self):
        steps = [Step("a", "a", 1, depends_on=["b"]), Step("b", "b", 1, depends_on=["a"])]
        with self.assertRaises(PlanError) as ctx:
            critical_path(steps)
        self.assertIn("Circular", str(ctx.exception))

    def test_unknown_dependency_is_reported(self):
        with self.assertRaises(PlanError) as ctx:
            critical_path([Step("a", "a", 1, depends_on=["ghost"])])
        self.assertIn("ghost", str(ctx.exception))

    def test_empty_plan_is_zero_days(self):
        self.assertEqual(critical_path([]), (0, []))

    def test_all_done_is_zero_days(self):
        days, path = critical_path([Step("a", "a", 90, done=True)])
        self.assertEqual((days, path), (0, []))


class Stages(unittest.TestCase):
    def test_no_stage_reached_until_baseline_is_complete(self):
        steps = [Step("a", "a", 1, stage=STAGE_BASELINE),
                 Step("b", "b", 1, stage=STAGE_BASELINE, done=True)]
        self.assertEqual(stage_reached(steps), -1)

    def test_baseline_reached_when_all_its_steps_are_done(self):
        steps = [Step("a", "a", 1, stage=STAGE_BASELINE, done=True),
                 Step("b", "b", 1, stage=STAGE_PREPARE)]
        self.assertEqual(stage_reached(steps), STAGE_BASELINE)

    def test_stages_do_not_skip(self):
        steps = [Step("a", "a", 1, stage=STAGE_BASELINE),
                 Step("b", "b", 1, stage=STAGE_MOVE, done=True)]
        self.assertEqual(stage_reached(steps), -1)


class Gap(unittest.TestCase):
    def setUp(self):
        self.plan = ExitPlan(destination="CAN", steps=[Step("a", "a", 300)])

    def test_behind_when_the_path_exceeds_the_assumed_window(self):
        r = assess(self.plan, exit_pressure=3.0)     # window 120
        self.assertTrue(r.behind)
        self.assertEqual(r.gap, 300 - DEFAULT_WINDOW_DAYS[3])

    def test_margin_when_the_window_is_wide(self):
        r = assess(self.plan, exit_pressure=0.0)     # window 1825
        self.assertFalse(r.behind)
        self.assertLess(r.gap, 0)

    def test_rising_exit_pressure_narrows_the_window(self):
        windows = [assess(self.plan, p).window_days for p in (0, 1, 2, 3, 4)]
        self.assertEqual(windows, sorted(windows, reverse=True))

    def test_pressure_is_rounded_and_clamped(self):
        self.assertEqual(assess(self.plan, 99.0).window_days, DEFAULT_WINDOW_DAYS[4])
        self.assertEqual(assess(self.plan, -5.0).window_days, DEFAULT_WINDOW_DAYS[0])

    def test_owners_on_the_path_are_reported(self):
        plan = ExitPlan(steps=[Step("a", "a", 10, owner="adult-1"),
                               Step("b", "b", 200, owner="adult-2")])
        self.assertEqual(assess(plan, 2.0).owners_on_path, ["adult-2"])


class DefaultPlan(unittest.TestCase):
    def setUp(self):
        self.plan = default_plan("CAN", most_exposed="adult-2")

    def test_it_is_a_valid_graph(self):
        days, path = critical_path(self.plan.steps)
        self.assertGreater(days, 0)
        self.assertTrue(path)

    def test_the_application_is_on_the_critical_path(self):
        _, path = critical_path(self.plan.steps)
        self.assertIn("application", [s.id for s in path])

    def test_the_most_exposed_member_owns_the_bottleneck(self):
        _, path = critical_path(self.plan.steps)
        self.assertIn("adult-2", [s.owner for s in path])

    def test_it_warns_that_the_durations_are_placeholders(self):
        self.assertIn("PLACEHOLDER", self.plan.note)

    def test_round_trips_through_json(self):
        import json
        restored = ExitPlan.from_dict(json.loads(json.dumps(self.plan.to_dict())))
        self.assertEqual(restored.to_dict(), self.plan.to_dict())


if __name__ == "__main__":
    unittest.main()
