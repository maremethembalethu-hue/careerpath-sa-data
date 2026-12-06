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
USER_AGENT = "CareerPathSA/0.2 (student project; contact: thembasfiso36@gmail.com)"

current_dir = Path(__file__).resolve().parent
OUTPUT_FOLDER =  current_dir / "data/raw"   # CSV results go here
CACHE_FOLDER = current_dir / ".cache"          # downloaded pages are saved here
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

# TURNING PAGES INTO ROWS

def log(writers, src, url, status, detail):
   # Print a progress line AND record it in scrape_log.csv.
    print(f"[{status:>12}] {src['id']:<16} {detail[:100]}")
    writers["scrape_log"].write(dict(source_id=src["id"], url=url, status=status,
                                     detail=detail, date=TODAY))


def save_raw_page(src, url, title, headings, date_pairs, file_links, lines, writers):
    # One summary row per page: title, headings, dates seen, files linked.
    unique_dates = list(dict.fromkeys(d for d, _ in date_pairs))     # keep order, drop repeats
    file_text = " | ".join(f"{label or 'file'} -> {u}" for u, label in file_links[:15])
    writers["raw_pages"].write(dict(
        source_id=src["id"], module=src["module"], url=url, title=title,
        headings=" | ".join(h for h in headings if h),
        date_mentions=" | ".join(unique_dates)[:500],
        file_links=file_text, text_excerpt=" ".join(lines)[:600],
        date_accessed=TODAY, verification_status="PENDING"))


def save_application_dates(src, url, date_pairs, writers):
   # opening / closing / residence / funding dates, kept apart.
    for date_text, sentence in date_pairs:
        writers["application_periods"].write(dict(
            institution=src["name"], source_id=src["id"],
            intake_year=guess_intake_year(sentence + " " + date_text),
            date_type=classify_date(sentence), date_text=date_text,
            context=sentence[:300], source_url=url,
            date_accessed=TODAY, verification_status="PENDING"))


def save_admission_requirement_lines(src, url, lines, writers):
    # We store the ORIGINAL SENTENCE and only a guessed APS number.  We do not
    # interpret it - you check it against the prospectus.
    saved = 0
    for line in lines:
        if saved >= MAX_REQUIREMENT_ROWS_PER_PAGE:
            break
        if not (15 < len(line) < 300):
            continue
        mentions_aps = APS_RE.search(line)
        subject_with_number = SUBJECT_RE.search(line) and re.search(r"\d", line)
        if not (mentions_aps or subject_with_number):
            continue

        aps_match = APS_VALUE_RE.search(line)
        writers["admission_requirements"].write(dict(
            institution=src["name"], source_id=src["id"], intake_year=guess_intake_year(line),
            aps_value=aps_match.group(1) if aps_match else "",
            requirement_text=line, source_url=url,
            date_accessed=TODAY, verification_status="PENDING"))
        saved += 1


def save_bursary(src, url, title, lines, date_pairs, links, writers):
    # one candidate bursary row per bursary page.
    closing_dates = []
    for date_text, sentence in date_pairs:
        if classify_date(sentence) == "closing":
            closing_dates.append(date_text)

    apply_url = ""
    for link_url, link_text in links:
        if re.search(r"apply|application|portal", link_url + " " + link_text, re.I):
            apply_url = link_url
            break

    writers["bursaries"].write(dict(
        bursary_name=title, organisation=src["name"], summary=" ".join(lines)[:400],
        closing_date_text=" | ".join(dict.fromkeys(closing_dates)),
        official_application_url=apply_url, source_url=url,
        date_accessed=TODAY, verification_status="PENDING"))


def save_institution(src, writers):
    # Province/city/registration are left empty on purpose - fill them in by hand from the DHET master list.
    writers["institutions"].write(dict(
        institution_name=src["name"], institution_type=src["institution_type"],
        province="", city="", official_website=src["url"], registration_info="",
        source_url=src["url"], date_accessed=TODAY, verification_status="PENDING"))


