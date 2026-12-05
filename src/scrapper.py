import csv
import hashlib
import io
import re
import sys
import time
from datetime import date
from pathlib import Path
from urllib.parse import urljoin, urlparse, urlunparse
from urllib.robotparser import RobotFileParser

import requests
from bs4 import BeautifulSoup


# We tell every website who we are.  CHANGE THE EMAIL before real use (I Will change it later).
USER_AGENT = "CareerPathSA-research/0.2 (student project; contact: CHANGE_ME@example.com)"

OUTPUT_FOLDER = Path("data/raw")   # CSV results go here
CACHE_FOLDER = Path(".cache")          # downloaded pages are saved here
TODAY = date.today().isoformat()       # e.g. "2026-12-05"


def make_source(source_id, name, module, url, mode="http", kind="page", institution_type=""):
    return {
        "id": source_id, "name": name, "module": module, "url": url,
        "mode": mode, "kind": kind, "institution_type": institution_type,
    }

#The 26 public universities from doc 2, section 4.
UNIVERSITIES = [
    ("up", "University of Pretoria", "https://www.up.ac.za/"),
    ("uj", "University of Johannesburg", "https://www.uj.ac.za/"),
    ("wits", "University of the Witwatersrand", "https://www.wits.ac.za/"),
    ("unisa", "University of South Africa", "https://www.unisa.ac.za/"),
    ("tut", "Tshwane University of Technology", "https://www.tut.ac.za/"),
    ("vut", "Vaal University of Technology", "https://www.vut.ac.za/"),
    ("nwu", "North-West University", "https://www.nwu.ac.za/"),
    ("uct", "University of Cape Town", "https://www.uct.ac.za/"),
    ("sun", "Stellenbosch University", "https://www.sun.ac.za/"),
    ("uwc", "University of the Western Cape", "https://www.uwc.ac.za/"),
    ("cput", "Cape Peninsula University of Technology", "https://www.cput.ac.za/"),
    ("ukzn", "University of KwaZulu-Natal", "https://ukzn.ac.za/"),
    ("dut", "Durban University of Technology", "https://www.dut.ac.za/"),
    ("unizulu", "University of Zululand", "https://www.unizulu.ac.za/"),
    ("mut", "Mangosuthu University of Technology", "https://www.mut.ac.za/"),
    ("ufs", "University of the Free State", "https://www.ufs.ac.za/"),
    ("cut", "Central University of Technology", "https://www.cut.ac.za/"),
    ("ul", "University of Limpopo", "https://www.ul.ac.za/"),
    ("univen", "University of Venda", "https://www.univen.ac.za/"),
    ("smu", "Sefako Makgatho Health Sciences University", "https://www.smu.ac.za/"),
    ("ump", "University of Mpumalanga", "https://www.ump.ac.za/"),
    ("spu", "Sol Plaatje University", "https://www.spu.ac.za/"),
    ("nmu", "Nelson Mandela University", "https://www.mandela.ac.za/"),
    ("ufh", "University of Fort Hare", "https://www.ufh.ac.za/"),
    ("rhodes", "Rhodes University", "https://www.ru.ac.za/"),
    ("wsu", "Walter Sisulu University", "https://www.wsu.ac.za/"),
]



