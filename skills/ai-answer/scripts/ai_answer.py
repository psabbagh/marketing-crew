#!/usr/bin/env python3
"""ai-answer: check whether AI answers name a business for its customers' questions.

Standard library only, Python 3.9 or newer. Every command reads and writes files in one run
folder: ~/ai-answer/<business>/<date>/ (AI_ANSWER_HOME moves the root). Nothing here signs
in anywhere, posts anything, or changes a live website. The only network calls are polite GETs
of the owner's own site (robots.txt obeyed, one request a second).

Commands: init, crawl, access, schema, nap, coverage, answer, answers, report, changes,
approve, apply, paste, compare. Run `ai_answer.py <command> -h` for each one's options.
"""

from __future__ import annotations

import argparse
import datetime as _dt
import gzip
import hashlib
import html
import json
import os
import re
import shutil
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import urllib.robotparser
from html.parser import HTMLParser

VERSION = "0.1.0"
HOME_ENV = "AI_ANSWER_HOME"
USER_AGENT = "ai-answer/0.1 (site check run by the site owner)"
NEED_RE = re.compile(r"<<NEED:[^>]*>>")
RUN_RE = re.compile(r"^\d{4}-\d{2}-\d{2}(-\d+)?$")

STATUSES = ("good", "needs work", "missing", "could not check")
IMPACTS = ("high", "medium", "low")
WHERES = ("site", "profile", "listings", "owner")
CHECK_IDS = ("answers", "profile-reviews", "site-answers", "listings-mentions", "access-speed")
ENGINES = ("google-ai-mode", "google-ai-overview", "chatgpt", "perplexity", "gemini", "copilot",
           "claude-search")
METHODS = ("by-hand", "claude-search")
CHANGE_KINDS = ("new_page", "page_text", "schema", "robots", "profile", "review_request",
                "listing", "other")
FOLDER_KINDS = ("new_page", "page_text", "schema", "robots")

# Who reads robots.txt for what. Checked 2026-12-01 on each maker's own page; the sources and
# quotes are in references/crawlers.md, which must say the same thing.
BOTS = [
    # token, maker, role, what blocking it does
    ("Googlebot", "Google", "search",
     "Google Search, AI Overviews and AI Mode all use Googlebot. Blocked, the site cannot appear in any of them."),
    ("Google-Extended", "Google", "training",
     "Gemini training and grounding in Gemini apps. Google says it does not affect Google Search or AI Overviews."),
    ("OAI-SearchBot", "OpenAI", "search",
     "ChatGPT search. OpenAI says sites that block it will not be shown in ChatGPT search answers."),
    ("ChatGPT-User", "OpenAI", "user",
     "Pages a ChatGPT user asks it to open. OpenAI says robots.txt may not apply and it does not decide search."),
    ("GPTBot", "OpenAI", "training",
     "OpenAI model training only. Blocking it does not remove the site from ChatGPT search."),
    ("PerplexityBot", "Perplexity", "search",
     "Perplexity's search results. Perplexity recommends allowing it to appear there."),
    ("Perplexity-User", "Perplexity", "user",
     "Pages a Perplexity user's question opens. Perplexity says it generally ignores robots.txt."),
    ("Claude-SearchBot", "Anthropic", "search",
     "Claude's search index. Anthropic says blocking it may reduce visibility in Claude's search results."),
    ("Claude-User", "Anthropic", "user",
     "Pages a Claude user's question opens. Anthropic says blocking it may reduce visibility."),
    ("ClaudeBot", "Anthropic", "training",
     "Anthropic model training only."),
]

STOPWORDS = set("""a an and are as at be best by can cost costs do does for from get good how i in is it
its me my near need of on or should the their there this to vs what when where which who why will with
you your much many long take one way better""".split())

LOCAL_TYPES = set("""LocalBusiness ProfessionalService HomeAndConstructionBusiness Plumber Electrician
HVACBusiness RoofingContractor GeneralContractor Locksmith MovingCompany HousePainter Dentist Physician
MedicalBusiness MedicalClinic Optician Pharmacy LegalService Attorney AccountingService FinancialService
InsuranceAgency RealEstateAgent AutoRepair AutomotiveBusiness AutoDealer BeautySalon HairSalon DaySpa
HealthAndBeautyBusiness NailSalon ExerciseGym HealthClub SportsActivityLocation FoodEstablishment
Restaurant CafeOrCoffeeShop Bakery BarOrPub Store ClothingStore HardwareStore PetStore LodgingBusiness
Hotel ChildCare DryCleaningOrLaundry EmploymentAgency TravelAgency VeterinaryCare""".split())


class AnswerError(Exception):
    """A problem to report to the person in plain words."""


# ------------------------------------------------------------------ files and folders


def home_root() -> str:
    return os.path.expanduser(os.environ.get(HOME_ENV) or "~/ai-answer")


def slugify(text: str) -> str:
    text = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return text[:60] or "business"


def read_json(path: str, default=None):
    if not os.path.exists(path):
        return default
    with open(path, encoding="utf-8") as fh:
        try:
            return json.load(fh)
        except json.JSONDecodeError as exc:
            raise AnswerError(f"{path} is not valid JSON: {exc}") from None


def write_json(path: str, obj) -> None:
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, indent=2, ensure_ascii=False)
        fh.write("\n")
    os.replace(tmp, path)


def write_text(path: str, text: str) -> None:
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)


def now_iso() -> str:
    return _dt.datetime.now(_dt.timezone.utc).replace(microsecond=0).isoformat()


def today() -> str:
    return _dt.date.today().isoformat()


def sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def run_dir(run: str) -> str:
    path = os.path.abspath(os.path.expanduser(run))
    if not os.path.isfile(os.path.join(path, "business.json")):
        raise AnswerError(f"{run} is not a run folder (no business.json). Start one with `init`.")
    return path


def business(run: str) -> dict:
    return read_json(os.path.join(run, "business.json"), {})


def domain_of(url: str) -> str:
    host = urllib.parse.urlparse(url if "//" in url else "https://" + url).netloc.lower()
    host = host.split("@")[-1].split(":")[0]
    return host[4:] if host.startswith("www.") else host


def normalize_site(site: str) -> str:
    site = site.strip()
    if not re.match(r"^https?://", site, re.I):
        site = "https://" + site
    parts = urllib.parse.urlparse(site)
    if parts.scheme not in ("http", "https") or not parts.netloc:
        raise AnswerError(f"{site} does not look like a website address.")
    return f"{parts.scheme}://{parts.netloc}/"


# ------------------------------------------------------------------ init


def cmd_init(args) -> None:
    site = normalize_site(args.site)
    name = args.name.strip()
    if not name:
        raise AnswerError("--name is required: the business name customers use.")
    base = os.path.join(home_root(), slugify(args.slug or name))
    day = args.date or today()
    path = os.path.join(base, day)
    n = 2
    while os.path.exists(path):
        path = os.path.join(base, f"{day}-{n}")
        n += 1
    os.makedirs(os.path.join(path, "checks"))
    os.makedirs(os.path.join(path, "raw"))
    info = {
        "name": name,
        "aliases": [a.strip() for a in args.alias if a.strip()],
        "site": site,
        "domain": domain_of(site),
        "area": args.area or "",
        "services": [s.strip() for s in (args.services or "").split(",") if s.strip()],
        "local": bool(args.local),
        "created": now_iso(),
        "tool": VERSION,
    }
    write_json(os.path.join(path, "business.json"), info)
    print(path)


