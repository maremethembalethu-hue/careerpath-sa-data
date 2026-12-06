import re
from datetime import timedelta

import matplotlib
matplotlib.use("Agg")                 # draw to files, no pop-up window needed
import matplotlib.pyplot as plt
import pandas as pd
import seaborn as sns

from common import OUTPUT_FOLDER, TODAY, go_to_script_folder, load_clean, subjects_in

sns.set_theme(style="whitegrid")
summary_lines = []


def say(message=""):
    print(message)
    summary_lines.append(message)


def bar_chart(counts, title, file_name, xlabel="Number of records"):
    #Horizontal bar chart from a pandas Series (index = labels, values = counts).
    if counts is None or len(counts) == 0 or counts.sum() == 0:
        say(f"   (not enough data for the chart '{title}' yet)")
        return
    plt.figure(figsize=(8, max(3, 0.45 * len(counts) + 1.2)))
    sns.barplot(x=counts.values, y=list(counts.index), color="#2E86AB")
    plt.title(title)
    plt.xlabel(xlabel)
    plt.ylabel("")
    plt.tight_layout()
    plt.savefig(OUTPUT_FOLDER / file_name, dpi=150)
    plt.close()
    say(f"   chart saved: {OUTPUT_FOLDER / file_name}")


def no_data(table):
    say(f"   (no '{table}' data yet - run the scraper and clean_data.py first)")



# Q1. How many institutions are there per province and type?

def q1_institutions():
    say("\nQ1. Institutions per province and type")
    df = load_clean("institutions")
    if df.empty:
        return no_data("institutions")
    df["province"] = df["province"].replace("", "Unknown")
    table = pd.crosstab(df["province"], df["institution_type"])
    say(table.to_string())
    table = table.loc[table.sum(axis=1).sort_values().index]      # biggest at the top
    table.plot(kind="barh", stacked=True, figsize=(8, 5), colormap="viridis")
    plt.title("Institutions per province and type")
    plt.xlabel("Number of institutions")
    plt.ylabel("")
    plt.tight_layout()
    plt.savefig(OUTPUT_FOLDER / "q1_institutions_per_province.png", dpi=150)
    plt.close()
    say("   chart saved: analysis_output/q1_institutions_per_province.png")



# Q2. Which fields have the most bursaries?

# A keyword list is a very simple form of text classification:
# if a bursary's text contains one of the words, we say it belongs to that field.
FIELD_KEYWORDS = {
    "Engineering":          r"engineer",
    "Health & medical":     r"health|medic|nurs|pharm|dentist|dental|clinical",
    "Education / teaching": r"teach|educator|pgce|funza",
    "IT & computing":       r"computer|information technology|software|\bict\b|cyber|data science",
    "Business & finance":   r"account|commerce|\bfinance\b|business|econom|actuar",
    "Science":              r"\bscience|physics|chemistry|biolog|mathematic",
    "Agriculture":          r"agricult|farm|forestry",
    "Law & social":         r"\blaw\b|legal|social work|psycholog",
    "Built environment":    r"construction|architect|quantity survey|built environment",
    "Mining & energy":      r"mining|energy|geolog",
}


def q2_bursary_fields():
    say("\nQ2. Which fields have the most bursaries?")
    df = load_clean("bursaries")
    if df.empty:
        return no_data("bursaries")
    # Look at the name, the fields column and the summary (not the organisation name).
    text = (df["bursary_name"] + " " + df["fields_of_study"] + " " + df["summary"]).str.lower()
    counts = {}
    for field, pattern in FIELD_KEYWORDS.items():
        counts[field] = int(text.str.contains(pattern, regex=True).sum())
    counts = pd.Series(counts).sort_values(ascending=False)
    say(counts.to_string())
    say("   Note: one bursary can match several fields. Keyword matching is a rough guide.")
    bar_chart(counts[counts > 0].sort_values(), "Bursaries mentioning each field",
              "q2_bursaries_by_field.png", "Number of bursaries")



# Q3. How many bursaries close in the next 30 days?

def q3_closing_soon():
    say("\nQ3. Bursaries closing in the next 30 days")
    df = load_clean("bursaries")
    if df.empty:
        return no_data("bursaries")
    df["closing_date"] = pd.to_datetime(df["closing_date"], errors="coerce")   # text -> real dates
    known = df.dropna(subset=["closing_date"])
    say(f"   {len(known)} of {len(df)} bursaries have a readable closing date.")
    soon = known[(known["closing_date"].dt.date >= TODAY) &
                 (known["closing_date"].dt.date <= TODAY + timedelta(days=30))]
    say(f"   Closing in the next 30 days (from {TODAY}): {len(soon)}")
    if len(soon):
        columns = ["bursary_name", "organisation", "closing_date", "verification_status"]
        say(soon.sort_values("closing_date")[columns].to_string(index=False))
        soon.to_csv(OUTPUT_FOLDER / "q3_bursaries_closing_soon.csv", index=False)
    say("   Warning: dates come from web pages and may be outdated. Check before showing them.")



