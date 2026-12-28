![A sealed tube of anonymous records beside the number 66, spelled out in 66 dots, one for each patient](docs/banner.png)

# Mini Clinical Data Platform

Turns four raw patient CSV files into one clean, private dataset, and answers questions about it
with counts only. Built for Dumroo Hackathon 2026, Problem 3.

## Try it live

**https://mini-clinical-data.onrender.com**

The real data may not be uploaded, so the live site runs on 3,500 invented patients and its answer
is 875. On the supplied data the answer is **66**, as the video shows. The first visit can take about
a minute while the free server wakes up.

## Watch the demo

Two and a half minutes: the problem first, then the platform running on the full dataset.

https://github.com/user-attachments/assets/8726e480-d90a-4dfd-9a2a-aad93c09a584

## Run it

You need [uv](https://docs.astral.sh/uv/getting-started/installation/). It installs Python 3.12 and
everything else.

```
uv sync
uv run clinical run --data path/to/coherent-clinical-data-csv
```

This cleans the data, removes identities, checks for leaks and answers the research question. The
full dataset took about 20 seconds on a 16-thread laptop. Any folder with the same four files works.

No data at hand? Make some invented patients:

```
uv run clinical sample --out sample-data
uv run clinical run --data sample-data --out out-sample
```

## Check it

| Command | What it does |
|---|---|
| `uv run clinical verify --data <folder>` | Recalculates the answer without the pipeline, recounts the rows, and searches all outputs for raw IDs and names |
| `uv run clinical attack --out out` | Feeds in 28 bad inputs and hostile queries and shows each response |
| `uv run clinical ask <study.yaml>` | Answers another question. Try the files in `studies/examples` |
| `uv run pytest -n auto` | Runs the tests |

## Watch it live

After one `clinical run`:

```
uv run clinical serve --data path/to/coherent-clinical-data-csv
```

Open http://127.0.0.1:8000 and press "Run the pipeline". The real pipeline runs, and every number on
the screen comes from it as it happens. You can also attack it, try to cheat it, or ask your own
question. `/results` has the full tables and `/docs` lists the API. Without `--data` everything works
except starting a run.

To run the pipeline from the terminal into the same output folder, stop `clinical serve` first.

## Ask a new question

Questions are short files, so no code changes are needed:

```yaml
title: Patients who started simvastatin at 50 or over and had LDL under 100 within a year
start_event:
  drug: {ingredient: simvastatin}
all_of:
  - lab: {code: "18262-6", unit: mg/dL, below: 100}
    when: after            # a later calendar day; also: before, on_or_after, same_day ...
    within_days: 365
age_at_start: {min: 50}
```

`any_of` and `none_of` work the same way. `pick: first` or `pick: last` judges only that result.

## What comes out

| Folder | For | Contents |
|---|---|---|
| `out/research` | The query service | `research.duckdb` and Parquet copies, with made-up IDs and shifted dates |
| `out/steward` | The data owner | `quality_report.json`, and `row_log.csv` with every rejected, removed, changed or flagged row |
| `private` | Nobody else | The secret key and the ledger of released counts. **Never share this folder** |

To reuse the same made-up IDs on another machine, set `CLINICAL_KEY` to a 64-character hex key.

## Where things are

| Path | Purpose |
|---|---|
| `src/clinical_platform/sql/` | The transformations, in the order they run |
| `src/clinical_platform/rules/` | Lab units, drug names and data quality rules, as plain files |
| `src/clinical_platform/query/` | Study format, patient matching and the privacy guard |
| `src/clinical_platform/checks/` | The independent answer and the leak scan |
| `src/clinical_platform/api/` | The API, the live event stream and the built screens (`static/`) |
| `frontend/` | The source of the screens: React, TypeScript and Three.js |
| `docs/` | [Design](docs/DESIGN.md), [data rules](docs/DATA_RULES.md), [AI log](docs/AI_LOG.md), [demo script](docs/DEMO.md) |

The built screens are included, so you only need Node.js to change them: in `frontend`, run
`npm ci`, then `npm run dev` while `clinical serve` is running, and `npm run build` when done.

Data: [Coherent Data Set](https://registry.opendata.aws/synthea-coherent-data/), MITRE,
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). All patients are synthetic. This project
has not been assessed for use with real patient data.