# ------------------------------------------------------------------ fetching


def fetch(url: str, timeout: int = 20, limit: int = 3_000_000):
    """GET a URL. Returns (status, final_url, headers dict, body bytes) or raises AnswerError."""
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "*/*"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read(limit)
            headers = {k.lower(): v for k, v in resp.headers.items()}
            if headers.get("content-encoding") == "gzip" or url.endswith(".gz"):
                try:
                    body = gzip.decompress(body)
                except OSError:
                    pass
            return resp.status, resp.geturl(), headers, body
    except urllib.error.HTTPError as exc:
        location = exc.headers.get("Location") if exc.headers else None
        if exc.code in (307, 308) and location:
            # urllib does not follow 308 before Python 3.11.
            return fetch(urllib.parse.urljoin(url, location), timeout, limit)
        return exc.code, url, {k.lower(): v for k, v in (exc.headers or {}).items()}, b""
    except (urllib.error.URLError, OSError, ValueError) as exc:
        raise AnswerError(f"could not fetch {url}: {exc}") from None


def decode(body: bytes, headers: dict) -> str:
    m = re.search(r"charset=([\w-]+)", headers.get("content-type", ""), re.I)
    for enc in ([m.group(1)] if m else []) + ["utf-8", "latin-1"]:
        try:
            return body.decode(enc)
        except (LookupError, UnicodeDecodeError):
            continue
    return body.decode("utf-8", "replace")