# Q4. What is the distribution of APS requirements?

def q4_aps_distribution():
    say("\nQ4. Distribution of APS requirements")
    df = load_clean("admission_requirements")
    if df.empty:
        return no_data("admission_requirements")
    aps = pd.to_numeric(df["aps_value"], errors="coerce").dropna()
    if len(aps) < 3:
        return say("   (fewer than 3 APS values found yet)")
    say(aps.describe().round(1).to_string())
    plt.figure(figsize=(8, 4))
    sns.histplot(aps, bins=range(int(aps.min()), int(aps.max()) + 2), color="#2E86AB")
    plt.title("APS values found in admission requirements")
    plt.xlabel("APS")
    plt.ylabel("Number of requirement lines")
    plt.tight_layout()
    plt.savefig(OUTPUT_FOLDER / "q4_aps_distribution.png", dpi=150)
    plt.close()
    say("   chart saved: analysis_output/q4_aps_distribution.png")
    say("   Note: APS is calculated differently by each university. Never compare blindly.")



# Q5. Which subjects appear most often in admission requirements?

def q5_subjects():
    say("\nQ5. Subjects mentioned in admission requirements (Mathematics vs Maths Literacy ...)")
    df = load_clean("admission_requirements")
    if df.empty:
        return no_data("admission_requirements")
    counts = {}
    for text in df["requirement_text"]:
        for subject in subjects_in(text):             # each line counts once per subject
            counts[subject] = counts.get(subject, 0) + 1
    counts = pd.Series(counts, dtype=int).sort_values(ascending=False)
    say(counts.to_string() if len(counts) else "   no subjects found")
    bar_chart(counts.sort_values(), "Subjects mentioned in admission requirements",
              "q5_subjects_in_requirements.png", "Requirement lines mentioning the subject")



# Q6. Which bursary requirements are most common?

THEMES = {
    "Minimum marks / average":    r"\b\d{2}\s?%|average|aggregate|\baps\b|distinction",
    "South African citizenship":  r"citizen|south african",
    "Financial need / income":    r"household income|financial need|means test|income|needy",
    "Matric (NSC) required":      r"matric|national senior certificate|\bnsc\b|grade 12",
    "Work-back / service period": r"work[- ]back|service obligation|contract",
    "Priority groups":            r"disabilit|female|women|rural|quintile",
}


def q6_bursary_requirements():
    say("\nQ6. Most common bursary requirements")
    df = load_clean("bursaries")
    if df.empty:
        return no_data("bursaries")
    text = (df["minimum_academic_requirements"] + " " + df["citizenship_requirements"] + " " +
            df["financial_eligibility"] + " " + df["summary"] + " " +
            df["application_instructions"]).str.lower()
    counts = pd.Series({theme: int(text.str.contains(p, regex=True).sum())
                        for theme, p in THEMES.items()}).sort_values(ascending=False)
    say(counts.to_string())
    bar_chart(counts[counts > 0].sort_values(), "Requirements mentioned in bursaries",
              "q6_bursary_requirements.png", "Number of bursaries")



# Bonus: how many application dates of each type do we have?

def bonus_date_types():
    say("\nBonus. Application dates by type (opening / closing / residence / funding ...)")
    df = load_clean("application_periods")
    if df.empty:
        return no_data("application_periods")
    counts = df["date_type"].value_counts()
    say(counts.to_string())
    bar_chart(counts.sort_values(), "Application dates collected, by type",
              "bonus_application_date_types.png", "Number of dates")


def bonus_data_quality():
   # How much of what we hold is checked? (very important for a guidance site)
    say("\nBonus. Data quality: how many rows are VERIFIED?")
    for table in ["institutions", "bursaries", "application_periods", "admission_requirements",
                  "careers", "subjects"]:
        df = load_clean(table)
        if df.empty:
            continue
        verified = int((df["verification_status"] == "VERIFIED").sum())
        say(f"   {table:<24} {verified:>5} verified of {len(df):>5} rows")


def main():
    go_to_script_folder()
    OUTPUT_FOLDER.mkdir(exist_ok=True)
    say(f"DATA ANALYSIS - {TODAY}")
    say("=" * 60)
    for question in (q1_institutions, q2_bursary_fields, q3_closing_soon, q4_aps_distribution,
                     q5_subjects, q6_bursary_requirements, bonus_date_types, bonus_data_quality):
        try:
            question()
        except Exception as problem:             # one failing question must not stop the others
            say(f"   ERROR in {question.__name__}: {type(problem).__name__}: {problem}")
    (OUTPUT_FOLDER / "analysis_summary.txt").write_text("\n".join(summary_lines) + "\n", encoding="utf-8")
    say("\nSaved analysis_output/analysis_summary.txt")


if __name__ == "__main__":
    main()
