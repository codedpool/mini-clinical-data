# AI log

An AI coding assistant did most of the typing on this project: it profiled the data, drafted the
plan, and wrote the code, tests and documents. A person chose the direction, approved the plan and
is responsible for the result.

## What it got wrong, and what changed

| What happened | How it was found | What changed |
|---|---|---|
| Its data profile caught the mislabelled globulin unit but missed the matching error in total protein | Listing every test's value range before writing the unit rules: 80 g/dL is impossible | Both are corrected and tested |
| It planned to put each patient's made-up ID in the row log | Review: a line number next to a made-up ID links it straight back to the raw file | The log has line numbers only |
| It planned to refuse a count if it differed by 1 to 9 patients "in either direction" | Thinking through two large, unrelated groups, which would be refused for no reason | The guard now looks at the total number of patients that differ |
| The pipeline crashed when a folder had no usable patients | A test for messy files | Fixed, with its own test |
| It wrote SQL that this DuckDB version does not support, twice | Running it | Rewritten |
| Its leak scan reported a leaked patient ID under the wrong name | The test that plants leaks on purpose | Fixed |
| Log entries called privacy changes "repaired" | Looking at the demo screen | Renamed to "changed" |

## What was rejected

- **Reporting how the answer moves when the definition changes.** It is useful for science, but the
  differences between those counts are themselves small groups of patients. This led to the
  differencing guard.
- **Trusting unit labels** and converting them all by formula, which would have made 12,773 results
  ten times too small.
- **Removing repeats by patient, time and code.** One code is used for both the appearance and the
  odor of urine, so real results would have been lost.
- **An AI model for cleaning or for writing queries.** Results must be repeatable and explainable.
- **HTMX for the demo screen.** A few lines of plain JavaScript were enough.

## How its work was checked

- The answer was recalculated separately, and the two sets of patients compared, not just the totals.
- Three more questions were compared with hand-written SQL on the raw files. All three matched.
- Five bugs were planted on purpose, such as counting same-day tests. The tests caught all five, and
  an unchanged copy passed.
- 28 bad inputs and hostile queries run with every change.
