import pytest

from clinical_platform.drugs import generic_name, read_description


@pytest.mark.parametrize(
    ("description", "expected"),
    [
        ("24 HR Metformin hydrochloride 500 MG Extended Release Oral Tablet", ["metformin"]),
        ("metformin hydrochloride 850 MG Oral Tablet", ["metformin"]),
        ("sitagliptin 50 MG / metformin hydrochloride 500 MG Tablet", ["metformin", "sitagliptin"]),
        ("NDA020800 0.3 ML Epinephrine 1 MG/ML Auto-Injector", ["epinephrine"]),
        ("1 ML Epoetin Alfa 4000 UNT/ML Injection [Epogen]", ["epoetin alfa"]),
        ("Yaz 28 Day Pack", None),
        ("Pulmozyme (Dornase Alfa)", None),
        ("", None),
    ],
)
def test_reads_generic_names_but_never_guesses_from_brands(
    description: str, expected: list[str] | None
) -> None:
    assert read_description(description) == expected


def test_known_codes_win_over_the_text() -> None:
    assert generic_name("748856", "Yaz 28 Day Pack").ingredients == [
        "drospirenone",
        "ethinyl estradiol",
    ]


def test_unknown_brand_is_reported_as_unmapped() -> None:
    assert generic_name("999999", "Brandname 28 Day Pack") == (None, "unmapped")
