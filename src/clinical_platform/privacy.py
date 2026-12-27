"""Made-up IDs, date shifts and the secret key they come from.

Both use HMAC-SHA256. A plain hash would not be private: anyone could hash every possible SSN and
look for matches. With HMAC they would also need the key, which never enters the output folder.
"""

import hashlib
import hmac
import os
import secrets
from pathlib import Path

from clinical_platform.errors import KeyProblem

KEY_VARIABLE = "CLINICAL_KEY"
MIN_KEY_BYTES = 32
MAX_SHIFT_DAYS = 365

PREFIX = {
    "patient": "PT",
    "encounter": "EN",
    "payer": "PY",
    "name": "NM",
    "address": "AD",
    "ssn": "SS",
    "drivers": "DL",
    "passport": "PP",
}


class Pseudonymizer:
    """Turns raw IDs into stable made-up ones. Same key and input, same result."""

    def __init__(self, key: bytes, *, shift_dates: bool = True) -> None:
        if len(key) < MIN_KEY_BYTES:
            raise KeyProblem(f"The secret key must be at least {MIN_KEY_BYTES} bytes long.")
        self._key = key
        self._shift_dates = shift_dates

    def _digest(self, purpose: str, value: str) -> bytes:
        return hmac.new(self._key, f"{purpose}\x00{value}".encode(), hashlib.sha256).digest()

    def made_up_id(self, kind: str, raw: str) -> str:
        return f"{PREFIX[kind]}-{self._digest(kind, raw).hex()[:20]}"

    def shift_days(self, raw_patient_id: str) -> int:
        """Between 1 and 365 days, earlier or later. Never 0, so no date is left as it was."""
        if not self._shift_dates:
            return 0
        number = int.from_bytes(self._digest("date-shift", raw_patient_id)[:8])
        days = number % (2 * MAX_SHIFT_DAYS) - MAX_SHIFT_DAYS
        return days if days < 0 else days + 1

    def fingerprint(self, content_hash: str) -> str:
        """Names a dataset without letting outsiders confirm which files it came from."""
        return self._digest("dataset", content_hash).hex()[:16]


def load_key(private_dir: Path, output_dir: Path | None = None) -> bytes:
    """Read the key from the environment or the private folder, creating it on first use."""
    if from_environment := os.environ.get(KEY_VARIABLE):
        return _decode(from_environment)
    if output_dir and private_dir.resolve().is_relative_to(output_dir.resolve()):
        raise KeyProblem("The private folder must not be inside the output folder.")
    path = private_dir / "pseudonym.key"
    if not path.exists():
        private_dir.mkdir(parents=True, exist_ok=True)
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, "w", encoding="ascii") as file:
            file.write(secrets.token_hex(MIN_KEY_BYTES))
    return _decode(path.read_text(encoding="ascii"))


def _decode(text: str) -> bytes:
    try:
        return bytes.fromhex(text.strip())
    except ValueError:
        raise KeyProblem("The secret key must be written in hexadecimal.") from None
