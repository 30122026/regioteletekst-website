from urllib.request import Request, urlopen
from xml.etree import ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
import json, re, html
from html.parser import HTMLParser

FEEDS = [
    {"name": "NH Nieuws", "url": "https://rss.nhnieuws.nl/rss", "region": "Amstelland"},
    {"name": "Rick FM", "url": "https://www.rickfm.nl/rss", "region": "Amstelland"},
    {"name": "Gemeenteraad Nieuwkoop", "url": "https://www.raadnieuwkoop.nl/rss/content-list?sort_by=published_at&sort_order=DESC&tags%5B%5D=16&type%5B%5D=news", "region": "Groene Hart"},
    {"name": "Studio Alphen", "url": "https://www.studioalphen.nl/rss/", "region": "Groene Hart"},
    {"name": "Groene Hart Koerier", "url": "https://www.groenehartkoerier.nl/feed/", "region": "Groene Hart"},
    {"name": "RTV Midden Holland", "url": "https://rtvmiddenholland.nl/feed/", "region": "Groene Hart"},
    {"name": "Omroep West", "url": "https://www.omroepwest.nl/rss/index.xml", "region": "Groene Hart"},
]

class StudioNieuwkoopParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.items = []
        self.current = None
        self.depth = 0

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag.lower() == "a":
            href = attrs.get("href", "")
            if re.match(r"^https?://studionieuwkoop\.nl/nieuws/[^?#]+/?$", href) or re.match(r"^/nieuws/[^?#]+/?$", href):
                if self.current is None:
                    self.current = {"href": href if href.startswith("http") else "https://studionieuwkoop.nl" + href, "title": ""}
                    self.depth = 1
        elif self.current is not None and tag.lower() in ("span", "strong", "h2", "h3"):
            self.depth += 1

    def handle_endtag(self, tag):
        if self.current is not None and tag.lower() == "a":
            title = clean(self.current["title"])
            if title and len(title) > 8:
                self.items.append({"title": title, "link": self.current["href"]})
            self.current = None
            self.depth = 0

    def handle_data(self, data):
        if self.current is not None:
            self.current["title"] += " " + data

class DeKwakelParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.items = []
        self.current = None

    def handle_starttag(self, tag, attrs):
        if tag.lower() != "a":
            return
        attrs = dict(attrs)
        href = attrs.get("href", "")
        if re.match(r"^https?://de-kwakel\.com/nieuws/\d+/[^?#]+/?$", href) or re.match(r"^/nieuws/\d+/[^?#]+/?$", href):
            self.current = {"link": href if href.startswith("http") else "https://de-kwakel.com" + href, "title": ""}

    def handle_endtag(self, tag):
        if tag.lower() == "a" and self.current is not None:
            title = clean(self.current["title"])
            if title and title.lower() not in ("lees meer", "lees verder"):
                self.items.append({"title": title, "link": self.current["link"]})
            self.current = None

    def handle_data(self, data):
        if self.current is not None:
            self.current["title"] += " " + data

def fetch_de_kwakel():
    url = "https://de-kwakel.com/nieuws/"
    request = Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; RegioTeletekst/1.0)", "Accept": "text/html"})
    with urlopen(request, timeout=25) as response:
        page = response.read(4_000_000).decode("utf-8", errors="replace")
    parser = DeKwakelParser()
    parser.feed(page)
    results, seen = [], set()
    for item in parser.items:
        if item["link"] in seen or len(item["title"]) < 8:
            continue
        seen.add(item["link"])
        results.append({
            "title": item["title"],
            "description": "",
            "link": item["link"],
            "date": "",
            "source": "De Kwakel Toen & Nu",
            "region": "Amstelland",
        })
    return results[:30]


class RadioArchiefParser(HTMLParser):
    """Leest de links in het onderdeel 'Het Radio Archief' van de homepage."""
    def __init__(self):
        super().__init__()
        self.in_archive = False
        self.current = None
        self.items = []

    def handle_starttag(self, tag, attrs):
        if tag.lower() == "a" and self.in_archive:
            href = dict(attrs).get("href", "").strip()
            if href and not href.startswith(("#", "mailto:", "javascript:")):
                self.current = {"href": href, "title": ""}

    def handle_endtag(self, tag):
        if tag.lower() == "a" and self.current is not None:
            title = clean(self.current["title"])
            href = self.current["href"]
            if title and len(title) > 3:
                if href.startswith("/"):
                    href = "https://jankonst.nl" + href
                elif not href.startswith(("http://", "https://")):
                    href = "https://jankonst.nl/" + href.lstrip("./")
                if href.startswith("https://jankonst.nl/"):
                    self.items.append({"title": title, "link": href})
            self.current = None

    def handle_data(self, data):
        value = clean(data)
        if value == "Het Radio Archief":
            self.in_archive = True
        elif value == "De stichting steunen":
            self.in_archive = False
        if self.current is not None:
            self.current["title"] += " " + data