SOURCES = [
    # Career discovery
    make_source("ncap", "National Career Advice Portal (NCAP)", "careers",
                "https://ncap.careerhelp.org.za/", mode="playwright"),
    make_source("khetha", "Khetha - Career Development Services", "careers", "https://www.careerhelp.org.za/"),
    make_source("dhet_home", "DHET", "careers", "https://www.dhet.gov.za/"),
    make_source("statssa_home", "Statistics South Africa", "careers", "https://www.statssa.gov.za/"),
    make_source("onet", "O*NET (download the database files by hand)", "careers",
                "https://www.onetcenter.org/database.html", mode="download"),

    # Subjects and marks 
    make_source("dbe_caps", "DBE - CAPS documents", "subjects",
                "https://www.education.gov.za/Curriculum/CurriculumAssessmentPolicyStatements(CAPS).aspx",
                kind="caps"),
    make_source("gov_caps", "gov.za - What is CAPS?", "subjects", "https://www.gov.za/faq/education/what-caps"),
    make_source("dbe_home", "Department of Basic Education", "subjects", "https://www.education.gov.za/"),
    make_source("dbe_exams", "DBE - Examinations", "subjects", "https://www.education.gov.za/Examinations.aspx"),

    # Institutions and qualifications
    make_source("dhet_master", "DHET Master Lists", "institutions",
                "https://www.dhet.gov.za/SitePages/MasterLists.aspx"),
    make_source("saqa", "SAQA Registered Qualifications Database", "qualifications",
                "https://regqs.saqa.org.za/search.php", kind="saqa"),
    make_source("che", "Council on Higher Education", "institutions", "https://www.che.ac.za/"),
    make_source("umalusi", "Umalusi - Accreditation", "institutions",
                "https://www.umalusi.org.za/services/accreditation/"),

    # Bursaries and scholarships
    make_source("nsfas", "NSFAS", "bursaries", "https://www.nsfas.org.za/"),
    make_source("gov_bursary", "gov.za - Bursary guidance", "bursaries",
                "https://www.gov.za/faq/education/where-can-i-get-bursaryfunds-further-my-studies"),
    make_source("funza", "Funza Lushaka", "bursaries", "https://www.education.gov.za/Programmes/FunzaLushaka.aspx"),
    make_source("nsf", "National Skills Fund", "bursaries", "https://nsf.org.za/bursaries-and-scholarships/"),
    make_source("dhet_bursary", "DHET - bursary announcements", "bursaries", "https://www.dhet.gov.za/"),
    make_source("nyda", "National Youth Development Agency", "bursaries", "https://www.nyda.gov.za/"),
    make_source("merseta", "merSETA", "bursaries", "https://www.merseta.org.za/"),
    make_source("mict", "MICT SETA", "bursaries", "https://www.mict.org.za/"),
    make_source("etdp", "ETDP SETA", "bursaries", "https://www.etdpseta.org.za/"),
    make_source("fasset", "FASSET", "bursaries", "https://www.fasset.org.za/"),
    make_source("sasol", "Sasol bursaries", "bursaries", "https://www.sasolbursaries.com/"),

    # Application dates and admission requirements
    make_source("uct_keydates", "University of Cape Town", "application",
                "https://www.uct.ac.za/students/applications/key-dates"),
    make_source("uct_nsc", "University of Cape Town", "application",
                "https://uct.ac.za/students/applications-admission-requirements/national-senior-certificate-requirements"),
    make_source("wits_apply", "University of the Witwatersrand", "application",
                "https://www.wits.ac.za/undergraduate/apply-to-wits/"),
    make_source("wits_timelines", "University of the Witwatersrand", "application",
                "https://www.wits.ac.za/undergraduate/apply-to-wits/timelines/"),
    make_source("wits_entry", "University of the Witwatersrand", "application",
                "https://www.wits.ac.za/undergraduate/entry-requirements/"),
    make_source("uj_apply", "University of Johannesburg", "application", "https://www.uj.ac.za/"),
    make_source("up_apply", "University of Pretoria", "application", "https://www.up.ac.za/"),
    make_source("tut_closing", "Tshwane University of Technology", "application",
                "https://www.tut.ac.za/programme-closing-dates/"),
    make_source("unisa_apply", "University of South Africa", "application",
                "https://www.unisa.ac.za/sites/corporate/default/Apply-for-admission"),
    make_source("cao", "Central Applications Office (CAO)", "application", "https://www.cao.ac.za/"),
    make_source("nsfas_dates", "NSFAS - application periods", "application", "https://www.nsfas.org.za/"),

    # labour-market context 
    make_source("statssa_qlfs", "Stats SA - Quarterly Labour Force Survey", "labour",
                "https://www.statssa.gov.za/?page_id=16408"),
    make_source("statssa_labour", "Stats SA - Labour Statistics Data Portal", "labour",
                "https://isibaloweb.statssa.gov.za/pages/labour.php"),
    make_source("dhet_demand", "DHET - Occupations in High Demand", "labour", "https://www.dhet.gov.za/"),
    make_source("saqa_home", "SAQA", "labour", "https://www.saqa.org.za/"),
    make_source("che_labour", "Council on Higher Education", "labour", "https://www.che.ac.za/"),
]

for uni_id, uni_name, uni_url in UNIVERSITIES:
    SOURCES.append(make_source(f"inst_{uni_id}", uni_name, "institutions", uni_url,
                               institution_type="public university"))
    
    
# OUTPUT: THE CSV FILES

COLUMNS = {
    "raw_pages": ["source_id", "module", "url", "title", "headings", "date_mentions",
                  "file_links", "text_excerpt", "date_accessed", "verification_status"],
    "application_periods": ["institution", "source_id", "intake_year", "date_type", "date_text",
                            "context", "source_url", "date_accessed", "verification_status"],
    "admission_requirements": ["institution", "source_id", "intake_year", "aps_value",
                               "requirement_text", "source_url", "date_accessed", "verification_status"],
    "bursaries": ["bursary_name", "organisation", "summary", "closing_date_text",
                  "official_application_url", "source_url", "date_accessed", "verification_status"],
    "institutions": ["institution_name", "institution_type", "province", "city", "official_website",
                     "registration_info", "source_url", "date_accessed", "verification_status"],
    "subjects": ["document_name", "phase", "document_url", "source_url", "date_accessed",
                 "verification_status"],
    "qualifications": ["qualification_id", "qualification_title", "nqf_level", "row_text", "query",
                       "source_url", "date_accessed", "verification_status"],
    "scrape_log": ["source_id", "url", "status", "detail", "date"],
}


