"""Build one RSS feed of NFL arrival galleries. pip install requests beautifulsoup4 feedgen"""
import json, pathlib, re
from datetime import datetime, timezone
from urllib.parse import urljoin, urlparse
import requests
from bs4 import BeautifulSoup
from feedgen.feed import FeedGenerator

SITES = """azcardinals atlantafalcons baltimoreravens buffalobills panthers chicagobears
bengals clevelandbrowns dallascowboys denverbroncos detroitlions packers houstontexans colts
jaguars chiefs raiders chargers therams miamidolphins vikings patriots neworleanssaints giants
newyorkjets philadelphiaeagles steelers 49ers seahawks buccaneers tennesseetitans commanders""".split()
PATHS = ["/photos/", "/photos/arrivals", "/photos/arrival"]  # not every team has all three
STATE = pathlib.Path("seen.json")
HTTP = requests.Session()
HTTP.headers["User-Agent"] = "nfl-arrivals-rss/1.0 (personal feed reader)"

def soup(url):
    r = HTTP.get(url, timeout=20)
    r.raise_for_status()
    return BeautifulSoup(r.content, "html.parser")

def meta(page, prop):
    tag = page.find("meta", property=prop)
    return tag.get("content") if tag else None

UNKNOWN = "2000-01-01T00:00:00+00:00"  # undated galleries sink to the bottom
MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()

def text_date(text):
    m = re.search(r"\b(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.? (\d{1,2}), (20\d\d)", text or "")
    if not m:
        return None
    try:
        return datetime(int(m[3]), MONTHS.index(m[1].lower()) + 1, int(m[2]), 12, tzinfo=timezone.utc).isoformat()
    except ValueError:
        return None

def find_date(page):
    published = re.search(r'"datePublished"\s*:\s*"(20[^"]+)"', str(page))
    return (meta(page, "article:published_time")
            or (published[1] if published else None)
            or text_date(meta(page, "og:title"))
            or text_date(meta(page, "og:description"))
            or UNKNOWN)

def find_links(site):
    base, found = f"https://www.{site}.com", set()
    for path in PATHS:
        try:
            page = soup(base + path)
        except requests.RequestException:
            continue
        for a in page.find_all("a", href=True):
            url = urljoin(base, a["href"]).split("#")[0].split("?")[0]
            label = f'{a.get_text(" ")} {a.get("title", "")} {url}'.lower()
            is_listing = urlparse(url).path.rstrip("/") in [p.rstrip("/") for p in PATHS]
            if "arriv" in label and not is_listing and urlparse(url).netloc.endswith(site + ".com"):
                found.add(url)
    return found

seen = json.loads(STATE.read_text()) if STATE.exists() else {}
for site in SITES:
    links = find_links(site)
    print(f"{site}: {len(links)} arrival links")
    old = {u for u, i in seen.items() if i["team"] == site and i.get("v") != 2}
    for url in (links - seen.keys()) | old:
        try:
            page = soup(url)
        except requests.RequestException as e:
            print("  skipped", url, e)
            continue
        seen[url] = {
            "title": meta(page, "og:title") or url,
            "image": meta(page, "og:image"),
            "team": site,
            "date": find_date(page),
            "v": 2,
        }
STATE.write_text(json.dumps(seen, indent=1))

def when(item):
    try:
        d = datetime.fromisoformat(item[1]["date"].replace("Z", "+00:00"))
    except ValueError:
        d = datetime.now(timezone.utc)
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)

fg = FeedGenerator()
fg.title("NFL Player Arrivals")
fg.link(href="https://www.nfl.com")
fg.description("Arrival photo galleries from all 32 teams")
for url, item in sorted(seen.items(), key=when, reverse=True)[:200]:
    e = fg.add_entry(order="append")
    e.id(url)
    e.link(href=url)
    e.title(f'[{item["team"]}] {item["title"]}')
    e.published(when((url, item)))
    if item["image"]:
        e.description(f'<img src="{item["image"]}">')
fg.rss_file("feed.xml", pretty=True)