class PageParser(HTMLParser):
    """Pulls what the checks need out of one HTML page."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.title = ""
        self.meta = {}
        self.canonical = ""
        self.h1 = []
        self.headings = []
        self.links = []
        self.jsonld = []
        self.text_parts = []
        self.script_bytes = 0
        self._stack = []
        self._in_jsonld = False
        self._buf = []

    def handle_starttag(self, tag, attrs):
        a = {k.lower(): (v or "") for k, v in attrs}
        self._stack.append(tag)
        if tag == "meta":
            key = (a.get("name") or a.get("property") or a.get("http-equiv") or "").lower()
            if key:
                self.meta[key] = a.get("content", "")
        elif tag == "link" and "canonical" in a.get("rel", "").lower():
            self.canonical = a.get("href", "")
        elif tag == "a" and a.get("href"):
            self.links.append(a["href"])
        elif tag == "script":
            self._in_jsonld = "ld+json" in a.get("type", "").lower()
            self._buf = []
        if tag in ("h1", "h2", "h3"):
            self._buf = []

    def handle_endtag(self, tag):
        if tag == "script":
            content = "".join(self._buf)
            if self._in_jsonld:
                self.jsonld.append(content.strip())
            else:
                self.script_bytes += len(content)
            self._in_jsonld = False
            self._buf = []
        elif tag in ("h1", "h2", "h3"):
            text = " ".join("".join(self._buf).split())
            if text:
                self.headings.append((tag, text))
                if tag == "h1":
                    self.h1.append(text)
            self._buf = []
        while self._stack:
            if self._stack.pop() == tag:
                break

    def handle_data(self, data):
        current = self._stack[-1] if self._stack else ""
        if current == "script":
            self._buf.append(data)
            return
        if current == "style" or current == "noscript":
            return
        if current == "title" and not self.title:
            self.title = " ".join(data.split())
        if current in ("h1", "h2", "h3") or any(t in ("h1", "h2", "h3") for t in self._stack[-3:]):
            self._buf.append(data)
        if current != "title":
            self.text_parts.append(data)


def parse_page(url: str, text: str) -> dict:
    p = PageParser()
    try:
        p.feed(text)
        p.close()
    except Exception:  # html.parser is forgiving; anything left is a broken page
        pass
    body = " ".join(" ".join(p.text_parts).split())
    links = []
    for href in p.links:
        full = urllib.parse.urljoin(url, href.split("#")[0])
        if full.startswith("http"):
            links.append(full)
    return {
        "title": p.title,
        "description": p.meta.get("description", ""),
        "robots_meta": " ".join(v for k, v in p.meta.items() if k in ("robots", "googlebot")).lower(),
        "canonical": p.canonical,
        "h1": p.h1,
        "headings": [list(h) for h in p.headings[:40]],
        "jsonld": p.jsonld,
        "text": body[:30000],
        "words": len(body.split()),
        "script_bytes": p.script_bytes,
        "links": sorted(set(links)),
    }


def sitemap_urls(xml_text: str) -> tuple:
    """Returns (page urls, child sitemap urls)."""
    locs = [html.unescape(x.strip()) for x in re.findall(r"<loc>\s*([^<]+?)\s*</loc>", xml_text, re.I)]
    if re.search(r"<sitemapindex", xml_text, re.I):
        return [], locs
    return locs, []


def same_site(url: str, dom: str) -> bool:
    return domain_of(url) == dom


def cmd_crawl(args) -> None:
    run = run_dir(args.run)
    info = business(run)
    out = os.path.join(run, "crawl.json")
    crawl = read_json(out, {"site": info["site"], "pages": {}, "robots": None, "sitemaps": [], "notes": []})

    if args.add:
        if not args.file:
            raise AnswerError("--add needs --file: the saved HTML of that page.")
        with open(args.file, encoding="utf-8", errors="replace") as fh:
            text = fh.read()
        page = parse_page(args.add, text)
        page.update({"status": 200, "final_url": args.add, "x_robots": "", "source": "added by hand"})
        crawl["pages"][args.add] = page
        write_json(out, crawl)
        print(f"added {args.add}: {page['words']} words")
        return

    site = info["site"]
    dom = info["domain"]
    robots_url = urllib.parse.urljoin(site, "/robots.txt")
    rp = urllib.robotparser.RobotFileParser()
    robots_text = ""
    try:
        status, _, headers, body = fetch(robots_url)
        robots_text = decode(body, headers) if status == 200 else ""
        crawl["robots"] = {"status": status, "text": robots_text[:20000]}
    except AnswerError as exc:
        crawl["robots"] = {"status": None, "text": "", "error": str(exc)}
        crawl["notes"].append(str(exc))
    rp.parse(robots_text.splitlines())

    queue = []
    sitemaps = [l.split(":", 1)[1].strip() for l in robots_text.splitlines()
                if l.lower().startswith("sitemap:")] or [urllib.parse.urljoin(site, "/sitemap.xml")]
    seen_maps = set()
    while sitemaps and len(seen_maps) < 10:
        sm = sitemaps.pop(0)
        if sm in seen_maps:
            continue
        seen_maps.add(sm)
        try:
            status, _, headers, body = fetch(sm)
        except AnswerError as exc:
            crawl["notes"].append(str(exc))
            continue
        if status != 200:
            continue
        pages, children = sitemap_urls(decode(body, headers))
        crawl["sitemaps"].append({"url": sm, "pages": len(pages)})
        queue += [u for u in pages if same_site(u, dom)]
        sitemaps += children
    if site not in queue:
        queue.insert(0, site)

    started = time.time()
    fetched = 0
    seen = set(crawl["pages"])
    i = 0
    while i < len(queue) and fetched < args.max:
        url = queue[i]
        i += 1
        if url in seen:
            continue
        seen.add(url)
        if not rp.can_fetch(USER_AGENT, url) and not rp.can_fetch("*", url):
            crawl["pages"][url] = {"status": "blocked by robots.txt"}
            continue
        if fetched:
            time.sleep(args.delay)
        try:
            status, final, headers, body = fetch(url)
        except AnswerError as exc:
            crawl["pages"][url] = {"status": "error", "error": str(exc)}
            continue
        fetched += 1
        ctype = headers.get("content-type", "")
        if status != 200 or ("html" not in ctype and ctype):
            crawl["pages"][url] = {"status": status, "final_url": final, "content_type": ctype}
            continue
        page = parse_page(final, decode(body, headers))
        page.update({"status": status, "final_url": final, "x_robots": headers.get("x-robots-tag", "").lower()})
        crawl["pages"][url] = page
        if len(queue) < args.max * 3:
            for link in page["links"]:
                if same_site(link, dom) and link not in seen and not re.search(
                        r"\.(pdf|jpe?g|png|gif|webp|svg|zip|mp4|mp3|css|js|xml)$", link, re.I):
                    queue.append(link)
        if time.time() - started > args.seconds:
            crawl["notes"].append("stopped on time; run crawl again to continue")
            break
    crawl["finished"] = i >= len(queue) or fetched >= args.max
    crawl["updated"] = now_iso()
    write_json(out, crawl)
    ok = sum(1 for p in crawl["pages"].values() if p.get("status") == 200)
    errors = sum(1 for p in crawl["pages"].values() if p.get("status") == "error")
    print(f"pages read: {ok}, errors: {errors}, sitemap pages listed: {sum(s['pages'] for s in crawl['sitemaps'])}")
    print("CRAWL FINISHED" if crawl["finished"] else "CRAWL NOT FINISHED: run the same command again")
    if errors and not ok:
        print("The site refused this reader. Fetch the key pages with your own web fetch, save each as HTML, "
              "and add them with `crawl --add <url> --file <saved.html>`.")


def load_crawl(run: str) -> dict:
    crawl = read_json(os.path.join(run, "crawl.json"))
    if not crawl:
        raise AnswerError("no crawl.json yet. Run `crawl` first.")
    return crawl


def ok_pages(crawl: dict) -> dict:
    return {u: p for u, p in crawl["pages"].items() if p.get("status") == 200}


# ------------------------------------------------------------------ access


def robots_groups(text: str) -> list:
    """Parse robots.txt into [(agents, [(directive, path)])]."""
    groups, agents, rules, last_was_agent = [], [], [], False
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].strip()
        if ":" not in line:
            continue
        key, value = [x.strip() for x in line.split(":", 1)]
        key = key.lower()
        if key == "user-agent":
            if not last_was_agent and agents:
                groups.append((agents, rules))
                agents, rules = [], []
            agents.append(value.lower())
            last_was_agent = True
        elif key in ("allow", "disallow"):
            rules.append((key, value))
            last_was_agent = False
    if agents:
        groups.append((agents, rules))
    return groups


def bot_allowed(text: str, token: str, path: str = "/") -> tuple:
    """Whether robots.txt lets this token fetch path, by the longest matching rule.
    Returns (allowed, which group applied)."""
    groups = robots_groups(text)
    t = token.lower()
    chosen = [g for g in groups if t in g[0]]
    applied = token
    if not chosen:
        chosen = [g for g in groups if "*" in g[0]]
        applied = "*"
    if not chosen:
        return True, "none"
    best, verdict = -1, True
    for _, rules in chosen:
        for directive, rule_path in rules:
            if directive == "disallow" and rule_path == "":
                continue
            pattern = "^" + re.escape(rule_path).replace(r"\*", ".*")
            if pattern.endswith(r"\$"):
                pattern = pattern[:-2] + "$"
            if re.match(pattern, path):
                length = len(rule_path)
                if length > best or (length == best and directive == "allow"):
                    best, verdict = length, directive == "allow"
    return verdict, applied


def cmd_access(args) -> None:
    run = run_dir(args.run)
    crawl = load_crawl(run)
    robots = crawl.get("robots") or {}
    text = robots.get("text", "")
    findings, bots = [], []
    for token, maker, role, effect in BOTS:
        allowed, group = bot_allowed(text, token)
        bots.append({"bot": token, "maker": maker, "role": role, "allowed_by_robots": allowed,
                     "rule_group": group, "what_it_controls": effect})
        if not allowed and role == "search":
            impact = "high" if token == "Googlebot" else "medium"
            findings.append({
                "what": f"robots.txt blocks {token} ({maker} {role})",
                "evidence": f"robots.txt group '{group}' disallows / for {token}",
                "fix": f"Allow {token} in robots.txt. {effect}",
                "where": "site", "impact": impact})
    if robots.get("status") not in (200, None) and robots.get("status") != 404:
        findings.append({"what": "robots.txt did not load normally",
                         "evidence": f"status {robots.get('status')}",
                         "fix": "Make /robots.txt load (a missing file is fine; an error can stop crawlers).",
                         "where": "site", "impact": "medium"})
    pages = ok_pages(crawl)
    noindex, nosnippet, thin = [], [], []
    for url, p in pages.items():
        flags = (p.get("robots_meta", "") + " " + p.get("x_robots", "")).lower()
        if "noindex" in flags or "none" in flags.split():
            noindex.append(url)
        if "nosnippet" in flags or re.search(r"max-snippet\s*:\s*0\b", flags):
            nosnippet.append(url)
        if p.get("words", 0) < 80 and p.get("script_bytes", 0) > 20000:
            thin.append(url)
    if noindex:
        findings.append({"what": f"{len(noindex)} page(s) tell Google not to index them",
                         "evidence": ", ".join(noindex[:8]),
                         "fix": "Remove noindex from any page customers should find. Google only uses indexed pages in AI answers.",
                         "where": "site", "impact": "high"})
    if nosnippet:
        findings.append({"what": f"{len(nosnippet)} page(s) forbid snippets",
                         "evidence": ", ".join(nosnippet[:8]),
                         "fix": "Remove nosnippet or max-snippet:0. Google needs a page to be snippet-eligible to use it in AI answers.",
                         "where": "site", "impact": "high"})
    if thin:
        findings.append({"what": f"{len(thin)} page(s) show almost no text until JavaScript runs",
                         "evidence": ", ".join(thin[:8]),
                         "fix": "Make the main text part of the page itself (server-rendered), not drawn later by scripts. Many AI crawlers do not run JavaScript.",
                         "where": "site", "impact": "medium"})
    if not crawl.get("sitemaps"):
        findings.append({"what": "no sitemap found", "evidence": "none listed in robots.txt and /sitemap.xml did not load",
                         "fix": "Publish a sitemap and list it in robots.txt (most site builders have a setting).",
                         "where": "site", "impact": "low"})
    owner_checks = [
        "Firewall or CDN bot blocking (for example Cloudflare's AI Crawl Control) can block AI search crawlers whatever robots.txt says. "
        "This tool cannot see it: a request pretending to be a bot proves nothing. Open your CDN's bot settings and check that "
        "Googlebot, OAI-SearchBot, PerplexityBot and Claude-SearchBot are allowed.",
        "Google Search Console, Settings, Search generative AI: it must say Include for the site to be eligible for AI Overviews "
        "and AI Mode. Include is the default. Only the owner can see it.",
    ]
    result = {"pages_read": len(pages), "robots_status": robots.get("status"), "bots": bots,
              "findings": findings, "owner_checks": owner_checks}
    write_json(os.path.join(run, "raw", "access.json"), result)
    print(f"bots checked: {len(bots)}, findings: {len(findings)} (owner must still check 2 things this tool cannot see)")
    for f in findings:
        print(f"- [{f['impact']}] {f['what']}")


# ------------------------------------------------------------------ schema


def flatten_ld(data) -> list:
    out = []
    if isinstance(data, list):
        for item in data:
            out += flatten_ld(item)
    elif isinstance(data, dict):
        if "@graph" in data:
            out += flatten_ld(data["@graph"])
        else:
            out.append(data)
    return out


def types_of(item: dict) -> list:
    t = item.get("@type", [])
    return [t] if isinstance(t, str) else [x for x in t if isinstance(x, str)]


def digits(text: str) -> str:
    d = re.sub(r"\D", "", text or "")
    return d[-10:] if len(d) >= 10 else d


def address_text(addr) -> str:
    if isinstance(addr, str):
        return addr
    if isinstance(addr, dict):
        keys = ("streetAddress", "addressLocality", "addressRegion", "postalCode", "addressCountry")
        return ", ".join(str(addr.get(k)) for k in keys if addr.get(k) and isinstance(addr.get(k), str))
    if isinstance(addr, list) and addr:
        return address_text(addr[0])
    return ""


def cmd_schema(args) -> None:
    run = run_dir(args.run)
    info = business(run)
    pages = ok_pages(load_crawl(run))
    blocks, broken, business_blocks = 0, [], []
    for url, p in pages.items():
        for raw in p.get("jsonld", []):
            blocks += 1
            try:
                data = json.loads(raw)
            except json.JSONDecodeError as exc:
                broken.append({"url": url, "error": str(exc)})
                continue
            for item in flatten_ld(data):
                types = types_of(item)
                if any(t in LOCAL_TYPES for t in types) or "Organization" in types or (
                        "Person" in types and not info.get("local")) or (item.get("address") and item.get("name")):
                    business_blocks.append({"url": url, "types": types, "item": item})
    findings = []
    best = None
    for b in business_blocks:
        if any(t in LOCAL_TYPES for t in b["types"]):
            best = b
            break
    best = best or (business_blocks[0] if business_blocks else None)
    detail = {}
    if best:
        item = best["item"]
        page_text = pages.get(best["url"], {}).get("text", "")
        detail = {"url": best["url"], "types": best["types"], "name": item.get("name"),
                  "telephone": item.get("telephone"), "address": address_text(item.get("address")),
                  "url_field": item.get("url"), "has_hours": bool(item.get("openingHours") or item.get("openingHoursSpecification")),
                  "same_as": item.get("sameAs")}
        wanted = ["name", "url"] + (["telephone", "address"] if info.get("local") else [])
        missing = [k for k in wanted if not item.get(k)]
        if info.get("local") and not detail["has_hours"]:
            missing.append("openingHours")
        if missing:
            findings.append({"what": "the business details block is missing fields",
                             "evidence": f"{best['url']}: no {', '.join(missing)}",
                             "fix": "Add the missing fields, using only facts shown on the page.",
                             "where": "site", "impact": "low"})
        tel = digits(str(item.get("telephone") or ""))
        if tel and tel not in digits_all(page_text):
            findings.append({"what": "the phone in the business details block is not on the page",
                             "evidence": f"{best['url']}: block says {item.get('telephone')}",
                             "fix": "Make the block and the visible page show the same phone number.",
                             "where": "site", "impact": "medium"})
        name = str(item.get("name") or "")
        if name and name.lower() not in page_text.lower():
            findings.append({"what": "the name in the business details block is not on the page",
                             "evidence": f"{best['url']}: block says {name}",
                             "fix": "Use the same business name in the block and on the page.",
                             "where": "site", "impact": "low"})
    else:
        findings.append({"what": "no business details block (structured data) found",
                         "evidence": f"{blocks} JSON-LD block(s) on {len(pages)} page(s), none describing the business",
                         "fix": ("Add a LocalBusiness block" if info.get("local") else "Add an Organization block")
                                + " with the name, website, phone and address shown on the page. Google says it is not required "
                                  "for AI answers, but it helps Google read your details.",
                         "where": "site", "impact": "low"})
    for b in broken:
        findings.append({"what": "a structured data block is broken", "evidence": f"{b['url']}: {b['error']}",
                         "fix": "Fix or remove the broken block.", "where": "site", "impact": "low"})
    result = {"blocks": blocks, "broken": broken, "business_block": detail, "findings": findings,
              "note": "Google: structured data isn't required for generative AI search, and there is no special markup for it."}
    write_json(os.path.join(run, "raw", "schema.json"), result)
    print(f"JSON-LD blocks: {blocks}, broken: {len(broken)}, business block: {'yes' if best else 'no'}, findings: {len(findings)}")


def digits_all(text: str) -> str:
    return re.sub(r"\D", "", text or "")


# ------------------------------------------------------------------ name, address, phone

PHONE_RE = re.compile(r"(?<!\d)(?:\+?1[\s.-]?)?\(?\d{3}\)?[\s.-]?\d{3}[\s.-]?\d{4}(?!\d)")
STREET_RE = re.compile(
    r"\b\d{1,6}\s+(?:[A-Z][\w'.-]*\s+){1,4}(?:St|Street|Ave|Avenue|Rd|Road|Blvd|Boulevard|Dr|Drive|Ln|Lane|Way|Ct|Court|"
    r"Pl|Place|Pkwy|Parkway|Hwy|Highway|Cres|Crescent|Terrace|Trail)\b\.?")


def cmd_nap(args) -> None:
    run = run_dir(args.run)
    pages = ok_pages(load_crawl(run))
    phones, streets = {}, {}
    for url, p in pages.items():
        text = p.get("text", "")
        for m in PHONE_RE.findall(text):
            phones.setdefault(digits(m), set()).add(url)
        for m in STREET_RE.findall(text):
            streets.setdefault(" ".join(m.split()).rstrip("."), set()).add(url)
    phones_out = sorted(({"phone": k, "pages": len(v), "example": sorted(v)[0]} for k, v in phones.items()),
                        key=lambda x: -x["pages"])
    streets_out = sorted(({"street": k, "pages": len(v), "example": sorted(v)[0]} for k, v in streets.items()),
                         key=lambda x: -x["pages"])
    findings = []
    if len(phones_out) > 1:
        findings.append({"what": f"{len(phones_out)} different phone numbers appear on the site",
                         "evidence": "; ".join(f"{p['phone']} on {p['pages']} page(s)" for p in phones_out[:5]),
                         "fix": "If these are not separate lines on purpose, use one main number everywhere.",
                         "where": "site", "impact": "low"})
    main_phone = phones_out[0]["phone"] if phones_out else ""
    main_street = streets_out[0]["street"] if streets_out else ""
    listings_out = []
    if args.listings:
        data = read_json(args.listings, {})
        for row in data.get("listings", []):
            entry = dict(row)
            if row.get("found"):
                lp = digits(str(row.get("phone") or ""))
                entry["phone_matches"] = (not lp or not main_phone) or lp == main_phone
                la = (row.get("address") or "").lower()
                entry["street_matches"] = (not la or not main_street) or main_street.lower().split(" ")[0] in la
                if not entry["phone_matches"] or not entry["street_matches"]:
                    bad = [w for w, ok in (("phone", entry["phone_matches"]), ("address", entry["street_matches"])) if not ok]
                    findings.append({"what": f"{row.get('site')} shows a different {' and '.join(bad)}",
                                     "evidence": f"{row.get('url', '')}: phone {row.get('phone')}, address {row.get('address')}",
                                     "fix": f"Change the listing on {row.get('site')} to match the site: phone {main_phone or 'as on site'}, address {main_street or 'as on site'}.",
                                     "where": "listings", "impact": "medium"})
            else:
                findings.append({"what": f"no listing found on {row.get('site')}",
                                 "evidence": "not found by search", "fix": f"Claim or create a listing on {row.get('site')} if customers use it.",
                                 "where": "listings", "impact": "low"})
            listings_out.append(entry)
    result = {"phones": phones_out, "streets": streets_out, "main_phone": main_phone, "main_street": main_street,
              "listings": listings_out, "findings": findings,
              "note": "Street addresses are found by pattern and may miss some formats. Check against the owner's real address."}
    write_json(os.path.join(run, "raw", "nap.json"), result)
    print(f"phones: {len(phones_out)}, street addresses: {len(streets_out)}, listings compared: {len(listings_out)}, findings: {len(findings)}")


# ------------------------------------------------------------------ questions and coverage


def load_questions(run: str) -> list:
    data = read_json(os.path.join(run, "questions.json"))
    if not data or not isinstance(data.get("questions"), list) or not data["questions"]:
        raise AnswerError("questions.json is missing or empty. Write it as {\"questions\": [{\"q\": \"...\"}]}.")
    out = []
    for i, item in enumerate(data["questions"], 1):
        q = item.get("q") if isinstance(item, dict) else item
        if not isinstance(q, str) or not q.strip():
            raise AnswerError(f"question {i} in questions.json has no text.")
        out.append(q.strip())
    return out


def terms(text: str) -> list:
    words = re.findall(r"[a-z0-9]+", text.lower())
    return [w for w in words if w not in STOPWORDS and len(w) > 2]


def cmd_coverage(args) -> None:
    run = run_dir(args.run)
    pages = ok_pages(load_crawl(run))
    questions = load_questions(run)
    rows = []
    for n, q in enumerate(questions, 1):
        qt = set(terms(q))
        scored = []
        for url, p in pages.items():
            head = " ".join([p.get("title", "")] + p.get("h1", [])).lower()
            sub = " ".join(h[1] for h in p.get("headings", []) if h[0] != "h1").lower()
            body = p.get("text", "").lower()
            hit_head = {t for t in qt if re.search(r"\b" + re.escape(t), head)}
            hit_sub = {t for t in qt if re.search(r"\b" + re.escape(t), sub)}
            hit_body = {t for t in qt if re.search(r"\b" + re.escape(t), body)}
            score = 4 * len(hit_head) + len(hit_sub) + len(hit_body)
            if score:
                scored.append((score, url, sorted(hit_head | hit_sub | hit_body)))
        scored.sort(key=lambda x: (-x[0], x[1]))
        top = [{"url": u, "score": s, "matched": m} for s, u, m in scored[:3]]
        coverage = round(len(set(top[0]["matched"])) / len(qt), 2) if top and qt else 0.0
        rows.append({"n": n, "q": q, "terms": sorted(qt), "best_pages": top, "term_coverage": coverage})
    write_json(os.path.join(run, "raw", "coverage.json"), {"questions": rows,
               "note": "A word match is a first pass only. Open the best page and judge whether it answers the question near the top."})
    weak = [r for r in rows if r["term_coverage"] < 0.6]
    print(f"questions: {len(rows)}, weakly matched (under 60% of their words on any one page): {len(weak)}")
    for r in weak:
        print(f"- Q{r['n']}: {r['q']}")


# ------------------------------------------------------------------ answers from the engines


def name_patterns(info: dict) -> list:
    names = [info.get("name", "")] + info.get("aliases", [])
    return [re.compile(r"(?<![\w])" + re.escape(n.strip()) + r"(?![\w])", re.I) for n in names if n and n.strip()]


def detect(text: str, info: dict) -> dict:
    named = any(p.search(text) for p in name_patterns(info))
    doms = sorted({domain_of(d) for d in re.findall(r"(?:https?://)?(?:www\.)?((?:[a-z0-9-]+\.)+[a-z]{2,})(?:/[^\s)\]]*)?",
                                                     text, re.I) if "." in d})
    doms = [d for d in doms if not re.match(r"^\d+(\.\d+)+$", d) and not d.endswith((".png", ".jpg"))]
    own = info.get("domain", "")
    cited = any(d == own or d.endswith("." + own) for d in doms)
    return {"named": named, "cited": cited, "domains": [d for d in doms if d != own][:30]}


def yes_no(value):
    if value is None:
        return None
    return value.lower() in ("yes", "y", "true", "1")


def cmd_answer(args) -> None:
    run = run_dir(args.run)
    info = business(run)
    questions = load_questions(run)
    if not 1 <= args.q <= len(questions):
        raise AnswerError(f"--q must be between 1 and {len(questions)}.")
    if args.engine not in ENGINES:
        raise AnswerError(f"--engine must be one of: {', '.join(ENGINES)}.")
    method = args.method or ("claude-search" if args.engine == "claude-search" else "by-hand")
    if method not in METHODS:
        raise AnswerError(f"--method must be one of: {', '.join(METHODS)}.")
    if args.no_answer:
        text = ""
    else:
        if not args.file:
            raise AnswerError("--file is required (the answer text saved to a file), or --no-answer if the engine showed none.")
        with open(args.file, encoding="utf-8", errors="replace") as fh:
            text = fh.read()
    found = detect(text, info)
    record = {
        "q": args.q, "question": questions[args.q - 1], "engine": args.engine, "method": method,
        "showed_answer": not args.no_answer,
        "named_detected": found["named"], "cited_detected": found["cited"],
        "named": found["named"] if yes_no(args.named) is None else yes_no(args.named),
        "cited": found["cited"] if yes_no(args.cited) is None else yes_no(args.cited),
        "others": [o.strip() for o in (args.others or "").split(";") if o.strip()],
        "domains": found["domains"], "excerpt": text.strip()[:1500], "text_sha": sha(text),
        "where": args.where or "", "recorded": now_iso(),
    }
    path = os.path.join(run, "answers.json")
    data = read_json(path, {"answers": []})
    data["answers"] = [a for a in data["answers"] if not (a["q"] == args.q and a["engine"] == args.engine)]
    data["answers"].append(record)
    data["answers"].sort(key=lambda a: (a["q"], a["engine"]))
    write_json(path, data)
    override = ""
    if record["named"] != found["named"] or record["cited"] != found["cited"]:
        override = " (overridden by you)"
    print(f"Q{args.q} {args.engine}: named={record['named']} cited={record['cited']}{override}; "
          f"auto-detect said named={found['named']} cited={found['cited']}")


def answers_grid(run: str) -> list:
    return read_json(os.path.join(run, "answers.json"), {"answers": []})["answers"]


def cmd_answers(args) -> None:
    run = run_dir(args.run)
    rows = answers_grid(run)
    if not rows:
        print("no answers recorded yet")
        return
    for a in rows:
        mark = "NAMED" if a["named"] else ("cited" if a["cited"] else ("no answer" if not a["showed_answer"] else "not named"))
        print(f"Q{a['q']:>2} {a['engine']:<18} {mark:<10} {a['question']}")


def answer_summary(rows: list) -> dict:
    shown = [a for a in rows if a["showed_answer"]]
    others = {}
    for a in shown:
        if not a["named"]:
            for o in a["others"]:
                others[o] = others.get(o, 0) + 1
    by_engine = {}
    for a in rows:
        e = by_engine.setdefault(a["engine"], {"asked": 0, "answered": 0, "named": 0, "cited": 0, "method": a["method"]})
        e["asked"] += 1
        e["answered"] += int(a["showed_answer"])
        e["named"] += int(bool(a["named"]))
        e["cited"] += int(bool(a["cited"]))
    return {"by_engine": by_engine, "named_instead": sorted(others.items(), key=lambda x: -x[1])[:10]}


# ------------------------------------------------------------------ report


def validate_check(data, path: str) -> list:
    problems = []
    if not isinstance(data, dict):
        return [f"{path}: not a JSON object"]
    if data.get("status") not in STATUSES:
        problems.append(f"{path}: status must be one of {', '.join(STATUSES)}")
    if not isinstance(data.get("summary"), str) or not data["summary"].strip():
        problems.append(f"{path}: summary is missing")
    for i, f in enumerate(data.get("findings", []) or [], 1):
        for key in ("what", "evidence", "fix"):
            if not isinstance(f.get(key), str) or not f[key].strip():
                problems.append(f"{path}: finding {i} has no {key}")
        if f.get("impact") not in IMPACTS:
            problems.append(f"{path}: finding {i} impact must be high, medium or low")
        if f.get("where") not in WHERES:
            problems.append(f"{path}: finding {i} where must be one of {', '.join(WHERES)}")
    if not isinstance(data.get("could_not_see", []), list):
        problems.append(f"{path}: could_not_see must be a list")
    return problems


def cmd_report(args) -> None:
    run = run_dir(args.run)
    info = business(run)
    checks, problems, missing = {}, [], []
    for cid in CHECK_IDS:
        path = os.path.join(run, "checks", f"{cid}.json")
        data = read_json(path)
        if data is None:
            missing.append(cid)
            continue
        problems += validate_check(data, f"checks/{cid}.json")
        checks[cid] = data
    if problems:
        raise AnswerError("fix these before the report:\n- " + "\n- ".join(problems))
    rows = answers_grid(run)
    summary = answer_summary(rows)
    order = {"high": 0, "medium": 1, "low": 2}
    findings = []
    for cid, data in checks.items():
        for f in data.get("findings", []):
            findings.append(dict(f, check=cid))
    findings.sort(key=lambda f: order[f["impact"]])
    for i, f in enumerate(findings, 1):
        f["id"] = f"F{i}"
    write_json(os.path.join(run, "findings.json"), {"findings": findings})
    baseline = {"business": info, "date": os.path.basename(run), "answers": rows,
                "questions": load_questions(run) if os.path.exists(os.path.join(run, "questions.json")) else []}
    write_json(os.path.join(run, "baseline.json"), baseline)

    out = [f"# AI answer check: {info['name']}", "",
           f"Site: {info['site']}. Checked {os.path.basename(run)}. Tool version {VERSION}.", "",
           "## What the AI answers say today", ""]
    if summary["by_engine"]:
        out += ["| Engine | How it was asked | Questions | Answered | You named | Your site cited |",
                "|---|---|---|---|---|---|"]
        for engine, e in summary["by_engine"].items():
            how = "by you, by hand" if e["method"] == "by-hand" else "Claude's own search (a stand-in, not the engine itself)"
            out.append(f"| {engine} | {how} | {e['asked']} | {e['answered']} | {e['named']} | {e['cited']} |")
        if summary["named_instead"]:
            out += ["", "Named instead of you, most often first: " +
                    ", ".join(f"{n} ({c})" for n, c in summary["named_instead"]) + "."]
    else:
        out.append("No answers recorded. This report covers the site only.")
    out += ["", "Each answer is one look, from one place, on one device, on one day. AI answers change between searches.", "",
            "## Fixes, biggest first", ""]
    if findings:
        out += ["| Id | Impact | Where | What | Fix |", "|---|---|---|---|---|"]
        for f in findings:
            out.append(f"| {f['id']} | {f['impact']} | {f['where']} | {cell(f['what'])} | {cell(f['fix'])} |")
    else:
        out.append("No findings.")
    out += ["", "## The checks", ""]
    for cid in CHECK_IDS:
        if cid in checks:
            out += [f"**{cid}**: {checks[cid]['status']}. {checks[cid]['summary']}", ""]
        else:
            out += [f"**{cid}**: did not run.", ""]
    unseen = [x for cid in checks for x in checks[cid].get("could_not_see", [])]
    access = read_json(os.path.join(run, "raw", "access.json"), {})
    unseen += access.get("owner_checks", [])
    out += ["## What this check could not see", ""] + [f"- {x}" for x in unseen] + [
        "", "## What it cannot promise", "",
        "Nobody outside Google, OpenAI or Perplexity controls what their AI answers say, and no tool can make them name you. "
        "These fixes improve what the engines draw on: pages that answer your customers' questions, a complete profile, "
        "listings that agree, and a site they can read. Check again in three to four weeks with `compare`.", ""]
    write_text(os.path.join(run, "report.md"), "\n".join(out))
    print(f"report: {os.path.join(run, 'report.md')}")
    print(f"findings: {len(findings)}; checks missing: {', '.join(missing) if missing else 'none'}")


def cell(text: str) -> str:
    return " ".join(str(text).split()).replace("|", "/")


# ------------------------------------------------------------------ changes, approval, applying


def change_fingerprint(change: dict) -> str:
    keep = {k: change.get(k) for k in ("id", "kind", "target", "where", "text")}
    return sha(json.dumps(keep, sort_keys=True, ensure_ascii=False))


def load_changes(run: str) -> list:
    data = read_json(os.path.join(run, "changes.json"))
    if not data or not isinstance(data.get("changes"), list):
        raise AnswerError("changes.json is missing. Write it as {\"changes\": [{\"id\": \"C1\", ...}]}.")
    return data["changes"]


def change_problems(change: dict) -> list:
    cid = change.get("id", "?")
    out = []
    if not re.fullmatch(r"C\d{1,3}", str(change.get("id", ""))):
        out.append(f"{cid}: id must look like C1")
    if change.get("kind") not in CHANGE_KINDS:
        out.append(f"{cid}: kind must be one of {', '.join(CHANGE_KINDS)}")
    if not isinstance(change.get("text"), str) or not change["text"].strip():
        out.append(f"{cid}: text is empty")
    elif NEED_RE.search(change["text"]):
        out.append(f"{cid}: still has {NEED_RE.search(change['text']).group(0)}; ask the owner and fill it in")
    if change.get("kind") in FOLDER_KINDS and not change.get("target"):
        out.append(f"{cid}: target (the file or page it goes in) is missing")
    if change.get("kind") == "schema" and isinstance(change.get("text"), str) and not NEED_RE.search(change["text"]):
        try:
            json.loads(change["text"])
        except json.JSONDecodeError as exc:
            out.append(f"{cid}: schema text is not valid JSON ({exc})")
    return out


def cmd_changes(args) -> None:
    run = run_dir(args.run)
    changes = load_changes(run)
    ids = [c.get("id") for c in changes]
    problems = [f"{i}: used twice" for i in set(ids) if ids.count(i) > 1]
    for c in changes:
        problems += change_problems(c)
    if problems:
        print("NOT READY:")
        for p in problems:
            print(f"- {p}")
        sys.exit(1)
    print(f"{len(changes)} change(s) ready to show the owner, one at a time.")


def approvals_path(run: str) -> str:
    return os.path.join(run, "approvals.json")


def cmd_approve(args) -> None:
    run = run_dir(args.run)
    changes = {c["id"]: c for c in load_changes(run)}
    if not args.said or not args.said.strip():
        raise AnswerError("--said needs the owner's own words of approval, copied exactly.")
    data = read_json(approvals_path(run), {"approvals": {}})
    for cid in args.id:
        change = changes.get(cid)
        if not change:
            raise AnswerError(f"{cid} is not in changes.json.")
        problems = change_problems(change)
        if problems:
            raise AnswerError("not approvable: " + "; ".join(problems))
        data["approvals"][cid] = {"fingerprint": change_fingerprint(change), "said": args.said.strip(), "at": now_iso()}
    write_json(approvals_path(run), data)
    print(f"approved: {', '.join(args.id)}. Any edit to a change after this voids its approval.")


def approved(run: str, change: dict) -> bool:
    rec = read_json(approvals_path(run), {"approvals": {}})["approvals"].get(change["id"])
    return bool(rec) and rec["fingerprint"] == change_fingerprint(change)


def safe_join(site: str, target: str) -> str:
    target = target.lstrip("/").replace("\\", "/")
    full = os.path.realpath(os.path.join(site, target))
    if not (full == os.path.realpath(site) or full.startswith(os.path.realpath(site) + os.sep)):
        raise AnswerError(f"{target} is outside the site folder.")
    return full


def backup(path: str, stamp: str) -> str:
    dest = f"{path}.ai-answer-{stamp}.bak"
    shutil.copy2(path, dest)
    return dest


def insert_before(content: str, markers: list, snippet: str):
    for marker in markers:
        idx = content.lower().rfind(marker)
        if idx != -1:
            return content[:idx] + snippet + "\n" + content[idx:]
    return None


def cmd_apply(args) -> None:
    run = run_dir(args.run)
    site = os.path.abspath(os.path.expanduser(args.site))
    if not os.path.isdir(site):
        raise AnswerError(f"{args.site} is not a folder.")
    changes = {c["id"]: c for c in load_changes(run)}
    log_path = os.path.join(run, "applied.json")
    log = read_json(log_path, {"applied": []})
    stamp = _dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    for cid in args.id:
        change = changes.get(cid)
        if not change:
            print(f"NOT changed {cid}: not in changes.json")
            continue
        problems = change_problems(change)
        if problems:
            print(f"NOT changed {cid}: " + "; ".join(problems))
            continue
        if change["kind"] not in FOLDER_KINDS:
            print(f"NOT changed {cid}: a {change['kind']} change is made by the owner; it goes in paste-ready.md")
            continue
        if not approved(run, change):
            print(f"NOT changed {cid}: no approval for this exact text (approve it, or approve again after an edit)")
            continue
        kind, text = change["kind"], change["text"]
        try:
            if kind == "new_page":
                dest = safe_join(os.path.join(site, "ai-answer-drafts"), change["target"])
                if os.path.exists(dest):
                    print(f"NOT changed {cid}: {dest} already exists")
                    continue
                write_text(dest, text)
                log["applied"].append({"id": cid, "file": dest, "backup": None, "at": now_iso()})
                print(f"changed {cid}: new draft page at {dest} (not live until you publish it)")
                continue
            path = safe_join(site, change["target"])
            if kind == "robots":
                bak = backup(path, stamp) if os.path.exists(path) else None
                write_text(path, text if text.endswith("\n") else text + "\n")
                log["applied"].append({"id": cid, "file": path, "backup": bak, "at": now_iso()})
                print(f"changed {cid}: {path}" + (f" (backup {bak})" if bak else ""))
                continue
            if not os.path.isfile(path):
                print(f"NOT changed {cid}: {change['target']} is not a file in the site folder")
                continue
            with open(path, encoding="utf-8") as fh:
                content = fh.read()
            if kind == "schema":
                snippet = '<script type="application/ld+json">\n' + text.strip() + "\n</script>"
                new = insert_before(content, ["</head>"], snippet)
            else:
                if path.lower().endswith((".md", ".markdown", ".mdx", ".txt")):
                    new = content.rstrip("\n") + "\n\n" + text.strip() + "\n"
                else:
                    new = insert_before(content, ["</main>", "</article>", "</body>"], text.strip())
            if new is None:
                print(f"NOT changed {cid}: found no place to put it in {change['target']}; paste it by hand")
                continue
            bak = backup(path, stamp)
            write_text(path, new)
            log["applied"].append({"id": cid, "file": path, "backup": bak, "at": now_iso()})
            print(f"changed {cid}: {path} (backup {bak})")
        except AnswerError as exc:
            print(f"NOT changed {cid}: {exc}")
    write_json(log_path, log)
    print("Nothing was committed or published. Look at each change, then publish the way you usually do.")


def cmd_paste(args) -> None:
    run = run_dir(args.run)
    changes = load_changes(run)
    done = {a["id"] for a in read_json(os.path.join(run, "applied.json"), {"applied": []})["applied"]}
    groups = {}
    for c in changes:
        if c["id"] in done:
            continue
        groups.setdefault(c["kind"], []).append(c)
    titles = {"new_page": "New pages to add", "page_text": "Text to add to existing pages",
              "schema": "Business details block (paste into your site's header or SEO plugin)",
              "robots": "robots.txt", "profile": "Google Business Profile", "review_request": "Review requests to send yourself",
              "listing": "Listings on other sites", "other": "Other steps"}
    out = ["# Ready to paste", "", "Each change below is yours to make. Make one, check it, then the next.", ""]
    for kind in CHANGE_KINDS:
        for c in groups.get(kind, []):
            flag = " (STILL NEEDS A FACT FROM YOU)" if NEED_RE.search(c.get("text", "")) else ""
            out += [f"## {c['id']}: {titles[kind]}{flag}", "",
                    f"Where: {c.get('target') or c.get('where') or 'see the step'}", ""]
            if c.get("why"):
                out += [f"Why: {c['why']}", ""]
            fence = "```json" if kind == "schema" else "```"
            out += [fence, c.get("text", "").strip(), "```", ""]
    path = os.path.join(run, "paste-ready.md")
    write_text(path, "\n".join(out))
    print(f"wrote {path} ({sum(len(v) for v in groups.values())} change(s))")


# ------------------------------------------------------------------ compare


def cmd_compare(args) -> None:
    before = read_json(os.path.join(run_dir(args.before), "baseline.json"))
    after_run = run_dir(args.after)
    if not before:
        raise AnswerError("the before run has no baseline.json. Run `report` on it first.")
    after = answers_grid(after_run)
    b_map = {(a["question"].lower(), a["engine"]): a for a in before["answers"]}
    a_map = {(a["question"].lower(), a["engine"]): a for a in after}
    warnings = []
    only_b = set(b_map) - set(a_map)
    only_a = set(a_map) - set(b_map)
    if only_b or only_a:
        warnings.append(f"{len(only_b)} question and engine pair(s) only in the before run, {len(only_a)} only in the after run; "
                        "they are left out of the comparison.")
    lines, counts = [], {"now named": 0, "no longer named": 0, "still named": 0, "still not named": 0}
    for key in sorted(set(b_map) & set(a_map)):
        b, a = b_map[key], a_map[key]
        if b["method"] != a["method"]:
            warnings.append(f"'{b['question']}' on {key[1]} was asked {b['method']} before and {a['method']} after; not compared.")
            continue
        if b["named"] and a["named"]:
            state = "still named"
        elif a["named"]:
            state = "now named"
        elif b["named"]:
            state = "no longer named"
        else:
            state = "still not named"
        counts[state] += 1
        cited = " (site now cited)" if a["cited"] and not b["cited"] else (" (site no longer cited)" if b["cited"] and not a["cited"] else "")
        lines.append((state, key[1], b["question"], cited))
    order = ["now named", "no longer named", "still named", "still not named"]
    lines.sort(key=lambda x: order.index(x[0]))
    out = ["# Before and after", "", f"Before: {before.get('date')}. After: {os.path.basename(after_run)}.", "",
           " ".join(f"{k}: {v}." for k, v in counts.items()), ""]
    out += [f"- {s.upper()}: {q} ({e}){c}" for s, e, q, c in lines]
    out += ["", "How to read it: AI answers change from one search to the next, so one question flipping is weak evidence. "
            "A shift across many questions is stronger. This shows what changed, not why.", ""]
    if warnings:
        out += ["## Not like for like", ""] + [f"- {w}" for w in warnings] + [""]
    path = os.path.join(after_run, "before-after.md")
    write_text(path, "\n".join(out))
    print(f"wrote {path}")
    for w in warnings:
        print(f"WARNING: {w}")


# ------------------------------------------------------------------ main


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="ai_answer.py", description="ai-answer: is this business named in AI answers?")
    p.add_argument("--version", action="version", version=VERSION)
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("init", help="start a run folder")
    s.add_argument("--site", required=True)
    s.add_argument("--name", required=True)
    s.add_argument("--alias", action="append", default=[])
    s.add_argument("--area", default="")
    s.add_argument("--services", default="")
    s.add_argument("--local", action="store_true", help="a business customers visit or that serves an area")
    s.add_argument("--slug")
    s.add_argument("--date")
    s.set_defaults(func=cmd_init)

    s = sub.add_parser("crawl", help="read the site politely")
    s.add_argument("--run", required=True)
    s.add_argument("--max", type=int, default=60)
    s.add_argument("--delay", type=float, default=1.0)
    s.add_argument("--seconds", type=int, default=100)
    s.add_argument("--add", help="add one page you fetched yourself (its URL)")
    s.add_argument("--file", help="the saved HTML for --add")
    s.set_defaults(func=cmd_crawl)

    for name, func, helptext in (("access", cmd_access, "crawler access and indexing"),
                                 ("schema", cmd_schema, "structured data against the page"),
                                 ("coverage", cmd_coverage, "which pages answer which question (first pass)")):
        s = sub.add_parser(name, help=helptext)
        s.add_argument("--run", required=True)
        s.set_defaults(func=func)

    s = sub.add_parser("nap", help="name, address and phone across the site and listings")
    s.add_argument("--run", required=True)
    s.add_argument("--listings")
    s.set_defaults(func=cmd_nap)

    s = sub.add_parser("answer", help="record one engine's answer to one question")
    s.add_argument("--run", required=True)
    s.add_argument("--q", type=int, required=True)
    s.add_argument("--engine", required=True)
    s.add_argument("--file")
    s.add_argument("--no-answer", action="store_true")
    s.add_argument("--method")
    s.add_argument("--named", help="yes or no, to override the automatic match")
    s.add_argument("--cited", help="yes or no, to override the automatic match")
    s.add_argument("--others", help="businesses named instead, separated by ;")
    s.add_argument("--where", help="where it was asked, e.g. 'phone, private window, Austin'")
    s.set_defaults(func=cmd_answer)

    s = sub.add_parser("answers", help="show the answers recorded")
    s.add_argument("--run", required=True)
    s.set_defaults(func=cmd_answers)

    s = sub.add_parser("report", help="merge the checks into report.md")
    s.add_argument("--run", required=True)
    s.set_defaults(func=cmd_report)

    s = sub.add_parser("changes", help="check changes.json is ready to show")
    s.add_argument("--run", required=True)
    s.set_defaults(func=cmd_changes)

    s = sub.add_parser("approve", help="record the owner's yes to exact changes")
    s.add_argument("--run", required=True)
    s.add_argument("--id", nargs="+", required=True)
    s.add_argument("--said", required=True)
    s.set_defaults(func=cmd_approve)

    s = sub.add_parser("apply", help="make approved changes in a site folder")
    s.add_argument("--run", required=True)
    s.add_argument("--site", required=True)
    s.add_argument("--id", nargs="+", required=True)
    s.set_defaults(func=cmd_apply)

    s = sub.add_parser("paste", help="write every change not made yet to paste-ready.md")
    s.add_argument("--run", required=True)
    s.set_defaults(func=cmd_paste)

    s = sub.add_parser("compare", help="before and after, like for like")
    s.add_argument("--before", required=True)
    s.add_argument("--after", required=True)
    s.set_defaults(func=cmd_compare)
    return p


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    try:
        args.func(args)
    except AnswerError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
