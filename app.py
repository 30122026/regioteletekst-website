from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.request import Request, urlopen
from urllib.parse import urlparse
from xml.etree import ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import json, time, re, html, os
from pathlib import Path

PORT = int(os.environ.get("PORT", "8000"))
CACHE_SECONDS = 900
cache = {"updated": 0, "items": [], "errors": []}
FEEDS = [
 {"name":"NH Nieuws","url":"https://rss.nhnieuws.nl/rss","region":"Amstelland"},
 {"name":"Gemeenteraad Nieuwkoop","url":"https://www.raadnieuwkoop.nl/rss/content-list?sort_by=published_at&sort_order=DESC&tags%5B%5D=16&type%5B%5D=news","region":"Nieuwkoop"}
]
PLACE_WORDS = {
 "Amstelland": ["amstelveen","uithoorn","aalsmeer","ouder-amstel","amstelland","de kwakel","schiphol","amsterdam","amstel"],
 "Nieuwkoop": ["nieuwkoop","ter aar","noorden","zevenhoven","langeraar","woerdense verlaat","nieuwveen"]
}
def clean(s):
 s = re.sub(r"<[^>]+>", " ", s or "")
 return re.sub(r"\s+", " ", html.unescape(s)).strip()
def get_text(node, names):
 for x in node.iter():
  if x.tag.split("}")[-1].lower() in [n.lower() for n in names] and x.text:
   return x.text.strip()
 return ""
def parse_date(s):
 try:
  d=parsedate_to_datetime(s)
  if d.tzinfo is None: d=d.replace(tzinfo=timezone.utc)
  return d.isoformat()
 except: return ""
def fetch(feed):
 req=Request(feed["url"],headers={"User-Agent":"RegioTeletekst RSS reader"})
 with urlopen(req,timeout=15) as r: root=ET.fromstring(r.read(2500000))
 out=[]
 for n in root.iter():
  if n.tag.split("}")[-1].lower() not in ("item","entry"): continue
  title=clean(get_text(n,["title"]))
  link=get_text(n,["link"])
  if not link:
   for c in n:
    if c.tag.split("}")[-1].lower()=="link":
     link=c.attrib.get("href",""); break
  desc=clean(get_text(n,["description","summary","content"]))
  date=parse_date(get_text(n,["pubDate","published","updated","date"]))
  if title and link.startswith(("http://","https://")):
   if feed["region"]=="Amstelland":
    hay=(title+" "+desc).lower()
    if not any(w in hay for w in PLACE_WORDS["Amstelland"]): continue
   out.append({"title":title,"description":desc[:300],"link":link,"date":date,"source":feed["name"],"region":feed["region"]})
 return out
def refresh(force=False):
 now=time.time()
 if cache["items"] and now-cache["updated"]<CACHE_SECONDS and not force: return
 items=[]; errors=[]
 for f in FEEDS:
  try: items += fetch(f)
  except Exception as e: errors.append(f'{f["name"]}: {type(e).__name__}')
 def stamp(x):
  try:return datetime.fromisoformat(x["date"].replace("Z","+00:00")).timestamp()
  except:return 0
 items.sort(key=stamp,reverse=True)
 seen=set(); unique=[]
 for x in items:
  if x["link"] not in seen: seen.add(x["link"]); unique.append(x)
 cache.update(updated=now,items=unique[:80],errors=errors)
class Handler(BaseHTTPRequestHandler):
 def send(self,status,data,ctype):
  self.send_response(status); self.send_header("Content-Type",ctype); self.send_header("Cache-Control","no-store"); self.end_headers(); self.wfile.write(data)
 def do_GET(self):
  p=urlparse(self.path).path
  if p in ("/api/news","/api/refresh"):
   refresh(p=="/api/refresh")
   data={"updated":datetime.fromtimestamp(cache["updated"],timezone.utc).isoformat(),"items":cache["items"],"errors":cache["errors"]}
   self.send(200,json.dumps(data,ensure_ascii=False).encode(),"application/json; charset=utf-8"); return
  if p in ("/","/index.html"):
   self.send(200,(Path(__file__).parent/"index.html").read_bytes(),"text/html; charset=utf-8"); return
  self.send(404,b"Niet gevonden","text/plain")
 def log_message(self,fmt,*args): print(fmt%args)
if __name__=="__main__":
 print(f"Regioteletekst: http://localhost:{PORT}")
 ThreadingHTTPServer(("0.0.0.0",PORT),Handler).serve_forever()
