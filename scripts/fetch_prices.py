#!/usr/bin/env python3
"""Rebuild the medicine price CSVs from MedEx, the Wayback Machine and Arogga.

Usage:
    python3 scripts/fetch_prices.py                # full run (Wayback + live MedEx + Arogga)
    python3 scripts/fetch_prices.py --no-wayback   # skip Wayback; reuse data/wayback_snapshots.csv
    python3 scripts/fetch_prices.py --items 1-5,9  # only some items (CSV outputs still cover all
                                                   # items: other items' rows are kept as they were)

Every price written to the CSVs keeps the link it came from: the original MedEx brand URL,
the Wayback snapshot URL (old prices), the live MedEx URL (current price) and the Arogga
product URL (Arogga MRP / selling price / stock).

Old prices come from data/wayback_snapshots.csv, a store of every Wayback snapshot parsed so
far. A Wayback run only adds snapshots for years (and a latest snapshot) not in the store yet,
so reruns are cheap. Requests to the Wayback Machine are spaced WAYBACK_DELAY seconds apart,
with long back-offs on errors, so the archive does not block us.

Standard library only.
"""
import argparse
import csv
import datetime as dt
import difflib
import gzip
import hashlib
import html
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from brands import ITEMS, ANY  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE = os.path.join(ROOT, ".cache")
STORE = os.path.join(ROOT, "data", "wayback_snapshots.csv")
OUT_COMPARISON = os.path.join(ROOT, "medicine_price_comparison.csv")
OUT_HISTORY = os.path.join(ROOT, "medicine_price_history.csv")
OUT_PRICES = os.path.join(ROOT, "medicine_prices.csv")

MEDEX = "https://medex.com.bd"
AROGGA_API = "https://api.arogga.com/general/v3/search"
AROGGA_PRODUCT = "https://www.arogga.com/product"
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36"

MEDEX_DELAY = 1.5      # seconds between MedEx requests
AROGGA_DELAY = 1.0
WAYBACK_DELAY = 8.0    # seconds between Wayback requests (keep it slow: the archive rate-limits)
WAYBACK_BACKOFF = [30, 90, 180]
WAYBACK_GIVE_UP_AFTER = 3   # consecutive failed requests -> stop using Wayback for this run

TODAY = dt.date.today().isoformat()


def log(*a):
    print(*a, file=sys.stderr, flush=True)


# --------------------------------------------------------------------------- HTTP

class Fetcher:
    def __init__(self, cache_live=False):
        self.last = {}
        self.cache_live = cache_live
        self.wayback_failures = 0
        self.wayback_disabled = False

    def _wait(self, kind, delay):
        t = self.last.get(kind, 0) + delay - time.time()
        if t > 0:
            time.sleep(t)
        self.last[kind] = time.time()

    @staticmethod
    def _raw(url, timeout=90):
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Encoding": "gzip"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = r.read()
            final = r.geturl()
        if data[:2] == b"\x1f\x8b":
            data = gzip.decompress(data)
        return data.decode("utf-8", "replace"), final

    def _cache_path(self, sub, url):
        return os.path.join(CACHE, sub, hashlib.sha1(url.encode()).hexdigest() + ".json")

    def _cached(self, sub, url):
        p = self._cache_path(sub, url)
        if os.path.exists(p):
            with open(p, encoding="utf-8") as f:
                d = json.load(f)
            return d["text"], d["final"]
        return None

    def _store(self, sub, url, text, final):
        p = self._cache_path(sub, url)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            json.dump({"url": url, "final": final, "text": text}, f)

    def live(self, url, kind):
        """MedEx / Arogga: fresh each run (or cached for today with --cache-live)."""
        sub = f"live/{TODAY}"
        if self.cache_live:
            c = self._cached(sub, url)
            if c:
                return c
        delay = MEDEX_DELAY if kind == "medex" else AROGGA_DELAY
        for attempt in range(4):
            self._wait(kind, delay)
            try:
                text, final = self._raw(url)
                if self.cache_live:
                    self._store(sub, url, text, final)
                return text, final
            except urllib.error.HTTPError as e:
                if e.code == 404:
                    return None, url
                log(f"  {kind} HTTP {e.code} for {url}; retry {attempt + 1}")
            except Exception as e:  # network errors
                log(f"  {kind} error {e!r} for {url}; retry {attempt + 1}")
            time.sleep(5 * (attempt + 1))
        log(f"  giving up on {url}")
        return None, url

    def wayback(self, url):
        """Wayback: cached forever on disk; spaced WAYBACK_DELAY apart; back off on errors."""
        c = self._cached("wayback", url)
        if c:
            return c[0]
        if self.wayback_disabled:
            return None
        for attempt, backoff in enumerate([0] + WAYBACK_BACKOFF):
            if backoff:
                log(f"  Wayback: waiting {backoff}s before retry {attempt}")
                time.sleep(backoff)
            self._wait("wayback", WAYBACK_DELAY)
            try:
                text, final = self._raw(url, timeout=120)
                if "Temporarily Offline" in text[:5000] or "Wayback Machine is currently" in text[:5000]:
                    raise RuntimeError("Wayback temporarily offline")
                self._store("wayback", url, text, final)
                self.wayback_failures = 0
                return text
            except urllib.error.HTTPError as e:
                if e.code == 404:
                    return None
                log(f"  Wayback HTTP {e.code} for {url}")
            except Exception as e:
                log(f"  Wayback error {e!r} for {url}")
        self.wayback_failures += 1
        if self.wayback_failures >= WAYBACK_GIVE_UP_AFTER:
            log("  Wayback unreachable: skipping it for the rest of this run")
            self.wayback_disabled = True
        return None