class CsvWriter:
    # Appends rows to one CSV file and never writes the same row twice.

    def __init__(self, name):
        OUTPUT_FOLDER.mkdir(parents=True, exist_ok=True)
        self.path = OUTPUT_FOLDER / f"{name}.csv"
        self.fields = COLUMNS[name]
        self.seen = set()

        file_is_new = not self.path.exists()
        if not file_is_new:
            self._remember_existing_rows()

        self.file = open(self.path, "a", newline="", encoding="utf-8")
        self.writer = csv.DictWriter(self.file, fieldnames=self.fields, extrasaction="ignore")
        if file_is_new:
            self.writer.writeheader()

    def _make_key(self, row):
        """A row's 'fingerprint' = all its values except date_accessed."""
        parts = []
        for field in self.fields:
            if field != "date_accessed":
                parts.append(str(row.get(field, "")))
        return tuple(parts)

    def _remember_existing_rows(self):
        with open(self.path, newline="", encoding="utf-8") as old_file:
            for old_row in csv.DictReader(old_file):
                self.seen.add(self._make_key(old_row))

    def write(self, row):
        key = self._make_key(row)
        if key in self.seen:
            return
        self.seen.add(key)
        self.writer.writerow({field: row.get(field, "") for field in self.fields})
        self.file.flush()       # save to disk straight away

# when we are not allowed
class Blocked(Exception):
    pass

# THE POLITE FETCHER
class Fetcher:
    def __init__(self, delay, use_cache, ignore_unreadable_robots):
        self.session = requests.Session()           # reuses the connection
        self.session.headers["User-Agent"] = USER_AGENT
        self.delay = delay
        self.use_cache = use_cache
        self.ignore_unreadable_robots = ignore_unreadable_robots
        self.last_request_time = {}                
        self.robots_cache = {}                      

    #  robots.txt 
    def _load_robots(self, url):
        # Download and read https://site/robots.txt 
        site = urlparse(url)
        if site.netloc in self.robots_cache:
            return self.robots_cache[site.netloc]

        rules = None
        state = "allow-all"
        try:
            response = self.session.get(f"{site.scheme}://{site.netloc}/robots.txt", timeout=20)
            if response.status_code == 200:
                rules = RobotFileParser()
                rules.parse(response.text.splitlines())
                state = "parsed"
            elif 400 <= response.status_code < 500:
                state = "allow-all"        # site has no robots.txt: nothing forbidden
            else:
                state = "unreachable"      # server error: we cannot tell
        except requests.RequestException:
            state = "unreachable"

        self.robots_cache[site.netloc] = (rules, state)
        return self.robots_cache[site.netloc]

    def is_allowed(self, url):
        rules, state = self._load_robots(url)
        if state == "unreachable":
            return self.ignore_unreadable_robots     # default: play safe, skip
        if rules is None:
            return True
        return rules.can_fetch(USER_AGENT, url)

    #  politeness 
    def _wait_your_turn(self, url):
        site = urlparse(url).netloc
        seconds_since_last = time.time() - self.last_request_time.get(site, 0)
        if seconds_since_last < self.delay:
            time.sleep(self.delay - seconds_since_last)
        self.last_request_time[site] = time.time()

    def _check_and_wait(self, url):
        if not self.is_allowed(url):
            raise Blocked("robots.txt disallows this URL or could not be read")
        self._wait_your_turn(url)

    #  the actual download 
    def get(self, url, binary=False, render=False):
        # Return the page text .
        CACHE_FOLDER.mkdir(exist_ok=True)
        file_name = hashlib.sha1(url.encode()).hexdigest() + (".bin" if binary else ".html")
        cache_file = CACHE_FOLDER / file_name

        if self.use_cache and cache_file.exists():       # already downloaded before
            return cache_file.read_bytes() if binary else cache_file.read_text("utf-8")

        self._check_and_wait(url)
        print(f"      downloading {url[:90]}")

        if render:
            data = self._download_with_browser(url)
        else:
            response = self.session.get(url, timeout=30)
            if response.status_code in (403, 429):
                raise Blocked(f"HTTP {response.status_code} (bot protection or rate limit) - not bypassing")
            response.raise_for_status()                  # error for 404, 500, ...
            data = response.content if binary else response.text

        if binary:
            cache_file.write_bytes(data)
        else:
            cache_file.write_text(data, "utf-8")
        return data

    def post(self, url, form_data):
        # Submit a search form (used for SAQA).
        self._check_and_wait(url)
        response = self.session.post(url, data=form_data, timeout=30)
        response.raise_for_status()
        return response.text

    def _download_with_browser(self, url):
        # For sites that build their content with JavaScript.
        # A normal download would return an almost empty page
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            raise Blocked("playwright not installed: pip install playwright && playwright install chromium")
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            page = browser.new_page(user_agent=USER_AGENT)
            page.goto(url, wait_until="networkidle", timeout=45000)
            html = page.content()
            browser.close()
        return html


