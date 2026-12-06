import re
from datetime import date, datetime

import pandas as pd

from common import (AUGMENT_FOLDER, CLEAN_FOLDER, RAW_FOLDER, TODAY,
                    go_to_script_folder, read_csv_safe)

report_lines = []          # everything we print is also saved in cleaning_report.txt


def say(message=""):
    print(message)
    report_lines.append(message)



# SMALL CLEANING TOOLS (each one does one simple job)

# Broken characters you sometimes get when a web page is read with the wrong encoding.
MOJIBAKE = {"Â ": " ", "Â": "", "â€™": "'", "â€“": "-", "â€œ": '"', "â€\x9d": '"'}


def clean_text(value):
    """Tidy one cell: fix odd characters, collapse spaces, turn placeholders into ''."""
    text = "" if value is None else str(value)
    for bad, good in MOJIBAKE.items():
        text = text.replace(bad, good)
    text = text.replace("\xa0", " ")
    text = re.sub(r"\s+", " ", text).strip()
    if text.upper().startswith("NOT_FOUND") or text.upper() in ("N/A", "NA", "NONE", "NULL", "-"):
        return ""                                   # empty cell -> NULL in PostgreSQL later
    return text


def tidy(df):
    """Apply clean_text to every cell of a table."""
    df = df.copy()
    for column in df.columns:
        df[column] = df[column].map(clean_text)
    return df


def name_key(name):
    """A 'fingerprint' of a name so spelling differences still match.
    'University of the Witwatersrand' and 'university  of Witwatersrand' -> same key."""
    text = re.sub(r"[^a-z0-9 ]", " ", str(name).lower())
    text = re.sub(r"\b(the|of)\b", " ", text)
    return re.sub(r"\s+", " ", text).strip()


PROVINCES = {
    "gauteng": "Gauteng", "western cape": "Western Cape", "eastern cape": "Eastern Cape",
    "northern cape": "Northern Cape", "kwazulu-natal": "KwaZulu-Natal",
    "kwazulu natal": "KwaZulu-Natal", "kzn": "KwaZulu-Natal", "free state": "Free State",
    "north west": "North West", "north-west": "North West", "limpopo": "Limpopo",
    "mpumalanga": "Mpumalanga",
}


def standard_province(text):
    return PROVINCES.get(text.lower().strip(), text)


MONTH_NUMBERS = {m: i for i, m in enumerate(
    ["january", "february", "march", "april", "may", "june", "july", "august",
     "september", "october", "november", "december"], start=1)}
DATE_PATTERN = re.compile(r"(\d{1,2})\s+(" + "|".join(MONTH_NUMBERS) + r")\s+(\d{4})", re.I)


def find_dates(text):
    """'closes 30 September 2026 | 15 January 2027' -> [date(2026,9,30), date(2027,1,15)]"""
    dates = []
    for day, month, year in DATE_PATTERN.findall(text or ""):
        try:
            dates.append(date(int(year), MONTH_NUMBERS[month.lower()], int(day)))
        except ValueError:
            pass                                    
    return dates


def pick_closing_date(dates):
    # Several dates on one page? Prefer the next one coming up, else the latest one.
    if not dates:
        return ""
    upcoming = [d for d in dates if d >= TODAY]
    return (min(upcoming) if upcoming else max(dates)).isoformat()


def clean_iso_date(text):
   # Keep only real YYYY-MM-DD dates (PostgreSQL DATE columns reject anything else).
    try:
        return datetime.strptime(text[:10], "%Y-%m-%d").date().isoformat()
    except (ValueError, TypeError):
        return ""


def to_whole_number(text, low=None, high=None):
    """'33.0' / ' 30 ' -> '30'. Not a number, or outside [low, high] -> ''."""
    try:
        number = float(str(text).replace(",", "").strip())
    except ValueError:
        return ""
    if (low is not None and number < low) or (high is not None and number > high):
        return ""
    return str(int(round(number)))