def fetch_radio_archief():
    url = "https://jankonst.nl/"
    request = Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; RegioTeletekst/1.0)", "Accept": "text/html"})
    with urlopen(request, timeout=25) as response:
        page = response.read(4_000_000).decode("utf-8", errors="replace")
    parser = RadioArchiefParser()
    parser.feed(page)
    results, seen = [], set()
    for item in parser.items:
        if item["link"] in seen:
            continue
        seen.add(item["link"])
        results.append({
            "title": item["title"],
            "description": "Nieuw onderdeel uit het historische radioarchief van De Kwakel.",
            "link": item["link"],
            "date": "",
            "source": "Stichting Radio Archief De Kwakel",
            "region": "Amstelland",
        })
    return results[:30]

def fetch_studio_nieuwkoop():
    url = "https://studionieuwkoop.nl/nieuws/"
    request = Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; RegioTeletekst/1.0)", "Accept": "text/html"})
    with urlopen(request, timeout=25) as response:
        page = response.read(4_000_000).decode("utf-8", errors="replace")
    parser = StudioNieuwkoopParser()
    parser.feed(page)
    results, seen = [], set()
    for item in parser.items:
        if item["link"] in seen:
            continue
        seen.add(item["link"])
        results.append({
            "title": item["title"],
            "description": "",
            "link": item["link"],
            "date": "",
            "source": "Studio Nieuwkoop",
            "region": "Groene Hart",
        })
    return results

POLICE_FEEDS = [
    {"name": "Aalsmeer", "url": "https://rss.politie.nl/rss/ab/gemeenten/noord-holland/aalsmeer.xml", "region": "Politie 112"},
    {"name": "Amstelveen", "url": "https://rss.politie.nl/rss/ab/gemeenten/noord-holland/amstelveen.xml", "region": "Politie 112"},
    {"name": "Uithoorn", "url": "https://rss.politie.nl/rss/ab/gemeenten/noord-holland/uithoorn.xml", "region": "Politie 112"},
    {"name": "De Ronde Venen", "url": "https://rss.politie.nl/rss/ab/gemeenten/utrecht/de-ronde-venen.xml", "region": "Politie 112"},
    {"name": "Alphen aan den Rijn", "url": "https://rss.politie.nl/rss/ab/gemeenten/zuid-holland/alphen-aan-den-rijn.xml", "region": "Politie 112"},
    {"name": "Kaag en Braassem", "url": "https://rss.politie.nl/rss/ab/gemeenten/zuid-holland/kaag-en-braassem.xml", "region": "Politie 112"},
    {"name": "Nieuwkoop", "url": "https://rss.politie.nl/rss/ab/gemeenten/zuid-holland/nieuwkoop.xml", "region": "Politie 112"},
    {"name": "Bodegraven-Reeuwijk", "url": "https://rss.politie.nl/rss/ab/gemeenten/zuid-holland/bodegraven-reeuwijk.xml", "region": "Politie 112"},
    {"name": "Gouda", "url": "https://rss.politie.nl/rss/ab/gemeenten/zuid-holland/gouda.xml", "region": "Politie 112"},
    {"name": "Woerden", "url": "https://rss.politie.nl/rss/ab/gemeenten/utrecht/woerden.xml", "region": "Politie 112"},
]

PLACE_WORDS = {
    "Amstelland": ["aalsmeer", "uithoorn", "de kwakel"],
    "Groene Hart": ["nieuwkoop", "ter aar", "noorden", "alphen aan den rijn", "alphen", "kaag en braassem", "roelofarendsveen", "leimuiden", "oude wetering", "nieuwe wetering", "woubrugge", "hoogmade", "rijnsaterwoude", "kaag", "rijpwetering", "oud ade", "bodegraven", "reeuwijk", "gouda", "waddinxveen", "woerden", "boskoop", "hazerswoude", "benthuizen", "koudekerk aan den rijn"],
}

