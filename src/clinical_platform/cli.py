"""Command line: run, ask, verify, attack, serve and sample."""

import json
import os
import sys
from datetime import date, datetime
from pathlib import Path
from typing import Annotated

import typer

from clinical_platform import pipeline
from clinical_platform.attack import run_attacks, save_report
from clinical_platform.checks import independent, leaks
from clinical_platform.errors import PlatformError
from clinical_platform.privacy import Pseudonymizer, load_key
from clinical_platform.quality import QualityReport, shareable
from clinical_platform.query.service import Answer, QueryService
from clinical_platform.query.spec import load_study
from clinical_platform.sample import Sample

OFFICIAL_STUDY = Path(__file__).parents[2] / "studies" / "metformin_hba1c.yaml"

app = typer.Typer(
    add_completion=False, no_args_is_help=True, pretty_exceptions_enable=False, help=__doc__
)

Data = Annotated[Path, typer.Option("--data", help="Folder with the four CSV files.")]
Out = Annotated[Path, typer.Option("--out", help="Where the results go.")]
Private = Annotated[Path, typer.Option("--private", help="Secret key and query ledger.")]
AsOf = Annotated[
    datetime | None,
    typer.Option("--as-of", formats=["%Y-%m-%d"], help="Dates after this are impossible. [today]"),
]
StudyFile = Annotated[Path, typer.Option("--study", help="Study file to answer.")]


@app.command()
def run(
    data: Data,
    out: Out = Path("out"),
    private: Private = Path("private"),
    as_of: AsOf = None,
    study: StudyFile = OFFICIAL_STUDY,
    shift_dates: Annotated[bool, typer.Option(help="Shift each patient's dates.")] = True,
) -> None:
    """Clean and de-identify a data folder, then answer the research question."""
    question = load_study(study)
    report = pipeline.run(pipeline.RunOptions(data, out, private, _day(as_of), shift_dates))
    _print_report(report)
    service = QueryService(out, private)
    try:
        _print_answer(service.count(question))
    finally:
        service.close()


@app.command()
def ask(
    study: Annotated[Path, typer.Argument(help="Study file (YAML).")],
    out: Out = Path("out"),
    private: Private = Path("private"),
) -> None:
    """Answer another study from the finished research data."""
    question = load_study(study)
    service = QueryService(out, private)
    try:
        _print_answer(service.count(question))
    finally:
        service.close()


@app.command()
def verify(
    data: Data,
    out: Out = Path("out"),
    private: Private = Path("private"),
    as_of: AsOf = None,
) -> None:
    """Check the answer, the row counts and the privacy of a finished run."""
    service = QueryService(out, private)
    try:
        ours = service.matching_patients(load_study(OFFICIAL_STUDY))
    finally:
        service.close()
    second = independent.answer(data, _day(as_of))
    pseudonymizer = Pseudonymizer(load_key(private, out))
    theirs = {pseudonymizer.made_up_id("patient", raw) for raw in second.patients}
    report = json.loads((out / "steward" / "quality_report.json").read_text(encoding="utf-8"))
    checks = {
        "Independent calculation finds exactly the same patients": ours == theirs,
        "Independent row counts match for all four files": second.rows_read
        == {file["file"]: file["read"] for file in report["files"]},
        "Every row is kept, or removed with a reason": not any(
            file["unexplained"] for file in report["files"]
        ),
        "No raw ID, name or address in any output": not leaks.scan(data, out),
    }
    for check, passed in checks.items():
        typer.echo(f"{'PASS' if passed else 'FAIL'}  {check}")
    if not all(checks.values()):
        raise typer.Exit(1)


@app.command()
def attack(
    out: Annotated[
        Path | None, typer.Option("--out", help="Also save the results for the demo screen.")
    ] = None,
) -> None:
    """Feed the pipeline bad data and hostile queries, and show how it responds."""
    results = []
    group = ""
    for result in run_attacks(OFFICIAL_STUDY):
        results.append(result)
        if result.group != group:
            group = result.group
            typer.echo(f"\n{group}")
        typer.echo(f"  {'PASS' if result.passed else 'FAIL'}  {result.attack}")
        typer.echo(f"        {result.actual}")
        if not result.passed:
            typer.echo(f"        expected: {result.expected}")
    passed = sum(result.passed for result in results)
    typer.echo(f"\n{passed} of {len(results)} attacks handled as expected.")
    if out and (out / "steward").is_dir():
        save_report(results, out)
    if passed != len(results):
        raise typer.Exit(1)


@app.command()
def sample(
    out: Annotated[Path, typer.Option("--out", help="New folder for the invented CSV files.")],
    patients: Annotated[int, typer.Option(min=1, max=100_000)] = 200,
    seed: int = 1,
) -> None:
    """Make a small folder of invented patients, to try the pipeline without the real download."""
    if out.exists() and any(out.iterdir()):
        raise PlatformError(f"{out} is not empty.")
    people = Sample(seed)
    people.add_people(patients)
    people.save(out)
    typer.echo(f"Made {patients} invented patients in {out}")


@app.command()
def serve(
    out: Out = Path("out"),
    private: Private = Path("private"),
    data: Annotated[
        Path | None, typer.Option("--data", help="Lets the live screen run the pipeline.")
    ] = None,
    as_of: AsOf = None,
    host: str = "127.0.0.1",
    port: int = 8000,
) -> None:
    """Start the API and the live screen."""
    import uvicorn

    from clinical_platform.api.app import create_app

    options = pipeline.RunOptions(data, out, private, _day(as_of)) if data else None
    if options and not (out / "research").is_dir():
        typer.echo("No results yet, so the pipeline runs once first.")
        pipeline.run(options)
    typer.echo(f"Live screen: http://{host}:{port}   API docs: http://{host}:{port}/docs")
    uvicorn.run(
        create_app(out, private, OFFICIAL_STUDY, options),
        host=host,
        port=port,
        log_level="warning",
    )


def _day(value: datetime | None) -> date:
    return value.date() if value else date.today()


def _print_report(report: QualityReport) -> None:
    typer.echo(
        f"\n{'File':14}{'Read':>11}{'Kept':>11}{'Rejected':>10}{'Repeats':>9}{'Withheld':>10}"
    )
    for f in report.files:
        typer.echo(
            f"{f.file:14}{f.read:>11,}{f.kept:>11,}{f.rejected:>10,}"
            f"{f.duplicate_removed:>9,}{f.withheld:>10,}"
        )
    typer.echo("\nRules that affected rows (every rule is in steward/quality_report.json)")
    for rule in report.rules:
        if rule.rows:
            rows = shareable(rule.rows)
            shown = "under 10" if rows is None else f"{rows:,}"
            typer.echo(f"  {shown:>8}  {rule.name:28}{rule.action}")


def _print_answer(answer: Answer) -> None:
    typer.echo(f"\n{answer.title}\n")
    for step in answer.funnel:
        shown = "hidden" if step.patients is None else f"{step.patients:,}"
        typer.echo(f"  {shown:>8}  {step.label}")
    typer.echo(f"\nAnswer: {answer.message}")


def main() -> None:
    try:
        app()
    except PlatformError as error:
        typer.echo(f"Error: {error}", err=True)
        sys.exit(1)
    except Exception as error:
        # An unexpected message could quote patient data, so only its kind is shown.
        if os.environ.get("CLINICAL_DEBUG"):
            raise
        typer.echo(f"Unexpected problem ({type(error).__name__}). Nothing was shown.", err=True)
        sys.exit(1)