def save_caps_documents(url, file_links, writers):
    """Doc 2 module 2: the list of official CAPS curriculum documents."""
    for file_url, label in file_links:
        phase = ""
        for candidate in ("Foundation", "Intermediate", "Senior", "FET"):
            if candidate.lower() in label.lower():
                phase = candidate
                break
        writers["subjects"].write(dict(
            document_name=label, phase=phase, document_url=file_url, source_url=url,
            date_accessed=TODAY, verification_status="PENDING"))


def read_linked_pdfs(src, file_links, fetcher, writers, args, state):
    # Optionally open relevant PDFs and mine them too.
    for file_url, label in file_links:
        if state["pdfs_read"] >= args.pdfs:
            break
        if file_url in state["pdfs_seen"] or not PDF_WANTED_RE.search(f"{label} {file_url}"):
            continue
        state["pdfs_seen"].add(file_url)

        try:
            text = read_pdf_text(fetcher.get(file_url, binary=True))
        except Blocked as problem:
            log(writers, src, file_url, "blocked", str(problem))
            continue
        except Exception as problem:             # not a PDF, corrupt
            log(writers, src, file_url, "skipped-file", f"{type(problem).__name__}: {problem}")
            continue

        state["pdfs_read"] += 1
        pdf_lines = [clean_spaces(x) for x in text.splitlines() if x.strip()]
        writers["raw_pages"].write(dict(
            source_id=src["id"], module=src["module"], url=file_url, title=label,
            text_excerpt=" ".join(pdf_lines)[:600], date_accessed=TODAY,
            verification_status="PENDING"))
        pdf_pairs = find_date_sentences(pdf_lines)
        save_application_dates(src, file_url, pdf_pairs, writers)
        save_admission_requirement_lines(src, file_url, pdf_lines, writers)


def process_page(src, url, html, writers, fetcher, args, state):
    # Everything we do with ONE downloaded page.  Returns its links.
    soup = BeautifulSoup(html, "html.parser")               

    # FIND 
    title = clean_spaces(soup.title.get_text()) if soup.title else ""
    headings = [clean_spaces(h.get_text(" ")) for h in soup.find_all(["h1", "h2", "h3"])][:15]
    links = get_links(soup, url)
    file_links = [(u, label) for u, label in links if is_file_link(u)]
    lines = get_page_lines(soup)
    date_pairs = find_date_sentences(lines)

    # SAVE
    save_raw_page(src, url, title, headings, date_pairs, file_links, lines, writers)

    if src["module"] in ("institutions", "application", "bursaries"):
        save_application_dates(src, url, date_pairs, writers)
    if src["module"] in ("institutions", "application"):
        save_admission_requirement_lines(src, url, lines, writers)
    if src["module"] == "bursaries":
        save_bursary(src, url, title, lines, date_pairs, links, writers)
    if src["institution_type"] and not state["institution_saved"]:
        state["institution_saved"] = True
        save_institution(src, writers)
    if src["kind"] == "caps":
        save_caps_documents(url, file_links, writers)
    if args.pdfs:
        read_linked_pdfs(src, file_links, fetcher, writers, args, state)

    return links


def pick_links_to_follow(start_url, links, already_seen, limit):
    #Choose up to `limit` same-website links that look like admissions/dates pages.
    start_site = urlparse(start_url).netloc
    picked = []
    for link_url, label in links:
        if urlparse(link_url).netloc != start_site:      # stay on the same website
            continue
        if link_url in already_seen or link_url in picked or is_file_link(link_url):
            continue
        if FOLLOW_RE.search(f"{link_url} {label}"):
            picked.append(link_url)
        if len(picked) >= limit:
            break
    return picked