# --------------------------------------------------------------------------- parsing helpers

def page_text(raw):
    t = re.sub(r"<script.*?</script>|<style.*?</style>", " ", raw, flags=re.S | re.I)
    t = html.unescape(re.sub(r"<[^>]+>", " ", t))
    return re.sub(r"\s+", " ", t).strip()


def money(s):
    return float(s.replace(",", "")) if s not in (None, "") else None


def fmt(v):
    return "" if v is None or v == "" else f"{float(v):.2f}"


RELEASE = {"XR", "EC", "SR", "MR", "PR", "DR", "ER", "CR", "IR", "MUPS"}


def base_form(form):
    form = re.sub(r"\s*\(.*?\)", "", form or "").strip()
    words = form.split()
    while len(words) > 1 and words[0].upper() in RELEASE:
        words = words[1:]
    return " ".join(words)


def short_strength(s):
    parts = [p.strip() for p in s.split("+")]
    units = {re.sub(r"^[\d\.]+\s*", "", p) for p in parts}
    if len(parts) > 1 and len(units) == 1 and all(re.match(r"^[\d\.]+\s*\S+$", p) for p in parts):
        unit = units.pop()
        return "+".join(re.match(r"^[\d\.]+", p).group(0) for p in parts) + " " + unit
    return s


def product_label(name, strength, form):
    return f"{name} {short_strength(strength)} {base_form(form)}".strip()


def nums(s):
    return sorted(float(x) for x in re.findall(r"\d+(?:\.\d+)?", s or ""))


def parse_brand_page(raw):
    """Return dict(name, strength, form, manufacturer, generic, generic_id, prices=[...]) or None."""
    if not raw:
        return None
    info = {}
    m = re.search(r"<title>(.*?)</title>", raw, re.S | re.I)
    if m:
        parts = [html.unescape(p).strip() for p in m.group(1).split("|")]
        if len(parts) >= 4:
            ind = next((i for i, x in enumerate(parts) if x.lower().startswith("indications")), len(parts))
            mfr = parts[ind - 1] if ind >= 4 else (parts[4] if len(parts) > 4 else "")
            info.update(name=parts[0], strength=parts[1], form=parts[2], manufacturer=mfr)
    g = re.search(r'href="(?:https?:)?(?://medex\.com\.bd)?/generics/(\d+)/[^"/]+"[^>]*>\s*([^<]+?)\s*<', raw)
    if g:
        info["generic_id"], info["generic"] = g.group(1), html.unescape(g.group(2)).strip()
    info["prices"] = parse_prices(page_text(raw))
    return info


UNIT_RE = re.compile(
    r"Unit Price:\s*৳\s*([\d,]+(?:\.\d+)?)\s*(?:\(\s*(\d+\s*x\s*\d+)\s*:\s*৳\s*([\d,]+(?:\.\d+)?)\s*\))?"
    r"\s*(?:Strip Price:\s*৳\s*([\d,]+(?:\.\d+)?))?")
PACK_RE = re.compile(
    r"(\d[\d\.]*\s*(?:ml|gm|mg|mcg|g|L)?\s+[A-Za-z][A-Za-z\- ]*?)\s*(?:\([^)]*\))?\s*:\s*৳\s*([\d,]+(?:\.\d+)?)"
    r"(?:\s*\(\s*(\d+)'s pack:\s*৳\s*([\d,]+(?:\.\d+)?)\s*\))?")
END_MARKERS = ["Also available as", "Alternate Brands", "Innovator's Monograph", "Indications", "বাংলায়"]


def parse_prices(text):
    start = text.find("Filter Default Brand Generic Indication")
    start = start if start >= 0 else 0
    first = text.find("৳", start)
    if first < 0:
        return []
    end = len(text)
    for mk in END_MARKERS:
        i = text.find(mk, first)
        if 0 <= i < end:
            end = i
    region = text[start:end]
    rows = []
    for m in UNIT_RE.finditer(region):
        rows.append(dict(price_type="unit", price=money(m.group(1)),
                         pack_size=(m.group(2) or "").replace(" ", ""),
                         pack_price=money(m.group(3)), strip_price=money(m.group(4))))
    rest = UNIT_RE.sub(" ", region)
    seen = set()
    for m in PACK_RE.finditer(rest):
        label = re.sub(r"\s+", " ", m.group(1)).strip()
        if label.lower().startswith(("unit price", "strip price")) or label in seen:
            continue   # same bottle size in several flavours: keep the first
        seen.add(label)
        rows.append(dict(price_type=label, price=money(m.group(2)), pack_size="",
                         pack_price=money(m.group(4)) if m.group(4) else None, strip_price=None,
                         multi_pack=f"{m.group(3)}'s pack" if m.group(3) else ""))
    return rows


