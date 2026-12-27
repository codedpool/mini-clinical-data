# AI log

**What I used AI for.** Profiling the data, drafting the plan, writing code, tests and documents, and
making the demo video. I set the direction, approved the plan and decided what to keep.

**What I changed**

- Sent the first demo page back. I wanted to watch the real pipeline run, on a better stack than
  plain HTML.
- Had the refusal screen redone. It went dark without a clear reason; now the released answer stays
  lit beside the refused one.
- Made the 3D tube do real work: it pours out the patients and locks on a refusal.
- Asked for a full bug check after everything looked finished. It found the last two mistakes below.

**What it got wrong**

- Caught the wrong unit label on globulin but missed the same error in total protein.
- Planned a row log that would have linked made-up IDs back to the raw files.
- Let one blank `TYPE` cell stop the whole run.
- Wrote a leak scan that skipped files with lower-case column headers.

All four are fixed, and the code fixes have tests.

**What was rejected**

- Converting units by their labels alone, which would have made 12,773 results ten times too small.
- Removing repeats by patient, time and code, which would have lost real results.
- An AI model inside the pipeline. The same input must always give the same answer.