#  a search FORM instead of a normal page 
def scrape_saqa(src, fetcher, writers, queries):
    # Some data hides behind a search form.  We read the form, fill in the
    # qualification-title box ourselves, and POST it - just like a browser does.
    base_url = src["url"]
    soup = BeautifulSoup(fetcher.get(base_url), "html.parser")
    form = soup.find("form")
    if not form:
        log(writers, src, base_url, "error", "no search form found on page")
        return

    action_url = urljoin(base_url, form.get("action") or base_url)
    form_values = {}
    title_field = None
    for box in form.find_all(["input", "select", "textarea"]):
        field_name = box.get("name")
        if not field_name:
            continue
        box_type = (box.get("type") or "text").lower()
        if box.name == "input" and box_type in ("text", "search"):
            form_values[field_name] = ""
            if title_field is None or re.search(r"title", field_name, re.I):
                title_field = field_name
        elif box.name == "input" and box_type in ("hidden", "submit"):
            form_values[field_name] = box.get("value", "")
        elif box.name == "select":
            blank_option = next((o for o in box.find_all("option") if not o.get("value")), None)
            if blank_option is not None:
                form_values[field_name] = ""

    if not title_field:
        log(writers, src, base_url, "error", "could not find the qualification title field")
        return

    for query in queries:
        data = dict(form_values)
        data[title_field] = query
        try:
            results = BeautifulSoup(fetcher.post(action_url, data), "html.parser")
        except Exception as problem:
            log(writers, src, action_url, "error", f"query '{query}': {type(problem).__name__}: {problem}")
            continue

        count = 0
        for link in results.find_all("a", href=re.compile(r"id=(\d+)")):
            if "qual" not in link["href"].lower():
                continue
            qualification_id = re.search(r"id=(\d+)", link["href"]).group(1)
            table_row = link.find_parent("tr")
            row_text = clean_spaces(table_row.get_text(" ")) if table_row else ""
            nqf = re.search(r"NQF\s*Level\s*(\d+)", row_text, re.I)
            writers["qualifications"].write(dict(
                qualification_id=qualification_id, qualification_title=clean_spaces(link.get_text(" ")),
                nqf_level=nqf.group(1) if nqf else "", row_text=row_text[:300], query=query,
                source_url=urljoin(base_url, link["href"]),
                date_accessed=TODAY, verification_status="PENDING"))
            count += 1
        log(writers, src, action_url, "ok", f"query '{query}': {count} result rows (first page only)")

# RUN EVERYTHING

class RunSettings:
    follow = 5                  # admission/apply/dates links to open per source
    pdfs = 3                    # relevant PDFs (prospectus, closing dates) to read per source
    delay = 6.0                 # seconds to wait between requests to ONE website
    use_cache = True            # True = never download the same page twice
    allow_unreadable_robots = False
    career_page_limit = 150     # max pages crawled on EACH career website
    career_depth = 3            # how many link-clicks deep to go from the start page
    import_onet = True          # download the O*NET occupation list (about 1,000 careers)
    saqa_queries = ("Computer Science,Information Technology,Software,Engineering,Civil Engineering,"
                    "Electrical Engineering,Mechanical Engineering,Nursing,Medicine,Pharmacy,Education,"
                    "Teaching,Accounting,Law,Commerce,Finance,Marketing,Management,Agriculture,Psychology,"
                    "Social Work,Architecture,Mathematics,Physics,Chemistry,Biology,Design,Journalism,"
                    "Hospitality,Tourism,Public Administration")


# The order the modules are scraped in (same order as doc 2).
MODULE_ORDER = ["careers", "subjects", "institutions", "qualifications",
                "bursaries", "application", "labour"]

# Career websites we crawl page by page ("every career possible").
CAREER_CRAWL_IDS = {"ncap", "khetha"}

# Links on career sites that are worth following.
CAREER_LINK_RE = re.compile(r"career|occupation|job|profession|qualification|learnership|"
                            r"apprentice|trade|field|study|industry|sector", re.I)