# --------------------------------------------------------------------------- MedEx

SEARCH_ROW = re.compile(
    r'<a href="https://medex\.com\.bd/brands/(\d+)/([^"]+)">\s*(.*?)\s*</a>.*?<p>.*?<i>\((.*?)\)</i>'
    r"\s*is (?:manufactured|marketed) by (.*?)</p>", re.S)


class MedEx:
    def __init__(self, fetcher):
        self.f = fetcher
        self.search_cache = {}
        self.page_cache = {}
        self.generic_cache = {}

    def search(self, query):
        """All search hits for query: list of (id, title, generic, manufacturer)."""
        if query in self.search_cache:
            return self.search_cache[query]
        first = query.split()[0].lower()
        hits, ids, page, last = [], set(), 1, 1
        while page <= min(last, 8):
            url = f"{MEDEX}/search?search={urllib.parse.quote(query)}" + (f"&page={page}" if page > 1 else "")
            raw, _ = self.f.live(url, "medex")
            if not raw:
                break
            if page == 1:
                last = max([int(x) for x in re.findall(r"search=[^\"&]*&(?:amp;)?page=(\d+)", raw)] + [1])
            page_hits = 0
            for bid, _slug, title, gen, mfr in SEARCH_ROW.findall(raw):
                title = html.unescape(re.sub(r"\s+", " ", title)).strip()
                if bid in ids:
                    continue
                ids.add(bid)
                hits.append((bid, title, html.unescape(gen).strip(), html.unescape(mfr).strip()))
                if title.lower().startswith(first):
                    page_hits += 1
            # results are relevance-sorted: stop once a page has no hit for the brand
            if page > 1 and page_hits == 0:
                break
            page += 1
        self.search_cache[query] = hits
        return hits

    def brand_page(self, bid):
        if bid not in self.page_cache:
            raw, final = self.f.live(f"{MEDEX}/brands/{bid}/x", "medex")
            info = parse_brand_page(raw)
            if info is not None:
                info["url"] = final
            self.page_cache[bid] = info
        return self.page_cache[bid]

    def generic_brands(self, gpage):
        """(generic name, brand-names URL, [(name, strength, form)]) of a generic page."""
        if gpage in self.generic_cache:
            return self.generic_cache[gpage]
        url = f"{MEDEX}/generics/{gpage}/brand-names"
        raw, _ = self.f.live(url, "medex")
        name, rows = gpage.split("/", 1)[1].replace("-", " ").title(), []
        if raw:
            m = re.search(r"<title>(.*?)</title>", raw, re.S | re.I)
            if m:
                name = re.sub(r"\s*(Brand Names?|Brands).*$", "", html.unescape(m.group(1).split("|")[0]).strip(),
                              flags=re.I) or name
            for tr in re.findall(r'<tr class="brand-row"(.*?)</tr>', raw, re.S):
                n = re.search(r'data-name="([^"]*)"', tr)
                s = re.search(r'data-strength="([^"]*)"', tr)
                fm = re.search(r"title='([^']*)' class='dosage-icon'", tr)
                if n:
                    rows.append((html.unescape(n.group(1)).strip(), html.unescape(s.group(1)).strip() if s else "",
                                 html.unescape(fm.group(1)) if fm else ""))
        self.generic_cache[gpage] = (name, url, rows)
        return self.generic_cache[gpage]


def closest_name(brand, rows):
    names = {}
    for n, s, _ in rows:
        names.setdefault(n, [])
        if s and s not in names[n]:
            names[n].append(s)
    if not names:
        return ""
    best = max(names, key=lambda n: difflib.SequenceMatcher(None, brand.lower(), n.lower()).ratio())
    strengths = sorted(names[best], key=nums)
    units = {re.sub(r"^[\d\.]+\s*", "", s) for s in strengths}
    if len(units) == 1 and all(re.match(r"^[\d\.]+\s*\S+$", s) for s in strengths):
        figures = "/".join(re.match(r"^[\d.]+", x).group(0) for x in strengths)
        return f"{best} {figures} {units.pop()}"
    return f"{best} {' / '.join(strengths)}".strip()


def generic_ok(generic, expect, allow=None):
    g = (generic or "").lower()
    if allow and allow.lower() in g:
        return True
    return any(e.lower() in g for e in expect)


