import unittest

from bellwether import taxonomy as tx


class CameoCategories(unittest.TestCase):
    def test_specific_code_wins_over_root(self):
        self.assertEqual(tx.cameo_category("1451"), tx.RIOT)      # via 145
        self.assertEqual(tx.cameo_category("1411"), tx.PROTEST)   # via root 14

    def test_unlisted_subcode_falls_back_to_root(self):
        self.assertEqual(tx.cameo_category("1999"), tx.ARMED_CLASH)
        self.assertEqual(tx.cameo_category("1899"), tx.ATTACK_ON_CIVILIANS)

    def test_repression_subcodes(self):
        self.assertEqual(tx.cameo_category("1721"), tx.EMERGENCY_MEASURE)
        self.assertEqual(tx.cameo_category("173"), tx.ARREST_DETENTION)
        self.assertEqual(tx.cameo_category("175"), tx.STATE_REPRESSION)

    def test_unknown_code_is_other(self):
        self.assertEqual(tx.cameo_category("99"), tx.OTHER)
        self.assertEqual(tx.cameo_category(""), tx.OTHER)

    def test_every_mapped_category_is_canonical(self):
        for value in tx.CAMEO_TO_CATEGORY.values():
            self.assertIn(value, tx.CATEGORIES)
        for value in tx.ACLED_TO_CATEGORY.values():
            self.assertIn(value, tx.CATEGORIES)
        for value in tx.ACLED_SUB_TO_CATEGORY.values():
            self.assertIn(value, tx.CATEGORIES)


class KeywordOverride(unittest.TestCase):
    def test_coup_promoted_from_verbal_code(self):
        self.assertEqual(
            tx.cameo_category("0110", "Generals announce military takeover"),
            tx.COUP_MUTINY)

    def test_violence_is_never_downgraded_by_keywords(self):
        # A clash reported in an article about a curfew is still a clash.
        self.assertEqual(
            tx.cameo_category("193", "Curfew imposed as fighting spreads"),
            tx.ARMED_CLASH)

    def test_emergency_only_promotes_weak_categories(self):
        self.assertEqual(
            tx.cameo_category("0110", "Governor declares state of emergency"),
            tx.EMERGENCY_MEASURE)
        # Arrests are already specific; a curfew mention must not overwrite them.
        self.assertEqual(
            tx.cameo_category("173", "Curfew announced after arrests"),
            tx.ARREST_DETENTION)


class Actors(unittest.TestCase):
    def test_role_codes(self):
        self.assertEqual(tx.cameo_actor("UKRCOP", "COP", "UKR", "UKR"), tx.STATE_SECURITY)
        self.assertEqual(tx.cameo_actor("UKROPP", "OPP", "UKR", "UKR"), tx.OPPOSITION)
        self.assertEqual(tx.cameo_actor("UKRREB", "REB", "UKR", "UKR"), tx.REBEL)

    def test_foreign_state_actor_is_external(self):
        self.assertEqual(tx.cameo_actor("RUSMIL", "MIL", "RUS", "UKR"), tx.EXTERNAL_STATE)

    def test_role_recovered_from_actor_code_when_type_missing(self):
        self.assertEqual(tx.cameo_actor("UKRMIL", "", "UKR", "UKR"), tx.STATE_SECURITY)

    def test_unknown_is_unknown(self):
        self.assertEqual(tx.cameo_actor("", "", "", ""), tx.UNKNOWN)


class Acled(unittest.TestCase):
    def test_sub_event_beats_event_type(self):
        self.assertEqual(
            tx.acled_category("Riots", "Excessive force against protesters"),
            tx.STATE_REPRESSION)

    def test_case_insensitive(self):
        self.assertEqual(tx.acled_category("BATTLES", ""), tx.ARMED_CLASH)

    def test_unknown_is_other(self):
        self.assertEqual(tx.acled_category("Nonsense", "Nonsense"), tx.OTHER)


if __name__ == "__main__":
    unittest.main()
