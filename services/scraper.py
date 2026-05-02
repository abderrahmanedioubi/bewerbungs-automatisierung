"""Job board scraping for Ausbildung listings."""
import re
import httpx
from bs4 import BeautifulSoup
from urllib.parse import urljoin, quote
from database.db import insert_job


HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "de-DE,de;q=0.9,en;q=0.8",
}

# ── Search keywords for each specialty ────────────────
SEARCH_QUERIES = [
    "Fachinformatiker Systemintegration",
    "Fachinformatiker Anwendungsentwicklung",
    "Fachinformatiker Daten Prozessanalyse",
    "Kaufmann Digitalisierungsmanagement",
    "Duales Studium Informatik",
    "Duales Studium IT",
]


async def scrape_ausbildung_de(max_pages=5):
    """
    Scrape ausbildung.de for IT Ausbildung listings.
    Returns count of new jobs inserted.
    """
    from config.settings import SPECIALTY_MAP
    
    # Collect all keywords from all specialties for strict filtering
    all_keywords = set()
    for spec in SPECIALTY_MAP.values():
        all_keywords.update(spec.get("keywords", []))
    
    # Add some base mandatory keywords
    mandatory_keywords = {
        "fachinformatik", "informatik", "it-", "it ", 
        "digitalisierungsmanagement", "kaufmann", "kauffrau",
        "systemintegration", "anwendungsentwicklung", "daten", "analyse",
        "programmierung", "software", "netzwerk", "server"
    }
    all_keywords.update(mandatory_keywords)

    new_count = 0
    base_url = "https://www.ausbildung.de"

    async with httpx.AsyncClient(headers=HEADERS, timeout=15, follow_redirects=True) as client:
        for query in SEARCH_QUERIES:
            for page in range(1, max_pages + 1):
                url = f"{base_url}/suche/?what={quote(query)}&where=&page={page}"
                try:
                    resp = await client.get(url)
                    if resp.status_code != 200:
                        break

                    soup = BeautifulSoup(resp.text, "html.parser")

                    # Find job listing links - ausbildung.de uses /stellen/ URLs
                    listing_links = soup.find_all("a", href=True)
                    job_links = [
                        a for a in listing_links
                        if "/stellen/" in a.get("href", "") and a.get_text(strip=True)
                    ]

                    if not job_links:
                        break

                    for link in job_links:
                        href = urljoin(base_url, link["href"])
                        text = link.get_text(separator=" ", strip=True)

                        # Extract company and title from the listing text
                        # Format is typically: "Title bei Company Location Date"
                        parts = text.split("bei ")
                        title = parts[0].strip() if parts else text
                        company = ""
                        location = ""

                        if len(parts) > 1:
                            rest = parts[1]
                            # Try to extract company (before location/date)
                            company_parts = rest.split("\n")
                            company = company_parts[0].strip()

                        if not title or not company:
                            continue

                        title_lower = title.lower()
                        
                        # Hard reject useless university ads that pollute ausbildung.de
                        if any(bad in title_lower for bad in [
                            "bachelor", "master", "b.a.", "b.sc.", "b.eng.", "ll.b.",
                            "soziale arbeit", "gesundheit", "marketing", "pflege", 
                            "logistik", "business administration", "dozent", "physiotherapie",
                            "fernstudium", "bwl", "maschinenbau", "elektrotechnik",
                            "handwerk", "verkauf", "einzelhandel", "lager", "medizin"
                        ]):
                            continue

                        # Keep only valid IT listings that match at least one keyword
                        if not any(kw in title_lower for kw in all_keywords):
                            continue

                        job_id = insert_job(
                            source="ausbildung.de",
                            url=href,
                            company=company,
                            title=title[:200],
                            location=location,
                        )
                        if job_id:
                            new_count += 1

                except Exception as e:
                    print(f"[scraper] Error on {url}: {e}")
                    continue

    return new_count