def find_products(mx, item_no, item, entry):
    """Return (products, not_found) for one brand entry of the config."""
    names = entry.get("names") or [entry["brand"]]
    forms, strengths = entry.get("forms"), entry.get("strengths")
    hits = mx.search(entry["brand"])
    candidates, wrong_generic = [], []
    for bid, title, gen, mfr in hits:
        for name in names:
            m = re.match(re.escape(name) + r" (\d.*?) \((.*)\)$", title, re.I)
            if not m:
                continue
            strength, form = m.group(1).strip(), m.group(2).strip()
            bf = base_form(form)
            if not generic_ok(gen, item["expect"], entry.get("allow_generic")):
                wrong_generic.append((title, gen))
                break
            if forms is None:
                if not re.search(r"tablet|capsule", bf, re.I):
                    continue
            elif forms != ANY and bf.lower() not in [x.lower() for x in forms]:
                continue
            if strengths and strength.lower() not in [s.lower() for s in strengths]:
                continue
            candidates.append((bid, name))
            break
    products = []
    candidates.sort(key=lambda c: next(nums(t) for b, t, _, _ in hits if b == c[0]))
    for bid, name in candidates:
        info = mx.brand_page(bid)
        if not info or not info.get("prices"):
            log(f"  item {item_no}: no prices on MedEx page for brand id {bid}")
            continue
        if info.get("name", "").lower() != name.lower():
            log(f"  item {item_no}: page name {info.get('name')!r} != {name!r} (id {bid}); skipped")
            continue
        if not generic_ok(info.get("generic"), item["expect"], entry.get("allow_generic")):
            wrong_generic.append((f"{info['name']} {info['strength']} ({info['form']})", info.get("generic")))
            continue
        products.append(dict(item_no=item_no, medex_id=bid, name=info["name"], strength=info["strength"],
                             form=info["form"], manufacturer=info.get("manufacturer", ""),
                             generic=info.get("generic", ""), url=info["url"], prices=info["prices"],
                             label=product_label(info["name"], info["strength"], info["form"]),
                             note=entry.get("note", "")))
    if products:
        return products, None
    # NOT FOUND
    gname, gurl, grows = mx.generic_brands(entry["generic_page"]) if entry.get("generic_page") else ("", "", [])
    note = entry.get("not_found_note")
    if not note:
        close = closest_name(entry["brand"], grows)
        if wrong_generic:
            t, g = wrong_generic[0]
            note = (f"NOT FOUND: MedEx lists {t} as {g}, not {item['generic']}; "
                    f"closest name on MedEx {gname} brand list is {close}")
        else:
            note = f"NOT FOUND: Not listed on MedEx {gname} brand list; closest name is {close}"
    nf = dict(item_no=item_no, brand=entry["brand"], generic=gname or item["generic"], url=gurl,
              generic_id=entry.get("generic_page", "").split("/")[0], note=note)
    return [], nf


# --------------------------------------------------------------------------- Arogga

FORM_WORDS = {"tablet", "tablets", "tab", "capsule", "capsules", "cap", "syrup", "suspension", "susp", "oral",
              "injection", "inj", "drop", "drops", "pediatric", "paediatric", "powder", "sachet", "solution"}
FLAVOURS = {"orange", "mango", "raspberry", "strawberry", "banana", "vanilla", "mixed", "fruit", "flavour",
            "flavor", "lemon", "pineapple", "chocolate"}
CONTAINERS = {"vial", "flexpen", "penfill", "pen", "kwikpen", "cartridge", "syringe", "bottle", "sachet", "inhaler"}
FORM_GROUPS = [{"syrup", "suspension"}, {"injection", "vial", "pen", "flexpen", "penfill", "cartridge", "syringe"}]


def name_tokens(name):
    out = set()
    for t in re.split(r"[\s/\-]+", name.lower().replace("cartidge", "cartridge")):
        t = t.strip("().,")
        if (not t or re.match(r"^\d[\d\.]*(mg|ml|mcg|gm|g|iu|%)?$", t) or t in FORM_WORDS or t in FLAVOURS
                or t in CONTAINERS):
            continue
        out.add(t)
    return out


def form_family(form):
    f = base_form(form).lower()
    for w in ("tablet", "capsule", "syrup", "suspension", "injection", "drop", "infusion", "powder", "inhaler"):
        if w in f:
            return w
    return f.split()[-1] if f else ""


def form_matches(fam, p):
    pf = (p.get("p_form") or "").lower()
    hay = pf or (p.get("p_name") or "").lower()
    if fam in hay:
        return True
    for g in FORM_GROUPS:
        if fam in g and any(w in hay for w in g):
            return True
    return False


