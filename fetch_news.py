#!/usr/bin/env python3
"""Collects headlines from chosen news feeds, scores them against the family's
interests, drops rubbish, and writes data/news.json for the front page.

Only headline + short summary + link are kept (no full articles are copied).
Optional: set ANTHROPIC_API_KEY to have Claude write short original summaries.
"""
import json, os, re, sys, html, urllib.request, xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

# ---------- 1. SOURCES (edit freely) ----------
# section: uk / us / world / faith ; tier: "main" = your preferred voices,
# "facts" = BBC/Sky used only for hard facts + the "Also in the news" box
FEEDS = [
    ("GB News",       "uk",    "main",  "https://www.gbnews.com/feeds/politics.rss"),
    ("GB News",       "uk",    "main",  "https://www.gbnews.com/feeds/news.rss"),
    ("Fox News",      "us",    "main",  "https://moxie.foxnews.com/google-publisher/politics.xml"),
    ("NY Post",       "us",    "main",  "https://nypost.com/politics/feed/"),
    ("Daily Wire",    "us",    "main",  "https://www.dailywire.com/feeds/rss.xml"),
    ("Fox News",      "world", "main",  "https://moxie.foxnews.com/google-publisher/world.xml"),
    ("Christian Post","faith", "main",  "https://www.christianpost.com/rss"),
    ("Christian Institute","faith","main", "scrape:christian_institute"),
    ("Tousi TV",      "video", "main",  "https://www.youtube.com/feeds/videos.xml?channel_id=UCjJec0wv1EUomjrBNt1xCTA"),
    ("Google News",   "tommy", "main",  "https://news.google.com/rss/search?q=%22Tommy+Robinson%22+when:7d&hl=en-GB&gl=GB&ceid=GB:en"),
    ("Google News",   "wars",  "main",  "https://news.google.com/rss/search?q=%28Ukraine+Russia+war+OR+Kyiv+OR+Zelensky%29+when:2d&hl=en-GB&gl=GB&ceid=GB:en"),
    ("Google News",   "wars",  "main",  "https://news.google.com/rss/search?q=%28Israel+OR+Gaza+OR+Iran+OR+Hezbollah+OR+Lebanon+OR+Houthi%29+%28strike+OR+war+OR+ceasefire%29+when:2d&hl=en-GB&gl=GB&ceid=GB:en"),
    ("Google News",   "wars",  "main",  "https://news.google.com/rss/search?q=%28Sudan+OR+Congo+OR+Myanmar+OR+Taiwan+OR+Syria%29+%28war+OR+fighting+OR+conflict%29+when:2d&hl=en-GB&gl=GB&ceid=GB:en"),
    ("Nigel Farage", "video", "main", "https://www.youtube.com/feeds/videos.xml?channel_id=UCLNgS-wbHodu_lsh1k8DzBQ"),
    ("Nick Shirley", "video", "main", "https://www.youtube.com/feeds/videos.xml?channel_id=UC2Uioh1tYQkNuHLSBpzdfCg"),
    ("Reform UK", "video", "main", "https://www.youtube.com/feeds/videos.xml?channel_id=UC1uGcWCrFTcoUzAaW7JRRMA"),
    ("PBCC", "video", "main", "https://www.youtube.com/feeds/videos.xml?channel_id=UC76fGueDJBbLvhs988yTBXQ"),
    ("GB News", "video", "main", "https://www.youtube.com/feeds/videos.xml?channel_id=UC0vn8ISa4LKMunLbzaXLnOQ"),
    ("The White House", "video", "main", "https://www.youtube.com/feeds/videos.xml?channel_id=UCYxRlFDqcWM4y7FfpiAN3KQ"),
    ("Telegraph", "uk", "main", "https://news.google.com/rss/search?q=site:telegraph.co.uk+%28Reform+OR+Farage+OR+Starmer+OR+Badenoch+OR+Burnham+OR+immigration+OR+%22small+boats%22+OR+Britain%29+when:2d&hl=en-GB&gl=GB&ceid=GB:en"),
    ("Telegraph", "us", "main", "https://news.google.com/rss/search?q=site:telegraph.co.uk+%28Trump+OR+Rubio+OR+Vance+OR+Republican+OR+White+House%29+when:2d&hl=en-GB&gl=GB&ceid=GB:en"),
    ("Christianity.com","faith","main", "https://www.christianity.com/rss/"),
    ("BBC News",      "uk",    "facts", "https://feeds.bbci.co.uk/news/politics/rss.xml"),
    ("Sky News",      "uk",    "facts", "https://feeds.skynews.com/feeds/rss/politics.xml"),
    ("BBC News",      "world", "facts", "https://feeds.bbci.co.uk/news/world/rss.xml"),
    ("Sky News",      "world", "facts", "https://feeds.skynews.com/feeds/rss/world.xml"),
]

