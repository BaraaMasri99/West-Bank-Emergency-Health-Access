"""Read-only summaries of household CSVs for the Streamlit Data Explorer."""
import csv
from io import BytesIO, StringIO

from jsonschema.exceptions import ValidationError
import pandas as pd

from ml.SCRUM6 import shared_preprocessing as shared

MAX_BYTES = 2 * 1024 * 1024
MAX_ROWS = 10000
MAX_COLUMNS = 64
LABELS = {0: "No difficulty", 1: "Difficulty"}


def read_upload(payload):
    if not 0 < len(payload) <= MAX_BYTES:
        raise ValueError("Choose a nonempty CSV up to 2 MiB.")
    try:
        reader = csv.reader(StringIO(payload.decode("utf-8-sig"), newline=""), strict=True)
        header = next(reader, [])
        if not 1 <= len(header) <= MAX_COLUMNS or not all(header) or len(set(header)) != len(header):
            raise ValueError("Supply 1–64 unique, nonempty column names.")
        missing = sorted(set(shared.RAW_FEATURES + [shared.TARGET]) - set(header))
        if missing:
            raise ValueError("Missing household columns: " + ", ".join(missing))
        count = 0
        for count, row in enumerate(reader, 1):
            if count > MAX_ROWS:
                raise ValueError("CSV exceeds 10,000 household rows.")
            if len(row) != len(header):
                raise ValueError(f"CSV record {count + 1} has the wrong number of fields.")
        if not count:
            raise ValueError("CSV has a header but no households.")
        return pd.read_csv(BytesIO(payload), encoding="utf-8-sig", dtype={shared.ID: str})
    except (UnicodeError, csv.Error, pd.errors.ParserError) as exc:
        raise ValueError("Could not parse a UTF-8 comma-separated CSV: " + str(exc)) from exc


def audit(frame):
    """Validate candidate rows without changing uploaded values or writing any files."""
    reasons = []
    duplicate_ids = (frame[shared.ID].duplicated(keep=False) | frame[shared.ID].isna()
                     if shared.ID in frame else pd.Series(False, index=frame.index))
    for record, target, bad_id in zip(frame[shared.RAW_FEATURES].to_dict("records"),
                                      frame[shared.TARGET], duplicate_ids):
        reason = ""
        if bad_id:
            reason = "Missing or repeated household ID"
        elif pd.isna(target) or target not in LABELS:
            reason = "Target must be 0 or 1"
        elif any(pd.isna(v) for v in record.values()):
            reason = "Missing predictor"
        else:
            try:
                shared.validate_input(record)
            except ValidationError as exc:
                reason = f"{'.'.join(map(str, exc.path))}: {exc.message}"
            except ValueError as exc:
                reason = str(exc)
        reasons.append(reason)
    return pd.Series(reasons, index=frame.index, dtype=str)


def target_counts(frame):
    counts = frame[shared.TARGET].value_counts()
    return pd.Series({label: int(counts.get(code, 0)) for code, label in LABELS.items()},
                     name="Households")
