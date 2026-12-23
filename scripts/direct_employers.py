"""Listed employer feeds. Public, read-only endpoints; bounded queries; no credentials."""
import csv
import io
import re
import json
import urllib.parse
import urllib.request
import zipfile
from xml.etree import ElementTree as ET

BOARD_TICKERS = {
    "cloudflare":"NET","okta":"OKTA","datadog":"DDOG","gitlab":"GTLB",
    "twilio":"TWLO","dropbox":"DBX","figma":"FIG","asana":"ASAN","mongodb":"MDB",
    "elastic":"ESTC","zscaler":"ZS","airbnb":"ABNB","reddit":"RDDT",
    "robinhood":"HOOD","coinbase":"COIN","lyft":"LYFT","pinterest":"PINS",
    "duolingo":"DUOL","boxinc":"BOX","roblox":"RBLX","unity3d":"U",
    "palantir":"PLTR","netflix":"NFLX","spotify":"SPOT","shopify":"SHOP",
}
SMART = [
    ("ServiceNow","ServiceNow","NOW"),("WesternDigital","Western Digital","WDC"),
    ("Intuitive","Intuitive Surgical","ISRG"),("AECOM2","AECOM","ACM"),
    ("wabtec","Wabtec","WAB"),
]
WORKDAY = [
    ("boeing","wd1","EXTERNAL_CAREERS","Boeing","BA"),
    ("walmart","wd504","WalmartExternal","Walmart","WMT"),
    ("chevron","wd5","Jobs","Chevron","CVX"),
    ("capitalone","wd12","Capital_One","Capital One","COF"),
]
QUERIES = ("CISO", "Chief Information Security Officer", "Chief Information Officer",
           "Chief Security Officer", "Information Security", "Cybersecurity")
BOARD_RESULTS = {}
MARKET_LABELS = (
    "Nasdaq-listed",
    "S&P 500 tracker holding (IVV)",
    "Dow Jones tracker holding (DIA)",
)
MARKET_URLS = (
    "https://www.nasdaqtrader.com/dynamic/SymDir/nasdaqlisted.txt",
    "https://www.ishares.com/us/products/239726/ishares-core-s-p-500-etf/latest-holdings.csv",
    "https://www.ssga.com/library-content/products/fund-data/etfs/us/holdings-daily-us-en-dia.xlsx",
)

def record_board(source, token, ok, count=0, truncated=False):
    BOARD_RESULTS[(source,token)] = {"source":source,"board":token,
        "ok":ok,"matched":count,"truncated":truncated}

def ticker_key(s):
    return str(s or "").strip().upper().replace(".", "-").replace("/", "-")

def nasdaq_symbols(body):
    rows = csv.DictReader(io.StringIO(body.decode("utf-8-sig")), delimiter="|")
    return {ticker_key(row["Symbol"]) for row in rows
            if row.get("Test Issue") == "N" and row.get("ETF") == "N" and row.get("Symbol")}

def ivv_symbols(body):
    rows = list(csv.reader(io.StringIO(body.decode("utf-8-sig"))))
    for i, row in enumerate(rows):
        if "Ticker" in row and "Asset Class" in row:
            t, a = row.index("Ticker"), row.index("Asset Class")
            return {ticker_key(r[t]) for r in rows[i+1:]
                    if len(r)>max(t,a) and r[a].strip().lower()=="equity" and r[t].strip()}
    return set()

def dia_symbols(body):
    # Parse sponsor workbook without adding an executable dependency.
    ns = {"x":"http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
    with zipfile.ZipFile(io.BytesIO(body)) as z:
        strings = []
        if "xl/sharedStrings.xml" in z.namelist():
            strings = ["".join(t.text or "" for t in si.findall(".//x:t",ns))
                       for si in ET.fromstring(z.read("xl/sharedStrings.xml")).findall("x:si",ns)]
        for name in z.namelist():
            if not re.fullmatch(r"xl/worksheets/sheet\d+\.xml",name):
                continue
            header = None
            result = set()
            for row in ET.fromstring(z.read(name)).findall(".//x:row",ns):
                vals = {}
                for c in row.findall("x:c",ns):
                    col = re.sub(r"\d+", "", c.get("r",""))
                    v = c.findtext("x:v",default="",namespaces=ns)
                    if c.get("t")=="s" and v.isdigit():
                        v = strings[int(v)]
                    elif c.get("t")=="inlineStr":
                        v = "".join(t.text or "" for t in c.findall(".//x:t",ns))
                    vals[col] = v.strip()
                if header is None:
                    header = next((k for k,v in vals.items() if v.lower() in ("ticker","symbol")),None)
                    continue
                t = vals.get(header,"")
                if re.fullmatch(r"[A-Z]{1,5}(?:[.\-/][A-Z])?",t) and t not in {"USD","CASH","OTHER"}:
                    result.add(ticker_key(t))
            if 25 <= len(result) <= 35:
                return result
    return set()

def load_market_groups(http_get):
    reports, memberships = [], {}
    parsers = (nasdaq_symbols, ivv_symbols, dia_symbols)
    limits = ((1000,10000),(450,600),(25,35))
    for label, url, parser, limits_ in zip(MARKET_LABELS,MARKET_URLS,parsers,limits):
        try:
            status, body = http_get(url, retries=1)
            if status != 200:
                raise ValueError("HTTP error")
            symbols = parser(body)
            if not limits_[0] <= len(symbols) <= limits_[1]:
                raise ValueError("unexpected size")
            memberships[label] = symbols
            reports.append({"group":label,"ok":True,"securityCount":len(symbols),"source":url})
        except Exception:
            reports.append({"group":label,"ok":False,"securityCount":None,"source":url})
    return memberships,reports

def annotate_jobs(jobs, memberships):
    for job in jobs:
        ticker = ticker_key(job.get("ticker"))
        job["marketGroups"] = [label for label,symbols in memberships.items() if ticker and ticker in symbols]

def post_json(url, body, agent, timeout):
    request = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"),
        headers={"User-Agent":agent,"Accept":"application/json","Content-Type":"application/json"},
        method="POST")
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))

