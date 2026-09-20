import unittest
from datetime import date

from threshold import indicators as ind
from threshold.classify import (
    RuleSet, Rule, apply_rule, classify, infer_categories, severity_for,
)
from threshold.models import (
    KIND_ENACTED, KIND_OPERATION, KIND_PROPOSAL, KIND_STATEMENT, Document,
)

RULES = RuleSet.load()


def doc(title, summary="", kind=KIND_ENACTED, jurisdiction="USA"):
    return Document(source="t", doc_id="1", published=date(2026, 9, 1), title=title,
                    summary=summary, kind=kind, jurisdiction=jurisdiction)


class RuleSetIntegrity(unittest.TestCase):
    def test_every_rule_names_a_real_indicator(self):
        for rule in RULES.rules:
            self.assertIn(rule.indicator, ind.KEYS)

    def test_every_indicator_has_at_least_one_rule(self):
        covered = {r.indicator for r in RULES.rules}
        self.assertEqual(set(ind.KEYS) - covered, set(),
                         "an indicator with no rule can never fire")

    def test_rule_ids_are_unique(self):
        ids = [r.id for r in RULES.rules]
        self.assertEqual(len(ids), len(set(ids)))

    def test_a_rule_must_have_match_groups(self):
        with self.assertRaises(ValueError):
            Rule(id="x", indicator="categorization", max_severity=2, all_of=(),
                 affects=("*",), rationale="")

    def test_an_unknown_indicator_is_rejected(self):
        with self.assertRaises(KeyError):
            Rule(id="x", indicator="nonsense", max_severity=2,
                 all_of=(("a",),), affects=("*",), rationale="")


class CoOccurrence(unittest.TestCase):
    """The precision property: one concept alone must not fire a rule."""

    def test_single_concept_does_not_fire(self):
        self.assertEqual(classify(doc("Passport agency hours for the holiday period"),
                                  RULES), [])

    def test_both_concepts_fire(self):
        found = classify(doc("Revocation of passports for certain persons",
                             "The Department will revoke the passport."), RULES)
        self.assertIn("exit_restriction", {f.indicator for f in found})

    def test_none_of_suppresses_a_known_false_positive(self):
        found = classify(doc("Passport fee schedule adjustment",
                             "Routine processing; revoke of prior fee notice."), RULES)
        self.assertNotIn("exit_restriction", {f.indicator for f in found})

    def test_emergency_rule_ignores_natural_disasters(self):
        found = classify(doc("President declares a national emergency",
                             "Following the hurricane and flood damage."), RULES)
        self.assertNotIn("due_process", {f.indicator for f in found})

    def test_word_boundaries_prevent_substring_matches(self):
        # "alienate" must not match "alien"; "invasive" must not match "invasion".
        found = classify(doc("Report on invasive species control",
                             "Measures that may alienate stakeholders."), RULES)
        self.assertEqual(found, [])


class SeverityFromKind(unittest.TestCase):
    def test_same_words_score_lower_as_a_proposal(self):
        text = ("Establishes a registration requirement; all residents shall register "
                "and the agency will maintain a central database.")
        proposed = classify(doc("Registry bill", text, kind=KIND_PROPOSAL), RULES)
        enacted = classify(doc("Registry rule", text, kind=KIND_ENACTED), RULES)
        self.assertLess(max(f.severity for f in proposed),
                        max(f.severity for f in enacted))

    def test_operations_outrank_enactments(self):
        rule = next(r for r in RULES.rules if r.id == "local_operation")
        self.assertEqual(severity_for(doc("x", kind=KIND_OPERATION), rule),
                         ind.SEV_OPERATING)
        self.assertEqual(severity_for(doc("x", kind=KIND_ENACTED), rule),
                         ind.SEV_ENACTED)

    def test_rule_ceiling_caps_the_kind(self):
        rhetoric = next(r for r in RULES.rules if r.id == "dehumanizing_language")
        self.assertEqual(severity_for(doc("x", kind=KIND_OPERATION), rhetoric),
                         rhetoric.max_severity)

    def test_statements_are_only_ever_proposals(self):
        found = classify(doc("Minister calls migrants an infestation",
                             "The minister said the migrant arrivals were an infestation.",
                             kind=KIND_STATEMENT), RULES)
        self.assertTrue(all(f.severity <= ind.SEV_PROPOSED for f in found))


class CategoryInference(unittest.TestCase):
    def test_named_status_is_extracted(self):
        cats = infer_categories("Termination for lawful permanent resident holders",
                                RULES.category_phrases)
        self.assertIn("status:permanent_resident", cats)

    def test_axis_wildcards_are_extracted(self):
        cats = infer_categories("Guidance on national origin discrimination",
                                RULES.category_phrases)
        self.assertIn("national_origin:*", cats)

    def test_a_universal_rule_narrows_when_the_document_names_a_group(self):
        found = classify(doc("Revocation of passports of naturalized citizens",
                             "The Department will revoke the passport of any "
                             "naturalized citizen."), RULES)
        exit_finding = next(f for f in found if f.indicator == "exit_restriction")
        self.assertIn("status:citizen_naturalized", exit_finding.categories)
        self.assertNotIn("*", exit_finding.categories)

    def test_a_universal_rule_stays_universal_when_no_group_is_named(self):
        found = classify(doc("Departure levy imposed on all persons",
                             "A levy is imposed on assets on departure."), RULES)
        levy = next(f for f in found if f.rule_id == "exit_levy")
        self.assertIn("*", levy.categories)


class JurisdictionScope(unittest.TestCase):
    def test_destination_scoped_rule_ignores_home_documents(self):
        d = doc("Immigration levels cap reduced",
                "Will reduce the annual immigration levels cap.", jurisdiction="USA")
        found = classify(d, RULES, home="USA", destination="CAN")
        self.assertNotIn("destination_tightening", {f.rule_id for f in found})

    def test_destination_scoped_rule_fires_on_destination_documents(self):
        d = doc("Immigration levels cap reduced",
                "Will reduce the annual immigration levels cap.", jurisdiction="CAN")
        found = classify(d, RULES, home="USA", destination="CAN")
        self.assertIn("destination_tightening", {f.rule_id for f in found})

    def test_documents_with_no_jurisdiction_are_never_filtered_out(self):
        d = doc("Immigration levels cap reduced",
                "Will reduce the annual immigration levels cap.", jurisdiction="")
        found = classify(d, RULES, home="USA", destination="CAN")
        self.assertIn("destination_tightening", {f.rule_id for f in found})


class Rationale(unittest.TestCase):
    def test_a_finding_says_which_phrases_matched(self):
        found = classify(doc("Revocation of citizenship obtained by naturalization",
                             "Establishes revocation of citizenship review."), RULES)
        f = next(x for x in found if x.indicator == "status_revocation")
        self.assertIn("Matched:", f.rationale)
        self.assertIn("revocation of citizenship", f.rationale)


if __name__ == "__main__":
    unittest.main()