def ensure_columns(df, columns):
    """Make sure the table has exactly these columns, in this order."""
    df = df.copy()
    for column in columns:
        if column not in df.columns:
            df[column] = ""
    return df[columns].fillna("")


def finish_common_columns(df):
    # Same small fixes for every table that has these columns.
    if "verification_status" in df.columns:
        df["verification_status"] = df["verification_status"].str.upper().replace("", "PENDING")
    if "confidence" in df.columns:
        df["confidence"] = df["confidence"].str.upper()
    if "date_accessed" in df.columns:
        df["date_accessed"] = df["date_accessed"].map(clean_iso_date)
    return df


def add_ids(df):
    df = df.reset_index(drop=True)
    df.insert(0, "id", range(1, len(df) + 1))
    return df


def load_raw(file_name, origin="scraped"):
    # Read + tidy one scraper file and label where it came from.
    df = read_csv_safe(RAW_FOLDER / file_name)
    if df.empty:
        say(f"   (no {file_name} in {RAW_FOLDER}/ - skipped)")
        return df
    df = tidy(df)
    df["data_origin"] = origin
    say(f"   read {len(df):>5} rows from {RAW_FOLDER}/{file_name}")
    return df


def load_augment(keywords, origin="ai_seed"):
    # Read every CSV in dataAugmentation/ whose file name contains one of the keywords.
    frames = []
    if AUGMENT_FOLDER.exists():
        for path in sorted(AUGMENT_FOLDER.glob("*.csv")):
            if "gap_map" in path.name.lower():
                continue                            # a to-do list, not data
            if any(word in path.name.lower() for word in keywords):
                df = read_csv_safe(path)
                if df.empty:
                    continue
                df = tidy(df)
                df["data_origin"] = origin
                say(f"   read {len(df):>5} rows from {AUGMENT_FOLDER}/{path.name}")
                frames.append(df)
    return frames


def merge_by_name(frames, name_column):
    # Merge tables that describe the SAME things (e.g. the same university).
    frames = [f for f in frames if not f.empty]
    if not frames:
        return pd.DataFrame()
    rows = pd.concat(frames, ignore_index=True)
    rows["_key"] = rows[name_column].map(name_key)
    rows = rows[rows["_key"] != ""]
    origins = rows.groupby("_key", sort=False)["data_origin"].agg(
        lambda values: "+".join(sorted(set(values))))
    merged = rows.mask(rows == "").groupby("_key", sort=False).first()
    merged["data_origin"] = origins
    return merged.reset_index(drop=True).fillna("")


#  ONE FUNCTION PER TABLE
def build_institutions():
    say("\n[institutions]")
    columns = ["id", "institution_name", "institution_type", "province", "city",
               "official_website", "registration_info", "source_url", "date_accessed",
               "confidence", "notes", "verification_status", "data_origin"]
    frames = [load_raw("institutions.csv")]
    for df in load_augment(["universit", "institution"]):
        frames.append(df.rename(columns={"head_office_city": "city"}))
    merged = merge_by_name(frames, "institution_name")
    if merged.empty:
        return pd.DataFrame(columns=columns)
    merged["province"] = merged["province"].map(standard_province)
    merged = finish_common_columns(ensure_columns(merged, columns[1:]))
    return add_ids(merged.sort_values("institution_name"))


def build_subjects():
    say("\n[subjects]")
    columns = ["id", "subject_name", "phase", "grade_band", "subject_group", "is_language",
               "description", "caps_document_name", "caps_document_url", "source_url",
               "date_accessed", "confidence", "notes", "verification_status", "data_origin"]
    frames = load_augment(["subject"])
    if not frames:
        return pd.DataFrame(columns=columns)
    df = pd.concat(frames, ignore_index=True)
    # PostgreSQL BOOLEAN wants true/false
    df["is_language"] = df["is_language"].str.upper().map({"YES": "true", "NO": "false"}).fillna("")
    df = df[df["subject_name"] != ""]
    df = df.drop_duplicates(subset=["subject_name", "phase"])
    return add_ids(finish_common_columns(ensure_columns(df, columns[1:])))


