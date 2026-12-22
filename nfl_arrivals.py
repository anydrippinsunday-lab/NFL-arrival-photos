"""Build one RSS feed of NFL arrival galleries. pip install requests beautifulsoup4 feedgen"""
import json, pathlib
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
    for url in links - seen.keys():
        try:
            page = soup(url)
        except requests.RequestException as e:
            print("  skipped", url, e)
            continue
        seen[url] = {
            "title": meta(page, "og:title") or url,
            "image": meta(page, "og:image"),
            "team": site,
            "date": meta(page, "article:published_time") or datetime.now(timezone.utc).isoformat(),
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