async def scrape_job_page(url):
    """
    Scrape a single job posting page for its full description text.
    Returns the cleaned text or None.
    """
    async with httpx.AsyncClient(headers=HEADERS, timeout=15, follow_redirects=True) as client:
        try:
            resp = await client.get(url)
            if resp.status_code != 200:
                return None

            soup = BeautifulSoup(resp.text, "html.parser")

            # Remove non-content elements
            for tag in soup(["script", "style", "nav", "footer", "header", "aside"]):
                tag.extract()

            text = soup.get_text(separator="\n")
            lines = [line.strip() for line in text.splitlines() if line.strip()]
            clean = "\n".join(lines)
            return clean[:8000]  # Cap at 8000 chars for API input

        except Exception as e:
            print(f"[scraper] Failed to scrape {url}: {e}")
            return None


async def add_manual_job(url=None, company="", title="", description="", location=""):
    """
    Add a job manually by providing the URL and/or details.
    If URL is provided and description is empty, scrape the page.
    """
    if url and not description:
        description = await scrape_job_page(url) or ""

    if not company and not title:
        return None

    job_id = insert_job(
        source="manual",
        url=url or "",
        company=company,
        title=title,
        location=location,
        description=description,
    )
    return job_id


async def add_quick_link(url: str):
    """
    Given just a URL, extract basic details and insert it.
    """
    async with httpx.AsyncClient(headers=HEADERS, timeout=15, follow_redirects=True) as client:
        try:
            resp = await client.get(url)
            if resp.status_code != 200:
                return None
                
            soup = BeautifulSoup(resp.text, "html.parser")
            
            # Try to get title from <title> tag
            page_title = soup.title.string if soup.title else ""
            
            # Ausbildung.de title format: "Title bei Company | Ausbildung.de"
            company = "Unknown Company"
            job_title = "Unknown Job"
            
            if " bei " in page_title:
                parts = page_title.split("|")[0].split(" bei ")
                job_title = parts[0].strip()
                if len(parts) > 1:
                    company = parts[1].strip()
            else:
                job_title = page_title.split("-")[0].split("|")[0].strip() or "Manual Link Job"

            # Remove non-content elements for description
            for tag in soup(["script", "style", "nav", "footer", "header", "aside"]):
                tag.extract()

            text = soup.get_text(separator="\n")
            lines = [line.strip() for line in text.splitlines() if line.strip()]
            description = "\n".join(lines)[:8000]

            job_id = insert_job(
                source="manual_link",
                url=url,
                company=company,
                title=job_title,
                location="",
                description=description,
            )
            return job_id

        except Exception as e:
            print(f"[scraper] Failed quick link {url}: {e}")
            return None


async def enrich_job_descriptions(jobs):
    """
    Scrape full descriptions for jobs that don't have one yet.
    """
    enriched = 0
    async with httpx.AsyncClient(headers=HEADERS, timeout=15, follow_redirects=True) as client:
        for job in jobs:
            if job.get("description") or not job.get("url"):
                continue
            try:
                desc = await scrape_job_page(job["url"])
                if desc:
                    from database.db import update_job
                    update_job(job["id"], description=desc)
                    enriched += 1
            except Exception:
                continue
    return enriched


def extract_emails_from_text(text):
    """Extract email addresses from text using regex."""
    pattern = r'[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}'
    emails = re.findall(pattern, text)
    # Filter out common false positives
    blocked = ['example.com', 'domain.com', 'email.com', 'test.com', 'placeholder']
    return [e for e in emails if not any(b in e.lower() for b in blocked)]


async def extract_emails_batch(jobs):
    """
    Try to extract recruiter emails from job pages.
    Updates the job's email field if found.
    """
    found = 0
    async with httpx.AsyncClient(headers=HEADERS, timeout=15, follow_redirects=True) as client:
        for job in jobs:
            if job.get('email') or not job.get('url'):
                continue
            try:
                resp = await client.get(job['url'])
                if resp.status_code != 200:
                    continue

                soup = BeautifulSoup(resp.text, 'html.parser')

                # Method 1: Look for mailto links
                emails = []
                for a in soup.find_all('a', href=True):
                    if a['href'].startswith('mailto:'):
                        email = a['href'].replace('mailto:', '').split('?')[0].strip()
                        if email:
                            emails.append(email)

                # Method 2: Regex scan the page text
                if not emails:
                    page_text = soup.get_text()
                    emails = extract_emails_from_text(page_text)

                if emails:
                    from database.db import update_job
                    update_job(job['id'], email=emails[0])
                    found += 1

            except Exception:
                continue
    return found
