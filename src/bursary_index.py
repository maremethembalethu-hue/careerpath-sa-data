
import csv
from pathlib import Path
from urllib.parse import urlparse

from bs4 import BeautifulSoup

from common import go_to_script_folder
from scraper import TODAY, Blocked, Fetcher, get_links

HOME = "https://www.zabursaries.co.za/"
OUTPUT_FILE = Path("research/raw/bursary_index.csv")
COLUMNS = ["bursary_name", "category", "listing_url", "official_application_url",
           "source_site", "date_accessed", "verification_status", "notes"]

# First part of the web address -> readable category (taken from the site's own menu)
CATEGORY_LABELS = {
    "accounting-bursaries-south-africa": "Accounting",
    "music-and-performing-arts-bursaries-south-africa": "Arts",
    "commerce-bursaries-south-africa": "Commerce",
    "computer-science-it-bursaries-south-africa": "Computer Science & IT",
    "construction-and-built-environment-bursaries-south-africa": "Construction & Built Environment",
    "education-bursaries-south-africa": "Education",
    "engineering-bursaries-south-africa": "Engineering",
    "general-bursaries-south-africa": "General",
    "government-bursaries-south-africa": "Government",
    "international-scholarships-bursaries-south-africa": "International",
    "law-bursaries-south-africa": "Law",
    "mba-postgraduate": "MBA & Postgraduate",
    "medical-bursaries-south-africa": "Medical",
    "science-bursaries-south-africa": "Science",
}
GENERIC_LINK_TEXT = {"read more", "more", "apply", "apply now", "view", "click here", ""}


def path_parts(url):
    return [part for part in urlparse(url).path.split("/") if part]


def on_this_site(url):
    return urlparse(url).netloc.endswith("zabursaries.co.za")


def find_listings(links):
    """Links shaped like  /<category>/<bursary-name>/   are individual bursary listings."""
    found = {}
    for url, text in links:
        parts = path_parts(url)
        if on_this_site(url) and len(parts) == 2 and parts[0] in CATEGORY_LABELS:
            if text.lower() in GENERIC_LINK_TEXT:
                continue
            found[url] = (text, CATEGORY_LABELS[parts[0]])
    return found


def find_category_pages(links):
   # Links shaped like  /<category>/   are the category pages (one per field of study)
    pages = []
    for url, _ in links:
        parts = path_parts(url)
        if on_this_site(url) and len(parts) == 1 and parts[0] in CATEGORY_LABELS and url not in pages:
            pages.append(url)
    return pages


def main():
    go_to_script_folder()
    fetcher = Fetcher(delay=3.0, use_cache=True, ignore_unreadable_robots=False)

    try:
        home_links = get_links(BeautifulSoup(fetcher.get(HOME), "html.parser"), HOME)
    except Blocked as problem:
        raise SystemExit(f"Not allowed to read the home page ({problem}). Stopping, as we should.")

    listings = find_listings(home_links)
    category_pages = find_category_pages(home_links)
    print(f"Home page: {len(listings)} listings, {len(category_pages)} category pages found")

    for page_url in category_pages:
        try:
            links = get_links(BeautifulSoup(fetcher.get(page_url), "html.parser"), page_url)
        except Blocked as problem:
            print(f"   skipped {page_url}: {problem}")
            continue
        except Exception as problem:
            print(f"   skipped {page_url}: {type(problem).__name__}: {problem}")
            continue
        for url, value in find_listings(links).items():
            listings.setdefault(url, value)

    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(OUTPUT_FILE, "w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=COLUMNS)
        writer.writeheader()
        for url, (name, category) in sorted(listings.items(), key=lambda item: (item[1][1], item[1][0])):
            writer.writerow({
                "bursary_name": name, "category": category, "listing_url": url,
                "official_application_url": "", "source_site": "zabursaries.co.za",
                "date_accessed": TODAY, "verification_status": "PENDING",
                "notes": "Directory entry only. Get requirements and dates from the funder's official page.",
            })

    print(f"\nSaved {len(listings)} bursary names to {OUTPUT_FILE}")
    counts = {}
    for _, category in listings.values():
        counts[category] = counts.get(category, 0) + 1
    for category, number in sorted(counts.items(), key=lambda item: -item[1]):
        print(f"   {category:<34} {number:>5}")


if __name__ == "__main__":
    main()