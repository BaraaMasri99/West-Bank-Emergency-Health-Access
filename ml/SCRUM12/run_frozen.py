"""Reproduce the historical SCRUM-12 run from the pinned SCRUM-6 Git revision."""
import argparse
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
REVISION = "5b6eafdc5470d20b708ddd2b4aee084efbe3af9b"
FROZEN_FILES = (
    "ml/SCRUM6/shared_preprocessing.py", "ml/SCRUM6/prediction_input.schema.json",
    "ml/SCRUM6/outputs/handoff_metadata.json", "ml/SCRUM6/outputs/split_manifest.csv",
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    destination = parser.parse_args().output.resolve()
    with TemporaryDirectory() as temp:
        staging = Path(temp)
        for name in FROZEN_FILES:
            path = staging / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(subprocess.check_output(["git", "show", f"{REVISION}:{name}"], cwd=ROOT))
        for name in ("ml/SCRUM7/cv_engine.py", "ml/SCRUM12/naive_bayes.py",
                     "data/synthetic/Virtual_PCBS_Compatible_Health_Access_Classification_Dataset.csv"):
            path = staging / name
            path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / name, path)
        subprocess.run([sys.executable, "-m", "ml.SCRUM12.naive_bayes", "--output",
                        str(destination)], cwd=staging, check=True)


if __name__ == "__main__":
    main()
