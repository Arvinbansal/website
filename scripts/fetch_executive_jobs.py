#!/usr/bin/env python3
"""Fetch USA executive cybersecurity jobs into data/executive-jobs.json.

Keyless public sources are tried in order. Optional API keys add extra sources
when present. A failed run never wipes the last good dataset.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from html import unescape
from pathlib import Path
from direct_employers import (BOARD_TICKERS, BOARD_RESULTS, record_board, smart_jobs,
    workday_jobs, load_market_groups, annotate_jobs, coverage_report)

ROOT = Path(__file__).resolve().parents[1]
DATA_PATH = ROOT / "data" / "executive-jobs.json"
USER_AGENT = (
    "ArvinBansalJobsBot/1.0 (+https://github.com/arvinbansal1/website; "
    "executive cybersecurity listings)"
)
MIN_HEALTHY_JOBS = 8
REQUEST_TIMEOUT = 30

# Public ATS boards that publish JSON without a key. Tokens are the board slug.
GREENHOUSE_BOARDS = [
    "topsteptrader",
    "ians",
    "pingcap",
    "gleanwork",
    "tractcapitalmanagementlp",
    "accesso",
    "triplewhale",
    "workatbackbase",
    "cloudflare",
    "okta",
    "datadog",
    "stripe",
    "gitlab",
    "twilio",
    "dropbox",
    "figma",
    "asana",
    "mongodb",
    "elastic",
    "zscaler",
    "huntress",
    "coalition",
    "expel",
    "canonical",
    "airbnb",
    "reddit",
    "robinhood",
    "coinbase",
    "discord",
    "lyft",
    "pinterest",
    "squarespace",
    "duolingo",
    "grammarly",
    "boxinc",
    "twitch",
    "roblox",
    "unity3d",
    "epicgames",
    "riotgames",
]
LEVER_BOARDS = [
    "standtogether",
    "jobgether",
    "Way",
    "palantir",
    "netflix",
    "spotify",
    "shopify",
    "twilio",
    "anduril",
    "shieldai",
]
ASHBY_BOARDS = [
    "titan-msp",
    "notion",
    "ramp",
    "linear",
    "vercel",
    "openai",
    "anthropic",
    "retool",
    "rippling",
    "plaid",
    "vanta",
    "drata",
    "supabase",
    "replit",
    "mercury",
    "posthog",
    "clerk",
    "hex",
]

HIMALAYAS_QUERIES = [
    "CISO",
    "Chief Information Security Officer",
    "Chief Information Officer",
    "Chief Security Officer",
    "Chief Trust Officer",
    "Deputy CISO",
    "VP Information Security",
    "VP Cybersecurity",
    "Head of Security",
    "Head of Information Security",
    "Chief Executive Officer cybersecurity",
]

US_STATE_NAMES = {
    "alabama", "alaska", "arizona", "arkansas", "california", "colorado",
    "connecticut", "delaware", "florida", "georgia", "hawaii", "idaho",
    "illinois", "indiana", "iowa", "kansas", "kentucky", "louisiana", "maine",
    "maryland", "massachusetts", "michigan", "minnesota", "mississippi",
    "missouri", "montana", "nebraska", "nevada", "new hampshire", "new jersey",
    "new mexico", "new york", "north carolina", "north dakota", "ohio",
    "oklahoma", "oregon", "pennsylvania", "rhode island", "south carolina",
    "south dakota", "tennessee", "texas", "utah", "vermont", "virginia",
    "washington", "west virginia", "wisconsin", "wyoming",
    "district of columbia", "washington dc", "washington d.c.",
}
US_STATE_ABBR = {
    "al", "ak", "az", "ar", "ca", "co", "ct", "de", "fl", "ga", "hi", "id",
    "il", "in", "ia", "ks", "ky", "la", "me", "md", "ma", "mi", "mn", "ms",
    "mo", "mt", "ne", "nv", "nh", "nj", "nm", "ny", "nc", "nd", "oh", "ok",
    "or", "pa", "ri", "sc", "sd", "tn", "tx", "ut", "vt", "va", "wa", "wv",
    "wi", "wy", "dc",
}
US_CITY_HINTS = {
    "austin", "boston", "chicago", "denver", "seattle", "atlanta", "dallas",
    "houston", "miami", "philadelphia", "phoenix", "san francisco", "san jose",
    "los angeles", "new york", "arlington", "omaha", "santa clara", "mountain view",
    "palo alto", "irvine", "san diego", "minneapolis", "detroit", "charlotte",
    "raleigh", "nashville", "pittsburgh", "baltimore", "tampa", "orlando",
    "portland", "salt lake", "kansas city", "st louis", "st. louis",
    "washington", "mclean", "reston", "bethesda", "cambridge", "brooklyn",
    "jersey city", "newark", "richmond", "columbus", "indianapolis",
    "cincinnati", "cleveland", "milwaukee", "sacramento", "oakland",
}
NON_US_HINTS = {
    "israel", "jerusalem", "tel aviv", "amsterdam", "london", "berlin",
    "paris", "madrid", "dublin", "toronto", "vancouver", "montreal",
    "sydney", "melbourne", "singapore", "tokyo", "bangalore", "bengaluru",
    "hyderabad", "mumbai", "zurich", "geneva", "munich", "emea only",
    "uk only", "canada only", "europe only", "united kingdom", "germany",
    "netherlands", "france", "spain", "italy", "poland", "ireland",
    "australia", "india", "brazil", "mexico city",
}

EXCLUDE_TITLE = re.compile(
    r"\b("
    r"account executive|sales executive|sales director|sales manager|"
    r"account manager|business development|marketing|recruiter|recruiting|"
    r"intern|internship|coordinator|specialist|analyst|"
    r"software engineer|security engineer|staff engineer|principal engineer|"
    r"solutions engineer|sales engineer|customer success|"
    r"office of the c(?:iso|io)|executive assistant|"
    r"product manager|program manager|project manager|"
    r"chief innovation office|chief investment officer|"
    r"chief revenue officer|chief marketing officer|chief people officer|"
    r"chief financial officer|chief operating officer|"
    r"chief strategy officer|chief sales officer|chief of staff|"
    r"ciso strategy|ciso client|national security|"
    r"security operations|security engineering|security architecture|"
    r"detection engineering|appsec|application security"
    r")\b",
    re.I,
)
COMPANY_DISPLAY = {
    "titan-msp": "Titan",
    "standtogether": "Stand Together",
    "jobgether": "Jobgether",
    "topsteptrader": "Topstep",
    "pingcap": "PingCAP",
    "tractcapitalmanagementlp": "Tract Capital Management",
    "ians": "IANS",
    "accesso": "accesso",
    "gleanwork": "Glean",
}

CYBER_CONTEXT = re.compile(
    r"\b(cyber|security|infosec|information security|ciso|zero trust|soc 2)\b",
    re.I,
)


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def log(message: str) -> None:
    print(message, flush=True)


def load_previous() -> dict:
    if not DATA_PATH.exists():
        return {}
    try:
        return json.loads(DATA_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def sleep_politely(seconds: float) -> None:
    time.sleep(seconds)


def http_get(url: str, headers: dict | None = None, retries: int = 3) -> tuple[int, bytes]:
    req_headers = {
        "User-Agent": USER_AGENT,
        "Accept": "application/json,text/plain,*/*",
    }
    if headers:
        req_headers.update(headers)
    last_error = None
    for attempt in range(retries):
        request = urllib.request.Request(url, headers=req_headers)
        try:
            with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT) as response:
                return response.status, response.read()
        except urllib.error.HTTPError as exc:
            last_error = exc
            if exc.code in {429, 500, 502, 503, 504} and attempt < retries - 1:
                retry_after = exc.headers.get("Retry-After") if exc.headers else None
                wait = float(retry_after) if retry_after and retry_after.isdigit() else (2 ** attempt) * 2
                log(f"  retry {urllib.parse.urlsplit(url).hostname} after HTTP {exc.code}, waiting {wait:.0f}s")
                sleep_politely(min(wait, 30))
                continue
            body = exc.read() if exc.fp else b""
            return exc.code, body
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            last_error = exc
            if attempt < retries - 1:
                sleep_politely((2 ** attempt) * 1.5)
                continue
            raise
    raise RuntimeError("request failed") from last_error


def get_json(url: str, headers: dict | None = None) -> object:
    status, body = http_get(url, headers=headers)
    if status != 200:
        raise RuntimeError(f"HTTP {status}")
    return json.loads(body.decode("utf-8"))


def clean_text(value: object) -> str:
    text = unescape(str(value or ""))
    text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def normalize_key(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (value or "").lower()).strip()


def parse_date(value: object) -> str | None:
    if value in (None, ""):
        return None
    if isinstance(value, (int, float)):
        timestamp = float(value)
        if timestamp > 10_000_000_000:
            timestamp /= 1000.0
        try:
            return datetime.fromtimestamp(timestamp, tz=timezone.utc).date().isoformat()
        except (OverflowError, OSError, ValueError):
            return None
    text = str(value).strip()
    if not text:
        return None
    if text.isdigit():
        return parse_date(int(text))
    text = text.replace("Z", "+00:00")
    try:
        return datetime.fromisoformat(text).date().isoformat()
    except ValueError:
        match = re.match(r"(\d{4}-\d{2}-\d{2})", text)
        return match.group(1) if match else None


def display_company(name: str) -> str:
    cleaned = clean_text(name)
    mapped = COMPANY_DISPLAY.get(cleaned.lower())
    if mapped:
        return mapped
    if cleaned.islower():
        return cleaned.replace("-", " ").title()
    return cleaned


def classify_role(title: str, company: str = "", description: str = "") -> str | None:
    raw = clean_text(title)
    lowered = raw.lower()
    if not lowered:
        return None

    executive_ciso = bool(
        re.search(
            r"\b(deputy\s+ciso|deputy chief information security officer|"
            r"chief information security officer|virtual chief information security officer|"
            r"field ciso|fractional(?:\s+chief information security officer|\s+ciso)|"
            r"vciso|v-ciso)\b",
            lowered,
        )
        or re.search(r"(?:^|[\s,/\-(])ciso(?:$|[\s,)/\-])", lowered)
    )
    if EXCLUDE_TITLE.search(lowered) and not executive_ciso:
        return None
    if re.search(r"\bciso strategy\b|\bciso client\b|\boffice of the ciso\b", lowered):
        return None

    if re.search(r"\bdeputy\s+ciso\b|\bdeputy chief information security officer\b", lowered):
        return "Deputy CISO"
    if executive_ciso:
        return "CISO"
    if re.search(r"\bchief trust officer\b", lowered):
        return "Chief Trust Officer"
    if re.search(r"\bchief security officer\b", lowered) or (
        re.search(r"\bcso\b", lowered) and CYBER_CONTEXT.search(f"{raw} {company} {description}")
    ):
        return "CSO"
    if re.search(r"\bchief information officer\b", lowered) or re.search(
        r"head of technology\s*/\s*cio|(?:^|[\s,/\-(])cio(?:$|[\s,)/\-])",
        lowered,
    ):
        if re.search(r"chief innovation|chief investment|advisory|analyst", lowered):
            return None
        return "CIO"
    if re.search(r"\b(ceo|chief executive officer)\b", lowered):
        blob = f"{raw} {company} {description}"
        if CYBER_CONTEXT.search(blob):
            return "CEO"
        return None
    if re.search(
        r"\b((?:executive |senior |e)?(?:vice president|vp|svp|evp).{0,40}"
        r"(?:information security|cybersecurity|cyber security|infosec|security)|"
        r"(?:information security|cybersecurity|cyber security|infosec).{0,20}"
        r"(?:vice president|vp|svp|evp))\b",
        lowered,
    ):
        if re.search(r"\b(sales|marketing|partner|alliances)\b", lowered):
            return None
        return "VP / Head of Security"
    if re.search(
        r"\bhead of (?:information |corporate |cyber ?)?security\b|"
        r"\bhead of cybersecurity\b|"
        r"\bhead of information security\b",
        lowered,
    ):
        if re.search(r"security operations|security engineering|sales", lowered):
            return None
        return "VP / Head of Security"
    if re.search(
        r"\b((?:senior |sr\.? )?director.{0,30}(?:information security|cybersecurity|"
        r"cyber security|infosec)|director of (?:information security|cybersecurity|"
        r"cyber security|security))\b",
        lowered,
    ):
        if re.search(r"security engineering|sales|marketing", lowered):
            return None
        return "VP / Head of Security"
    return None


def location_blob(location: object) -> str:
    if isinstance(location, list):
        return ", ".join(clean_text(item) for item in location if item)
    if isinstance(location, dict):
        return clean_text(location.get("name") or location.get("location") or "")
    return clean_text(location)


def is_usa_location(location: object, extra: str = "") -> bool:
    text = f"{location_blob(location)} {extra}".lower()
    if not text.strip():
        return False
    if any(hint in text for hint in NON_US_HINTS) and not re.search(
        r"\b(united states|usa|u\.s\.a?\.|us only|remote[- ,]*us)\b", text
    ):
        # Allow mixed listings that still include the United States.
        if "united states" not in text and "usa" not in text and not re.search(r"\bus\b", text):
            return False
    if re.search(r"\b(united states|usa|u\.s\.a?\.|u\.s\.|us only|remote[- ,]*us[a]?)\b", text):
        return True
    if re.search(r"\b(remote|worldwide|anywhere|work from home)\b", text) and not any(
        hint in text for hint in NON_US_HINTS
    ):
        return True
    for name in US_STATE_NAMES:
        if re.search(rf"\b{re.escape(name)}\b", text):
            return True
    if re.search(r",\s*(" + "|".join(sorted(US_STATE_ABBR, key=len, reverse=True)) + r")\b", text):
        return True
    if re.search(r"\bus-[a-z]{2}-", text):
        return True
    for city in US_CITY_HINTS:
        if re.search(rf"\b{re.escape(city)}\b", text):
            return True
    if re.fullmatch(r"us|usa", text.strip()):
        return True
    return False


def workplace_type(location: object, remote_flag: object = None) -> str:
    text = location_blob(location).lower()
    if remote_flag is True or re.search(r"\b(remote|worldwide|anywhere|distributed|telecommute)\b", text):
        if re.search(r"\bhybrid\b", text):
            return "hybrid"
        return "remote"
    if re.search(r"\bhybrid\b", text):
        return "hybrid"
    return "onsite"


def display_location(location: object, workplace: str) -> str:
    text = location_blob(location) or "United States"
    lowered = text.lower()
    if workplace == "remote":
        if re.search(r"united states|usa|\bus\b", lowered):
            return "Remote - USA"
        if re.search(r"worldwide|anywhere|remote", lowered):
            return "Remote - USA eligible"
        return f"Remote - USA · {text}"
    if workplace == "hybrid" and "hybrid" not in lowered:
        return f"{text} · Hybrid"
    return text


def job_id(company: str, title: str, location: str, url: str) -> str:
    raw = f"{normalize_key(company)}|{normalize_key(title)}|{normalize_key(location)}|{url}"
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]


def make_job(
    *,
    title: str,
    company: str,
    location: object,
    url: str,
    source: str,
    posted: object = None,
    description: str = "",
    remote_flag: object = None,
    extra_location: str = "",
    ticker: str = "",
    origin: str = "",
) -> dict | None:
    title = clean_text(title)
    company = display_company(company) or "Unknown company"
    url = clean_text(url)
    parsed = urllib.parse.urlsplit(url)
    if not title or parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
        return None
    category = classify_role(title, company, description)
    if not category:
        return None
    if not is_usa_location(location, extra_location):
        return None
    workplace = workplace_type(location, remote_flag)
    loc = display_location(location, workplace)
    posted_at = parse_date(posted)
    return {
        "id": job_id(company, title, loc, url),
        "title": title,
        "company": company,
        "location": loc,
        "workplace": workplace,
        "category": category,
        "postedAt": posted_at,
        "source": source,
        "sourceType": origin or ("direct" if source in {"Greenhouse","Lever","Ashby","Workday","SmartRecruiters"} else "government" if source == "USAJOBS" else "aggregator"),
        "ticker": ticker or None,
        "marketGroups": [],
        "url": url,
    }


def source_rank(source: str) -> int:
    order = {
        "Greenhouse": 0,
        "Lever": 1,
        "Ashby": 2,
        "SmartRecruiters": 2,
        "Workday": 2,
        "USAJOBS": 3,
        "Adzuna": 4,
        "Himalayas": 5,
        "Jobicy": 6,
        "Remotive": 7,
        "Remote OK": 8,
        "Arbeitnow": 9,
        "Working Nomads": 10,
    }
    return order.get(source, 50)


def compact(value: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (value or "").lower())


def company_key(name: str) -> str:
    text = normalize_key(name)
    text = re.sub(
        r"\b(inc|llc|lp|ltd|corp|corporation|company|co|na|usa|us|msp|group)\b",
        " ",
        text,
    )
    return compact(text)


def titles_match(left: str, right: str) -> bool:
    a, b = compact(left), compact(right)
    if not a or not b:
        return False
    if a == b or a in b or b in a:
        return True
    return False


def companies_match(left: str, right: str) -> bool:
    a, b = company_key(left), company_key(right)
    if not a or not b:
        return False
    return a == b or a in b or b in a


def dedupe(jobs: list[dict]) -> list[dict]:
    ranked = sorted(jobs, key=lambda item: (item.get("sourceType") != "direct", source_rank(item["source"]), item.get("postedAt") or ""))
    kept: list[dict] = []
    for job in ranked:
        duplicate = None
        for existing in kept:
            same_company = companies_match(job["company"], existing["company"])
            same_title = titles_match(job["title"], existing["title"])
            same_location = compact(job["location"]) == compact(existing["location"])
            ats_pair = job.get("sourceType") == existing.get("sourceType") == "direct"
            if same_company and same_title and (same_location or not ats_pair):
                duplicate = existing
                break
        if duplicate is None:
            kept.append(job)
            continue
        # ranked is already best-source first, so the kept row wins.
    kept.sort(key=lambda item: (item.get("postedAt") or "", item["title"]), reverse=True)
    return kept


def fetch_himalayas() -> list[dict]:
    jobs: list[dict] = []
    headers = {}
    api_key = os.environ.get("HIMALAYAS_API_KEY", "").strip()
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    seen = set()
    for query in HIMALAYAS_QUERIES:
        for page in (1, 2, 3):
            params = urllib.parse.urlencode(
                {"q": query, "country": "US", "sort": "recent", "page": page}
            )
            url = f"https://himalayas.app/jobs/api/search?{params}"
            payload = get_json(url, headers=headers or None)
            batch = payload.get("jobs") if isinstance(payload, dict) else None
            if not batch:
                break
            for item in batch:
                guid = item.get("guid") or item.get("applicationLink")
                if guid in seen:
                    continue
                seen.add(guid)
                restrictions = item.get("locationRestrictions") or ["United States"]
                job = make_job(
                    title=item.get("title") or "",
                    company=item.get("companyName") or "",
                    location=restrictions,
                    url=item.get("applicationLink") or item.get("guid") or "",
                    source="Himalayas",
                    posted=item.get("pubDate"),
                    description=item.get("excerpt") or "",
                    remote_flag=True,
                    extra_location="United States remote",
                )
                if job:
                    jobs.append(job)
            sleep_politely(1.4)
            if len(batch) < 20:
                break
        sleep_politely(1.4)
    return jobs


def fetch_jobicy() -> list[dict]:
    jobs: list[dict] = []
    headers = {}
    api_key = os.environ.get("JOBICY_API_KEY", "").strip()
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    endpoints = [
        "https://jobicy.com/api/jobs?count=50&geo=usa&industry=cybersecurity",
        "https://jobicy.com/api/jobs?count=50&geo=usa&tag=security",
        "https://jobicy.com/api/jobs?count=50&geo=usa&tag=ciso",
    ]
    seen = set()
    for url in endpoints:
        payload = get_json(url, headers=headers or None)
        for item in payload.get("jobs") or []:
            job_key = item.get("id") or item.get("url")
            if job_key in seen:
                continue
            seen.add(job_key)
            job = make_job(
                title=item.get("jobTitle") or "",
                company=item.get("companyName") or "",
                location=item.get("jobGeo") or "USA",
                url=item.get("url") or "",
                source="Jobicy",
                posted=item.get("pubDate"),
                description=item.get("jobExcerpt") or "",
                remote_flag=True,
            )
            if job:
                jobs.append(job)
        sleep_politely(1.2)
    return jobs


def fetch_remotive() -> list[dict]:
    payload = get_json("https://remotive.com/api/remote-jobs?search=security")
    jobs = []
    for item in payload.get("jobs") or []:
        job = make_job(
            title=item.get("title") or "",
            company=item.get("company_name") or "",
            location=item.get("candidate_required_location") or "",
            url=item.get("url") or "",
            source="Remotive",
            posted=item.get("publication_date"),
            description=item.get("description") or "",
            remote_flag=True,
        )
        if job:
            jobs.append(job)
    return jobs


def fetch_remoteok() -> list[dict]:
    payload = get_json("https://remoteok.com/api")
    jobs = []
    if not isinstance(payload, list):
        return jobs
    for item in payload:
        if not isinstance(item, dict) or not item.get("position"):
            continue
        job = make_job(
            title=item.get("position") or "",
            company=item.get("company") or "",
            location=item.get("location") or "Remote",
            url=item.get("url") or item.get("apply_url") or "",
            source="Remote OK",
            posted=item.get("date") or item.get("epoch"),
            description=item.get("description") or "",
            remote_flag=True,
        )
        if job:
            jobs.append(job)
    return jobs


def fetch_arbeitnow() -> list[dict]:
    jobs = []
    for page in (1, 2):
        payload = get_json(f"https://www.arbeitnow.com/api/job-board-api?page={page}")
        batch = payload.get("data") or []
        if not batch:
            break
        for item in batch:
            job = make_job(
                title=item.get("title") or "",
                company=item.get("company_name") or "",
                location=item.get("location") or "",
                url=item.get("url") or "",
                source="Arbeitnow",
                posted=item.get("created_at"),
                description=item.get("description") or "",
                remote_flag=item.get("remote"),
            )
            if job:
                jobs.append(job)
        sleep_politely(1.2)
    return jobs


def fetch_working_nomads() -> list[dict]:
    payload = get_json("https://www.workingnomads.com/api/exposed_jobs/")
    jobs = []
    if not isinstance(payload, list):
        return jobs
    for item in payload:
        job = make_job(
            title=item.get("title") or "",
            company=item.get("company_name") or "",
            location=item.get("location") or "",
            url=item.get("url") or "",
            source="Working Nomads",
            posted=item.get("pub_date"),
            description=item.get("description") or "",
            remote_flag=True,
        )
        if job:
            jobs.append(job)
    return jobs


def fetch_greenhouse() -> list[dict]:
    jobs = []
    for token in GREENHOUSE_BOARDS:
        url = f"https://boards-api.greenhouse.io/v1/boards/{token}/jobs"
        try:
            payload = get_json(url)
        except Exception as exc:  # noqa: BLE001
            log(f"  greenhouse {token}: {type(exc).__name__}")
            record_board("Greenhouse",token,False)
            sleep_politely(0.35)
            continue
        if not isinstance(payload, dict) or not isinstance(payload.get("jobs"), list):
            record_board("Greenhouse",token,False)
            continue
        before = len(jobs)
        company_fallback = COMPANY_DISPLAY.get(token, token.replace("-", " ").title())
        for item in payload.get("jobs") or []:
            location = item.get("location") or {}
            job = make_job(
                title=item.get("title") or "",
                company=item.get("company_name") or company_fallback,
                location=location,
                url=item.get("absolute_url") or "",
                source="Greenhouse", ticker=BOARD_TICKERS.get(token,""),
                posted=item.get("updated_at") or item.get("first_published"),
            )
            if job:
                jobs.append(job)
        record_board("Greenhouse",token,True,len(jobs)-before)
        sleep_politely(0.35)
    return jobs


def fetch_lever() -> list[dict]:
    jobs = []
    for token in LEVER_BOARDS:
        url = f"https://api.lever.co/v0/postings/{urllib.parse.quote(token)}?mode=json"
        try:
            payload = get_json(url)
        except Exception as exc:  # noqa: BLE001
            log(f"  lever {token}: {type(exc).__name__}")
            record_board("Lever",token,False)
            sleep_politely(0.4)
            continue
        if not isinstance(payload, list):
            record_board("Lever",token,False)
            sleep_politely(0.4)
            continue
        before = len(jobs)
        for item in payload:
            categories = item.get("categories") or {}
            location = categories.get("location") or item.get("workplaceType") or ""
            extra = " ".join(
                str(part)
                for part in (
                    categories.get("allLocations") or [],
                    item.get("country") or "",
                    item.get("workplaceType") or "",
                )
            )
            job = make_job(
                title=item.get("text") or "",
                company=item.get("company") or COMPANY_DISPLAY.get(token, token),
                location=location,
                url=item.get("hostedUrl") or item.get("applyUrl") or "",
                source="Lever", ticker=BOARD_TICKERS.get(token,""),
                origin="aggregator" if token == "jobgether" else "direct",
                posted=item.get("createdAt"),
                description=item.get("descriptionPlain") or "",
                extra_location=extra,
            )
            if job:
                jobs.append(job)
        record_board("Lever",token,True,len(jobs)-before)
        sleep_politely(0.45)
    return jobs


def fetch_ashby() -> list[dict]:
    jobs = []
    for token in ASHBY_BOARDS:
        url = f"https://api.ashbyhq.com/posting-api/job-board/{token}"
        try:
            payload = get_json(url)
        except Exception as exc:  # noqa: BLE001
            log(f"  ashby {token}: {type(exc).__name__}")
            record_board("Ashby",token,False)
            sleep_politely(0.35)
            continue
        if not isinstance(payload, dict) or not isinstance(payload.get("jobs"), list):
            record_board("Ashby",token,False)
            continue
        before = len(jobs)
        for item in payload.get("jobs") or []:
            if item.get("isListed") is False:
                continue
            location = item.get("location") or ""
            secondary = item.get("secondaryLocations") or []
            extra = location_blob(secondary)
            job = make_job(
                title=item.get("title") or "",
                company=COMPANY_DISPLAY.get(token, token.replace("-", " ").title()),
                location=location,
                url=item.get("jobUrl") or item.get("applyUrl") or "",
                source="Ashby",
                posted=item.get("publishedAt"),
                description=item.get("descriptionPlain") or "",
                remote_flag=item.get("isRemote"),
                extra_location=extra,
            )
            if job:
                jobs.append(job)
        record_board("Ashby",token,True,len(jobs)-before)
        sleep_politely(0.35)
    return jobs


def fetch_usajobs() -> list[dict]:
    api_key = os.environ.get("USAJOBS_API_KEY", "").strip()
    email = os.environ.get("USAJOBS_EMAIL", "").strip()
    if not api_key or not email:
        return []
    jobs = []
    headers = {
        "Host": "data.usajobs.gov",
        "User-Agent": email,
        "Authorization-Key": api_key,
    }
    for keyword in ("CISO", "Chief Information Security Officer", "Chief Information Officer"):
        params = urllib.parse.urlencode(
            {"Keyword": keyword, "LocationName": "United States", "ResultsPerPage": 50}
        )
        payload = get_json(f"https://data.usajobs.gov/api/search?{params}", headers=headers)
        items = (
            payload.get("SearchResult", {}).get("SearchResultItems", [])
            if isinstance(payload, dict)
            else []
        )
        for wrapper in items:
            item = wrapper.get("MatchedObjectDescriptor") or {}
            locations = item.get("PositionLocationDisplay") or item.get("PositionLocation") or "United States"
            job = make_job(
                title=item.get("PositionTitle") or "",
                company=item.get("OrganizationName") or "U.S. Government",
                location=locations,
                url=item.get("PositionURI") or "",
                source="USAJOBS",
                posted=item.get("PublicationStartDate"),
                description=item.get("UserArea", {}).get("Details", {}).get("JobSummary") or "",
            )
            if job:
                jobs.append(job)
        sleep_politely(1.0)
    return jobs


def fetch_adzuna() -> list[dict]:
    app_id = os.environ.get("ADZUNA_APP_ID", "").strip()
    app_key = os.environ.get("ADZUNA_APP_KEY", "").strip()
    if not app_id or not app_key:
        return []
    jobs = []
    for what in ("CISO", "Chief Information Security Officer", "Head of Security"):
        params = urllib.parse.urlencode(
            {
                "app_id": app_id,
                "app_key": app_key,
                "what": what,
                "where": "USA",
                "results_per_page": 50,
                "content-type": "application/json",
            }
        )
        payload = get_json(f"https://api.adzuna.com/v1/api/jobs/us/search/1?{params}")
        for item in payload.get("results") or []:
            company = ((item.get("company") or {}).get("display_name")) or ""
            location = ((item.get("location") or {}).get("display_name")) or "USA"
            job = make_job(
                title=item.get("title") or "",
                company=company,
                location=location,
                url=item.get("redirect_url") or "",
                source="Adzuna",
                posted=item.get("created"),
                description=item.get("description") or "",
            )
            if job:
                jobs.append(job)
        sleep_politely(1.0)
    return jobs


SOURCES = [
    ("SmartRecruiters", lambda: smart_jobs(get_json, make_job, sleep_politely), True),
    ("Workday", lambda: workday_jobs(make_job, sleep_politely, USER_AGENT, REQUEST_TIMEOUT), True),
    ("Himalayas", fetch_himalayas, True),
    ("Jobicy", fetch_jobicy, True),
    ("Greenhouse", fetch_greenhouse, True),
    ("Lever", fetch_lever, True),
    ("Ashby", fetch_ashby, True),
    ("Remotive", fetch_remotive, False),
    ("Remote OK", fetch_remoteok, False),
    ("Arbeitnow", fetch_arbeitnow, False),
    ("Working Nomads", fetch_working_nomads, False),
    ("USAJOBS", fetch_usajobs, False),
    ("Adzuna", fetch_adzuna, False),
]


def write_payload(payload: dict) -> None:
    DATA_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = DATA_PATH.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(DATA_PATH)


def main() -> int:
    previous = load_previous()
    previous_jobs = previous.get("jobs") if isinstance(previous.get("jobs"), list) else []
    checked_at = utc_now()
    BOARD_RESULTS.clear()
    memberships, market_reports = load_market_groups(http_get)
    collected: list[dict] = []
    source_reports = []
    successes = 0
    failures = 0

    for name, fetcher, primary in SOURCES:
        log(f"Fetching {name}...")
        started = time.time()
        try:
            found = fetcher()
            board_rows = [row for row in BOARD_RESULTS.values() if row["source"] == name]
            source_ok = not board_rows or any(row["ok"] for row in board_rows)
            successes += int(source_ok)
            failures += int(not source_ok)
            collected.extend(found)
            source_reports.append(
                {
                    "name": name,
                    "ok": source_ok,
                    "primary": primary,
                    "matched": len(found),
                    "elapsedSec": round(time.time() - started, 2),
                }
            )
            log(f"  {name}: {len(found)} matching USA executive roles")
        except Exception as exc:  # noqa: BLE001
            failures += 1
            source_reports.append(
                {
                    "name": name,
                    "ok": False,
                    "primary": primary,
                    "matched": 0,
                    "error": type(exc).__name__,
                    "elapsedSec": round(time.time() - started, 2),
                }
            )
            log(f"  {name} failed: {type(exc).__name__}")
        sleep_politely(1.0)

    jobs = dedupe(collected)
    annotate_jobs(jobs, memberships)
    coverage = coverage_report(market_reports)
    healthy = len(jobs) >= MIN_HEALTHY_JOBS or (len(jobs) > 0 and not previous_jobs)

    if not healthy:
        log(
            f"Fetch produced {len(jobs)} jobs after {failures} source failures; "
            "preserving last-good dataset."
        )
        payload = {
            "generatedAt": previous.get("generatedAt") or checked_at,
            "lastChecked": checked_at,
            "lastUpdated": previous.get("lastUpdated") or previous.get("generatedAt"),
            "status": "stale" if previous_jobs else "error",
            "jobCount": len(previous_jobs),
            "preservedLastGood": True,
            "sources": source_reports,
            "coverage": coverage,
            "jobs": previous_jobs,
            "notes": previous.get("notes")
            or "USA executive cybersecurity roles refreshed daily from public job APIs.",
        }
        write_payload(payload)
        return 0 if previous_jobs else 1

    status = "ok" if failures == 0 and not coverage["boardsFailed"] and all(r["ok"] for r in market_reports) else "partial"
    payload = {
        "generatedAt": checked_at,
        "lastChecked": checked_at,
        "lastUpdated": checked_at,
        "status": status,
        "jobCount": len(jobs),
        "preservedLastGood": False,
        "sources": source_reports,
        "coverage": coverage,
        "jobs": jobs,
        "notes": (
            "USA executive cybersecurity roles refreshed daily from public job APIs. "
            "Aggregator listings keep the source URL required by Himalayas, Jobicy, "
            "Remotive, and Remote OK. Direct ATS postings are separate. Market labels use current public directory or tracker holdings where successfully retrieved. No exhaustive exchange coverage."
        ),
    }
    write_payload(payload)
    log(f"Wrote {len(jobs)} jobs to {DATA_PATH} ({status})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