def build_caps_documents():
    say("\n[caps_documents]")
    columns = ["id", "document_name", "phase", "document_url", "source_url",
               "date_accessed", "verification_status", "data_origin"]
    df = load_raw("subjects.csv")                   # the scraper's list of CAPS files
    if df.empty:
        return pd.DataFrame(columns=columns)
    df = df[df["document_url"] != ""].drop_duplicates(subset=["document_url"])
    return add_ids(finish_common_columns(ensure_columns(df, columns[1:])))


def build_qualifications():
    say("\n[qualifications]")
    columns = ["id", "qualification_id", "qualification_title", "nqf_level", "search_term",
               "saqa_row_text", "source_url", "date_accessed", "verification_status", "data_origin"]
    frames = [load_raw("qualifications.csv")]
    frames += load_augment(["qualification"])
    frames = [f for f in frames if not f.empty]
    if not frames:
        return pd.DataFrame(columns=columns)
    df = pd.concat(frames, ignore_index=True)
    df = df.rename(columns={"query": "search_term", "row_text": "saqa_row_text"})
    df = ensure_columns(df, columns[1:])
    df["nqf_level"] = df["nqf_level"].map(lambda v: to_whole_number(v, 1, 10))   # NQF is 1-10
    df = df[df["qualification_title"] != ""]
    df = df.drop_duplicates(subset=["qualification_id", "qualification_title"])
    return add_ids(finish_common_columns(df))


def build_bursaries():
    say("\n[bursaries]")
    columns = ["id", "bursary_name", "organisation", "fields_of_study", "study_level",
               "minimum_academic_requirements", "citizenship_requirements",
               "financial_eligibility", "benefits_covered", "opening_date_text",
               "closing_date_text", "closing_date", "application_year",
               "application_instructions", "official_application_url", "summary",
               "source_url", "date_accessed", "confidence", "notes", "verification_status",
               "data_origin"]
    frames = [load_raw("bursaries.csv")] + load_augment(["funder", "bursar"])
    frames = [f for f in frames if not f.empty]
    if not frames:
        return pd.DataFrame(columns=columns)
    df = ensure_columns(pd.concat(frames, ignore_index=True), columns[1:])
    # Page titles often look like "Funza Lushaka | Department of Basic Education"
    df["bursary_name"] = df["bursary_name"].str.split(" | ", regex=False).str[0].str.strip()
    df = df[df["bursary_name"] != ""]
    # The best guess for a closing date: any dated text we have, picked by pick_closing_date
    df["closing_date"] = df["closing_date_text"].map(lambda t: pick_closing_date(find_dates(t)))
    df["application_year"] = df["application_year"].map(lambda v: to_whole_number(v, 2000, 2100))
    df = df.drop_duplicates(subset=["bursary_name", "organisation", "source_url"])
    return add_ids(finish_common_columns(df))


def institution_lookup(institutions):
  #  name fingerprint to institution id 
    return {name_key(row.institution_name): row.id for row in institutions.itertuples()}


def build_application_periods(lookup):
    say("\n[application_periods]")
    columns = ["id", "institution_id", "institution_name", "source_id", "intake_year",
               "date_type", "qualification_or_faculty", "date_text", "date_iso", "applies_to",
               "context", "source_url", "date_accessed", "confidence", "notes",
               "verification_status", "data_origin"]
    frames = [load_raw("application_periods.csv")]
    for df in load_augment(["application"]):
        frames.append(df.rename(columns={"institution": "institution_name",
                                         "date_text_as_published": "date_text"}))
    frames = [f for f in frames if not f.empty]
    if not frames:
        return pd.DataFrame(columns=columns)
    df = pd.concat(frames, ignore_index=True)
    df = df.rename(columns={"institution": "institution_name"})
    df = ensure_columns(df, columns[1:])
    df["intake_year"] = df["intake_year"].map(lambda v: to_whole_number(v, 2000, 2100))
    # Use a date that is already ISO; otherwise read it out of the text.
    df["date_iso"] = df.apply(lambda r: clean_iso_date(r["date_iso"]) or
                              pick_closing_date(find_dates(r["date_text"])[:1]), axis=1)
    df["date_type"] = df["date_type"].str.lower()
    df["institution_id"] = df["institution_name"].map(lambda n: lookup.get(name_key(n), ""))
    df = df.drop_duplicates(subset=["institution_name", "date_type", "date_iso", "date_text", "context"])
    return add_ids(finish_common_columns(df))


