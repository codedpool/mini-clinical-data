# Data rules

What the pipeline does with messy rows, why, and how many rows each rule affected in the supplied
data. The rules live in `src/clinical_platform/rules/quality_rules.yaml`, and every run writes fresh
counts to `out/steward/quality_report.json`. Anywhere else, a rule that affected 1 to 9 rows says "under
10", because some rules count the very patients who share a rare trait.

## Every row, accounted for

| File | Read | Kept | Rejected | Exact repeats | Withheld |
|---|--:|--:|--:|--:|--:|
| patients.csv | 3,539 | 3,539 | 0 | 0 | 0 |
| conditions.csv | 35,874 | 35,874 | 0 | 0 | 0 |
| medications.csv | 371,210 | 371,210 | 0 | 0 | 0 |
| observations.csv | 1,480,409 | 1,477,016 | 0 | 1,249 | 2,144 |

## Rules

One row can be affected by several "changed" or "flagged" rules, but is removed only once.

| Rule | Action | Rows | Why |
|---|---|--:|---|
| malformed row | rejected | 0 | The row has too few or too many columns, or unreadable characters, so no field can be trusted. |
| exact duplicate | duplicate removed | 1,249 | Every column matches an earlier row, so it adds no information. |
| missing key field | rejected | 0 | Without a patient, date or code the record cannot be placed. |
| impossible date | rejected | 0 | The date is not a real calendar date in YYYY-MM-DD form (for example 30 February). We do not guess. |
| date out of range | rejected | 0 | The date is in the future or before 1900. |
| unknown patient | rejected | 0 | No row in patients.csv has this ID. |
| patient was rejected | rejected | 0 | The patient exists, but their own row was rejected, so age and identity are unreliable. |
| before birth | rejected | 0 | Nothing can be diagnosed, prescribed or measured before birth. |
| after death | flagged | 2,206 | Often legitimate (a cause of death is recorded later), so it is kept and marked. |
| stop date unreadable | changed | 0 | The stop date is not a real date. The start is still useful, so only the stop is blanked. |
| stop before start | changed | 70 | The stop contradicts the start. Queries rely on the start, so only the stop is blanked. |
| conflicting patient rows | rejected | 0 | Two different rows claim the same patient ID and we cannot tell which is true, so both go. |
| death date unusable | changed | 0 | The death date is unreadable, in the future or before birth, so it is blanked. |
| rare race grouped | changed | under 10 | Fewer than 10 patients share this race, which would single them out. Published as "other". |
| birth date hidden 90 plus | changed | 521 | Very old patients are easy to recognise, so their birth date is blanked and ages stop at 90. |
| near repeat prescription | flagged | 8,548 | Same patient, drug and start, but another column differs. Possibly two real prescriptions. |
| drug name unmapped | flagged | 0 | The code is not in drugs.csv and no generic name could be read from the description. |
| drug name from description | flagged | 0 | The code is not in drugs.csv, so the generic name was read from the description. |
| blank result | rejected | 0 | A result without a value says nothing. |
| value not numeric | rejected | 0 | This test needs a number and the value is not one. |
| missing unit | rejected | 0 | A number without its unit cannot be interpreted safely. |
| unit not convertible | rejected | 0 | We have no safe conversion from this unit to the test's standard unit. |
| value implausible | rejected | 0 | The value is impossible in its stated unit. It is probably in another unit, but we do not guess. |
| unit spelling | changed | 16,504 | Same unit written differently. The number is unchanged. |
| unit converted | changed | 12,773 | Converted to the test's standard unit with a published formula. |
| unit label corrected | changed | 25,546 | The label contradicts the value (globulin and total protein have g/L and g/dL swapped). |
| unlisted lab test | flagged | 0 | The test is not in labs.yaml, so its most common unit became the standard. |
| conflicting same time | flagged | 3,694 | Same patient, test and time with different values. Both are kept; neither is provably wrong. |
| waveform withheld | withheld | 2,144 | Long signal recordings (ECG) can act like a fingerprint and answer no count query. |
| rare text masked | changed | 89 | Fewer than 10 patients share this text result. No count could be released for it anyway. |

## Standards

- **Dates** are calendar dates, `YYYY-MM-DD`, exactly as written. No time zone conversion.
- **Drugs** use generic ingredient names from `rules/drugs.csv`. Combination products list every
  ingredient, so any product containing metformin counts as metformin.
- **Labs** have one unit per LOINC code, listed in `rules/labs.yaml`. HbA1c in mmol/mol becomes % with
  `0.09148 x value + 2.152`.
- **Blanks:** a blank stop date means ongoing. A blank unit is normal for text results and a reason to
  reject a number. The word `null` in the unit column is treated as blank.
- **Patients** are matched on `Id` only. Seven patients share an SSN with someone else.
