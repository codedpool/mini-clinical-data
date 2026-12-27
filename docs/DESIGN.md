# Design on one page

**Answer: 66 patients.** A second calculation, in plain Python and sharing no code with the
pipeline, finds the same 66 people.

**How it works.** The CSV files load as text into a temporary DuckDB database. SQL files check and
standardize them, then copy only approved columns into a new database with made-up IDs and shifted
dates. The temporary one is deleted. Results replace the old ones only if every row is accounted for
and a leak scan finds nothing. Researchers reach the data through a service that returns counts.

**Choices that mattered**

- *Check labels against values.* 12,773 globulin results say g/L and 12,773 total protein results
  say g/dL, but the numbers only make sense the other way round. We correct the label first.
- *Remove only exact repeats (1,249).* Another 8,548 prescriptions look repeated but differ in stop
  time, visit or cost, so they are kept and flagged.
- *Never guess.* An HbA1c of 48 labelled % is rejected, even though it is probably mmol/mol.
- *Age is calculated before dates shift.* Leap years could otherwise move an 18th birthday.
- *Made-up IDs use a secret key.* Without it, nobody can hash every possible SSN to find a match.

**Our own feature: the differencing guard.** While testing how strict the "above 5.7" limit was, we
saw that two nearly identical questions both passed the under-10 rule, yet subtracting them exposed
a handful of patients. So every released count is remembered, and a new one is refused if its
patients differ from an earlier one's by 1 to 9 people. The steps shown with an answer follow the
same rule. The ledger is shared, so two people cannot combine their answers.

**Several queries that together reveal one person.** The guard stops pairs. Three or more queries
can still be combined, and a refusal is itself a small hint. For real use we would add signed-in
users with a query budget per study, approve each study in advance, limit how finely values and ages
can be split, and add calibrated random noise (differential privacy), which is the only one of these
with a mathematical guarantee.

**Limits**

- Shifted dates keep the gaps between events, so someone who knows a patient's exact history could
  still recognise it. The row-level data should stay with the data owner.
- Lifelong records can still suggest that someone is over 90, although birth dates are hidden.
- The leak scan checks an ordinary surname such as "Long" only next to a first name.
- eGFR is stored under one unit because its LOINC code defines it that way; labels varied.
- Unit rules cover the tests in this data. A new test uses its most common unit and is flagged.
- Times of day are dropped, so events on one day have no order.

**Left out, and why.** ECG recordings (2,144 rows) act like fingerprints and no count needs them.
Costs, cities and postcodes narrow people down. There is no sign-in, because a demo account would
only look like security. No AI model runs in the pipeline: the same input must give the same answer.

**AI log, in short.** An AI assistant profiled the data, drafted the plan and wrote most of the code
and tests. It first missed the total protein error, planned a log that would have linked made-up IDs
to raw rows, and wrote a leak scan that skipped folders with lower-case headers. All three were
fixed. We rejected converting units by their labels alone, removing repeats by patient, time and
code, and using an AI model inside the pipeline. The full list is in [AI_LOG.md](AI_LOG.md).