# A new CSV for careers (it did not exist in COLUMNS before).
COLUMNS["careers"] = ["career_name", "onet_code", "description", "source_id", "source_url",
                      "licence_note", "date_accessed", "verification_status"]


def pick_career_links(start_url, links, already_seen, queued, limit=200):
    # Same idea as pick_links_to_follow, but for career pages
    start_site = urlparse(start_url).netloc
    picked = []
    for link_url, label in links:
        if urlparse(link_url).netloc != start_site:          # stay on the same website
            continue
        if link_url in already_seen or link_url in queued or link_url in picked:
            continue
        if is_file_link(link_url):
            continue
        if CAREER_LINK_RE.search(f"{link_url} {label}"):
            picked.append(link_url)
        if len(picked) >= limit:
            break
    return picked


def save_career_page(src, url, html, writers):
    # One row per career page: its name (the <h1> heading) and a short description.
    soup = BeautifulSoup(html, "html.parser")
    heading = soup.find("h1")
    if heading:
        name = clean_spaces(heading.get_text(" "))
    elif soup.title:
        name = clean_spaces(soup.title.get_text())
    else:
        name = ""
    lines = get_page_lines(soup)
    long_lines = [line for line in lines if len(line) > 60]
    writers["careers"].write(dict(
        career_name=name, onet_code="", description=" ".join(long_lines)[:600],
        source_id=src["id"], source_url=url, licence_note="",
        date_accessed=TODAY, verification_status="PENDING"))


def import_onet(src, fetcher, writers):
    import zipfile

    page_url = src["url"]
    soup = BeautifulSoup(fetcher.get(page_url), "html.parser")

    zip_url = ""
    for link_url, label in get_links(soup, page_url):
        lowered = link_url.lower()
        if lowered.endswith(".zip") and "text" in lowered:
            zip_url = link_url
            break
    if not zip_url:
        log(writers, src, page_url, "error", "no O*NET text-database .zip link found on the page")
        return

    zip_bytes = fetcher.get(zip_url, binary=True)
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as archive:
        file_name = None
        for name in archive.namelist():
            if name.lower().endswith("occupation data.txt"):
                file_name = name
                break
        if file_name is None:
            log(writers, src, zip_url, "error", "'Occupation Data.txt' not found inside the zip")
            return
        text = archive.read(file_name).decode("utf-8", errors="replace")

    count = 0
    for row in csv.DictReader(io.StringIO(text), delimiter="\t"):      # tab-separated file
        writers["careers"].write(dict(
            career_name=row.get("Title", ""), onet_code=row.get("O*NET-SOC Code", ""),
            description=row.get("Description", ""), source_id="onet", source_url=zip_url,
            licence_note="Contains information from O*NET, developed under the sponsorship of "
                         "the US Department of Labor/ETA. Check the current licence terms.",
            date_accessed=TODAY, verification_status="PENDING"))
        count += 1
    log(writers, src, zip_url, "ok", f"imported {count} O*NET occupations")


