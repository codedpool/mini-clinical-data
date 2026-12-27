# Demo script (about 3 minutes)

Before recording, run `uv run clinical run --data <folder>` once, then
`uv run clinical serve --data <folder>`, and open http://127.0.0.1:8000 in a full-screen browser. Keep
the `private` folder off screen.

| Time | Show | Say |
|---|---|---|
| 0:00 | The live screen, still | Four files, 1.9 million rows, and one question that must be answered without exposing anyone. |
| 0:15 | Press "Run the pipeline" | This is the real run, not a recording. Red means a name is still attached. |
| 0:30 | Bad rows drop into the dish | Every row is kept, or removed with a reason. Two protein tests had their units swapped, and we caught it by checking the values. |
| 0:45 | The label changes and the ring scans | Names become codes and dates move. If one real name is found in the output, nothing is published. |
| 1:00 | The tube pours out one dot per patient | Anyone who does not match goes back in. 66 patients are left. |
| 1:10 | Press "Attack it" | 28 attacks: wrong units, 30 February, an unknown patient, a name hidden in a text field. Red ones bounce off. |
| 1:45 | Press "Try to cheat" | Each answer is safe alone. Subtracting them would expose a handful of people, so the second is refused and the tube locks. |
| 2:10 | Terminal: `uv run clinical verify --data <folder>` | A second program that shares no code finds the same 66 people. |
| 2:35 | `/results` | Every rule, how many rows it touched, and why. |
| 2:50 | Closing | Limits: three or more queries can still combine. Next steps are query budgets and random noise. |

The run takes about 45 seconds on screen. The timeline at the bottom shows the pipeline's own times.

## Final call practice

- **New question:** copy a file from `studies/examples`, change the codes, run `clinical ask`. Find
  codes under "Ask a question" on the live screen or at `/v1/catalog`.
- **Small change:** likely ones are the minimum count (`MIN_COUNT` in `query/guard.py`), a new unit
  (`rules/labs.yaml`), a new drug code (`rules/drugs.csv`) or a new column (`sql/06_publish.sql`,
  then the column list in `tests/integration/test_pipeline.py`).
- **If a new question is refused:** an earlier answer was probably too close to it. That is the guard
  working. For a clean rehearsal, add `--private rehearsal` to start an empty ledger.
