# Demo script (about 3 minutes)

Before recording: run the pipeline and `clinical attack --out out` once, so that the demo screen has
everything. Each new pipeline run clears the saved attack results, so keep `--out out` when you run the
attacks on camera, and start `clinical serve` only after that. Keep the `private` folder off screen.

| Time | Show | Say |
|---|---|---|
| 0:00 | The research question | Four files, 1.9 million rows, and one question that must be answered without exposing anyone. |
| 0:20 | `uv run clinical run --data <folder>` | One command cleans the data, removes identities, scans for leaks and answers: 66 patients. |
| 0:50 | The row table in the terminal | Every row is kept, or removed with a reason. If one goes missing, the run stops. |
| 1:10 | `uv run clinical verify --data <folder>` | A second program that shares no code finds the same 66 people. |
| 1:30 | `uv run clinical attack --out out` | 28 attacks: wrong units, 30 February, an unknown patient, a name hidden in a text field. |
| 2:00 | Demo screen, then "Try to cheat" | Both counts would pass the under-10 rule. Subtracting them would expose a handful of people, so the second is refused. |
| 2:30 | Data quality section | The source had two protein units swapped. Trusting the labels would have made the values wrong. |
| 2:50 | Closing | Limits: three or more queries can still combine. Next steps are query budgets and random noise. |

## Final call practice

- **New question:** copy a file from `studies/examples`, change the codes, run `clinical ask`. Find
  codes on the demo screen or at `/v1/catalog`.
- **Small change:** likely ones are the minimum count (`MIN_COUNT` in `query/guard.py`), a new unit
  (`rules/labs.yaml`), a new drug code (`rules/drugs.csv`) or a new column (`sql/06_publish.sql`,
  then the column list in `tests/integration/test_pipeline.py`).
- **If a new question is refused:** an earlier answer was probably too close to it. That is the guard
  working. For a clean rehearsal, add `--private rehearsal` to start an empty ledger.