class Arogga:
    def __init__(self, fetcher):
        self.f = fetcher
        self.cache = {}

    def search(self, q):
        if q not in self.cache:
            url = f"{AROGGA_API}?_search={urllib.parse.quote(q)}&_perPage=50"
            raw, _ = self.f.live(url, "arogga")
            try:
                self.cache[q] = json.loads(raw)["data"] if raw else []
            except (ValueError, KeyError):
                self.cache[q] = []
        return self.cache[q]

    @staticmethod
    def url(p):
        parts = [p.get("p_name") or ""]
        form = p.get("p_form") or ""
        if form and form.lower() not in parts[0].lower():
            parts.append(form)
        parts.append(p.get("p_strength") or "")
        slug = re.sub(r"[^a-z0-9]+", "-", " ".join(parts).lower()).strip("-")
        return f"{AROGGA_PRODUCT}/{p['p_id']}/{slug}"

    def match(self, prod, price_row, all_types):
        """Best Arogga product for one MedEx product + price type, or None."""
        want = name_tokens(prod["name"])
        fam = form_family(prod["form"])
        mn = nums(prod["strength"])
        scored = []
        for i, p in enumerate(self.search(prod["name"])):
            if p.get("p_type") not in (None, "", "medicine") or not p.get("pv"):
                continue
            if name_tokens(p.get("p_name", "")) != want or not form_matches(fam, p):
                continue
            an = nums(p.get("p_strength")) or [x for x in nums(p.get("p_name")) if x in mn]
            if an == mn:
                s = 3
            elif an and set(an) <= set(mn):
                s = 1
            else:
                continue
            scored.append((s, i, p))
        if not scored:
            return None
        top = max(s for s, _, _ in scored)
        cands = [p for s, _, p in sorted(scored, key=lambda x: x[1]) if s == top]
        pname = lambda p: re.sub(r"\s+", "", (p.get("p_name") or "").lower())
        has_vol = lambda p: re.search(r"\d+(?:\.\d+)?ml", pname(p)) is not None
        if price_row["price_type"] == "unit":
            cands = [p for p in cands if not has_vol(p)]
            return cands[0] if cands else None
        label = price_row["price_type"].lower()
        vol = re.match(r"^([\d\.]+)\s*ml", label)
        if vol:
            for p in cands:
                if f"{vol.group(1)}ml" in pname(p):
                    return p
        cont = label.split()[-1]
        if cont in CONTAINERS and cont != "bottle":
            for p in cands:
                if cont in name_tokens_raw(p):
                    return p
        plain = [p for p in cands if not has_vol(p)]
        for p in plain:
            if abs(float(p["pv"][0].get("pv_mrp") or 0) - (price_row["price"] or -1)) < 0.005:
                return p
        if len(all_types) == 1 and len(plain) == 1:
            return plain[0]
        return None


def name_tokens_raw(p):
    text = ((p.get("p_name") or "") + " " + (p.get("p_form") or "")).lower().replace("cartidge", "cartridge")
    return set(re.split(r"[^a-z]+", text))


# --------------------------------------------------------------------------- Wayback store

STORE_COLS = ["kind", "medex_id", "brand", "date", "timestamp", "original_url", "wayback_url", "price_type",
              "price_bdt", "pack_size", "pack_price_bdt", "strip_price_bdt", "generic", "strength", "form",
              "manufacturer", "note"]


def ts_of(wayback_url):
    m = re.search(r"/web/(\d{8,14})", wayback_url or "")
    return m.group(1) if m else ""


def date_of(ts):
    return f"{ts[:4]}-{ts[4:6]}-{ts[6:8]}" if len(ts) >= 8 else ""


def brand_id_of(url):
    m = re.search(r"/brands/(\d+)/", url or "")
    return m.group(1) if m else ""


def store_key(r):
    return (r["kind"], r["medex_id"], r["brand"] if r["kind"] == "generic" else "", r["timestamp"],
            r["price_type"], r["pack_size"])


def read_csv(path):
    if not os.path.exists(path):
        return []
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def write_csv(path, cols, rows):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols, lineterminator="\n")
        w.writeheader()
        for r in rows:
            w.writerow({c: r.get(c, "") for c in cols})


def seed_store():
    """First run: build the store from the CSVs made for items 1-5 (their scratch files are gone)."""
    rows = {}

    def add(r):
        r = {c: r.get(c, "") or "" for c in STORE_COLS}
        k = store_key(r)
        if k in rows:
            for c in STORE_COLS:
                if not rows[k][c] and r[c]:
                    rows[k][c] = r[c]
        else:
            rows[k] = r

    for r in read_csv(OUT_PRICES):
        ts = ts_of(r["wayback_url"])
        if "/generics/" in r["medex_url"]:
            gid = re.search(r"/generics/(\d+)/", r["medex_url"]).group(1)
            add(dict(kind="generic", medex_id=gid, brand=r["brand"], date=r["snapshot_date"], timestamp=ts,
                     original_url=r["medex_url"], wayback_url=r["wayback_url"], price_type="brand-list",
                     generic=r["generic"], note=r["note"]))
            continue
        unit = r["unit_price_bdt"]
        add(dict(kind="brand", medex_id=brand_id_of(r["medex_url"]), brand=r["brand"], date=r["snapshot_date"],
                 timestamp=ts, original_url=r["medex_url"], wayback_url=r["wayback_url"],
                 price_type="unit" if unit else r["pack_size"], price_bdt=unit or r["pack_price_bdt"],
                 pack_size=r["pack_size"] if unit else "", pack_price_bdt=r["pack_price_bdt"] if unit else "",
                 strip_price_bdt=r["strip_price_bdt"], generic=r["generic"], strength=r["strength"],
                 form=r["form"], manufacturer=r["manufacturer"], note=r["note"]))
    for r in read_csv(OUT_HISTORY):
        if r["source"] != "wayback":
            continue
        ts = ts_of(r["wayback_url"])
        add(dict(kind="brand", medex_id=brand_id_of(r["original_medex_url"]), date=r["date"], timestamp=ts,
                 original_url=r["original_medex_url"], wayback_url=r["wayback_url"], price_type=r["price_type"],
                 price_bdt=r["price_bdt"], pack_size=r["pack_size"] if r["price_type"] == "unit" else "",
                 pack_price_bdt=r["pack_price_bdt"], strip_price_bdt=r["strip_price_bdt"], generic=r["generic"]))
    return list(rows.values())