# ---------- 2. TASTE (edit freely) ----------
LIKE = {  # keyword -> points
    "reform uk": 4, "farage": 4, "zia yusuf": 3, "lowe": 2, "trump": 4, "rubio": 4,
    "vance": 2, "starmer": 1, "reeves": 1, "border": 2, "small boats": 3, "illegal migra": 3,
    "net zero": 2, "tax": 1, "nhs": 1, "free speech": 3, "christian": 3, "church": 2,
    "bible": 3, "faith": 2, "persecut": 3, "pastor": 2, "prayer": 2, "israel": 1,
    "ukraine": 1, "china": 1, "economy": 1, "inflation": 1, "energy": 1, "justice": 1,
}
HIDE = [  # rubbish: gossip, clickbait, shopping, quizzes
    "kardashian", "love island", "strictly", "x factor", "i'm a celebrity", "horoscope",
    "best deals", "black friday", "coupon", "quiz:", "you won't believe", "shocking video",
    "gossip", "celeb", "taylor swift", "wordle", "recipe", "royal family feud", "tiktok star",
    "sponsored", "advertorial", "podcast:", "newsletter", "sign up",
]
# Sources never shown: state-run propaganda outlets and low-quality aggregators
BLOCK_SOURCES = ["tehran times", "press tv", "presstv", "rt.com", "rt ", "sputnik", "tass", "xinhua",
                 "cgtn", "global times", "al mayadeen", "mcgoo", "ea worldview", "people's daily",
                 "morning star", "pinewsuk"]
# Channels that post a lot: only keep videos that mention these topics
ONLY_KEYWORDS = {
    "GB News": ["farage", "trump", "reform", "rubio", "vance", "jenrick", "tice", "lee anderson",
                "zia yusuf", "white house", "maga", "republican", "tommy robinson", "free speech"],
}
# Broad search feeds: only keep stories that clearly match your interests (min LIKE points)
MIN_LIKE = {"The Telegraph": 3}
MAX_PER_SECTION = 14
MAX_AGE_HOURS = 48
MAX_AGE_VIDEO = 24 * 14

UA = {"User-Agent": "Mozilla/5.0 (FamilyNewsHub; personal use)"}
ns = {"media": "http://search.yahoo.com/mrss/", "content": "http://purl.org/rss/1.0/modules/content/"}

def clean(t, n=260):
    t = html.unescape(re.sub(r"<[^>]+>", " ", t or ""))
    t = re.sub(r"\s+", " ", t).strip()
    if len(t) > n:
        t = t[:n].rsplit(" ", 1)[0].rstrip(".,;:") + "…"
    return t

def parse_date(s):
    try:
        d = parsedate_to_datetime(s)
        return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    except Exception:
        try:
            return datetime.fromisoformat(s.replace("Z", "+00:00"))
        except Exception:
            return None

