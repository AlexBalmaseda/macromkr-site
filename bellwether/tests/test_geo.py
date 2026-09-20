import unittest

from bellwether import geo


class FipsTable(unittest.TestCase):
    def test_all_values_are_well_formed_iso3(self):
        for fips, iso3 in geo.FIPS_TO_ISO3.items():
            self.assertEqual(len(fips), 2, fips)
            self.assertTrue(fips.isupper(), fips)
            self.assertEqual(len(iso3), 3, iso3)
            self.assertTrue(iso3.isalpha() and iso3.isupper(), iso3)

    def test_only_intended_duplicate_targets(self):
        # West Bank (WE) and Gaza (GZ) both normalise to PSE; nothing else may collide.
        seen: dict[str, list[str]] = {}
        for fips, iso3 in geo.FIPS_TO_ISO3.items():
            seen.setdefault(iso3, []).append(fips)
        collisions = {k: sorted(v) for k, v in seen.items() if len(v) > 1}
        self.assertEqual(collisions, {"PSE": ["GZ", "WE"]})


class Normalisation(unittest.TestCase):
    def setUp(self):
        geo.reset_unmapped()

    def test_known_fips(self):
        self.assertEqual(geo.to_iso3("UP"), "UKR")
        self.assertEqual(geo.to_iso3("us"), "USA")

    def test_iso3_passes_through(self):
        self.assertEqual(geo.to_iso3("SDN"), "SDN")

    def test_unmapped_is_preserved_and_reported(self):
        self.assertEqual(geo.to_iso3("QQ"), "FIPS:QQ")
        self.assertIn("QQ", geo.unmapped_codes())

    def test_empty_is_unk(self):
        self.assertEqual(geo.to_iso3(""), "UNK")
        self.assertEqual(geo.unmapped_codes(), [])


if __name__ == "__main__":
    unittest.main()