class Store:
    def __init__(self):
        if os.path.exists(STORE):
            self.rows = read_csv(STORE)
        else:
            log("Seeding data/wayback_snapshots.csv from the existing CSVs")
            self.rows = seed_store()

    def add(self, r):
        r = {c: r.get(c, "") or "" for c in STORE_COLS}
        keys = {store_key(x) for x in self.rows}
        if store_key(r) not in keys:
            self.rows.append(r)

    def snapshots(self, medex_id):
        """{timestamp: [price rows]} for a brand id (rows with price_type 'none' mark pages with no price)."""
        out = {}
        for r in self.rows:
            if r["kind"] == "brand" and r["medex_id"] == medex_id:
                out.setdefault(r["timestamp"], []).append(r)
        return out

    def generic_row(self, gid, brand):
        for r in self.rows:
            if r["kind"] == "generic" and r["medex_id"] == gid and r["brand"] == brand:
                return r
        return None

    def save(self):
        self.rows.sort(key=lambda r: (r["kind"], int(r["medex_id"] or 0), r["brand"], r["timestamp"]))
        write_csv(STORE, STORE_COLS, self.rows)


def wayback_update(fetcher, store, prod):
    """Add one snapshot per year (earliest that has prices) + the latest snapshot, if missing."""
    bid = prod["medex_id"]
    cdx = ("https://web.archive.org/cdx/search/cdx?" + urllib.parse.urlencode(dict(
        url=f"medex.com.bd/brands/{bid}/", matchType="prefix", output="json",
        fl="timestamp,original,statuscode", filter="statuscode:200")))
    raw = fetcher.wayback(cdx)
    if not raw:
        return
    try:
        caps = json.loads(raw)[1:]
    except ValueError:
        return
    ok = re.compile(rf"^https?://(www\.)?medex\.com\.bd(:80)?/brands/{bid}/[^/?#]+/?$")
    caps = sorted((ts, orig) for ts, orig, _ in caps if ok.match(orig))
    have = store.snapshots(bid)
    have_years = {ts[:4] for ts, rows in have.items() if any(r["price_type"] != "none" for r in rows)}
    tried_years = {ts[:4] for ts in have}
    by_year = {}
    for ts, orig in caps:
        by_year.setdefault(ts[:4], []).append((ts, orig))
    todo = []
    for year, lst in sorted(by_year.items()):
        if year not in have_years and year not in tried_years:
            todo.append(lst[:3])            # earliest of the year; try up to 3 if pages lack prices
    if caps and caps[-1][0] not in have and caps[-1][0] > max(have, default=""):
        todo.append([caps[-1]])             # latest snapshot
    for options in todo:
        have = store.snapshots(bid)
        for ts, orig in options:
            if ts in have:
                break
            page = fetcher.wayback(f"https://web.archive.org/web/{ts}id_/{orig}")
            if page is None and fetcher.wayback_disabled:
                return
            info = parse_brand_page(page)
            wb = f"https://web.archive.org/web/{ts}/{orig}"
            base = dict(kind="brand", medex_id=bid, brand=(info or {}).get("name", ""), date=date_of(ts),
                        timestamp=ts, original_url=orig, wayback_url=wb,
                        generic=(info or {}).get("generic", ""), strength=(info or {}).get("strength", ""),
                        form=base_form((info or {}).get("form", "")),
                        manufacturer=(info or {}).get("manufacturer", ""))
            if info and info["prices"]:
                for p in info["prices"]:
                    store.add(dict(base, price_type=p["price_type"], price_bdt=fmt(p["price"]),
                                   pack_size=p["pack_size"], pack_price_bdt=fmt(p["pack_price"]),
                                   strip_price_bdt=fmt(p["strip_price"])))
                log(f"  Wayback {date_of(ts)} {prod['label']}: {len(info['prices'])} price(s)")
                break
            store.add(dict(base, price_type="none", note="no price found on snapshot"))