def build_admission_requirements(lookup):
    say("\n[admission_requirements]")
    columns = ["id", "institution_id", "institution_name", "qualification", "faculty",
               "source_id", "intake_year", "aps_value", "aps_text", "aps_calculation_note",
               "mathematics_requirement", "english_requirement", "other_subject_requirements",
               "additional_selection_criteria", "requirement_text", "source_url",
               "source_document", "date_accessed", "confidence", "notes",
               "verification_status", "data_origin"]
    frames = [load_raw("admission_requirements.csv")]
    for df in load_augment(["admission"]):
        frames.append(df.rename(columns={"institution": "institution_name",
                                         "minimum_aps": "aps_text"}))
    frames = [f for f in frames if not f.empty]
    if not frames:
        return pd.DataFrame(columns=columns)
    df = pd.concat(frames, ignore_index=True)
    df = df.rename(columns={"institution": "institution_name"})
    df = ensure_columns(df, columns[1:])
    # APS: a number between 10 and 60, or empty. (Wrong numbers are worse than none.)
    df["aps_value"] = df.apply(
        lambda r: to_whole_number(r["aps_value"], 10, 60)
        or to_whole_number(re.sub(r"[^\d.]", "", r["aps_text"]), 10, 60), axis=1)
    df["intake_year"] = df["intake_year"].map(lambda v: to_whole_number(v, 2000, 2100))
    # One text column holding every requirement sentence, so analysis has one place to look.
    detail = (df["mathematics_requirement"] + " " + df["english_requirement"] + " "
              + df["other_subject_requirements"] + " " + df["additional_selection_criteria"])
    df["requirement_text"] = df["requirement_text"].where(df["requirement_text"] != "", detail.str.strip())
    df = df[df["requirement_text"] != ""]
    df["institution_id"] = df["institution_name"].map(lambda n: lookup.get(name_key(n), ""))
    df = df.drop_duplicates(subset=["institution_name", "qualification", "requirement_text"])
    return add_ids(finish_common_columns(df))


def build_careers():
    say("\n[careers]")
    columns = ["id", "career_name", "career_field", "record_kind", "ofo_code", "onet_code",
               "description", "main_responsibilities", "skills_and_abilities",
               "suggested_school_subjects", "typical_qualifications", "typical_workplaces",
               "riasec_codes", "in_dhet_high_demand_list", "source_id", "source_url",
               "licence_note", "date_accessed", "confidence", "notes", "verification_status",
               "data_origin"]
    # Hand/AI-written career records go FIRST because they are richer than scraped ones.
    frames = load_augment(["career"]) + [load_raw("careers.csv")]
    frames = [f for f in frames if not f.empty]
    if not frames:
        return pd.DataFrame(columns=columns)
    merged = merge_by_name(frames, "career_name")
    merged = ensure_columns(merged, [c for c in columns if c not in ("id", "record_kind")] )
    # Pages crawled from Khetha/NCAP are general guidance pages, NOT individual careers.
    crawled = merged["source_id"].isin(["khetha", "ncap"]) & (merged["onet_code"] == "")
    merged["record_kind"] = crawled.map({True: "guidance_page", False: "occupation"})
    merged["riasec_codes"] = merged["riasec_codes"].str.upper().str.replace(r"[^RIASEC]", "", regex=True)
    merged = finish_common_columns(merged)
    return add_ids(ensure_columns(merged, columns[1:]))