def smart_jobs(get_json, make_job, sleep):
    jobs={}
    for token,company,ticker in SMART:
        matched={}
        try:
            # Bound listings to US, 100 entries per query, 6 queries.
            truncated=False
            for query in QUERIES:
                params=urllib.parse.urlencode({"q":query,"country":"us","limit":100,"offset":0})
                payload=get_json(f"https://api.smartrecruiters.com/v1/companies/{token}/postings?{params}")
                if not isinstance(payload,dict) or not isinstance(payload.get("content"),list):
                    raise ValueError("invalid posting response")
                rows=payload["content"]
                truncated |= len(rows)>=100
                for item in rows:
                    loc=item.get("location") or {}
                    if str(loc.get("country","")).lower() not in {"us","usa","united states"}:
                        continue
                    ref=str(item.get("id") or "")
                    if not re.fullmatch(r"[A-Za-z0-9-]+",ref):
                        continue
                    # Filter role first; publish only an actual URL from the posting detail.
                    if ref in matched:
                        continue
                    job=make_job(title=item.get("name") or "", company=company,
                        location=", ".join(filter(None,[loc.get("city"),loc.get("region"),"USA"])),
                        url=f"https://jobs.smartrecruiters.com/{token}/{ref}", source="SmartRecruiters",
                        posted=item.get("releasedDate"),remote_flag=loc.get("remote"),ticker=ticker)
                    if job:
                        detail=get_json(f"https://api.smartrecruiters.com/v1/companies/{token}/postings/{ref}")
                        official=detail.get("postingUrl") or detail.get("applyUrl") or ""
                        parsed=urllib.parse.urlsplit(official)
                        if parsed.scheme=="https" and parsed.hostname and not parsed.username:
                            job["url"]=official
                            matched[ref]=job
                sleep(.6)
            record_board("SmartRecruiters",token,True,len(matched),truncated)
            jobs.update({f"{token}/{k}":v for k,v in matched.items()})
        except Exception:
            record_board("SmartRecruiters",token,False)
    return list(jobs.values())

def workday_jobs(make_job, sleep, agent, timeout, post=post_json):
    jobs={}
    for tenant,cluster,site,company,ticker in WORKDAY:
        host=f"https://{tenant}.{cluster}.myworkdayjobs.com"
        matched={}
        try:
            truncated=False
            for query in QUERIES:
                payload=post(f"{host}/wday/cxs/{tenant}/{site}/jobs",
                    {"appliedFacets":{},"limit":20,"offset":0,"searchText":query},agent,timeout)
                if not isinstance(payload,dict) or not isinstance(payload.get("jobPostings"),list):
                    raise ValueError("invalid career search")
                rows=payload["jobPostings"]
                truncated |= len(rows)>=20
                for item in rows:
                    path=item.get("externalPath") or ""
                    if not path.startswith("/job/") or urllib.parse.urlsplit(path).netloc:
                        continue
                    location=item.get("locationsText") or ""
                    if re.fullmatch(r"remote|anywhere|multiple locations", location.strip(),re.I):
                        continue
                    job=make_job(title=item.get("title") or "",company=company,location=location,
                        url=f"{host}/{site}{path}",source="Workday",ticker=ticker)
                    if job:
                        matched[path]=job
                sleep(.7)
            record_board("Workday",tenant,True,len(matched),truncated)
            jobs.update({f"{tenant}/{k}":v for k,v in matched.items()})
        except Exception:
            record_board("Workday",tenant,False)
    return list(jobs.values())

def coverage_report(market_reports):
    mapped = set(BOARD_TICKERS.values()) | {r[2] for r in SMART} | {r[4] for r in WORKDAY}
    return {"mappedTickers":len(mapped),"scope":"Curated employer career boards only. Unmapped listed companies are not checked; tracker holdings are index proxies. Search caps and failed boards mean no finding is not proof of no vacancy.",
            "marketSources":market_reports,
            "boardsAttempted":len(BOARD_RESULTS),
            "boardsSucceeded":sum(row["ok"] for row in BOARD_RESULTS.values()),
            "boardsFailed":sum(not row["ok"] for row in BOARD_RESULTS.values()),
            "boardsTruncated":sum(row["truncated"] for row in BOARD_RESULTS.values()),
            "boards":list(BOARD_RESULTS.values())}