def wayback_generic(fetcher, store, nf):
    if not nf["generic_id"] or store.generic_row(nf["generic_id"], nf["brand"]):
        return
    target = nf["url"].replace("https://", "")
    cdx = ("https://web.archive.org/cdx/search/cdx?" + urllib.parse.urlencode(dict(
        url=target, output="json", fl="timestamp,original", filter="statuscode:200")))
    raw = fetcher.wayback(cdx)
    try:
        caps = json.loads(raw)[1:] if raw else []
    except ValueError:
        caps = []
    if caps:
        ts, orig = max(caps)
        store.add(dict(kind="generic", medex_id=nf["generic_id"], brand=nf["brand"], date=date_of(ts),
                       timestamp=ts, original_url=nf["url"], wayback_url=f"https://web.archive.org/web/{ts}/{orig}",
                       price_type="brand-list", generic=nf["generic"], note=nf["note"]))


# --------------------------------------------------------------------------- outputs

COMPARISON_COLS = ["item_no", "generic", "brand", "price_type", "old_price_bdt", "old_price_date", "old_wayback_url",
                   "medex_current_price_bdt", "medex_current_checked_date", "medex_current_medex_url", "change_bdt",
                   "change_pct", "arogga_mrp_bdt", "arogga_selling_price_bdt", "arogga_in_stock",
                   "arogga_checked_date", "arogga_url"]
HISTORY_COLS = ["item_no", "generic", "brand", "price_type", "price_bdt", "pack_size", "pack_price_bdt",
                "strip_price_bdt", "source", "date", "original_medex_url", "wayback_url"]
PRICES_COLS = ["item_no", "generic", "brand", "strength", "form", "manufacturer", "unit_price_bdt", "pack_size",
               "pack_price_bdt", "strip_price_bdt", "snapshot_date", "medex_url", "wayback_url", "note"]


def build_rows(results, store, arogga):
    comparison, history, prices, changes = [], [], [], []
    for item_no, entries in results:
        for kind, obj in entries:
            if kind == "nf":
                snap = store.generic_row(obj["generic_id"], obj["brand"])
                prices.append(dict(item_no=item_no, generic=(snap or {}).get("generic") or obj["generic"],
                                   brand=obj["brand"], snapshot_date=(snap or {}).get("date") or TODAY,
                                   medex_url=(snap or {}).get("original_url") or obj["url"],
                                   wayback_url=(snap or {}).get("wayback_url", ""),
                                   note=(snap or {}).get("note") or obj["note"]))
                continue
            prod = obj
            snaps = {ts: [r for r in rows if r["price_type"] != "none"]
                     for ts, rows in store.snapshots(prod["medex_id"]).items()}
            snaps = {ts: rows for ts, rows in snaps.items() if rows}
            ordered = sorted(snaps)
            gen = prod["generic"]
            # history: earliest snapshot of each year, then today's live price
            years = {}
            for ts in ordered:
                years.setdefault(ts[:4], ts)
            for ts in sorted(years.values()):
                for r in snaps[ts]:
                    history.append(dict(item_no=item_no, generic=gen, brand=prod["label"],
                                        price_type=r["price_type"], price_bdt=r["price_bdt"],
                                        pack_size=r["pack_size"], pack_price_bdt=r["pack_price_bdt"],
                                        strip_price_bdt=r["strip_price_bdt"], source="wayback", date=r["date"],
                                        original_medex_url=r["original_url"], wayback_url=r["wayback_url"]))
            for p in prod["prices"]:
                history.append(dict(item_no=item_no, generic=gen, brand=prod["label"], price_type=p["price_type"],
                                    price_bdt=fmt(p["price"]), pack_size=p["pack_size"],
                                    pack_price_bdt=fmt(p["pack_price"]), strip_price_bdt=fmt(p["strip_price"]),
                                    source="live medex", date=TODAY, original_medex_url=prod["url"], wayback_url=""))
            # medicine_prices: latest Wayback snapshot, else the live page
            if ordered:
                for r in snaps[ordered[-1]]:
                    unit = r["price_type"] == "unit"
                    # name / strength / form from today's page: old page titles are laid out differently
                    prices.append(dict(item_no=item_no, generic=r["generic"] or gen, brand=prod["name"],
                                       strength=prod["strength"], form=base_form(prod["form"]),
                                       manufacturer=r["manufacturer"] or prod["manufacturer"],
                                       unit_price_bdt=r["price_bdt"] if unit else "",
                                       pack_size=r["pack_size"] if unit else r["price_type"],
                                       pack_price_bdt=r["pack_price_bdt"] if unit else r["price_bdt"],
                                       strip_price_bdt=r["strip_price_bdt"], snapshot_date=r["date"],
                                       medex_url=r["original_url"], wayback_url=r["wayback_url"],
                                       note=r["note"] or prod["note"]))
            else:
                for p in prod["prices"]:
                    unit = p["price_type"] == "unit"
                    note = "; ".join(x for x in [prod["note"], "No Wayback snapshot yet: live MedEx price"] if x)
                    prices.append(dict(item_no=item_no, generic=gen, brand=prod["name"], strength=prod["strength"],
                                       form=base_form(prod["form"]), manufacturer=prod["manufacturer"],
                                       unit_price_bdt=fmt(p["price"]) if unit else "",
                                       pack_size=p["pack_size"] if unit else p["price_type"],
                                       pack_price_bdt=fmt(p["pack_price"] if unit else p["price"]),
                                       strip_price_bdt=fmt(p["strip_price"]), snapshot_date=TODAY,
                                       medex_url=prod["url"], wayback_url="", note=note))
            # comparison: one row per price type; old = oldest snapshot with that price type
            types = []
            for p in prod["prices"]:
                if p["price_type"] not in [t["price_type"] for t in types]:
                    types.append(p)
            for p in types:
                old = None
                for ts in ordered:
                    m = [r for r in snaps[ts] if r["price_type"] == p["price_type"]]
                    if m:
                        old = m[0]
                        break
                cur = p["price"]
                row = dict(item_no=item_no, generic=gen, brand=prod["label"],
                           price_type="per tablet/capsule" if p["price_type"] == "unit" else p["price_type"],
                           medex_current_price_bdt=fmt(cur), medex_current_checked_date=TODAY,
                           medex_current_medex_url=prod["url"], arogga_checked_date=TODAY)
                if old:
                    o = float(old["price_bdt"])
                    row.update(old_price_bdt=fmt(o), old_price_date=old["date"], old_wayback_url=old["wayback_url"],
                               change_bdt=fmt(cur - o), change_pct=f"{round((cur - o) / o * 100):.0f}%" if o else "")
                    if abs(cur - o) >= 0.005:
                        changes.append((item_no, prod["label"], row["price_type"], o, old["date"], cur))
                a = arogga.match(prod, p, types)
                if a:
                    v = a["pv"][0]
                    row.update(arogga_mrp_bdt=fmt(v.get("pv_mrp")),
                               arogga_selling_price_bdt=fmt(v.get("pv_b2c_discounted_price")),
                               arogga_in_stock="yes" if v.get("pv_stock_status") == 1 else "no (out of stock)",
                               arogga_url=Arogga.url(a))
                else:
                    row.update(arogga_in_stock="not listed")
                comparison.append(row)
    return comparison, history, prices, changes


