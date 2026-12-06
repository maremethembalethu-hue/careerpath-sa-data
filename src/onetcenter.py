#!/usr/bin/env python3

import csv
from datetime import date
from pathlib import Path

from common import go_to_script_folder

current_dir = Path(__file__).resolve().parent.parent
RAW_FOLDER =  current_dir / "data/raw"

SOURCE_FILE = Path("Occupation Data.txt")
OUTPUT_FILE =  current_dir / "data/raw/careers.csv"
COLUMNS = ["career_name", "onet_code", "description", "source_id", "source_url",
           "licence_note", "date_accessed", "verification_status"]
LICENCE_NOTE = ("O*NET(R) database, U.S. Department of Labor / Employment and Training "
                "Administration, Creative Commons licence - see the licence page on onetcenter.org "
                "for the exact attribution wording")


def main():
    go_to_script_folder()
    if not SOURCE_FILE.exists():
        raise SystemExit(f"Cannot find '{SOURCE_FILE}'. Copy it next to this script first "
                         "(see the steps at the top of the file).")

    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)

    # Remember which careers are already in the file, so running twice adds nothing new.
    already_there = set()
    file_is_new = not OUTPUT_FILE.exists()
    if not file_is_new:
        with open(OUTPUT_FILE, newline="", encoding="utf-8") as old_file:
            for row in csv.DictReader(old_file):
                already_there.add(row.get("onet_code", ""))

    added = 0
    with open(SOURCE_FILE, newline="", encoding="utf-8-sig") as source, \
         open(OUTPUT_FILE, "a", newline="", encoding="utf-8") as output:
        writer = csv.DictWriter(output, fieldnames=COLUMNS)
        if file_is_new:
            writer.writeheader()
        first_line = source.readline()            # peek at line 1 to see what separates the columns
        source.seek(0)
        delimiter = "\t" if "\t" in first_line else ","
        for row in csv.DictReader(source, delimiter=delimiter):        # the file is tab-separated
            code = row.get("O*NET-SOC Code", "").strip()
            if not code or code in already_there:
                continue
            writer.writerow({
                "career_name": row.get("Title", "").strip(),
                "onet_code": code,
                "description": row.get("Description", "").strip(),
                "source_id": "onet",
                "source_url": "https://onetcenter.org/database.html",
                "licence_note": LICENCE_NOTE,
                "date_accessed": date.today().isoformat(),
                "verification_status": "PENDING",
            })
            added += 1
    print(f"Added {added} occupations to {OUTPUT_FILE}")
    print("Next: run run_all.py again.")


if __name__ == "__main__":
    main()