def fetch(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.read()

def scrape_christian_institute(source, section, tier):
    """The Christian Institute's RSS feeds are broken, so read their news page."""
    page = fetch("https://www.christian.org.uk/news/").decode("utf8", "ignore")
    out, seen = [], set()
    for blk in re.findall(r"<article class=\"article__(?:strip|card)[^>]*>(.*?)</article>", page, re.S):
        m = re.search(r'<h\d[^>]*>\s*<a href="([^"]+)"[^>]*>(.*?)</a>', blk, re.S)
        if not m or m.group(1) in seen:
            continue
        seen.add(m.group(1))
        img = re.search(r'data-lazy-src="([^"]+)"', blk)
        para = re.search(r"<p[^>]*>(.*?)</p>", blk, re.S)
        out.append(dict(title=clean(m.group(2), 200), link=m.group(1), summary=clean(para.group(1)) if para else "",
                        source=source, section=section, tier=tier, image=img.group(1).replace("-200x150", "") if img else "", published=""))
    return out

def items(source, section, tier, url):
    if url == "scrape:christian_institute":
        try:
            return scrape_christian_institute(source, section, tier)
        except Exception as e:
            print(f"! {source}: {e}", file=sys.stderr); return []
    try:
        root = ET.fromstring(fetch(url))
    except Exception as e:
        print(f"! {source} ({url}): {e}", file=sys.stderr)
        return []
    out = []
    for it in root.iter():
        tag = it.tag.split("}")[-1]
        if tag not in ("item", "entry"):
            continue
        g = lambda n: next((c for c in it if c.tag.split("}")[-1] == n), None)
        title = clean(g("title").text if g("title") is not None else "", 200)
        link_el = g("link")
        link = (link_el.text or link_el.get("href") or "").strip() if link_el is not None else ""
        desc_el = g("description") if g("description") is not None else g("summary")
        desc = clean(desc_el.text if desc_el is not None else "")
        if not desc:
            md = next((c for c in it.iter() if c.tag.split("}")[-1] == "description" and c.text), None)
            desc = clean(md.text) if md is not None else ""
        date_el = next((x for x in (g("pubDate"), g("published"), g("updated")) if x is not None), None)
        when = parse_date(date_el.text) if date_el is not None else None
        img = ""
        for c in it.iter():
            if c.tag.split("}")[-1] in ("content", "thumbnail", "enclosure") and c.get("url"):
                if (c.get("type", "image") or "image").startswith("image") or c.tag.endswith("thumbnail"):
                    img = c.get("url"); break
        src = g("source")
        if src is not None and src.text:  # Google News: real publisher + noisy description
            title = re.sub(r"\s+-\s+" + re.escape(src.text.strip()) + r"$", "", title)
            source_name, desc = re.sub(r"^www\.", "", src.text.strip().split(" - ")[0]), ""
        else:
            source_name = source
        if title and link:
            out.append(dict(title=title, link=link, summary=desc, source=source_name,
                            section=section, tier=tier, image=img,
                            published=when.isoformat() if when else ""))
    return out

def recency_bonus(age):
    """Small nudge towards fresh stories. Deliberately capped (max +3) so it can
    never lift a poor story above a strong one - the HIDE filter still applies first."""
    if age is None: return 0
    return 3 if age < 3 else 2 if age < 8 else 1 if age < 16 else 0 if age < 24 else -2

def score(a):
    if any(b in a["source"].lower() for b in BLOCK_SOURCES):
        return None
    text = (a["title"] + " " + a["summary"]).lower()
    if any(h in text for h in HIDE):
        return None
    s = sum(p for k, p in LIKE.items() if k in text)
    if s < MIN_LIKE.get(a["source"], 0):
        return None
    if a["tier"] == "main":
        s += 2
    return s

def truth_posts(n=6):
    """Trump's Truth Social posts via the trumpstruth.org archive feed (text posts only)."""
    try:
        root = ET.fromstring(fetch("https://trumpstruth.org/feed"))
    except Exception as e:
        print("! Truth Social:", e, file=sys.stderr); return []
    out = []
    for it in root.iter("item"):
        d = it.findtext("description") or ""
        text = re.sub(r"https?://\S+", "", html.unescape(re.sub(r"<[^>]+>", " ", d)))
        text = re.sub(r"\bRT:?\b|View (image|video)|Quoted Donald J\. Trump|^[:\s]+", "", text); text = re.sub(r"\s+", " ", text).strip()
        if len(text) < 25 or text.startswith("Removed from"):
            continue  # image/video/retruth-only posts
        when = parse_date(it.findtext("pubDate") or "")
        age = round((datetime.now(timezone.utc) - when).total_seconds() / 3600, 1) if when else None
        if len(text) > 260:
            text = text[:260].rsplit(" ", 1)[0] + "…"
        link = (it.find("{https://www.trumpstruth.org/rss-extensions}originalUrl") is not None
                and it.find("{https://www.trumpstruth.org/rss-extensions}originalUrl").text) or it.findtext("link")
        out.append(dict(text=text, link=link, age_hours=age))
        if len(out) >= n:
            break
    return out

def white_house_live():
    """YouTube's /live page redirects its canonical link to a watch URL only while a stream is on."""
    try:
        page = fetch("https://www.youtube.com/@WhiteHouse/live").decode("utf8", "ignore")
        m = re.search(r'<link rel="canonical" href="(https://www\.youtube\.com/watch\?v=[^"]+)"', page)
        return {"live": bool(m), "url": m.group(1) if m else "https://www.youtube.com/@WhiteHouse/live"}
    except Exception as e:
        print("! live check:", e, file=sys.stderr)
        return {"live": False, "url": "https://www.youtube.com/@WhiteHouse/live"}

def main():
    now = datetime.now(timezone.utc)
    all_items, seen = [], set()
    for f in FEEDS:
        for a in items(*f):
            key = re.sub(r"\W+", "", a["title"].lower())[:60]
            if key in seen:
                continue
            seen.add(key)
            if a["published"]:
                age = (now - datetime.fromisoformat(a["published"])).total_seconds() / 3600
                if age > (MAX_AGE_VIDEO if a["section"] in ("video", "tommy") else MAX_AGE_HOURS):
                    continue
                a["age_hours"] = round(age, 1)
            kw = ONLY_KEYWORDS.get(a["source"]) if a["section"] == "video" else None
            if kw and not any(k in (a["title"] + " " + a["summary"]).lower() for k in kw):
                continue
            s = score(a)
            if s is None:
                continue
            a["score"] = s
            a["rank"] = s + recency_bonus(a.get("age_hours")) if a["section"] not in ("video", "tommy", "wars") else s
            all_items.append(a)

    sections = {}
    for sec in ("uk", "us", "world", "faith", "video", "tommy", "wars"):
        pool = [a for a in all_items if a["section"] == sec and a["tier"] == "main"]
        pool.sort(key=lambda a: (-a["rank"], a.get("age_hours", 99)))
        # every source gets a fair share (top 3 each), then fill the rest by score
        picked, count = [], {}
        for a in pool:
            if count.get(a["source"], 0) < 3:
                picked.append(a); count[a["source"]] = count.get(a["source"], 0) + 1
        if sec == "video":
            picked = [a for a in pool if sum(b["source"] == a["source"] for b in pool[:pool.index(a)]) < 4]
        else:
            picked += [a for a in pool if a not in picked]
        picked = picked[:(24 if sec == "video" else MAX_PER_SECTION)]
        picked.sort(key=lambda a: (-a["rank"], a.get("age_hours", 99)))
        if sec in ("video", "tommy", "wars"):
            picked.sort(key=lambda a: a.get("age_hours", 99))
        sections[sec] = picked
    # BBC / Sky: hard facts only, shown in the small "Also in the news" box
    facts = [a for a in all_items if a["tier"] == "facts"]
    facts.sort(key=lambda a: a.get("age_hours", 99))
    sections["also"] = facts[:8]

    maybe_ai_summaries(sections)
    out = {"updated": now.isoformat(), "sections": sections, "truth": truth_posts(), "live": white_house_live()}
    os.makedirs("data", exist_ok=True)
    with open("data/news.json", "w") as fh:
        json.dump(out, fh, ensure_ascii=False, indent=1)
    print({k: len(v) for k, v in sections.items()})

def maybe_ai_summaries(sections):
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        return
    # Remember summaries already written, so each story is only summarised once.
    cache = {}
    try:
        with open("data/news.json") as fh:
            old = json.load(fh)
        for v in old.get("sections", {}).values():
            for a in v:
                if a.get("ai_summary") and a.get("link"):
                    cache[a["link"]] = a["summary"]
    except Exception:
        pass
    batch = []
    for v in sections.values():
        for a in v:
            if a.get("link") in cache:
                a["summary"] = cache[a["link"]]; a["ai_summary"] = True
            else:
                batch.append(a)
    if not batch:
        return
    prompt = ("For each numbered story, write ONE plain-English sentence (max 30 words) in your own "
              "words saying what happened, neutral tone, British spelling. Do not copy the source's wording. "
              "Return JSON: {\"1\": \"...\", ...}\n\n" +
              "\n".join(f"{i+1}. {a['title']} \u2014 {a['summary']}" for i, a in enumerate(batch)))
    body = json.dumps({"model": os.environ.get("MODEL", "claude-haiku-5-5"), "max_tokens": 4000,
                       "messages": [{"role": "user", "content": prompt}]}).encode()
    req = urllib.request.Request("https://api.anthropic.com/v1/messages", body,
        {"x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"})
    try:
        txt = json.load(urllib.request.urlopen(req, timeout=90))["content"][0]["text"]
        data = json.loads(txt[txt.index("{"): txt.rindex("}") + 1])
        for i, a in enumerate(batch):
            if str(i + 1) in data:
                a["summary"] = data[str(i + 1)]; a["ai_summary"] = True
    except Exception as e:
        print("AI summaries skipped:", e, file=sys.stderr)

if __name__ == "__main__":
    main()
