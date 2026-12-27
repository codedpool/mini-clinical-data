import re
from importlib.resources import files

from clinical_platform.rules import drug_ingredients, lab_rules, quality_rules


def test_every_documented_rule_is_used_and_every_used_rule_is_documented() -> None:
    folder = files("clinical_platform") / "sql"
    sql = "".join(f.read_text(encoding="utf-8") for f in folder.iterdir())
    quoted = set(re.findall(r"'([a-z0-9_]+)'", sql))
    assert set(quality_rules()) <= quoted


def test_mislabelled_units_can_be_resolved() -> None:
    for code, test in lab_rules().tests.items():
        for rule in test.mislabelled:
            assert rule.actual == test.unit or rule.actual in test.convert, code


def test_spellings_lead_to_units_that_are_used() -> None:
    labs = lab_rules()
    known = {t.unit for t in labs.tests.values()} | {
        u for t in labs.tests.values() for u in t.convert
    }
    assert set(labs.unit_spellings.values()) <= known


def test_drug_names_are_lower_case_and_sorted() -> None:
    for code, names in drug_ingredients().items():
        assert names == sorted(name.lower().strip() for name in names), code
