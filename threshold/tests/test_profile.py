import unittest
from datetime import date

from threshold.profile import (
    ATTR_RELIGION, STATUS_CITIZEN_BIRTH, STATUS_PERMANENT_RESIDENT,
    STATUS_PROTECTION, STATUS_UNDOCUMENTED, Household, Person, TravelDocument,
    example_household,
)

TODAY = date(2026, 9, 20)


class Statuses(unittest.TestCase):
    def test_protection_ordering_matches_reality(self):
        self.assertGreater(STATUS_PROTECTION["citizen_birth"],
                           STATUS_PROTECTION["citizen_naturalized"])
        self.assertGreater(STATUS_PROTECTION["citizen_naturalized"],
                           STATUS_PROTECTION["permanent_resident"])
        self.assertGreater(STATUS_PROTECTION["permanent_resident"],
                           STATUS_PROTECTION["undocumented"])
        self.assertEqual(STATUS_PROTECTION["stateless"], 0.0)

    def test_unknown_status_is_rejected(self):
        with self.assertRaises(ValueError):
            Person(label="x", status="honorary_citizen")

    def test_unknown_attribute_axis_is_rejected(self):
        with self.assertRaises(ValueError):
            Person(label="x", attributes={"favourite_colour": ["blue"]})


class Documents(unittest.TestCase):
    def test_expired_document_is_not_usable(self):
        doc = TravelDocument("CAN", expires=date(2026, 1, 1))
        self.assertFalse(doc.usable_on(TODAY))

    def test_document_not_in_hand_is_not_usable(self):
        self.assertFalse(TravelDocument("CAN", in_hand=False).usable_on(TODAY))

    def test_document_with_no_expiry_is_usable(self):
        self.assertTrue(TravelDocument("CAN").usable_on(TODAY))

    def test_months_of_validity(self):
        doc = TravelDocument("CAN", expires=date(2027, 9, 20))
        self.assertEqual(doc.months_of_validity(TODAY), 12)


class Exposure(unittest.TestCase):
    def test_categories_are_flat_tokens(self):
        p = Person(label="a", status=STATUS_PERMANENT_RESIDENT,
                   attributes={ATTR_RELIGION: ["Northern"]})
        self.assertEqual(p.categories(),
                         {"status:permanent_resident", "religion:northern"})

    def test_exit_options_exclude_expired(self):
        p = Person(label="a", documents=[
            TravelDocument("CAN"), TravelDocument("USA", expires=date(2020, 1, 1))])
        self.assertEqual(p.exit_options(TODAY), ["CAN"])


class HouseholdLogic(unittest.TestCase):
    def setUp(self):
        self.h = example_household()

    def test_detects_mixed_status(self):
        self.assertTrue(self.h.is_mixed_status)

    def test_most_exposed_is_the_least_protected(self):
        self.assertEqual(self.h.most_exposed().label, "adult-2")

    def test_no_shared_destination_when_one_member_cannot_enter(self):
        # The whole point of the mixed-status case: the family has no country
        # it can enter together, even though one member holds two passports.
        self.assertEqual(self.h.shared_destinations(TODAY), [])

    def test_shared_destination_when_everyone_can_enter(self):
        h = Household(people=[
            Person(label="a", documents=[TravelDocument("CAN")]),
            Person(label="b", documents=[TravelDocument("CAN"), TravelDocument("USA")]),
        ])
        self.assertEqual(h.shared_destinations(TODAY), ["CAN"])

    def test_member_with_no_usable_document_is_flagged(self):
        h = Household(people=[
            Person(label="a", documents=[TravelDocument("USA", expires=date(2020, 1, 1))])])
        self.assertEqual([p.label for p in h.without_exit_option(TODAY)], ["a"])

    def test_expiring_documents_sorted_by_urgency(self):
        h = Household(people=[
            Person(label="a", documents=[TravelDocument("USA", expires=date(2027, 6, 1))]),
            Person(label="b", documents=[TravelDocument("USA", expires=date(2026, 11, 1))]),
        ])
        self.assertEqual([lbl for lbl, _ in h.expiring_documents(TODAY)], ["b", "a"])

    def test_empty_household_does_not_crash(self):
        h = Household()
        self.assertIsNone(h.most_exposed())
        self.assertEqual(h.shared_destinations(TODAY), [])

    def test_round_trips_through_json(self):
        import json
        restored = Household.from_dict(json.loads(json.dumps(self.h.to_dict())))
        self.assertEqual(restored.to_dict(), self.h.to_dict())


if __name__ == "__main__":
    unittest.main()
