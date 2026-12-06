import os
import re
from datetime import date
from pathlib import Path

import pandas as pd

current_dir = Path(__file__).resolve().parent.parent
RAW_FOLDER =  current_dir / "data/raw"
AUGMENT_FOLDER = current_dir / "data/dataAugmentation"
CLEAN_FOLDER = current_dir / "data/clean"
OUTPUT_FOLDER = current_dir / "data/analysis_output"
MODEL_FOLDER = current_dir / "data/models"
TODAY = date.today()


def go_to_script_folder():
    try:
        os.chdir(Path(__file__).resolve().parent)
    except NameError:
        pass


def read_csv_safe(path):
    # Read a CSV as plain text. 
    path = Path(path)
    if not path.exists():
        return pd.DataFrame()
    try:
        return pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    except Exception as problem:
        print(f"   could not read {path.name}: {problem}")
        return pd.DataFrame()


def load_clean(name):
   # Load one cleaned table
    return read_csv_safe(CLEAN_FOLDER / f"{name}.csv")


# Subjects we look for inside admission-requirement sentences.
# Each entry is  name to regular expression 
SUBJECT_PATTERNS = {
    "Mathematics":           r"(?<!technical )\bmathematics\b",
    "Mathematical Literacy": r"\bmathematical literacy\b|\bmaths? lit\b",
    "Technical Mathematics": r"\btechnical mathematics\b",
    "Physical Sciences":     r"\bphysical sciences?\b|\bphysics\b",
    "Life Sciences":         r"\blife sciences?\b|\bbiology\b",
    "English":               r"\benglish\b",
    "Accounting":            r"\baccounting\b",
    "Information Technology": r"\binformation technology\b",
    "Geography":             r"\bgeography\b",
    "Economics":             r"\beconomics\b",
    "Business Studies":      r"\bbusiness studies\b",
    "Life Orientation":      r"\blife orientation\b",
    "Home Language":         r"\bhome language\b",
}


def subjects_in(text):
    """Return the set of subject names mentioned in a piece of text."""
    found = set()
    for subject, pattern in SUBJECT_PATTERNS.items():
        if re.search(pattern, text or "", re.I):
            found.add(subject)
    return found