def parse_items(spec):
    out = set()
    for part in spec.split(","):
        if "-" in part:
            a, b = part.split("-")
            out.update(range(int(a), int(b) + 1))
        elif part:
            out.add(int(part))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--no-wayback", action="store_true", help="do not contact the Wayback Machine")
    ap.add_argument("--items", help="only these items, e.g. 1-5,9 (other items' rows are kept)")
    ap.add_argument("--cache-live", action="store_true",
                    help="reuse today's MedEx/Arogga responses from .cache (for re-running quickly)")
    args = ap.parse_args()

    fetcher = Fetcher(cache_live=args.cache_live)
    if args.no_wayback:
        fetcher.wayback_disabled = True
    mx, ag, store = MedEx(fetcher), Arogga(fetcher), Store()
    wanted = parse_items(args.items) if args.items else set(ITEMS)

    results = []
    for item_no, item in ITEMS.items():
        if item_no not in wanted:
            continue
        log(f"Item {item_no}: {item['generic']}")
        entries = []
        for entry in item["brands"]:
            products, nf = find_products(mx, item_no, item, entry)
            for p in products:
                log(f"  {p['label']} (MedEx {p['medex_id']}, {p['generic']})")
                entries.append(("product", p))
                if not fetcher.wayback_disabled:
                    wayback_update(fetcher, store, p)
                    store.save()   # save as we go, so an interrupted run resumes where it stopped
            if nf:
                log(f"  {entry['brand']}: {nf['note']}")
                entries.append(("nf", nf))
                if not fetcher.wayback_disabled:
                    wayback_generic(fetcher, store, nf)
        results.append((item_no, entries))
    store.save()

    comparison, history, prices, changes = build_rows(results, store, ag)
    if wanted != set(ITEMS):   # keep other items' rows as they were
        keep = lambda path: [r for r in read_csv(path) if int(r["item_no"]) not in wanted]
        comparison = sorted(keep(OUT_COMPARISON) + comparison, key=lambda r: int(r["item_no"]))
        history = sorted(keep(OUT_HISTORY) + history, key=lambda r: int(r["item_no"]))
        prices = sorted(keep(OUT_PRICES) + prices, key=lambda r: int(r["item_no"]))
    write_csv(OUT_COMPARISON, COMPARISON_COLS, comparison)
    write_csv(OUT_HISTORY, HISTORY_COLS, history)
    write_csv(OUT_PRICES, PRICES_COLS, prices)

    print(f"Wrote {len(comparison)} comparison rows, {len(history)} history rows, {len(prices)} price rows.")
    if fetcher.wayback_disabled and not args.no_wayback:
        print("Wayback Machine was unreachable: old prices only from data/wayback_snapshots.csv.")
    print("Price changes (oldest Wayback snapshot -> live MedEx):")
    for item_no, label, ptype, o, d, c in changes:
        print(f"  item {item_no}: {label} [{ptype}] {o:.2f} ({d}) -> {c:.2f} ({(c - o) / o * 100:+.0f}%)")


if __name__ == "__main__":
    main()