def clean(value):
    value = re.sub(r"<[^>]+>", " ", value or "")
    return re.sub(r"\s+", " ", html.unescape(value)).strip()

def text_in(node, names):
    for item in node.iter():
        if item.tag.split("}")[-1].lower() in names and item.text:
            return item.text.strip()
    return ""

def parse_date(value):
    try:
        dt = parsedate_to_datetime(value)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.isoformat()
    except Exception:
        try:
            return datetime.fromisoformat(value.replace("Z", "+00:00")).isoformat()
        except Exception:
            return ""

def fetch(feed):
    request = Request(feed["url"], headers={"User-Agent": "RegioTeletekst RSS reader"})
    with urlopen(request, timeout=25) as response:
        root = ET.fromstring(response.read(2_500_000))
    results = []
    for node in root.iter():
        if node.tag.split("}")[-1].lower() not in ("item", "entry"):
            continue
        title = clean(text_in(node, ["title"]))
        link = text_in(node, ["link"])
        if not link:
            for child in node:
                if child.tag.split("}")[-1].lower() == "link":
                    link = child.attrib.get("href", "")
                    break
        description = clean(text_in(node, ["description", "summary", "content"]))
        date = parse_date(text_in(node, ["pubdate", "published", "updated", "date"]))
        if not title or not link.startswith(("http://", "https://")):
            continue
        if feed["region"] in ("Amstelland", "Groene Hart") and feed["name"] != "Gemeenteraad Nieuwkoop":
            haystack = (title + " " + description).lower()
            if not any(word in haystack for word in PLACE_WORDS[feed["region"]]):
                continue
        results.append({
            "title": title,
            "description": description[:300],
            "link": link,
            "date": date,
            "source": feed["name"],
            "region": feed["region"],
        })
    return results

POLICE_API_LOCATIONS = [
    {"name": "Aalsmeer / Uithoorn", "lat": "52.250", "lon": "4.795"},
    {"name": "Nieuwkoop", "lat": "52.150", "lon": "4.776"},
    {"name": "Alphen aan den Rijn", "lat": "52.129", "lon": "4.655"},
    {"name": "Kaag en Braassem", "lat": "52.190", "lon": "4.590"},
    {"name": "Bodegraven / Gouda", "lat": "52.015", "lon": "4.720"},
    {"name": "Woerden", "lat": "52.085", "lon": "4.883"},
]

def fetch_police_api(location):
    params = (
        "language=nl"
        f"&lat={location['lat']}&lon={location['lon']}"
        "&radius=25.0&maxnumberofitems=25&offset=0"
    )
    url = "https://api.politie.nl/v4/nieuws/lokaal?" + params
    request = Request(url, headers={
        "User-Agent": "Mozilla/5.0 (compatible; RegioTeletekst/1.0)",
        "Accept": "application/json",
    })
    with urlopen(request, timeout=25) as response:
        payload = json.loads(response.read(3_000_000).decode("utf-8"))
    results = []
    for item in payload.get("nieuwsberichten", []):
        title = clean(item.get("titel") or item.get("displayName") or item.get("name") or "")
        description = clean(item.get("introductie") or "")
        link = item.get("url") or ""
        if link.startswith("/"):
            link = "https://www.politie.nl" + link
        if not title or not link.startswith(("http://", "https://")):
            continue
        results.append({
            "title": title,
            "description": description[:500],
            "link": link,
            "date": parse_date(item.get("publicatieDatum", "")),
            "source": "Politie.nl",
            "region": "Politie 112",
        })
    return results

SIRENES_GEMEENTEN = [
    {"name": "Aalsmeer", "slug": "aalsmeer"},
    {"name": "Amstelveen", "slug": "amstelveen"},
    {"name": "Uithoorn", "slug": "uithoorn"},
    {"name": "De Ronde Venen", "slug": "de-ronde-venen"},
    {"name": "Nieuwkoop", "slug": "nieuwkoop"},
    {"name": "Kaag en Braassem", "slug": "kaag-en-braassem"},
    {"name": "Alphen aan den Rijn", "slug": "alphen-aan-den-rijn"},
]

