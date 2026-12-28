"""Makes small, entirely invented data folders with the same layout as the real one."""

import csv
import io
import random
import uuid
from collections.abc import Mapping
from datetime import date, timedelta
from pathlib import Path

INVENTED_NOTE = "INVENTED.txt"


def _columns(text: str) -> list[str]:
    return text.split(",")


HEADERS = {
    "patients": _columns(
        "Id,BIRTHDATE,DEATHDATE,SSN,DRIVERS,PASSPORT,PREFIX,FIRST,LAST,SUFFIX,MAIDEN,MARITAL,RACE,"
        "ETHNICITY,GENDER,BIRTHPLACE,ADDRESS,CITY,STATE,COUNTY,ZIP,LAT,LON,HEALTHCARE_EXPENSES,"
        "HEALTHCARE_COVERAGE"
    ),
    "conditions": _columns("START,STOP,PATIENT,ENCOUNTER,CODE,DESCRIPTION"),
    "medications": _columns(
        "START,STOP,PATIENT,PAYER,ENCOUNTER,CODE,DESCRIPTION,BASE_COST,PAYER_COVERAGE,DISPENSES,"
        "TOTALCOST,REASONCODE,REASONDESCRIPTION"
    ),
    "observations": _columns("DATE,PATIENT,ENCOUNTER,CODE,DESCRIPTION,VALUE,UNITS,TYPE"),
}

DIABETES = {"CODE": "44054006", "DESCRIPTION": "Diabetes"}
PREDIABETES = {"CODE": "15777000", "DESCRIPTION": "Prediabetes"}
METFORMIN = {
    "CODE": "860975",
    "DESCRIPTION": "24 HR Metformin hydrochloride 500 MG Extended Release Oral Tablet",
}
LISINOPRIL = {"CODE": "314076", "DESCRIPTION": "lisinopril 10 MG Oral Tablet"}
HBA1C = {
    "CODE": "4548-4",
    "DESCRIPTION": "Hemoglobin A1c/Hemoglobin.total in Blood",
    "UNITS": "%",
    "TYPE": "numeric",
}
GLOBULIN = {
    "CODE": "10834-0",
    "DESCRIPTION": "Globulin [Mass/volume] in Serum by calculation",
    "UNITS": "g/L",
    "TYPE": "numeric",
}


class Sample:
    """A data folder being built in memory. Every `add` returns the line the row will have."""

    def __init__(self, seed: int = 1) -> None:
        self._random = random.Random(seed)  # noqa: S311 - invented data, not security
        self._lines: dict[str, list[str]] = {n: [_csv_line(h)] for n, h in HEADERS.items()}

    def add(self, file: str, row: Mapping[str, object]) -> int:
        return self.add_text(file, _csv_line([str(row.get(c, "")) for c in HEADERS[file]]))

    def add_text(self, file: str, line: str) -> int:
        self._lines[file].append(line)
        return len(self._lines[file])

    def new_id(self) -> str:
        return str(uuid.UUID(int=self._random.getrandbits(128), version=4))

    def patient(self, born: date, **changes: object) -> str:
        """Add a patient whose private details are unmistakable if they ever leak."""
        number = self._random.randint(100_000, 999_999)
        row: dict[str, object] = {
            "Id": self.new_id(),
            "BIRTHDATE": born,
            "SSN": f"999-{number % 90 + 10}-{number % 9000 + 1000}",
            "DRIVERS": f"S99{number}",
            "PASSPORT": f"X{number}77X",
            "FIRST": f"Secretfirst{number}",
            "LAST": f"Secretlast{number}",
            "RACE": self._random.choice(["white", "black", "asian"]),
            "ETHNICITY": "nonhispanic",
            "GENDER": self._random.choice("FM"),
            "ADDRESS": f"{number} Hidden Street Suite {number % 97}",
            "CITY": "Boston",
            "STATE": "Massachusetts",
        }
        row |= changes
        self.add("patients", row)
        return str(row["Id"])

    def diagnosis(self, patient: str, day: object, what: Mapping[str, str], **more: object) -> int:
        row = {"START": day, "PATIENT": patient, "ENCOUNTER": self.new_id(), **what, **more}
        return self.add("conditions", row)

    def prescription(
        self, patient: str, day: object, what: Mapping[str, str], **more: object
    ) -> int:
        start = f"{day}T09:30:00Z"
        row = {"START": start, "PATIENT": patient, "PAYER": "", "ENCOUNTER": self.new_id()}
        return self.add("medications", {**row, "DISPENSES": 1, **what, **more})

    def result(
        self, patient: str, day: object, value: object, what: Mapping[str, str], **more: object
    ) -> int:
        row = {"DATE": f"{day}T10:15:00Z", "PATIENT": patient, "ENCOUNTER": self.new_id()}
        return self.add("observations", {**row, "VALUE": value, **what, **more})

    def treated_diabetic(self, born: date, started: date) -> str:
        patient = self.patient(born)
        self.diagnosis(patient, started, DIABETES)
        self.prescription(patient, started, METFORMIN)
        return patient

    def add_people(self, count: int) -> None:
        """Four equal groups: high HbA1c after metformin, normal after it, prediabetic, healthy."""
        for i in range(count):
            born = date(1940, 1, 1) + timedelta(days=self._random.randrange(14_000))
            started = date(2005, 1, 1) + timedelta(days=self._random.randrange(4_000))
            later = started + timedelta(days=self._random.randrange(30, 900))
            if i % 4 < 2:
                patient = self.treated_diabetic(born, started)
                low, high = ((60, 95), (40, 56))[i % 4]
                self.result(patient, later, self._random.randint(low, high) / 10, HBA1C)
            else:
                patient = self.patient(born)
                if i % 4 == 2:
                    self.diagnosis(patient, started, PREDIABETES)
                    self.result(patient, later, self._random.randint(58, 64) / 10, HBA1C)
                self.prescription(patient, started, LISINOPRIL)
            self.result(patient, later, self._random.randint(20, 35) / 10, GLOBULIN)

    def save(self, folder: Path) -> Path:
        folder.mkdir(parents=True, exist_ok=True)
        for name, lines in self._lines.items():
            (folder / f"{name}.csv").write_text("".join(lines), encoding="utf-8", newline="")
        text = "Every patient in this folder is invented.\n"
        (folder / INVENTED_NOTE).write_text(text, encoding="utf-8", newline="")
        return folder


def is_invented(folder: Path) -> bool:
    return (folder / INVENTED_NOTE).is_file()


def _csv_line(values: list[str]) -> str:
    buffer = io.StringIO()
    csv.writer(buffer, lineterminator="\n").writerow(values)
    return buffer.getvalue()
