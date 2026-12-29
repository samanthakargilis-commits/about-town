"""Broke-Ass Stuart: the weekly "Best Bay Area Events" roundup (this week and
next), read from the site's RSS feed (brokeassstuart.com/feed redirects to a beehiiv feed
with each post's full text). No AI needed: every listing is a paragraph like

  <p><a class="link" href="https://brokeassstuart.dothebay.com/events/2026/12/29/...">
     <b>The Klezmatics</b></a><br>
     <b>12/29 & 12/30 | The Freight | 2020 Addison St, Berkeley | 8 p.m. | $39-$44</b></p>
  <p>The blurb.</p>

so the fields are read straight off the " | " line. Each event links to its own
page on Broke-Ass Stuart's calendar (brokeassstuart.dothebay.com)."""
import datetime as dt
import re
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime

from bs4 import BeautifulSoup

from ..core import TZ, Event, clean, iso, now, short_hash
from ..heuristics import price_from

NAME, LABEL = "brokeassstuart", "Broke-Ass Stuart"
# brokeassstuart.com refuses the daily job (403), but its /feed redirects to
# this beehiiv feed, which serves the same posts
FEEDS = ("https://rss.beehiiv.com/feeds/HJldsGW1WE.xml", "https://brokeassstuart.com/feed")
ROUNDUP = re.compile(r"\bevents?\b", re.I)          # "Best Bay Area Events 12/29-1/11"
MAX_AGE_DAYS = 16                                   # each roundup covers two weeks
CONTENT = "{http://purl.org/rss/1.0/modules/content/}encoded"
DATE = re.compile(r"(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?")
CLOCK = re.compile(r"(\d{1,2})(?::(\d{2}))?\s*(?:([ap])\.?\s*m\b\.?)?", re.I)


def _day(m, ref: dt.date) -> dt.date:
    month, day = int(m.group(1)), int(m.group(2))
    if m.group(3):
        year = int(m.group(3)) + (2000 if len(m.group(3)) == 2 else 0)
    else:   # the roundup spans New Year: a January date in a December post is next year
        year = ref.year + (1 if month < ref.month - 6 else 0) - (1 if month > ref.month + 6 else 0)
    return dt.date(year, month, day)


def parse_dates(text: str, ref: dt.date):
    """'12/31' -> [(12/31, None)]; '12/29 & 12/30' -> two days;
    '1/9-3/7' -> [(1/9, 3/7)], a run."""
    text = text.strip()
    rng = re.fullmatch(r"(\d{1,2}/\d{1,2}(?:/\d{2,4})?)\s*[-–]\s*(\d{1,2}/\d{1,2}(?:/\d{2,4})?)", text)
    if rng:
        return [(_day(DATE.match(rng.group(1)), ref), _day(DATE.match(rng.group(2)), ref))]
    return [(_day(m, ref), None) for m in DATE.finditer(text)]


def parse_clock(text: str):
    """First start time in '8 p.m.', '6:30 & 8:45 p.m.', '10 a.m.-2 p.m.', 'noon'."""
    if re.search(r"\bnoon\b", text, re.I) and not re.search(r"\d", text.split("noon")[0]):
        return 12, 0
    parts = [m for m in CLOCK.finditer(text) if m.group(0).strip()]
    if not parts:
        return None
    first = parts[0]
    ap = first.group(3) or next((m.group(3) for m in parts[1:] if m.group(3)), None)
    if not ap:
        return None
    h, mnt = int(first.group(1)), int(first.group(2) or 0)
    if h > 12:
        return None
    if ap.lower() == "p" and h != 12:
        h += 12
    if ap.lower() == "a" and h == 12:
        h = 0
    return h, mnt


def info_fields(line: str) -> dict | None:
    """'12/30 | Punch Line | 444 Battery St, SF | 6:30 & 8:45 p.m. | $41.50+'"""
    bits = [clean(b) for b in line.split("|")]
    if len(bits) < 3 or not DATE.match(bits[0]):
        return None
    out = {"dates": bits[0], "venue": bits[1], "address": "", "city": "", "time": "", "price": ""}
    for b in bits[2:]:
        if re.search(r"\bfree\b|\$\d", b, re.I) and not out["price"]:
            out["price"] = b
        elif re.search(r"\d\s*(?::\d\d)?\s*[ap]\.?\s*m\b|\bnoon\b|\bmidnight\b", b, re.I) and not out["time"]:
            out["time"] = b
        elif not out["address"]:
            out["address"] = b
            if "," in b:
                out["city"] = clean(b.rsplit(",", 1)[1])
    return out


def parse_roundup(html: str, post_url: str, ref: dt.date) -> list[Event]:
    soup = BeautifulSoup(html, "lxml")
    out = []
    for a in soup.find_all("a", href=True):
        p = a.find_parent("p")
        if p is None:
            continue
        title = clean(a.get_text(" "))
        # the info line: the paragraph's text after the title, e.g. after the <br>
        lines = [clean(t) for t in p.get_text("\n").split("\n")]
        line = next((l for l in lines if l.count("|") >= 2 and DATE.match(l)), None)
        if not title or not line:
            continue
        f = info_fields(line)
        if not f:
            continue
        blurb = ""
        nxt = p.find_next_sibling()
        if nxt is not None and nxt.name == "p" and "|" not in nxt.get_text() and not nxt.find("a", class_="link"):
            blurb = clean(nxt.get_text(" "))
        clock = parse_clock(f["time"]) if f["time"] else None
        price = price_from(f["price"]) or f["price"]
        if price and re.match(r"\$[\d.]+\+$", f["price"].replace(" ", "")):
            price = f["price"].replace(" ", "")          # "$41.50+": from $41.50
        url = a["href"].split("?")[0]
        try:
            dates = parse_dates(f["dates"], ref)
        except ValueError:
            continue
        for day, last in dates:
            if clock:
                start = dt.datetime(day.year, day.month, day.day, *clock, tzinfo=TZ)
            else:
                start = dt.datetime(day.year, day.month, day.day, tzinfo=TZ)
            end = dt.datetime(last.year, last.month, last.day, 23, 0, tzinfo=TZ) if last else None
            out.append(Event(
                source=NAME,
                source_id=short_hash(url, day.isoformat()),
                source_url=url,
                title=title,
                start=iso(start),
                end=iso(end) if end else None,
                all_day=clock is None,
                description=blurb[:1000],
                venue=f["venue"],
                address=f["address"],
                city=f["city"],
                price=price,
            ))
    return out


def fetch(f, start, end):
    root, err = None, None
    for url in FEEDS:
        try:
            root = ET.fromstring(f.get(url).encode())
            break
        except Exception as exc:
            err = exc
    if root is None:
        raise err
    out, seen = [], set()
    for item in root.iter("item"):
        title = item.findtext("title") or ""
        pub = parsedate_to_datetime(item.findtext("pubDate"))
        if not ROUNDUP.search(title) or (now() - pub).days > MAX_AGE_DAYS:
            continue
        html = item.findtext(CONTENT) or item.findtext("description") or ""
        for e in parse_roundup(html, item.findtext("link") or FEEDS[0], pub.astimezone(TZ).date()):
            if e.id not in seen:       # the newest roundup wins over last week's
                seen.add(e.id)
                out.append(e)
    return out