def build_labour_indicators():
    say("\n[labour_indicators]")
    columns = ["id", "indicator", "value", "period", "unit", "source_url", "date_accessed",
               "confidence", "notes", "verification_status", "data_origin"]
    frames = load_augment(["qlfs", "labour"])
    if not frames:
        return pd.DataFrame(columns=columns)
    df = pd.concat(frames, ignore_index=True)
    df = ensure_columns(df, columns[1:])
    df["value"] = df["value"].map(lambda v: v if re.fullmatch(r"-?\d+(\.\d+)?", v or "") else "")
    df["verification_status"] = df["verification_status"].replace("", "PENDING")
    return add_ids(finish_common_columns(df))


 
# WRITE THE FILES AND A DRAFT POSTGRESQL SCHEMA


INTEGER_COLUMNS = {"nqf_level", "intake_year", "application_year", "aps_value"}
DATE_COLUMNS = {"closing_date", "date_iso", "date_accessed"}


def sql_type(column):
    if column == "id":
        return "BIGINT PRIMARY KEY"
    if column == "institution_id":
        return "BIGINT REFERENCES institutions(id)"
    if column in INTEGER_COLUMNS:
        return "INTEGER"
    if column in DATE_COLUMNS:
        return "DATE"
    if column == "value":
        return "NUMERIC"
    if column == "is_language":
        return "BOOLEAN"
    return "TEXT"


def write_schema(tables):
    # Create schema_draft.sql: CREATE TABLE + \\copy lines, generated from the real columns."""
    lines = ["-- Draft PostgreSQL schema generated by clean_data.py", "-- Review it before use.", ""]
    for name, df in tables.items():
        lines.append(f"CREATE TABLE IF NOT EXISTS {name} (")
        lines.append(",\n".join(f"    {col} {sql_type(col)}" for col in df.columns))
        lines.append(");\n")
    lines.append("-- Load the data (run in psql from the project folder). Empty cells become NULL.")
    for name in tables:
        lines.append(f"\\copy {name} FROM 'research/clean/{name}.csv' WITH (FORMAT csv, HEADER true);")
    (CLEAN_FOLDER / "schema_draft.sql").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main():
    go_to_script_folder()
    CLEAN_FOLDER.mkdir(parents=True, exist_ok=True)
    say(f"CLEANING AND MERGING - {TODAY}")
    say("=" * 60)

    institutions = build_institutions()
    lookup = institution_lookup(institutions)

    # Order matters: institutions first, because other tables point to them.
    tables = {
        "institutions": institutions,
        "subjects": build_subjects(),
        "caps_documents": build_caps_documents(),
        "qualifications": build_qualifications(),
        "bursaries": build_bursaries(),
        "application_periods": build_application_periods(lookup),
        "admission_requirements": build_admission_requirements(lookup),
        "careers": build_careers(),
        "labour_indicators": build_labour_indicators(),
    }

    say("\n" + "=" * 60)
    say("RESULT (research/clean/)")
    say("=" * 60)
    written = {}
    for name, df in tables.items():
        if df.empty:
            say(f"  {name + '.csv':<28} EMPTY - no source data yet (file not written)")
            continue
        df.to_csv(CLEAN_FOLDER / f"{name}.csv", index=False, encoding="utf-8")
        written[name] = df
        blanks = int((df == "").sum().sum())
        say(f"  {name + '.csv':<28} {len(df):>6} rows, {len(df.columns):>2} columns, {blanks} empty cells")

    write_schema(written)
    say("\nAlso wrote research/clean/schema_draft.sql")
    say("\nReminder: rows are PENDING / LOW confidence until YOU check the source_url.")
    say("Use  WHERE verification_status = 'VERIFIED'  when you show data to learners.")
    (CLEAN_FOLDER / "cleaning_report.txt").write_text("\n".join(report_lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