# Helpers
MONTHS = "January|February|March|April|May|June|July|August|September|October|November|December"

# Matches
DATE_RE = re.compile(rf"\b(\d{{1,2}}\s+(?:{MONTHS})(?:\s+\d{{4}})?)\b", re.I)

# A date is only interesting if its sentence contains one of these words
KEEP_RE = re.compile(r"open|clos|deadline|apply|application|residen|housing|due|registr|"
                     r"bursar|nsfas|fund|intake|submit", re.I)

# Links that point to a downloadable file
FILE_RE = re.compile(r"\.(pdf|xlsx?|csv|docx?)(\?|$)|LinkClick\.aspx\?fileticket|/download/", re.I)

# Which PDFs are worth reading, and which links are worth following
PDF_WANTED_RE = re.compile(r"prospectus|closing|requirement|handbook|dates|admission|entry|apply|"
                           r"application|bursar|guide|learner|change", re.I)
FOLLOW_RE = re.compile(r"admission|apply|application|closing|key-dates|entry-requirement|"
                       r"prospectus|bursar|funding|financial-aid|timeline", re.I)

# Admission requirements APS and subject lines
APS_RE = re.compile(r"\bAPS\b|admission point score", re.I)
APS_VALUE_RE = re.compile(r"\bAPS\b[^\d]{0,25}(\d{1,2})(?!\d)", re.I)   
SUBJECT_RE = re.compile(r"mathematics|mathematical literacy|physical science|life science|english|"
                        r"home language|accounting|information technology|\bNSC\b|"
                        r"national senior certificate", re.I)
MAX_REQUIREMENT_ROWS_PER_PAGE = 40


def clean_spaces(text):
    return re.sub(r"\s+", " ", text).strip()


def classify_date(sentence):
   # So we label each date by the words around it.
    t = sentence.lower()
    if re.search(r"residen|housing|accommodation", t):
        return "residence"
    if re.search(r"nsfas|bursar|funding|financial aid|scholarship", t):
        return "funding"
    if re.search(r"registration|orientation", t):
        return "registration"
    if re.search(r"clos|deadline|due|final date|no later", t):
        return "closing"
    if "open" in t:
        return "opening"
    return "other"


def guess_intake_year(text):
    # Looks for '2027 intake' / 'intake 2027'.  Returns '' if unsure.
    match = (re.search(r"(20\d\d)\s*(?:academic\s*)?(?:intake|entry|cycle|admission)", text, re.I)
             or re.search(r"(?:intake|entry|cycle|admission)\D{0,15}(20\d\d)", text, re.I))
    return match.group(1) if match else ""


def get_page_lines(soup):
    #Visible text of a page as a list of clean, non-repeated lines
    for junk in soup(["script", "style", "noscript", "svg"]):
        junk.decompose()                                  # remove code, keep words
    lines = []
    for raw_line in soup.get_text("\n").splitlines():
        line = clean_spaces(raw_line)
        if line and (not lines or lines[-1] != line):
            lines.append(line)
    return lines


def find_date_sentences(lines):

    pairs = []
    current_date = None
    lines_left = 0

    for line in lines:
        dates_in_line = DATE_RE.findall(line)
        if dates_in_line:
            current_date = dates_in_line[0]
            lines_left = 4
            text_without_dates = DATE_RE.sub("", line).strip(" -:*")
            if len(text_without_dates) > 15:             # the line explains itself
                for d in dates_in_line:
                    pairs.append((d, line))
        elif current_date and lines_left > 0 and 15 < len(line) < 300:
            pairs.append((current_date, line))
            lines_left -= 1

    return [(d, sentence) for d, sentence in pairs if KEEP_RE.search(sentence)]


def is_file_link(href):
    return bool(FILE_RE.search(href))


def get_links(soup, page_url):
    # All links on a page 
    links = []
    for a in soup.find_all("a", href=True):
        href = a["href"].strip()
        if href.startswith(("mailto:", "javascript:", "tel:", "#")):
            continue
        full = urlparse(urljoin(page_url, href))              # make relative links absolute
        full_url = urlunparse((full.scheme, full.netloc, full.path, full.params, full.query, ""))
        links.append((full_url, clean_spaces(a.get_text(" "))))
    return links


def read_pdf_text(pdf_bytes, max_pages=15):
   # Extract text from the first pages of a PDF
    from pypdf import PdfReader
    reader = PdfReader(io.BytesIO(pdf_bytes))
    return "\n".join((page.extract_text() or "") for page in reader.pages[:max_pages])
