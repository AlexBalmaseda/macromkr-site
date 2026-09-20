import unittest
from datetime import date, timedelta

from bellwether import taxonomy as tx
from bellwether.store import Store, day_range
from tests.helpers import ev


class Persistence(unittest.TestCase):
    def setUp(self):
        self.store = Store(":memory:")

    def tearDown(self):
        self.store.close()

    def test_insert_and_read_back(self):
        e = ev(date(2026, 9, 1), tx.PROTEST, country="SDN", fatalities=3,
               admin1="Khartoum", headline="March in the capital")
        self.assertEqual(self.store.add_events([e]), 1)
        got = self.store.events_between("SDN", date(2026, 8, 1), date(2026, 10, 1))
        self.assertEqual(len(got), 1)
        self.assertEqual(got[0].headline, "March in the capital")
        self.assertEqual(got[0].fatalities, 3)
        self.assertEqual(got[0].admin1, "Khartoum")

    def test_reingesting_the_same_events_is_a_no_op(self):
        events = [ev(date(2026, 9, 1), tx.PROTEST, n=i) for i in range(5)]
        self.assertEqual(self.store.add_events(events), 5)
        self.assertEqual(self.store.add_events(events), 0)
        self.assertEqual(self.store.total_events(), 5)

    def test_same_id_from_different_sources_is_kept_separately(self):
        a = ev(date(2026, 9, 1), tx.PROTEST)
        b = type(a)(**{**a.__dict__, "source": "other"})
        self.assertEqual(self.store.add_events([a, b]), 2)

    def test_date_bounds_are_inclusive(self):
        for d in (date(2026, 9, 1), date(2026, 9, 5), date(2026, 9, 10)):
            self.store.add_events([ev(d, tx.PROTEST)])
        got = self.store.events_between("ZZT", date(2026, 9, 1), date(2026, 9, 10))
        self.assertEqual(len(got), 3)
        narrow = self.store.events_between("ZZT", date(2026, 9, 2), date(2026, 9, 9))
        self.assertEqual(len(narrow), 1)

    def test_empty_insert_is_safe(self):
        self.assertEqual(self.store.add_events([]), 0)

    def test_date_range_on_an_empty_store(self):
        self.assertEqual(self.store.date_range(), (None, None))


class Aggregates(unittest.TestCase):
    def setUp(self):
        self.store = Store(":memory:")
        for i in range(10):
            self.store.add_events([ev(date(2026, 9, 1), tx.PROTEST, country="AAA", n=i)])
        for i in range(3):
            self.store.add_events([ev(date(2026, 9, 2), tx.PROTEST, country="BBB", n=i)])

    def tearDown(self):
        self.store.close()

    def test_countries_respects_the_minimum(self):
        self.assertEqual(self.store.countries(min_events=1), ["AAA", "BBB"])
        self.assertEqual(self.store.countries(min_events=5), ["AAA"])

    def test_daily_counts(self):
        counts = self.store.daily_counts("AAA", date(2026, 8, 1), date(2026, 10, 1))
        self.assertEqual(counts, {date(2026, 9, 1): 10})

    def test_sources_for(self):
        self.assertEqual(
            self.store.sources_for("AAA", date(2026, 9, 1), date(2026, 9, 1)), ["test"])


class Assessments(unittest.TestCase):
    def test_saving_an_assessment_is_idempotent_per_day(self):
        from bellwether.config import Config
        from bellwether.risk import score_events
        store = Store(":memory:")
        cfg = Config(db_path=":memory:")
        a = score_events([ev(date(2026, 9, 1), tx.PROTEST)], "ZZT", date(2026, 9, 20), cfg)
        store.save_assessment(a)
        store.save_assessment(a)
        history = store.assessment_history("ZZT")
        self.assertEqual(len(history), 1)
        self.assertEqual(history[0]["country"], "ZZT")
        store.close()


class Helpers(unittest.TestCase):
    def test_day_range_is_inclusive(self):
        days = list(day_range(date(2026, 9, 1), date(2026, 9, 4)))
        self.assertEqual(len(days), 4)
        self.assertEqual(days[-1], date(2026, 9, 4))

    def test_day_range_of_a_single_day(self):
        self.assertEqual(list(day_range(date(2026, 9, 1), date(2026, 9, 1))),
                         [date(2026, 9, 1)])


if __name__ == "__main__":
    unittest.main()