def fetch_sirenes(gemeente):
    url = "https://sirenes.app/rss/" + gemeente["slug"]
    request = Request(url, headers={
        "User-Agent": "RegioTeletekst/1.0 (redactionele RSS-lezer)",
        "Accept": "application/rss+xml, application/xml, text/xml",
    })
    with urlopen(request, timeout=25) as response:
        root = ET.fromstring(response.read(2_000_000))
    results = []
    for node in root.iter():
        if node.tag.split("}")[-1].lower() not in ("item", "entry"):
            continue
        title = clean(text_in(node, ["title"]))
        link = text_in(node, ["link"])
        if not link:
            for child in node:
                if child.tag.split("}")[-1].lower() == "link":
                    link = child.attrib.get("href", "")
                    break
        description = clean(text_in(node, ["description", "summary", "content"]))
        date = parse_date(text_in(node, ["pubdate", "published", "updated", "date"]))
        if not title:
            continue
        if not link.startswith(("http://", "https://")):
            link = "https://sirenes.app/"
        results.append({
            "title": title,
            "description": description[:400],
            "link": link,
            "date": date,
            "source": "Sirenes.app",
            "city": gemeente["name"],
        })
    return results

def main():
    items, errors = [], []
    for feed in FEEDS:
        try:
            items.extend(fetch(feed))
        except Exception as exc:
            errors.append(f'{feed["name"]}: {type(exc).__name__}')
    try:
        items.extend(fetch_studio_nieuwkoop())
    except Exception as exc:
        errors.append(f"Studio Nieuwkoop: {type(exc).__name__}: {str(exc)[:120]}")
    try:
        items.extend(fetch_de_kwakel())
    except Exception as exc:
        errors.append(f"De Kwakel: {type(exc).__name__}: {str(exc)[:120]}")
    sirenes_items, sirenes_errors = [], []
    for gemeente in SIRENES_GEMEENTEN:
        try:
            sirenes_items.extend(fetch_sirenes(gemeente))
        except Exception as exc:
            sirenes_errors.append(gemeente["name"] + ": " + type(exc).__name__ + ": " + str(exc)[:120])
    police_items, police_errors = [], []
    # Officiele politiefeeds proberen; regionale nieuwsbronnen zijn de fallback.
    for feed in POLICE_FEEDS:
        try:
            police_items.extend(fetch(feed))
        except Exception as exc:
            police_errors.append(f'{feed["name"]}: {type(exc).__name__}: {str(exc)[:120]}')
    police_keywords = (
        "politie", "aangehouden", "aanhouding", "arrestatie", "verdachte",
        "inbraak", "overval", "beroving", "diefstal", "vermissing",
        "mishandeling", "oplichting", "fraude", "ongeval", "ongeluk",
        "brand", "steekincident", "schietincident", "vernieling",
        "verkeerscontrole", "hulpdiensten", "woninginbraak", "drug"
    )
    for feed in FEEDS:
        try:
            for item in fetch(feed):
                text = (item["title"] + " " + item["description"]).lower()
                if any(word in text for word in police_keywords):
                    police_items.append(item)
        except Exception:
            pass
    def timestamp(item):
        try:
            return datetime.fromisoformat(item["date"].replace("Z", "+00:00")).timestamp()
        except Exception:
            return 0
    # Pagina 101 (Amstelland) en 102 (Groene Hart): maximaal 14 dagen oud.
    cutoff = datetime.now(timezone.utc).timestamp() - 14 * 24 * 60 * 60
    items = [
        item for item in items
        if item["region"] not in ("Amstelland", "Groene Hart")
        or item["source"] == "Studio Nieuwkoop"
        or item["source"] == "De Kwakel Toen & Nu"
        or (timestamp(item) > 0 and timestamp(item) >= cutoff)
    ]
    items.sort(key=timestamp, reverse=True)
    unique, seen = [], set()
    for item in items:
        if item["link"] not in seen:
            seen.add(item["link"])
            unique.append(item)
    police_unique, police_seen = [], set()
    for item in sorted(police_items, key=timestamp, reverse=True):
        if item["link"] not in police_seen:
            police_seen.add(item["link"])
            police_unique.append(item)
    payload = {
        "updated": datetime.now(timezone.utc).isoformat(),
        "items": unique[:150],
        "police_items": police_unique[:100],
        "sirenes_items": sorted(sirenes_items, key=timestamp, reverse=True)[:150],
        "sirenes_errors": sirenes_errors,
        "errors": errors,
        "police_errors": police_errors,
    }
    output = Path("data/news.json")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f'Opgeslagen: {len(payload["items"])} berichten; bronfouten: {len(errors)}')

if __name__ == "__main__":
    main()