def run_source(src, fetcher, writers, args):
    #  special sources 
    if src["id"] == "onet":
        if not args.import_onet:
            log(writers, src, src["url"], "skipped", "import_onet is switched off in RunSettings")
            return
        try:
            import_onet(src, fetcher, writers)
        except Blocked as problem:
            log(writers, src, src["url"], "blocked", str(problem))
        except Exception as problem:
            log(writers, src, src["url"], "error", f"{type(problem).__name__}: {problem}")
        return

    if src["mode"] == "download":
        log(writers, src, src["url"], "manual",
            "Do not scrape: download the files by hand from this page and check the licence")
        return

    if src["kind"] == "saqa":
        queries = [q.strip() for q in args.saqa_queries.split(",") if q.strip()]
        try:
            scrape_saqa(src, fetcher, writers, queries)
        except Blocked as problem:
            log(writers, src, src["url"], "blocked", str(problem))
        except Exception as problem:
            log(writers, src, src["url"], "error", f"{type(problem).__name__}: {problem}")
        return

    #  normal and career sources --
    is_career_crawl = src["id"] in CAREER_CRAWL_IDS
    if is_career_crawl:
        page_limit = args.career_page_limit
        max_depth = args.career_depth
    else:
        page_limit = 1 + args.follow
        max_depth = 1

    state = {"institution_saved": False, "pdfs_read": 0, "pdfs_seen": set()}
    seen = set()
    queued = {src["url"]}
    queue = [(src["url"], 0)]           # (url, depth).  depth 0 = the start page
    pages_done = 0

    while queue and pages_done < page_limit:
        url, depth = queue.pop(0)
        if url in seen:
            continue
        seen.add(url)

        try:
            html = fetcher.get(url, render=(src["mode"] == "playwright"))
        except Blocked as problem:
            log(writers, src, url, "blocked", str(problem))
            continue
        except Exception as problem:
            log(writers, src, url, "error", f"{type(problem).__name__}: {problem}")
            continue

        pages_done += 1
        links = process_page(src, url, html, writers, fetcher, args, state)
        if is_career_crawl:
            save_career_page(src, url, html, writers)
        log(writers, src, url, "ok", f"page {pages_done} captured")

        if depth < max_depth:
            if is_career_crawl:
                next_urls = pick_career_links(url, links, seen, queued)
            elif args.follow and depth == 0:
                next_urls = pick_links_to_follow(url, links, seen, args.follow)
            else:
                next_urls = []
            for next_url in next_urls:
                queued.add(next_url)
                queue.append((next_url, depth + 1))

def print_summary():
    # how many rows are in each CSV, and how the sources went."""
    print("\n" + "=" * 60)
    print("FINISHED - rows in each file")
    print("=" * 60)
    for name in COLUMNS:
        path = OUTPUT_FOLDER / f"{name}.csv"
        if path.exists():
            with open(path, newline="", encoding="utf-8") as f:
                rows = sum(1 for _ in csv.reader(f)) - 1          # minus the header line
            print(f"  {name + '.csv':<30} {max(rows, 0):>7} rows")

    log_path = OUTPUT_FOLDER / "scrape_log.csv"
    if log_path.exists():
        counts = {}
        with open(log_path, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                if row.get("date") == TODAY:
                    counts[row["status"]] = counts.get(row["status"], 0) + 1
        print("\nToday's results:", ", ".join(f"{k}={v}" for k, v in sorted(counts.items())))
        print("See scrape_log.csv for every 'blocked' or 'error' line.")
    print("\nEverything is UNVERIFIED (PENDING).")
    print("source before moving.")


def main():
    # Make the script work from its own folder, wherever the RUN button starts it.
    import os
    try:
        os.chdir(Path(__file__).resolve().parent)
    except NameError:
        pass                                         # e.g. pasted into a notebook

    if hasattr(sys.stdout, "reconfigure"):           # stops Windows console crashes
        sys.stdout.reconfigure(errors="replace")

    settings = RunSettings()

    # careers first, labour last.
    sources = sorted(SOURCES, key=lambda s: MODULE_ORDER.index(s["module"]))

    writers = {name: CsvWriter(name) for name in COLUMNS}
    fetcher = Fetcher(settings.delay, settings.use_cache, settings.allow_unreadable_robots)

    print(f"Starting: {len(sources)} sources. Pages already downloaded are reused, so you can")
    print("stop (Ctrl+C) and run again later without starting from zero.\n")

    try:
        for number, src in enumerate(sources, start=1):
            print(f"\n {number}/{len(sources)}  {src['module']}  >  {src['name']}")
            try:
                run_source(src, fetcher, writers, settings)
            except Exception as problem:             # one bad source must never stop the run
                log(writers, src, src["url"], "error", f"{type(problem).__name__}: {problem}")
    except KeyboardInterrupt:
        print("\nStopped early - everything collected so far has been saved.")

    print_summary()


if __name__ == "__main__":
    main()