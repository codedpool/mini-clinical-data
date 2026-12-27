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
| The quality page, the terminal and one document showed exactly how many patients share a rare race: a count under 10 | Reading the finished page, then searching for the same number elsewhere | Rule counts of 1 to 9 are hidden everywhere except the data owner's own file, with a test |
| One blank `TYPE` cell on an unlisted test stopped the whole run | Feeding it folders of random mess and comparing with the independent answer | Fixed. A small version of that check now runs with the tests |
| The leak scan skipped names and IDs if a folder's column headers were in lower case, and names in scripts such as Hindi | The same random folders, then reading the scan again | Fixed, with a test |
| The memory of released counts started again whenever the pipeline ran on a later day | Review of what identifies a dataset | It now depends only on the files and the rules |

## What the person changed

- **Asked for a real screen.** The first version was a plain page. It was sent back twice: first to
  show the pipeline running live, then to use a better stack than plain HTML.
- **Said the refusal looked broken.** The screen went dark with no clear reason. It now shows the
  released answer next to the refused one, and the lights come back.
- **Said the 3D tube did nothing.** It now pours out the patients, locks on a refusal and can be moved.
- **Asked "are you sure it is complete?"** That led to the random-folder check, which found the blank
  `TYPE` and leak scan bugs listed above.

## What was rejected

- **Reporting how the answer moves when the definition changes.** It is useful for science, but the
  differences between those counts are themselves small groups of patients. This led to the
  differencing guard.
- **Trusting unit labels** and converting them all by formula, which would have made 12,773 results
  ten times too small.
- **Removing repeats by patient, time and code.** One code is used for both the appearance and the
  odor of urine, so real results would have been lost.
- **An AI model for cleaning or for writing queries.** Results must be repeatable and explainable.
- **The first demo screen, in plain HTML and JavaScript.** It was replaced with React and Three.js,
  driven by events from the real pipeline.

## How its work was checked

- The answer was recalculated separately, and the two sets of patients compared, not just the totals.
- Three more questions were compared with hand-written SQL on the raw files. All three matched.
- Five bugs were planted on purpose, such as counting same-day tests. The tests caught all five, and
  an unchanged copy passed.
- 28 bad inputs and hostile queries run with every change.
