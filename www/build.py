#!/usr/bin/env python3
"""Build the Snow Village Finder static site.

Reads only files under www/. Writes www/dist/. Does not modify the guide
site, Airtable, or DNS.

Canonical URLs point at https://www.snowvillagefinder.com/. NOINDEX is False
now that the site is live. Set it True only for a private preview.
"""

from __future__ import annotations

import json
import re
import shutil
import statistics
from datetime import datetime
from html import escape
from pathlib import Path
from urllib.parse import quote_plus
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
STATIC = ROOT / "static"
DIST = ROOT / "dist"
REPO = ROOT.parent

WWW = "https://www.snowvillagefinder.com"
GUIDE_VALUES = "https://guide.snowvillagefinder.com/values/"
# False on the live site (https://www.snowvillagefinder.com/). True only for a private preview.
NOINDEX = False
EPN = (
    "mkcid=1&mkrid=711-53200-19255-0&siteid=0&campid=5339226795"
    "&customid={customid}&toolid=10001&mkevt=1"
)
REL = 'rel="sponsored nofollow noopener"'
PIECE_RE = re.compile(r"^/piece-details/([a-z0-9-]+)/r/(rec[A-Za-z0-9]+)$")
PM_RE = re.compile(r"^/precious-moments-details/([a-z0-9-]+)/r/(rec[A-Za-z0-9]+)$")
RETAIL_RE = re.compile(r"Original retail price:\s*\$([0-9][0-9,]*(?:\.\d+)?)")
SKIP_FIELDS = {"Page", "Card Type", "Step", "Button URL", "Guide Example", "Order"}

SV_FIELDS = {
    "Series": "series",
    "Sub-series": "subseries",
    "Name Letter": "letter",
    "Status": "status",
    "Search Aliases": "aliases",
    "Has Photo (sort)": "hasPhoto",
    "Halloween Collection": "halloween",
    "eBay Median Ask": "median",
    "Retired Year (filter)": "retiredYear",
    "Year (filter)": "yearFilter",
    "Year Introduced": "yearIntro",
    "Year Retired": "yearRetired",
    "50th Anniversary": "anniversary",
    "Rare Today": "rareToday",
    "Holy Grail": "holyGrail",
    "D56 Public Retirement List": "retirementList",
    "Retired Decade": "retiredDecade",
    "Retired Decade (filter)": "retiredDecade",
    "Name": "name",
    "SortName": "sortName",
    "Line Key": "lineKey",
}
PM_FIELDS = {
    "Status": "status",
    "eBay Median Ask": "median",
    "Series": "series",
    "Year (filter)": "yearFilter",
    "Year Introduced": "yearIntro",
    "Name": "name",
    "Limited Edition": "limited",
}


def load_json(name):
    return json.loads((DATA / name).read_text())


def piece_count(n: int) -> str:
    return f"{n:,} piece" if n == 1 else f"{n:,} pieces"


def money(value) -> str | None:
    if value is None or value == "":
        return None
    number = float(value)
    if abs(number - round(number)) < 0.001:
        return f"${int(round(number)):,}"
    return f"${number:,.2f}"


def money_range(low, high) -> str | None:
    left, right = money(low), money(high)
    if left and right:
        return left if left == right else f"{left}–{right}"
    return left or right


def asking_span(low, high) -> tuple[str, str] | None:
    """Label a single ask as a price and a spread as a range."""
    span = money_range(low, high)
    if not span:
        return None
    label = "Asking range" if "–" in span else "Asking price"
    return label, span


def fmt_date(iso: str | None) -> str | None:
    if not iso:
        return None
    dt = datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(
        ZoneInfo("America/New_York")
    )
    return dt.strftime("%b %-d, %Y")


def e(value) -> str:
    return escape("" if value is None else str(value), quote=True)


def public_text(text: str) -> str:
    """Keep price language on asking prices. Never describe them as sales."""
    text = text.replace(
        "An asking price is just a hope; a sold price is a real sale.",
        "Use the median eBay asking price across current active listings, and read the range around it.",
    )
    text = text.replace("Turn on Sold Items", "Look at active listings")
    text = text.replace("what similar pieces sold for", "the median eBay asking price for similar pieces")
    text = re.sub(r"\bnot sales\b", "on active listings", text, flags=re.I)
    text = re.sub(r"\bsold[- ]prices?\b", "asking prices", text, flags=re.I)
    text = re.sub(r"\brecent eBay sold listings\b", "current eBay asking prices", text, flags=re.I)
    text = re.sub(r"\bsold listings\b", "current asking prices", text, flags=re.I)
    text = re.sub(r"\brecent sales\b", "current asking prices", text, flags=re.I)
    text = re.sub(r"\bsales\b", "listings", text, flags=re.I)
    text = re.sub(r"\bsale\b", "asking price", text, flags=re.I)
    return text


def guide_html(page: str) -> str:
    path = DATA / "guides.json"
    if not path.exists():
        return ""
    cards = json.loads(path.read_text()).get(page) or []
    parts = []
    for card in cards:
        if card.get("type") == "Related guide":
            continue
        title = public_text(card.get("title") or "")
        body = public_text(card.get("body") or "")
        if title.lower() == "short answer":
            parts.append(f"<p>{e(body)}</p>")
        elif card.get("type") == "Tip":
            parts.append(f"<h3>{e(title)}</h3><p>{e(body)}</p>")
        else:
            parts.append(f"<h2>{e(title)}</h2><p>{e(body)}</p>")
    return "".join(parts)


def href_attr(url: str) -> str:
    return escape(url, quote=True)


def epn_search(query: str, customid: str) -> str:
    return (
        "https://www.ebay.com/sch/i.html?_nkw="
        + quote_plus(query)
        + "&"
        + EPN.format(customid=customid)
    )


def epn_sold(query: str, customid: str) -> str:
    return (
        "https://www.ebay.com/sch/i.html?_nkw="
        + quote_plus(query)
        + "&LH_Sold=1&LH_Complete=1&"
        + EPN.format(customid=customid)
    )


def force_customid(url: str, customid: str) -> str:
    """Keep the EPN campaign and rewrite customid for the page's line."""
    if not url:
        return url
    if re.search(r"customid=", url):
        url = re.sub(r"customid=[^&#]*", f"customid={customid}", url)
    elif "campid=5339226795" in url:
        url = url.replace("campid=5339226795", f"campid=5339226795&customid={customid}", 1)
    return url


def affiliate(url: str | None, fallback: str, customid: str) -> str:
    chosen = url if url and "campid=5339226795" in url else fallback
    return force_customid(chosen, customid)


def junk_pm(raw: dict) -> bool:
    name = str(raw.get("Name") or "").strip()
    slug = str(raw.get("Slug") or raw.get("SEO:Slug") or "").strip()
    return raw.get("id") == "recHjUGLkdkqIelSJ" or name == "Name" or slug.lower() == "slug"


def line_page_for(raw: dict) -> str:
    series = raw.get("Series") or ""
    if series == "Snow Village":
        return "/original-snow-village"
    if series == "Unsorted":
        return "/pieces"
    page = raw.get("Line Page URL") or "/pieces"
    # Small lines have no collection hub, so the series crumb opens that series.
    if page in {"/pieces", "/collections"} and series:
        return "/search?line=" + quote_plus(series)
    return page


def line_label_for(raw: dict) -> str:
    if (raw.get("Series") or "") == "Unsorted":
        return "All pieces"
    return raw.get("Line Label") or raw.get("Series") or ""


def crumb_for(raw: dict) -> str:
    if (raw.get("Series") or "") == "Unsorted":
        return "All pieces"
    return raw.get("Crumb Label") or raw.get("Line Label") or raw.get("Series") or "Catalog"


def norm_sv(raw: dict) -> dict:
    photo = raw.get("eBay Photo URL") or ""
    if "ebayimg.com" not in photo:
        photo = ""
    retail = None
    desc = raw.get("Description") or ""
    match = RETAIL_RE.search(desc)
    if match:
        retail = match.group(1)
    return {
        "id": raw["id"],
        "kind": "sv",
        "name": raw.get("Name") or "Untitled piece",
        "sku": (raw.get("SKU") or "").strip(),
        "series": raw.get("Series") or "",
        "subseries": raw.get("Sub-series") or "",
        "status": raw.get("Status") or "",
        "yearIntro": raw.get("Year Introduced") or "",
        "yearRetired": raw.get("Year Retired") or "",
        "pieceType": raw.get("Piece Type") or "",
        "description": desc,
        "aliases": raw.get("Search Aliases") or "",
        "slug": raw.get("SEO:Slug") or "",
        "seoTitle": raw.get("SEO:Title") or "",
        "lineLabel": line_label_for(raw),
        "linePage": line_page_for(raw),
        "seriesPage": raw.get("Series Page URL") or "",
        "seriesPageLabel": raw.get("Series Page Label") or "",
        "valueGuide": raw.get("Value Guide URL") or "",
        "median": raw.get("eBay Median Ask"),
        "low": raw.get("eBay Low Ask"),
        "high": raw.get("eBay High Ask"),
        "listings": raw.get("eBay Listings Now"),
        "marketUpdated": raw.get("Market Updated") or "",
        "ebayLink": raw.get("eBay Link") or "",
        "ebaySoldLink": raw.get("eBay Sold Link") or "",
        "photo": photo,
        "photoListing": raw.get("eBay Photo Listing") or "",
        "photoCaption": raw.get("Photo Caption") or "",
        "photoCredit": raw.get("Photo Credit") or "",
        "made": raw.get("Made") or "",
        "priceRange": raw.get("Range") or "",
        "statusChip": raw.get("Status Chip") or raw.get("Status") or "",
        "halloween": raw.get("Halloween Collection") or "",
        "letter": raw.get("Name Letter") or "",
        "yearFilter": raw.get("Year (filter)") or "",
        "retiredYear": raw.get("Retired Year (filter)") or "",
        "retiredDecade": raw.get("Retired Decade (filter)") or "",
        "anniversary": bool(raw.get("50th Anniversary")),
        "holyGrail": bool(raw.get("Holy Grail")),
        "rareToday": bool(raw.get("Rare Today")),
        "sortName": raw.get("SortName") or (raw.get("Name") or "").lower(),
        "crumb": crumb_for(raw),
        "alt": raw.get("Alt Text") or "",
        "retirementList": raw.get("D56 Public Retirement List") or "",
        "lineKey": raw.get("Line Key") or "",
        "lastChance": bool(raw.get("Last Chance Banner")),
        "retail": retail,
        "hasPhoto": "1" if photo else "0",
        "path": "",
    }


def norm_pm(raw: dict) -> dict:
    photo = raw.get("Photo URL") or ""
    slug = raw.get("Slug") or raw.get("SEO:Slug") or ""
    return {
        "id": raw["id"],
        "kind": "pm",
        "name": raw.get("Name") or "Untitled figurine",
        "sku": (raw.get("Item Number") or "").strip(),
        "series": raw.get("Series") or "",
        "status": raw.get("Status") or "",
        "yearIntro": raw.get("Year Introduced") or "",
        "yearRetired": raw.get("Year Retired") or "",
        "pieceType": raw.get("Piece Type") or "",
        "description": "",
        "slug": slug,
        "seoTitle": raw.get("SEO:Title") or "",
        "lineLabel": "Precious Moments",
        "linePage": "/precious-moments",
        "valueGuide": "",
        "median": raw.get("eBay Median Ask"),
        "low": None,
        "high": None,
        "listings": raw.get("eBay Listings Now"),
        "marketUpdated": raw.get("Market Updated") or "",
        "ebayLink": raw.get("eBay Link") or "",
        "ebaySoldLink": raw.get("eBay Sold Link") or "",
        "photo": photo,
        "photoListing": raw.get("eBay Photo Listing") or "",
        "photoCaption": "",
        "photoCredit": raw.get("Photo Credit") or "",
        "made": "",
        "statusChip": raw.get("Status") or "",
        "yearFilter": raw.get("Year (filter)") or "",
        "limited": bool(raw.get("Limited Edition")),
        "annualMark": raw.get("Annual Mark Note") or "",
        "officialUrl": raw.get("Official Product URL") or "",
        "sortName": (raw.get("Name") or "").lower(),
        "crumb": "Precious Moments",
        "alt": "",
        "hasPhoto": "1" if photo else "0",
        "path": "",
    }


def live_paths() -> list[str]:
    text = (DATA / "live-urls.txt").read_text()
    return [line.strip() for line in text.splitlines() if line.strip()]


def assign_paths(pieces: list[dict], moments: list[dict], urls: list[str]) -> dict[str, str]:
    by_sv = {p["id"]: p for p in pieces}
    by_pm = {p["id"]: p for p in moments}
    sitemap_piece = {}
    sitemap_pm = {}
    for path in urls:
        match = PIECE_RE.match(path)
        if match:
            sitemap_piece[match.group(2)] = path
            continue
        match = PM_RE.match(path)
        if match:
            sitemap_pm[match.group(2)] = path
    for piece in pieces:
        path = sitemap_piece.get(piece["id"])
        if not path:
            slug = re.sub(r"[^a-z0-9-]+", "-", piece["slug"].lower()).strip("-") or "piece"
            path = f"/piece-details/{slug}/r/{piece['id']}"
        piece["path"] = path
    for piece in moments:
        path = sitemap_pm.get(piece["id"])
        if not path:
            slug = re.sub(r"[^a-z0-9-]+", "-", piece["slug"].lower()).strip("-") or "piece"
            path = f"/precious-moments-details/{slug}/r/{piece['id']}"
        piece["path"] = path
    return {"sv": sitemap_piece, "pm": sitemap_pm, "by_sv": by_sv, "by_pm": by_pm}


def write_page(path: str, html: str, written: dict[str, str]) -> None:
    if path in written:
        raise SystemExit(f"duplicate output path {path}")
    # Flat HTML files avoid Cloudflare Pages 308s from directory index.html.
    rel = "index.html" if path == "/" else path.strip("/") + ".html"
    dest = DIST / rel
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(html)
    written[path] = rel


def canonical(path: str) -> str:
    return WWW + "/" if path == "/" else WWW + path


def uses_precious_moments(path: str) -> bool:
    """Precious Moments hubs, including the worth page that does not share the prefix."""
    return path == "/worth-precious-moments" or path.startswith("/precious-moments")


def current_attr(path: str, href: str) -> str:
    if href == "/":
        on = path == "/"
    elif href == "/retired":
        on = path == "/retired" or path.startswith("/retired-")
    elif href == "/a-z-index-a-f":
        on = path.startswith("/a-z-index-")
    elif href == "/precious-moments":
        on = uses_precious_moments(path)
    else:
        on = path == href
    return ' aria-current="page"' if on else ""


def shell(title: str, description: str, path: str, body: str, json_ld: list | None = None, home: bool = False) -> str:
    ld = ""
    if json_ld:
        payload = json.dumps(json_ld, ensure_ascii=False).replace("<", "\\u003c")
        ld = f'<script type="application/ld+json">{payload}</script>'
    desc = public_text(re.sub(r"\s+", " ", description).strip())
    credit = "Preview by Red Clay Local" if NOINDEX else "Built by Red Clay Local"
    robots = "noindex, nofollow, noarchive" if NOINDEX else "index, follow"
    sheets = '<link rel="stylesheet" href="/homepage/style.css?v=9">'
    if not home:
        sheets += '<link rel="stylesheet" href="/homepage/inside.css?v=4">'
    script = "/homepage/home.js" if home else "/homepage/inside.js"
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="{robots}">
<link rel="icon" href="/favicon.ico?v=2" sizes="any">
<link rel="icon" type="image/png" sizes="32x32" href="/favicon-32x32.png?v=2">
<link rel="apple-touch-icon" sizes="180x180" href="/apple-touch-icon.png?v=2">
<link rel="canonical" href="{e(canonical(path))}">
<title>{e(title)}</title>
<meta name="description" content="{e(desc)}">
<link rel="preload" href="/homepage/shrikhand.ttf" as="font" type="font/ttf" crossorigin>
{sheets}
<script async src="https://www.googletagmanager.com/gtag/js?id=G-T9VVFYNX2K"></script>
<script>
  window.dataLayer = window.dataLayer || [];
  function gtag(){{dataLayer.push(arguments);}}
  gtag('js', new Date());
  gtag('config', 'G-T9VVFYNX2K', {{ 'anonymize_ip': true }});
</script>
<script defer src="{script}"></script>
{ld}
</head>
<body id="top">
<svg width="0" height="0" style="position:absolute" aria-hidden="true"><defs>
<symbol id="book" viewBox="0 0 24 24"><path d="M12 6Q7 3 2 5v14q5-2 10 1 5-3 10-1V5Q17 3 12 6v14"/></symbol>
<symbol id="glass" viewBox="0 0 24 24"><circle cx="10" cy="10" r="7.5"/><path d="m16 16 6 6"/></symbol>
<symbol id="star" viewBox="0 0 24 24"><path d="M12 1v22M2.5 6.5l19 11m0-11-19 11M9 4l3 3 3-3M9 20l3-3 3 3M3 10l4-1-1-4m12 14-1-4 4-1M3 14l4 1-1 4M18 5l-1 4 4 1"/></symbol>
</defs></svg>
<a class="skip" href="#content">Skip to content</a>
<header><div class="wrap bar"><a class="logo" href="/"><img src="/homepage/finder.webp" alt=""><span>Snow Village <strong>Finder</strong></span></a>
<button id="toggle" aria-controls="nav" aria-expanded="false" aria-label="Menu"><svg><path d="M2 6h20M2 12h20M2 18h20"/></svg></button>
<nav id="nav"><a href="/search">Search</a><a href="/collections">Collections</a><a href="{GUIDE_VALUES}">Price Guide</a><a href="/retired">Retired Pieces</a><a class="check" href="/checklists"><svg><use href="#book"/></svg>Printable Checklists</a></nav></div></header>
{body}
<footer><div class="wrap directory"><div><h3>Browse the catalog</h3><a href="/pieces">Department 56</a><a href="/precious-moments"{current_attr(path, "/precious-moments")}>Precious Moments</a><a href="/collections">All collections</a><a href="/a-z-index-a-f">A–Z index</a></div><div><h3>Collector resources</h3><a href="{GUIDE_VALUES}">Price guide</a><a href="/checklists">Printable checklists</a><a href="/rarest-snow-village-pieces">Rare finds</a><a href="/retired">Retired pieces</a></div><div><h3>Snow Village Finder</h3><a href="/about">About</a><a href="/faq">FAQ</a><a href="/feedback">Report a correction</a><a href="/privacy">Privacy</a></div></div><div class="wrap fine"><div>Independent of Department 56 and Enesco. We may earn a commission from eBay links.</div><a href="https://redclaylocal.com/">{credit}</a></div></footer>
</body>
</html>
"""


def layout(title, description, path, inner, json_ld=None, home: bool = False) -> str:
    body = f'<main id="content">\n{inner}\n</main>'
    return shell(title, description, path, body, json_ld, home=home)


def page_banner(title: str, lede: str = "", label: str = "Snow Village Finder", label_href: str = "/") -> str:
    lede = public_text(lede)
    lede_html = f"<p>{e(lede)}</p>" if lede else ""
    return (
        '<section class="winter"><div class="wrap">'
        f'<a class="label" href="{e(label_href)}"><svg aria-hidden="true"><use href="#star"/></svg> {e(label)}</a>'
        f"<h1>{e(title)}</h1>{lede_html}</div></section>"
    )


def asking_sentence(piece: dict) -> str:
    name = piece["name"]
    sku = f" #{piece['sku']}" if piece.get("sku") else ""
    span = money_range(piece.get("low"), piece.get("high"))
    median = money(piece.get("median"))
    listings = piece.get("listings")
    checked = fmt_date(piece.get("marketUpdated"))
    when = f", checked {checked}" if checked else ""
    count = ""
    if isinstance(listings, (int, float)) and listings > 0:
        noun = "active listing" if int(listings) == 1 else "active listings"
        count = f" across {int(listings)} {noun}"
    if median and span:
        return (
            f"Current eBay asking prices for {name}{sku} run {span}{count}, "
            f"with a {median} median eBay asking price{when}. These are asking prices on active listings."
        )
    if span:
        return (
            f"The catalog has no median eBay asking price for {name}{sku}. "
            f"Active asking prices on file run {span}{count}{when}. These are asking prices on active listings."
        )
    if median:
        return (
            f"The median eBay asking price for {name}{sku} is {median}{count}{when}. "
            "This is the median eBay asking price on active listings."
        )
    return (
        f"No current eBay asking prices are on file for {name}{sku}. "
        "Check eBay for active listings. Prices there are asking prices."
    )


def meta_description(piece: dict) -> str:
    sentence = asking_sentence(piece)
    if len(sentence) <= 180:
        return sentence
    return sentence[:177].rsplit(" ", 1)[0] + "…"


def ebay_urls(piece: dict) -> tuple[str, str]:
    customid = "pmf" if piece["kind"] == "pm" else "svf"
    query = piece["sku"] or piece["name"]
    if piece["kind"] == "sv" and piece.get("sku"):
        query = f"Department 56 {piece['sku']}"
    elif piece["kind"] == "pm" and piece.get("sku"):
        query = f"Precious Moments {piece['sku']}"
    ask = affiliate(piece.get("ebayLink"), epn_search(query, customid), customid)
    sold = affiliate(piece.get("ebaySoldLink"), epn_sold(query, customid), customid)
    return ask, sold


def ebay_buttons(piece: dict) -> str:
    ask, sold = ebay_urls(piece)
    worth = ""
    if piece.get("valueGuide"):
        worth = (
            f'<a class="text-link" href="{href_attr(piece["valueGuide"])}">Value guide</a>'
        )
    return (
        f'<p class="actions"><a class="pill" href="{href_attr(ask)}" {REL} target="_blank">'
        "Check current eBay prices</a>"
        f'<a class="pill ghost" href="{href_attr(sold)}" {REL} target="_blank">'
        f"See completed eBay listings</a>{worth}</p>"
    )


def photo_block(piece: dict) -> str:
    alt = piece.get("alt") or f"{piece['name']} {piece.get('sku', '')}".strip()
    if piece.get("photo"):
        cap = piece.get("photoCaption") or "Photo: eBay listing"
        credit = ""
        if piece.get("photoListing"):
            customid = "pmf" if piece.get("kind") == "pm" else "svf"
            listing = force_customid(piece["photoListing"], customid)
            credit = (
                f' <a href="{href_attr(listing)}" {REL} target="_blank">View the eBay listing</a>'
            )
        elif piece.get("photoCredit"):
            credit = " " + e(piece["photoCredit"])
        return (
            f'<img class="pic" src="{href_attr(piece["photo"])}" alt="{e(alt)}" '
            f'width="800" height="600" loading="lazy" referrerpolicy="no-referrer">'
            f'<p class="cap">{e(cap)}.{credit}</p>'
        )
    return (
        '<img class="pic placeholder" src="/assets/photo-coming-soon-1x1.png" '
        f'alt="Photo coming soon for {e(piece["name"])}" width="800" height="800">'
        '<p class="cap">Photo coming soon.</p>'
    )


def guide_link(piece: dict, guide_by_id: dict) -> str:
    url = piece.get("valueGuide") or guide_by_id.get(piece["id"]) or ""
    if not url:
        return ""
    return (
        f'<p><a href="{href_attr(url)}">Open the value guide page for this piece</a></p>'
    )


def product_ld(piece: dict) -> list:
    props = []
    if piece.get("median") is not None:
        props.append({
            "@type": "PropertyValue",
            "name": "Median eBay asking price (active listings, USD, shipping excluded)",
            "value": piece["median"],
        })
    if piece.get("low") is not None:
        props.append({"@type": "PropertyValue", "name": "Low eBay asking price", "value": piece["low"]})
    if piece.get("high") is not None:
        props.append({"@type": "PropertyValue", "name": "High eBay asking price", "value": piece["high"]})
    node = {
        "@context": "https://schema.org",
        "@type": "Product",
        "name": piece["name"],
        "sku": piece.get("sku") or None,
        "brand": {"@type": "Brand", "name": "Precious Moments" if piece["kind"] == "pm" else "Department 56"},
        "url": canonical(piece["path"]),
        "category": piece.get("series") or piece.get("lineLabel"),
        "description": asking_sentence(piece),
    }
    if piece.get("photo"):
        node["image"] = piece["photo"]
    if props:
        node["additionalProperty"] = props
    crumbs = [
        {"@type": "ListItem", "position": 1, "name": "Snow Village Finder", "item": WWW + "/"},
        {"@type": "ListItem", "position": 2, "name": piece.get("crumb") or "Catalog", "item": WWW + (piece.get("linePage") or "/pieces")},
        {"@type": "ListItem", "position": 3, "name": piece["name"], "item": canonical(piece["path"])},
    ]
    return [node, {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": crumbs}]


def spec_row(label: str, value: str) -> str:
    if not value:
        return ""
    return f"<div><dt>{e(label)}</dt><dd>{value}</dd></div>"


def render_piece(piece: dict, guide_by_id: dict) -> str:
    sku = piece.get("sku") or ""
    title = piece.get("seoTitle") or f"{piece['name']} {sku}".strip()
    if not piece.get("valueGuide"):
        piece["valueGuide"] = guide_by_id.get(piece["id"], "")
    line = piece.get("linePage") or "/pieces"
    crumb = (
        f'<a href="/">Home</a> <span>›</span> <a href="{e(line)}">{e(piece.get("crumb") or "Catalog")}</a>'
        f" <span>›</span> {e(piece['name'])}"
    )
    line_chip = ""
    if piece.get("lineLabel") or piece.get("series"):
        line_chip = f'<a class="tag gold" href="{e(line)}">{e(piece.get("lineLabel") or piece.get("series"))}</a>'
    status = piece.get("statusChip") or piece.get("status") or ""
    status_chip = f'<span class="tag navy">{e(status)}</span>' if status else ""
    median = money(piece.get("median"))
    span_pair = asking_span(piece.get("low"), piece.get("high"))
    span_label, span = span_pair if span_pair else ("", "")
    checked = fmt_date(piece.get("marketUpdated"))
    listings = ""
    if piece.get("listings") not in (None, ""):
        listings = str(int(piece["listings"]))
    series = ""
    if piece.get("seriesPage") and piece.get("seriesPageLabel"):
        series = f'<a href="{e(piece["seriesPage"])}">{e(piece["seriesPageLabel"])}</a>'
    official = ""
    if piece.get("officialUrl"):
        official = f'<a href="{href_attr(piece["officialUrl"])}">Official product page</a>'
    desc = piece.get("description") or ""
    specs = "".join([
        spec_row("Item #", e(sku)),
        spec_row("Notes", e(desc) if desc and len(desc) < 280 else ""),
        spec_row("Listed on eBay now", e(listings)),
        spec_row("Line", series or e(piece.get("lineLabel") or piece.get("series") or "")),
        spec_row("Type", e(piece.get("pieceType") or "")),
        spec_row("Sub-series", e(piece.get("subseries") or "")),
        spec_row("Introduced", e(piece.get("yearIntro") or "")),
        spec_row("Retired", e(piece.get("yearRetired") or "")),
        spec_row("Made", e(piece.get("made") or "")),
        spec_row("Original retail", e(f"${piece['retail']}") if piece.get("retail") else ""),
        spec_row("Median eBay asking price", e(median or "")),
        spec_row(span_label, e(span or "")),
        spec_row("Asking prices checked", e(checked or "")),
        spec_row("Annual mark", e(piece.get("annualMark") or "")),
        spec_row("Official page", official),
    ])
    photo_note = ""
    if piece.get("photo"):
        cap = piece.get("photoCaption") or "Photo: eBay listing"
        photo_note = e(cap)
    inner = f"""
<div class="trail"><div class="wrap">{crumb}</div></div>
<div class="wrap record">
  <div class="product">
    <div class="photo-card">{photo_block(piece)}</div>
    <div class="facts">
      <p class="tags">{line_chip}{status_chip}</p>
      <h1 class="piece-title">{e(piece['name'])}</h1>
      <p class="lede">{e(asking_sentence(piece))}</p>
      {ebay_buttons(piece)}
      <p class="meta-line">{e(f"Item #{sku}") if sku else ""}{(" · " + e(f"Introduced {piece['yearIntro']}")) if piece.get("yearIntro") else ""}{(" · " + photo_note) if photo_note else ""}</p>
    </div>
  </div>
  <h2>Piece details</h2>
  <dl class="specs">{specs}</dl>
  {guide_link(piece, guide_by_id)}
  <p class="note">Years, item number, and original retail come from the Snow Village Finder catalog. eBay figures are asking prices from active listings, excluding shipping. eBay links may earn a commission.</p>
  <p class="keep">Keep exploring: <a href="/pieces">All pieces</a> · <a href="/snow-village-retirements">Retirements</a> · <a href="/rarest-snow-village-pieces">Rare Finds</a></p>
</div>
"""
    return layout(title, meta_description(piece), piece["path"], inner, product_ld(piece))


def piece_card(piece: dict) -> str:
    alt = piece.get("alt") or piece["name"]
    src = piece["photo"] if piece.get("photo") else "/assets/photo-coming-soon-1x1.png"
    status = piece.get("statusChip") or piece.get("status") or ""
    status_html = f'<span class="tag navy">{e(status)}</span>' if status else ""
    lines = []
    if piece.get("sku"):
        lines.append(f"Item #{e(piece['sku'])}")
    if piece.get("yearIntro"):
        lines.append(f"Introduced {e(piece['yearIntro'])}")
    if piece.get("yearRetired"):
        lines.append(f"Retired {e(piece['yearRetired'])}")
    if piece.get("listings") not in (None, ""):
        lines.append(f"Listed on eBay now: {int(piece['listings'])}")
    median = money(piece.get("median"))
    if median:
        lines.append(f"Median asking price: {e(median)}")
    else:
        span_pair = asking_span(piece.get("low"), piece.get("high"))
        if span_pair:
            label, span = span_pair
            lines.append(f"{label}: {e(span)}")
    meta = "".join(f"<p>{line}</p>" for line in lines)
    ask, _sold = ebay_urls(piece)
    return (
        f'<article class="pcard"><a class="pcard-photo" href="{e(piece["path"])}">'
        f'<img src="{href_attr(src)}" alt="{e(alt)}" loading="lazy" referrerpolicy="no-referrer"></a>'
        f'<h3><a href="{e(piece["path"])}">{e(piece["name"])}</a></h3>'
        f'{status_html}{meta}'
        f'<p class="pcard-actions"><a class="pill" href="{href_attr(ask)}" {REL} target="_blank">Find on eBay</a>'
        f'<a class="pill ghost" href="{e(piece["path"])}">Details</a></p></article>'
    )


def piece_list(items: list[dict], heading: str | None = None, cards: bool = True, card_limit: int = 900) -> str:
    head = f"<h2>{e(heading)}</h2>" if heading else ""
    if not items:
        return head + "<p>No pieces in the catalog match this list.</p>"
    note = f'<p class="count">{piece_count(len(items))}. Prices are median eBay asking prices on active listings.</p>'
    if cards and len(items) <= card_limit:
        body = '<div class="piece-grid">' + "".join(piece_card(p) for p in items) + "</div>"
    else:
        rows = []
        for piece in items:
            median = money(piece.get("median"))
            price = f" · Median asking price {e(median)}" if median else ""
            sku = f" #{e(piece['sku'])}" if piece.get("sku") else ""
            rows.append(
                f'<li><a href="{e(piece["path"])}">{e(piece["name"])}</a>{sku}{price}</li>'
            )
        body = '<ul class="pieces">' + "".join(rows) + "</ul>"
    return head + note + body


def match_expr(item: dict, expr: dict, fields: dict) -> bool:
    key = fields.get(expr.get("field"))
    if key is None:
        return True
    raw = item.get(key)
    op = expr.get("op")
    vals = expr.get("value") or []
    if op == "IS_NOT_EMPTY":
        if isinstance(raw, bool):
            return raw is True
        return raw not in (None, "", [], {})
    if op == "IS_EMPTY":
        return raw in (None, "", [], {}, False)
    if op == "CONTAINS":
        hay = str(raw or "").casefold()
        return any(str(v).casefold() in hay for v in vals)
    if op in ("IS", "IS_ONE_OF", "IS_NONE_OF"):
        if isinstance(raw, bool):
            wanted = {str(v).casefold() in ("true", "1", "yes") for v in vals} if vals else {True}
            if op == "IS_NONE_OF":
                return raw not in wanted
            return raw in wanted
        if op == "IS":
            return str(raw) == (str(vals[0]) if vals else "")
        choices = {str(v) for v in vals}
        if op == "IS_NONE_OF":
            return str(raw) not in choices
        return str(raw) in choices
    return False


def catalog_exprs(cond: dict, fields: dict) -> list[dict] | None:
    exprs = []
    for expr in cond.get("exprs") or []:
        field = expr.get("field")
        if field in SKIP_FIELDS or field not in fields:
            continue
        exprs.append(expr)
    return exprs or None


def friendly_label(exprs: list[dict]) -> str:
    by = {e["field"]: e for e in exprs}
    if "Sub-series" in by:
        return str((by["Sub-series"].get("value") or ["Pieces"])[0])
    if "Halloween Collection" in by:
        return str((by["Halloween Collection"].get("value") or ["Halloween"])[0])
    if "Retired Year (filter)" in by:
        years = ", ".join(str(v) for v in by["Retired Year (filter)"].get("value") or [])
        return f"Retired in {years}"
    if "Name Letter" in by:
        letters = "".join(str(v) for v in by["Name Letter"].get("value") or [])
        return f"Names {letters[0]}–{letters[-1]}" if letters else "A–Z"
    if "Search Aliases" in by:
        term = ", ".join(str(v) for v in by["Search Aliases"].get("value") or [])
        return term.replace("theme_", "").replace("_", " ").title() or "Matching pieces"
    if "D56 Public Retirement List" in by:
        return str((by["D56 Public Retirement List"].get("value") or ["Retirement list"])[0])
    if "50th Anniversary" in by:
        return "50th Anniversary"
    if "Holy Grail" in by:
        return "Highest median asks"
    if "Rare Today" in by:
        return "Rare finds"
    if "eBay Median Ask" in by and "Series" in by:
        return str((by["Series"].get("value") or ["This line"])[0]) + " with a median ask"
    if "eBay Median Ask" in by:
        return "Pieces with a median asking price"
    if "Status" in by and "Series" in by:
        status = ", ".join(str(v) for v in by["Status"].get("value") or [])
        series = ", ".join(str(v) for v in by["Series"].get("value") or [])
        return f"{series} · {status}"
    if "Series" in by:
        return ", ".join(str(v) for v in by["Series"].get("value") or []) or "This line"
    if "Year (filter)" in by or "Year Introduced" in by:
        field = "Year (filter)" if "Year (filter)" in by else "Year Introduced"
        return "Introduced " + ", ".join(str(v) for v in by[field].get("value") or [])
    return "Matching pieces"


def sections_for(hub: dict, items: list[dict], fields: dict) -> list[tuple[str, list[dict]]]:
    found = []
    for cond in hub.get("conditions") or []:
        if "_error" in cond:
            continue
        exprs = catalog_exprs(cond, fields)
        if not exprs:
            continue
        matched = [item for item in items if all(match_expr(item, expr, fields) for expr in exprs)]
        price_sort = any(e["field"] in ("eBay Median Ask", "Holy Grail", "Rare Today") for e in exprs)
        if price_sort:
            matched.sort(key=lambda p: (-(p.get("median") or -1), p.get("sortName") or ""))
        else:
            matched.sort(key=lambda p: p.get("sortName") or "")
        found.append((friendly_label(exprs), matched))
    # Drop duplicate identical result sets (Softr pages often repeat a filter).
    unique = []
    seen = set()
    for label, matched in found:
        key = tuple(p["id"] for p in matched)
        if key in seen:
            continue
        seen.add(key)
        unique.append((label, matched))
    return unique


AZ_RANGES = (
    ("/a-z-index-a-f", "A–F"),
    ("/a-z-index-g-m", "G–M"),
    ("/a-z-index-n-s", "N–S"),
    ("/a-z-index-t-z", "T–Z"),
)


def az_switcher(path: str) -> str:
    if path not in {href for href, _label in AZ_RANGES}:
        return ""
    links = []
    for href, label in AZ_RANGES:
        current = ' aria-current="page"' if href == path else ""
        links.append(f'<a href="{href}"{current}>{label}</a>')
    return '<nav class="az-nav" aria-label="A to Z letter ranges">' + "".join(links) + "</nav>"


def h1_from(hub: dict) -> str:
    title = hub.get("title") or hub["path"]
    title = re.split(r"\s+\|\s+", title)[0].strip()
    return title or hub["path"]


def render_list_page(hub: dict, sections: list[tuple[str, list[dict]]]) -> str:
    title = hub.get("title") or h1_from(hub)
    desc = public_text(hub.get("description") or f"{h1_from(hub)}. eBay figures on these pages are asking prices on active listings.")
    # Line hubs and the Precious Moments worth pages stay card grids past the usual 900-piece cutoff.
    wide = {"/original-snow-village", "/worth-precious-moments", "/precious-moments-worth"}
    card_limit = 5000 if hub.get("path") in wide else 900
    blocks = []
    if hub.get("path") == "/retired" and len(sections) > 1:
        blocks.append(piece_list(sections[0][1], card_limit=card_limit))
        for label, items in sections[1:]:
            blocks.append(piece_list(items, label, card_limit=card_limit))
    elif len(sections) == 1:
        label, items = sections[0]
        blocks.append(piece_list(items, card_limit=card_limit))
    else:
        for label, items in sections:
            blocks.append(piece_list(items, label, card_limit=card_limit))
    if not blocks:
        blocks.append("<p>No catalog filter is published for this page.</p>")
    inner = (
        page_banner(h1_from(hub), desc, "All collections", "/collections")
        + '<div class="wrap content listing">'
        + az_switcher(hub.get("path") or "")
        + "".join(blocks)
        + "</div>"
    )
    return layout(title, desc, hub["path"], inner)


def card_grid(groups: list[dict], counts: dict[str, int]) -> str:
    html = []
    for group in groups:
        cards = []
        for item in group["items"]:
            count = counts.get(item["href"])
            if item.get("href") == "/original-snow-village":
                count = counts.get("series:Snow Village", count)
            count_bit = piece_count(count) if count is not None else "Open"
            years = f" · {e(item['years'])}" if item.get("years") else ""
            img = ""
            if item.get("img"):
                img = (
                    f'<img src="{href_attr(item["img"])}" alt="{e(item.get("alt") or item["name"])}" '
                    'loading="lazy" referrerpolicy="no-referrer">'
                )
            cards.append(
                f'<a class="card" href="{e(item["href"])}">{img}<span class="card-name">{e(item["name"])}</span>'
                f'<span class="card-meta">{count_bit}{years}</span></a>'
            )
        html.append(f'<h2>{e(group["label"])}</h2><div class="cards">{"".join(cards)}</div>')
    return "".join(html)


def theme_links() -> str:
    themes = [
        ("/churches", "Churches"),
        ("/lighthouses", "Lighthouses"),
        ("/new-york", "New York"),
        ("/ski-winter-sports", "Ski & winter sports"),
        ("/farms", "Farms"),
        ("/trains", "Trains"),
        ("/police", "Police"),
        ("/fire-stations", "Fire stations"),
        ("/gas-stations", "Gas stations"),
        ("/real-buildings", "Real buildings"),
    ]
    worth = [
        ("/worth-snow-village", "Snow Village"),
        ("/worth-christmas-in-the-city", "Christmas in the City"),
        ("/worth-dickens-village", "Dickens' Village"),
        ("/worth-new-england", "New England"),
        ("/worth-north-pole", "North Pole"),
        ("/worth-alpine", "Alpine"),
        ("/worth-halloween", "Halloween"),
        ("/worth-harry-potter", "Harry Potter"),
        ("/worth-precious-moments", "Precious Moments"),
    ]
    def chips(pairs):
        return "".join(f'<a class="chip-link" href="{e(href)}">{e(label)}</a>' for href, label in pairs)
    return (
        f'<h2>Browse by theme</h2><p class="chips">{chips(themes)}</p>'
        f'<h2>What’s the asking price?</h2><p class="chips">{chips(worth)}</p>'
        '<p class="note">Prices in these lists are median eBay asking prices on active listings.</p>'
    )


def median_of(values: list[float]) -> float | None:
    if not values:
        return None
    return statistics.median(values)


def render_home(pieces, moments, rare, counts, collections) -> str:
    n_lines = len({p["series"] for p in pieces if p.get("series")})
    intro = (
        f"Search Department 56 and Precious Moments by name or number. "
        f"The catalog lists {len(pieces):,} Department 56 pieces across {n_lines} series "
        f"and {len(moments):,} Precious Moments figurines, with median eBay asking prices on active listings."
    )
    inner = f"""
<section class="hero"><div class="scene"></div><div id="flakes" aria-hidden="true"></div>
<div class="wrap"><div class="copy"><div class="label"><svg><use href="#star"/></svg> Department 56 Collector’s Catalog</div>
<h1>Find your <br><em>village piece.</em></h1>
<p>Search Department 56 and Precious Moments by name or number. Find values and retirement dates.</p>
<div class="finder"><form role="search"><svg><use href="#glass"/></svg><input id="q" required type="search" aria-label="Piece name or item number" placeholder="Piece name or item number" autocomplete="off"><button aria-label="Search"><span>Search</span><svg><use href="#glass"/></svg></button></form>
<div id="results" hidden><div class="summary"><span id="count" role="status"></span><button id="close" aria-label="Close results">×</button></div><div id="matches"></div><a class="more" href="/search">Open full catalog search →</a></div></div>
<div class="try">Try <button>Country Church</button><b>·</b><button>50021</button><b>·</b><button>Santa’s Workshop</button></div></div></div>
<button id="snow" aria-label="Pause snowfall"><svg viewBox="0 0 24 24"><path d="M9 6v12m6-12v12"/></svg></button></section>
<section class="wrap" id="collections"><div class="heading"><h2>Browse by collection</h2><a class="more" href="/collections">All collections <span>→</span></a></div>
<div class="shelf">
<a href="/original-snow-village"><img src="/homepage/0-11.webp" alt="Christmas Lodge">Original Snow Village</a>
<a href="/dickens-village"><img src="/homepage/1-4.webp" alt="Fleet and Strand Chophouse">Dickens’ Village</a>
<a href="/christmas-in-the-city"><img src="/homepage/3-7.webp" alt="The Wescot">Christmas in the City</a>
<a href="/north-pole-series"><img src="/homepage/2-14.webp" alt="Belle’s Ornament House">North Pole Series</a>
</div></section>
<section class="resources"><div class="wrap"><article><h2>What’s it worth?</h2><p>Start with the item number on the base. The figure to compare is the median eBay asking price across current active listings.</p><a class="more" href="{GUIDE_VALUES}">Explore the price guide →</a></article>
<article><h2>Keep track of your village</h2><p>Print a checklist for your series and mark off each piece as you unpack it for the season.</p><a class="more" href="/checklists">Find your checklist →</a></article></div></section>
"""
    return layout(
        "Snow Village Finder | Department 56 Catalog & Price Guide",
        intro,
        "/",
        inner,
        home=True,
    )


def render_collections(hub, counts, collections) -> str:
    lede = hub.get("description") or "Pick a Department 56 village to see every piece."
    inner = (
        page_banner(h1_from(hub), lede)
        + '<div class="wrap content listing">'
        + card_grid(collections["lineGroups"], counts)
        + card_grid([{"label": "Inside Snow Village", "items": collections["snowVillage"]}], counts)
        + card_grid([{"label": "Snow Village Halloween", "items": collections["halloween"]}], counts)
        + theme_links()
        + "</div>"
    )
    return layout(hub["title"], lede, hub["path"], inner)


EBAY_PHOTO_PREFIX = "https://i.ebayimg.com/images/g/"


def search_photo(piece: dict) -> str:
    """Compact eBay image path. Shopify and other hosts stay off the search index."""
    photo = piece.get("photo") or ""
    if "ebayimg.com" not in photo or "cdn.shopify.com" in photo:
        return ""
    if photo.startswith(EBAY_PHOTO_PREFIX):
        return photo[len(EBAY_PHOTO_PREFIX):]
    return photo


def search_price(piece: dict) -> str:
    """Median ask only when the catalog has one and at least 3 active listings."""
    listings = piece.get("listings")
    try:
        count = int(listings)
    except (TypeError, ValueError):
        return ""
    if count < 3:
        return ""
    return money(piece.get("median")) or ""


def render_search(pieces, moments) -> str:
    index = []
    for piece in pieces:
        index.append([piece["name"], piece.get("sku") or "", piece["path"], piece.get("series") or "", "", search_price(piece), search_photo(piece)])
    for piece in moments:
        index.append([piece["name"], piece.get("sku") or "", piece["path"], "Precious Moments", piece.get("series") or "", search_price(piece), search_photo(piece)])
    (DIST / "assets").mkdir(parents=True, exist_ok=True)
    (DIST / "assets" / "search.json").write_text(json.dumps(index, ensure_ascii=False, separators=(",", ":")))
    lines = {p["series"] for p in pieces if p.get("series") and p["series"] != "Unsorted"}
    lines.add("Precious Moments")
    line_html = "".join(
        f'<li><a href="/search?line={quote_plus(name)}">{e(name)}</a></li>' for name in sorted(lines, key=str.lower)
    )
    lede = "Search Department 56 and Precious Moments by name, item number, or series. Results show median eBay asking prices when the catalog has them."
    inner = page_banner("Find a piece", lede, "Catalog search", "/") + """
<div class="wrap content listing">
<form class="search" action="/search" method="get">
  <label class="visually-hidden" for="q">Search</label>
  <input id="q" name="q" type="search" placeholder="Search by name or item #">
  <button class="btn" type="submit">Search</button>
</form>
<p id="count" class="count" role="status"></p>
<div id="results" class="piece-grid catalog-results"></div>
<div class="paging" id="pager" hidden>
  <button type="button" id="prev">Previous</button>
  <span id="page"></span>
  <button type="button" id="next">Next</button>
</div>
<h2>Lines</h2>
<ul class="plain">""" + line_html + """</ul>
</div>
<script>
(function () {
  var PAGE = 48;
  var input = document.getElementById("q");
  var list = document.getElementById("results");
  var count = document.getElementById("count");
  var pager = document.getElementById("pager");
  var prev = document.getElementById("prev");
  var next = document.getElementById("next");
  var pageLabel = document.getElementById("page");
  var data = [];
  var hits = [];
  var page = 0;
  var line = "";
  function esc(value) {
    return String(value || "").replace(/[&<>"']/g, function (ch) {
      return {"&":"&amp;","<":"&lt;",">":"&gt;","\\"":"&quot;","'":"&#39;"}[ch];
    });
  }
  function numeral(n) { return n.toLocaleString(); }
  function norm(s) { return String(s || "").toLowerCase().replace(/['’.,#]/g, "").trim(); }
  function query() { return norm(input.value || ""); }
  function matchesLine(row) {
    return !line || row[3] === line;
  }
  function matchesText(row, q) {
    if (!q) return true;
    var key = norm([row[0], row[1], row[3], row[4]].join(" "));
    var words = q.split(/\\s+/);
    var skuHit = norm(row[1]) === q.replace(/^56/, "") && q.length > 6;
    return words.every(function (word) { return key.indexOf(word) !== -1 || skuHit; });
  }
  var EBAY_PHOTO = "https://i.ebayimg.com/images/g/";
  function photoSrc(token) {
    if (!token || token.indexOf("cdn.shopify.com") !== -1) return "";
    if (token.indexOf("http://") === 0 || token.indexOf("https://") === 0) {
      return token.indexOf("ebayimg.com") === -1 ? "" : token;
    }
    return EBAY_PHOTO + token;
  }
  function card(row) {
    var seriesName = row[4] || row[3];
    var sku = row[1] ? "<p>Item #" + esc(row[1]) + "</p>" : "";
    var series = seriesName ? "<p>" + esc(seriesName) + "</p>" : "";
    var price = row[5] ? "<p>Median asking price: " + esc(row[5]) + "</p>" : "";
    var href = esc(row[2]);
    var src = photoSrc(row[6]);
    var photo = src ? "<a class='pcard-photo' href='" + href + "'><img src='" + esc(src) + "' alt='" + esc(row[0]) + "' loading='lazy' decoding='async' referrerpolicy='no-referrer'></a>" : "";
    return "<article class='pcard'>" + photo + "<h3><a href='" + href + "'>" + esc(row[0]) + "</a></h3>" +
      sku + series + price + "<p class='pcard-actions'><a class='pill ghost' href='" + href + "'>Details</a></p></article>";
  }
  function render() {
    var q = query();
    if (!q && !line) {
      list.innerHTML = "";
      count.textContent = "";
      pager.hidden = true;
      return;
    }
    var total = hits.length;
    if (!total) {
      list.innerHTML = "";
      count.textContent = "No matches in this catalog.";
      pager.hidden = true;
      return;
    }
    var pages = Math.ceil(total / PAGE);
    if (page >= pages) page = pages - 1;
    var start = page * PAGE;
    var slice = hits.slice(start, start + PAGE);
    var end = start + slice.length;
    count.textContent = "Showing " + numeral(start + 1) + "–" + numeral(end) + " of " + numeral(total) + " matches";
    list.innerHTML = slice.map(card).join("");
    pager.hidden = pages < 2;
    pageLabel.textContent = (page + 1) + " / " + pages;
    prev.disabled = page === 0;
    next.disabled = page + 1 >= pages;
  }
  function apply(reset) {
    if (reset) page = 0;
    var q = query();
    hits = data.filter(function (row) { return matchesLine(row) && matchesText(row, q); });
    render();
    var params = new URLSearchParams();
    if (q) params.set("q", input.value.trim());
    if (line) params.set("line", line);
    var nextUrl = "/search" + (params.toString() ? "?" + params.toString() : "");
    if (location.pathname + location.search !== nextUrl) history.replaceState(null, "", nextUrl);
  }
  input.form.addEventListener("submit", function (event) {
    event.preventDefault();
    apply(true);
  });
  prev.addEventListener("click", function () { if (page) { page -= 1; render(); list.scrollIntoView({block:"start"}); } });
  next.addEventListener("click", function () { page += 1; render(); list.scrollIntoView({block:"start"}); });
  var params = new URLSearchParams(location.search);
  line = params.get("line") || "";
  if (params.get("q")) input.value = params.get("q");
  fetch("/assets/search.json").then(function (r) { return r.json(); }).then(function (rows) {
    data = rows;
    apply(false);
    input.addEventListener("input", function () { apply(true); });
  });
})();
</script>
"""
    return layout(
        "Search Every Piece | Snow Village Finder",
        "Search Department 56 village pieces and Precious Moments figurines by name or item number.",
        "/search",
        inner,
    )


def render_about(hub, pieces, moments) -> str:
    lines = len({p["series"] for p in pieces if p.get("series")})
    lede = hub.get("description") or "A free, independent catalog of Department 56 village pieces."
    inner = page_banner("About Snow Village Finder", lede) + f"""
<div class="wrap content reading">
<p>Snow Village Finder covers every Department 56 village line — Dickens' Village, Christmas in the City, North Pole, Alpine, Halloween, the licensed villages and more.</p>
<p>The catalog lists {len(pieces):,} Department 56 pieces in {lines} series and {len(moments):,} Precious Moments figurines. Snow Village Finder is not affiliated with or endorsed by Department 56 or Enesco.</p>
<p>eBay buttons use the eBay Partner Network. Prices shown on piece pages are median eBay asking prices on active listings.</p>
<p><a href="/pieces">Browse every piece</a> · <a href="/collections">Collections</a> · <a href="{GUIDE_VALUES}">Value guide</a></p>
</div>
"""
    return layout(hub["title"], lede, "/about", inner)


def render_faq(hub, faqs) -> str:
    blocks = []
    entities = []
    for item in faqs:
        href = item.get("href") or ""
        if href.startswith(WWW):
            href = href[len(WWW):] or "/"
        link = f' <a href="{e(href)}">Related page</a>' if href else ""
        blocks.append(f"<h2>{e(item['q'])}</h2><p>{e(public_text(item['a']))}{link}</p>")
        entities.append({
            "@type": "Question",
            "name": item["q"],
            "acceptedAnswer": {"@type": "Answer", "text": item["a"]},
        })
    ld = [{"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": entities}]
    lede = hub.get("description") or "Answers about Department 56 Original Snow Village."
    inner = page_banner("Original Snow Village FAQ", lede) + '<div class="wrap content reading">' + "".join(blocks)
    inner += '<p class="note">Where an answer mentions completed eBay listings, those are separate from the asking prices this catalog displays.</p></div>'
    return layout(hub["title"], lede, "/faq", inner, ld)


def render_privacy(hub) -> str:
    inner = """
<section class="winter"><div class="wrap"><a class="label" href="/"><svg aria-hidden="true"><use href="#star"/></svg> Snow Village Finder</a><h1>Privacy</h1></div></section>
<div class="wrap content reading">
<p>Snow Village Finder is a free, independent catalog of Department 56 village pieces and Precious Moments figurines. It is not affiliated with Department 56 or Enesco.</p>
<p>This site uses Google Analytics (measurement ID G-T9VVFYNX2K) to understand which pages people visit. That tag sets analytics cookies and records page views. IP addresses are anonymized in the tag configuration.</p>
<p>Some links go to eBay through the eBay Partner Network. If you buy after using one of those links, Snow Village Finder may earn a commission at no extra cost to you. Those links are marked <code>rel="sponsored"</code>.</p>
<p>A correction email you send includes whatever you put in the message (piece name, item number, and the change you are reporting). That message is used only to check the catalog. It is not added to a mailing list.</p>
<p><a href="/feedback">How to report a correction</a></p>
</div>
"""
    return layout(hub["title"], "How Snow Village Finder uses Google Analytics and eBay affiliate links.", "/privacy", inner)


def render_feedback(hub) -> str:
    inner = """
<section class="winter"><div class="wrap"><a class="label" href="/"><svg aria-hidden="true"><use href="#star"/></svg> Snow Village Finder</a><h1>Report a correction</h1></div></section>
<div class="wrap content reading">
<p>Spot a wrong item number, retirement year, or photo? Send a note and we will check it against the catalog.</p>
<p>Include the piece name, the item number, what needs fixing, and a photo of the bottom or the box label if you have one.</p>
<p><a class="btn" href="mailto:hello@snowvillagefinder.com?subject=Snow%20Village%20Finder%20Catalog%20Correction">Email a correction</a></p>
</div>
"""
    return layout(hub["title"], "Report a wrong item number, year, or photo.", "/feedback", inner)


def render_checklists(hub) -> str:
    links = [
        ("/checklists/snow-village-1976-1989.html", "Original Snow Village, 1976–1989", "/checklist-snow-village-1976-1989"),
        ("/checklists/snow-village-1985.html", "Original Snow Village, 1985", "/checklist-snow-village-1985"),
        ("/checklists/snow-village-1990s.html", "Original Snow Village, 1990s", None),
        ("/checklists/snow-village-2000s.html", "Original Snow Village, 2000s", None),
        ("/checklists/snow-village-2010s.html", "Original Snow Village, 2010s", None),
        ("/checklists/snow-village-2020s.html", "Original Snow Village, 2020s", None),
        ("/checklists/dickens-village.html", "Dickens' Village", "/dickens-village"),
        ("/checklists/north-pole.html", "North Pole Series", "/north-pole-series"),
        ("/checklists/christmas-in-the-city.html", "Christmas in the City", "/christmas-in-the-city"),
        ("/checklists/halloween.html", "Snow Village Halloween", "/checklist-halloween"),
        ("/checklists/village-accessories-1990s.html", "Village Accessories, 1990s", "/village-accessories"),
        ("/checklists/snowbabies-2000s.html", "Snowbabies, 2000s", "/snowbabies"),
    ]
    items = []
    for guide, label, local in links:
        extra = f' · <a href="{e(local)}">Catalog list</a>' if local else ""
        items.append(
            f'<li><a href="https://guide.snowvillagefinder.com{guide}">{e(label)} printable checklist</a>{extra}</li>'
        )
    lede = "The printable Department 56 checklists stay on the guide site. Catalog lists at the same topics are linked beside them."
    inner = (
        page_banner("Printable checklists", lede)
        + '<div class="wrap content reading">'
        + f"<ul>{''.join(items)}</ul>"
        + '<p><a href="https://guide.snowvillagefinder.com/checklists/">All printable checklists</a></p></div>'
    )
    return layout(hub.get("title") or "Checklists", lede, "/checklists", inner)


def year_num(value: str) -> int | None:
    if value and re.fullmatch(r"\d{4}", str(value)):
        return int(value)
    return None


def render_checklist_pieces(hub, items: list[dict], guide_href: str) -> str:
    items = sorted(items, key=lambda p: p.get("sortName") or "")
    lede = public_text(hub.get("description") or "")
    inner = (
        page_banner(h1_from(hub), lede)
        + '<div class="wrap content listing">'
        + f'<p><a href="{e(guide_href)}">Open the printable checklist</a></p>'
        + piece_list(items)
        + "</div>"
    )
    return layout(hub["title"], lede or h1_from(hub), hub["path"], inner)


def render_value_guide(hub, pieces, guide_by_id) -> str:
    snow = [p for p in pieces if p.get("series") == "Snow Village" and p.get("median") is not None]
    bands = [("1976–1985", 1976, 1985), ("1986–1999", 1986, 1999), ("2000–2026", 2000, 2026)]
    rows = []
    for label, start, end in bands:
        group = [p["median"] for p in snow if (year_num(p.get("yearIntro")) or 0) >= start and (year_num(p.get("yearIntro")) or 9999) <= end]
        if not group:
            continue
        rows.append(
            f"<tr><td>{label}</td><td>{len(group):,}</td><td>{e(money(median_of(group)))}</td>"
            f"<td>{e(money(min(group)))}–{e(money(max(group)))}</td></tr>"
        )
    overall = [p["median"] for p in snow]
    top = sorted(snow, key=lambda p: p["median"], reverse=True)[:12]
    top_html = "".join(
        f'<li><a href="{e(p["path"])}">{e(p["name"])}</a> #{e(p["sku"])} · median ask {e(money(p["median"]))}</li>'
        for p in top
    )
    linked = sum(1 for p in pieces if p["id"] in guide_by_id or p.get("valueGuide"))
    inner = page_banner(
        "What is my Department 56 Snow Village piece worth?",
        "These figures are median eBay asking prices on active listings in the catalog.",
    ) + f"""
<div class="wrap content reading">
{guide_html("snow-village-value-guide")}
<p>Shipping is excluded. Condition, the original box, and working lights change what a seller asks.</p>
<p><a class="btn" href="{GUIDE_VALUES}">Check a piece's value →</a></p>
<p>Original Snow Village pieces with a median ask in the catalog: {len(snow):,}. The median of those median asks is {e(money(median_of(overall)))}.</p>
<table>
  <thead><tr><th>Introduced</th><th>Pieces with a median ask</th><th>Median of median asks</th><th>Lowest to highest median ask</th></tr></thead>
  <tbody>{''.join(rows)}</tbody>
</table>
<h2>Highest median asks in Original Snow Village</h2>
<ul>{top_html}</ul>
<p>{piece_count(linked)} also have a page on the <a href="{GUIDE_VALUES}">Snow Village value guide</a>. Each piece page links to its guide page when one exists.</p>
<p><a href="/worth-snow-village">All Original Snow Village pieces with a median ask</a></p>
</div>
"""
    desc = "Original Snow Village median eBay asking prices by era, from active listings."
    return layout(hub.get("title") or "Snow Village value guide", desc, "/snow-village-value-guide", inner)


def render_editorial(hub, page: str) -> str:
    lede = public_text(hub.get("description") or "")
    inner = page_banner(h1_from(hub), lede) + f'<div class="wrap content reading">{guide_html(page)}</div>'
    return layout(hub["title"], lede or h1_from(hub), hub["path"], inner)


def render_history(hub, pieces) -> str:
    return render_editorial(hub, "snow-village-history")


def render_howto(hub) -> str:
    return render_editorial(hub, "how-to-display-snow-village")


def render_xmas_checklist(hub) -> str:
    return render_editorial(hub, "snow-village-christmas-checklist")


def render_pm_home(hub, moments) -> str:
    series = sorted({p["series"] for p in moments if p.get("series")})
    inner = page_banner(
        "Precious Moments",
        f"The catalog includes {len(moments):,} Precious Moments figurines with item numbers, years, and eBay asking prices when the catalog has them. Snow Village Finder is not affiliated with Enesco or Precious Moments.",
    ) + (
        '<div class="wrap"><ul class="plain">'
        '<li><a href="/precious-moments-series">Series</a></li>'
        '<li><a href="/precious-moments-annual-marks">Annual marks</a></li>'
        '<li><a href="/precious-moments-retired">Retired</a></li>'
        '<li><a href="/precious-moments-worth">Median asking prices</a></li>'
        "</ul>"
        f"<p>{len(series):,} series names are filled in.</p></div>"
    )
    return layout(hub["title"], hub.get("description") or "Precious Moments catalog", "/precious-moments", inner)


def render_pm_series(hub, moments) -> str:
    groups: dict[str, list] = {}
    for piece in moments:
        groups.setdefault(piece.get("series") or "Series not listed", []).append(piece)
    blocks = []
    for name in sorted(groups, key=str.lower):
        items = sorted(groups[name], key=lambda p: p.get("sortName") or "")
        blocks.append(f"<h2>{e(name)}</h2>" + piece_list(items))
    lede = f"{len(groups):,} series in the catalog."
    inner = page_banner(h1_from(hub), lede) + '<div class="wrap content reading">' + "".join(blocks) + "</div>"
    return layout(hub.get("title") or "Precious Moments series", "Precious Moments series in the catalog.", hub["path"], inner)


def render_marks(hub, marks, moments) -> str:
    by_year: dict[str, list] = {}
    for piece in moments:
        year = piece.get("yearIntro")
        if year:
            by_year.setdefault(str(year), []).append(piece)
    rows = []
    for mark in marks:
        count = len(by_year.get(mark["year"], []))
        rows.append(
            f"<tr><td>{e(mark['year'])}</td><td>{e(mark['mark'])}</td><td>{e(mark['meaning'])}</td><td>{count}</td></tr>"
        )
    lede = "The annual mark identifies the production year of a figurine. Pieces made before the Triangle mark of 1981 are generally unmarked."
    inner = page_banner("Precious Moments annual marks", lede) + f"""
<div class="wrap content reading">
<p>The same mark name can appear in more than one year, so the symbol and the year go together.</p>
<div class="scroll"><table>
  <thead><tr><th>Year</th><th>Mark</th><th>Meaning</th><th>Figurines introduced that year in the catalog</th></tr></thead>
  <tbody>{''.join(rows)}</tbody>
</table></div>
</div>
"""
    return layout(hub.get("title") or "Annual marks", hub.get("description") or lede, hub["path"], inner)


def render_pieces_index(hub, pieces) -> str:
    items = sorted(pieces, key=lambda p: p.get("sortName") or "")
    lede = hub.get("description") or "Every Department 56 village piece in the catalog."
    inner = page_banner(h1_from(hub), lede) + '<div class="wrap content listing">' + piece_list(items, cards=False) + "</div>"
    return layout(hub["title"], lede, "/pieces", inner)


CSS = """
:root { --bg:#EFE2C8; --paper:#FBF6EC; --header:#F6EDD8; --navy:#1F2A44; --ink:#1F2A44; --gold:#9E7B40; --burgundy:#6A2425; --cream:#F7ECD8; }
* { box-sizing:border-box; }
body { margin:0; background:var(--bg); color:var(--ink); font-family:Inter,system-ui,sans-serif; line-height:1.5; padding-bottom:72px; }
a { color:var(--burgundy); }
img { max-width:100%; }
.preview { margin:0; padding:8px 16px; background:var(--burgundy); color:var(--cream); text-align:center; font-size:.9rem; }
.site-header { display:flex; align-items:center; gap:22px; padding:10px 22px; background:var(--header); border-bottom:1px solid rgba(158,123,64,.28); position:sticky; top:0; z-index:30; }
.logo img { height:42px; width:auto; display:block; }
.nav { display:flex; align-items:center; gap:18px; margin-left:auto; flex-wrap:wrap; }
.nav > a, .menu > summary { color:var(--navy); font-weight:500; font-size:15px; text-decoration:none; background:none; border:0; cursor:pointer; list-style:none; padding:10px 0; }
.nav > a[aria-current="page"], .menu > summary[aria-current="page"] { box-shadow:inset 0 -2px 0 var(--burgundy); }
.menu { position:relative; }
.menu > summary::-webkit-details-marker { display:none; }
.menu-panel { position:absolute; right:0; top:100%; min-width:210px; background:#fff; border:1px solid rgba(158,123,64,.45); border-radius:10px; padding:8px; box-shadow:0 8px 24px rgba(31,42,68,.12); display:flex; flex-direction:column; z-index:40; }
.menu-panel a { padding:8px 10px; border-radius:6px; text-decoration:none; color:var(--navy); }
.menu-panel a:hover { background:var(--bg); }
main { margin:0; }
.wrap { max-width:1140px; margin:0 auto; padding:22px 20px 36px; }
.home-hero { position:relative; min-height:560px; display:flex; align-items:center; justify-content:center; text-align:center; color:var(--cream); background:#182C45 url(/assets/hero.jpg) center/cover no-repeat; padding:48px 20px 64px; }
.home-hero::before { content:""; position:absolute; inset:0; background:linear-gradient(180deg, rgba(20,22,34,.72), rgba(30,24,28,.62) 55%, rgba(40,20,20,.78)); }
.home-hero-inner { position:relative; z-index:1; max-width:860px; }
.hero-logo { display:inline-block; width:221px; max-width:70%; margin-bottom:22px; }
.hero-logo img { width:100%; height:auto; }
.home-hero h1 { font-family:Shrikhand,serif; font-weight:400; font-size:30px; line-height:1.2; margin:0 0 14px; color:#F7ECD8; -webkit-text-stroke:1.2px #1F2A44; text-shadow:1px 1px 0 #6A2425, 2px 2px 0 #6A2425, 3px 3px 0 #6A2425, 4px 4px 0 #6A2425, 5px 5px 0 #1F2A44; }
.home-hero p { font-size:1.15rem; color:#F3E6CF; text-shadow:0 1px 6px rgba(0,0,0,.55); margin:0 0 22px; }
.rule { display:flex; align-items:center; justify-content:center; gap:12px; color:#C9A86A; margin:0 auto 16px; }
.rule span { height:1px; width:64px; background:#9E7B40; display:block; }
.hero-actions, .actions { display:flex; flex-wrap:wrap; gap:12px; justify-content:center; align-items:center; }
.btn, .pill { display:inline-flex; align-items:center; justify-content:center; min-height:48px; padding:0 28px; background:#6A2425; color:#F7ECD8; border:1px solid #9E7B40; border-radius:6px; font-weight:600; text-decoration:none; font-family:Inter,sans-serif; }
.btn.ghost { background:transparent; color:#F7ECD8; border:2px solid #F7ECD8; }
.btn.gold { background:#E8D3A8; color:#1F2A44; border:0; border-radius:999px; min-height:42px; }
.pill { min-height:40px; padding:0 16px; border-radius:999px; border:0; font-size:.95rem; }
.pill.ghost { background:#fff; color:var(--navy); border:1px solid #ddd; }
.value-band { background:#EFE2C8; text-align:center; padding:64px 20px 72px; }
.value-band h2, .piece-title, .wrap > h2 { font-family:"Playfair Display",Georgia,serif; font-weight:600; color:var(--navy); }
.value-band h2 { font-size:2rem; margin:0 0 8px; }
.value-band p { margin:0 0 28px; font-size:1.125rem; }
.banner-wrap { background:var(--bg); }
.crumbbar { max-width:1140px; margin:14px auto 0; background:#F8F1E4; border-left:4px solid var(--gold); border-radius:8px; padding:10px 14px; color:#6A2425; }
.crumbbar a { color:#6A2425; text-decoration:none; font-weight:600; }
.banner { position:relative; overflow:hidden; background:#182C45; color:#F7ECD8; padding:36px 24px 32px; margin-top:14px; }
.banner::after { content:""; position:absolute; right:8%; top:18%; width:18px; height:18px; background:#F2D38C; clip-path:polygon(50% 0, 61% 35%, 100% 50%, 61% 65%, 50% 100%, 39% 65%, 0 50%, 39% 35%); box-shadow:0 0 24px #F2D38C; }
.banner::before { content:""; position:absolute; inset:0; background-image:radial-gradient(#fff 1px, transparent 1px); background-size:46px 46px; opacity:.35; }
.banner h1, .banner .rule, .banner p, .banner .btn { position:relative; z-index:1; }
.banner h1 { font-family:Shrikhand,serif; font-weight:400; font-size:clamp(2.2rem,5vw,3.4rem); line-height:1.15; margin:0 0 8px; color:#F7ECD8; -webkit-text-stroke:.8px #1F2A44; text-shadow:1px 1px 0 #6A2425, 2px 2px 0 #6A2425, 3px 3px 0 #0F1626; max-width:900px; }
.banner p { max-width:760px; margin:0 0 8px; }
.banner .rule { justify-content:flex-start; }
.search-bar a, .rare-band { display:block; }
.search-bar a { background:#182C45; color:#F7ECD8; text-decoration:none; font-weight:700; border-radius:10px; padding:16px 18px; margin:8px 0 16px; }
.rare-band { background:#182C45; color:#F7ECD8; border-radius:12px; padding:22px 22px 18px; margin:0 0 22px; background-image:radial-gradient(rgba(255,255,255,.7) 1px, transparent 1px); background-size:34px 34px; }
.rare-band h2 { font-family:Shrikhand,serif; font-weight:400; margin:0 0 6px; color:#F7ECD8; }
.rare-band p { margin:0 0 14px; }
.cards, .piece-grid { display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:16px; }
.text-link { font-weight:600; }
.card, .pcard { background:#FBF6EC; border:1px solid #C4A574; border-radius:14px; padding:10px; color:var(--navy); text-decoration:none; }
.card { display:flex; flex-direction:column; }
.card img, .pcard img { width:100%; aspect-ratio:1/1; object-fit:contain; background:#fff; border-radius:8px; }
.card-name, .pcard h3 { font-weight:650; margin:8px 0 2px; font-size:1rem; }
.pcard h3 { font-family:"Playfair Display",Georgia,serif; font-weight:600; }
.pcard h3 a, .card { color:var(--navy); text-decoration:none; }
.card-meta, .pcard p { margin:2px 0; font-size:.92rem; color:#24344d; }
.pcard-actions { display:flex; gap:8px; margin-top:10px; }
.pcard-actions .pill:first-child { flex:1; white-space:nowrap; }
.tag { display:inline-block; margin:6px 6px 0 0; padding:3px 8px; border-radius:6px; font-size:.78rem; font-weight:700; }
.tag.navy { background:#182C45; color:#F7ECD8; }
.tag.gold { background:#F3E6CF; color:#6A2425; border:1px solid var(--gold); text-decoration:none; }
.photo-card { background:#F8F1E4; border-radius:16px; padding:16px; max-width:640px; }
.pic { display:block; width:auto; max-width:100%; max-height:460px; margin:0 auto; background:#fff; object-fit:contain; border-radius:8px; }
.piece-title { font-size:2.4rem; margin:18px 0 8px; }
.lede { font-size:1.05rem; max-width:760px; }
.specs { margin:18px 0; }
.specs div { display:grid; grid-template-columns:220px 1fr; gap:12px; padding:12px 0; border-bottom:1px solid rgba(31,42,68,.15); }
.specs dt { font-weight:700; }
.specs dd { margin:0; }
.note, .cap, .count, .keep { color:#3d4a63; }
.chips { display:flex; flex-wrap:wrap; gap:8px; }
.chip-link { display:inline-block; padding:6px 12px; border-radius:999px; background:var(--paper); border:1.5px solid var(--gold); color:var(--burgundy); font-weight:600; text-decoration:none; }
table { border-collapse:collapse; width:100%; background:#fff; }
th,td { text-align:left; padding:8px; border-bottom:1px solid #e3dccf; vertical-align:top; }
th { background:var(--navy); color:#F7ECD8; }
.search { display:flex; gap:8px; margin:0 0 18px; }
.search input { flex:1; padding:12px 16px; border:0; border-radius:999px; font:inherit; background:#F3E6CF; }
.site-footer { background:var(--header); color:var(--navy); text-align:center; padding:28px 20px 96px; border-top:1px solid rgba(158,123,64,.35); }
.site-footer .logo { display:inline-block; margin-bottom:8px; }
.site-footer a { color:var(--burgundy); margin:0 10px; font-weight:600; text-decoration:none; }
.tagline { font-weight:600; }
.tabbar, .tab-more { display:none; }
.tab-more summary { list-style:none; cursor:pointer; }
.tab-more summary::-webkit-details-marker { display:none; }
.tab-panel { position:fixed; left:12px; right:12px; bottom:72px; background:#fff; border:1px solid rgba(158,123,64,.4); border-radius:12px; padding:8px; text-align:left; box-shadow:0 10px 30px rgba(31,42,68,.18); display:flex; flex-direction:column; }
.tab-panel a { display:block; padding:10px 12px; text-decoration:none; color:var(--navy); font-weight:600; }
.visually-hidden { position:absolute; width:1px; height:1px; overflow:hidden; clip:rect(0 0 0 0); }
@media (min-width:768px) {
  .home-hero h1 { font-size:3rem; line-height:1.1; }
}
@media (max-width:800px) {
  .site-header { display:none; }
  .cards, .piece-grid { grid-template-columns:1fr; }
  .tabbar { display:flex; position:fixed; left:0; right:0; bottom:0; z-index:40; background:#FBF6EC; border-top:1px solid rgba(158,123,64,.35); }
  .tab-more { display:block; flex:1; }
  .tabbar a, .tab-more summary { flex:1; text-align:center; text-decoration:none; color:var(--navy); font-size:.78rem; font-weight:600; padding:8px 0 10px; }
  .tabbar a[aria-current="page"] { color:var(--burgundy); }
  .tabbar .ico { display:block; font-size:1.15rem; line-height:1.2; }
  .specs div { grid-template-columns:1fr; gap:2px; }
  .hero-actions { flex-direction:column; }
  .hero-actions .btn { width:min(100%,360px); }
  .value-band .btn { width:min(100%,360px); }
}
"""


PM_MEDIAN_FILTER = [{
    "op": "AND",
    "exprs": [{"field": "eBay Median Ask", "type": "NUMERIC", "op": "IS_NOT_EMPTY", "value": []}],
}]
RETIRED_2026_GROUPS = (
    ("Original Snow Village", "2026 Village Retirements", frozenset({"Snow Village"})),
    ("North Pole Series", "2026 Village Retirements", frozenset({"North Pole Series"})),
    ("Dickens' Village", "2026 Village Retirements", frozenset({"Dickens' Village"})),
    ("Christmas in the City", "2026 Village Retirements", frozenset({"Christmas in the City"})),
    ("Snow Village Halloween & Harvest", "2026 Halloween & Harvest Village Retirements", None),
)


def priced_moments(moments: list[dict]) -> list[dict]:
    return [piece for piece in moments if piece.get("median") not in (None, "")]


def hub_for_render(hub: dict, moments: list[dict]) -> dict:
    view = hub
    if hub["path"] == "/precious-moments-worth":
        view = {**hub, "conditions": PM_MEDIAN_FILTER}
    if hub["path"] in {"/worth-precious-moments", "/precious-moments-worth"}:
        priced = priced_moments(moments)
        med = statistics.median(float(piece["median"]) for piece in priced) if priced else None
        median_bit = f" (line median {money(med)})" if med is not None else ""
        view = {
            **view,
            "description": (
                f"Precious Moments: {len(priced):,} figurines with a median eBay asking price{median_bit}. "
                "These are asking prices on active listings."
            ),
        }
    return view


def retired_2026_sections(pieces: list[dict]) -> list[tuple[str, list[dict]]]:
    sections = []
    for label, listing, series in RETIRED_2026_GROUPS:
        rows = [
            piece for piece in pieces
            if piece.get("retirementList") == listing and (series is None or piece.get("series") in series)
        ]
        rows.sort(key=lambda piece: piece.get("sortName") or "")
        if rows:
            sections.append((label, rows))
    return sections


def retired_year_unknown(pieces: list[dict]) -> list[dict]:
    rows = [
        piece for piece in pieces
        if piece.get("status") in {"Retired", "Limited Edition"}
        and not piece.get("yearRetired")
        and not piece.get("retiredYear")
    ]
    rows.sort(key=lambda piece: piece.get("sortName") or "")
    return rows


def sections_for_hub(hub: dict, pieces: list[dict], moments: list[dict]) -> list[tuple[str, list[dict]]]:
    if hub["path"] == "/retired-2026":
        return retired_2026_sections(pieces)
    dataset = moments if uses_precious_moments(hub["path"]) else pieces
    fields = PM_FIELDS if dataset is moments else SV_FIELDS
    sections = sections_for(hub, dataset, fields)
    if hub["path"] == "/retired":
        sections = sections + [("Retirement year not listed", retired_year_unknown(pieces))]
    return sections


def section_counts(pieces: list[dict], moments: list[dict], hubs: list[dict]) -> dict[str, int]:
    counts = {}
    for hub in hubs:
        view = hub_for_render(hub, moments)
        sections = sections_for_hub(view, pieces, moments)
        if sections:
            ids = {piece["id"] for _, items in sections for piece in items}
            counts[hub["path"]] = len(ids)
    counts["series:Snow Village"] = sum(1 for piece in pieces if piece.get("series") == "Snow Village")
    return counts


def main() -> None:
    if DIST.exists():
        shutil.rmtree(DIST)
    DIST.mkdir(parents=True)
    (DIST / "assets").mkdir()
    shutil.copy(STATIC / "favicon.ico", DIST / "favicon.ico")
    shutil.copy(STATIC / "favicon-32x32.png", DIST / "favicon-32x32.png")
    shutil.copy(STATIC / "apple-touch-icon.png", DIST / "apple-touch-icon.png")
    shutil.copy(STATIC / "logo.png", DIST / "assets" / "logo.png")
    if (STATIC / "hero.jpg").exists():
        shutil.copy(STATIC / "hero.jpg", DIST / "assets" / "hero.jpg")
    shutil.copy(STATIC / "photo-coming-soon-1x1.png", DIST / "assets" / "photo-coming-soon-1x1.png")
    shutil.copy(STATIC / "photo-coming-soon-16x9.png", DIST / "assets" / "photo-coming-soon-16x9.png")
    (DIST / "assets" / "site.css").write_text(CSS)
    if NOINDEX:
        (DIST / "robots.txt").write_text("User-agent: *\nDisallow: /\n")
        (DIST / "_headers").write_text("/*\n  X-Robots-Tag: noindex, nofollow, noarchive\n")
    else:
        (DIST / "robots.txt").write_text("User-agent: *\nAllow: /\n\nSitemap: https://www.snowvillagefinder.com/sitemap.xml\n")
        (DIST / "_headers").write_text("")
    if (STATIC / "homepage").is_dir():
        shutil.copytree(STATIC / "homepage", DIST / "homepage", dirs_exist_ok=True)

    catalog = load_json("catalog.json")
    pm = load_json("precious-moments.json")
    hubs = load_json("hubs.json")
    faqs = load_json("faq.json")
    marks = load_json("annual-marks.json")
    collections = load_json("collections.json")
    guide_rows = load_json("value-guide.json")
    guide_by_id = {row["recordId"]: row["url"] for row in guide_rows}
    pieces = [norm_sv(raw) for raw in catalog["pieces"]]
    moments = [norm_pm(raw) for raw in pm["pieces"] if not junk_pm(raw)]
    urls = live_paths()
    assign_paths(pieces, moments, urls)
    for piece in pieces:
        if not piece.get("valueGuide"):
            piece["valueGuide"] = guide_by_id.get(piece["id"], "")

    written: dict[str, str] = {}
    for piece in pieces:
        write_page(piece["path"], render_piece(piece, guide_by_id), written)
    for piece in moments:
        write_page(piece["path"], render_piece(piece, guide_by_id), written)

    hub_by_path = {hub["path"]: hub for hub in hubs}
    counts = section_counts(pieces, moments, hubs)
    rare = sorted((p for p in pieces if p["rareToday"]), key=lambda p: (-(p.get("median") or -1), p["sortName"]))

    specials = {
        "/",
        "/pieces",
        "/search",
        "/collections",
        "/about",
        "/faq",
        "/privacy",
        "/feedback",
        "/checklists",
        "/checklist-halloween",
        "/checklist-snow-village-1976-1989",
        "/checklist-snow-village-1985",
        "/snow-village-value-guide",
        "/snow-village-history",
        "/how-to-display-snow-village",
        "/snow-village-christmas-checklist",
        "/precious-moments",
        "/precious-moments-series",
        "/precious-moments-annual-marks",
    }

    write_page("/", render_home(pieces, moments, rare, counts, collections), written)
    write_page("/search", render_search(pieces, moments), written)
    write_page("/collections", render_collections(hub_by_path["/collections"], counts, collections), written)
    write_page("/about", render_about(hub_by_path["/about"], pieces, moments), written)
    write_page("/faq", render_faq(hub_by_path["/faq"], faqs), written)
    write_page("/privacy", render_privacy(hub_by_path["/privacy"]), written)
    write_page("/feedback", render_feedback(hub_by_path["/feedback"]), written)
    write_page("/checklists", render_checklists(hub_by_path.get("/checklists") or {"title": "Checklists", "path": "/checklists"}), written)
    write_page("/pieces", render_pieces_index(hub_by_path["/pieces"], pieces), written)
    write_page("/snow-village-value-guide", render_value_guide(hub_by_path["/snow-village-value-guide"], pieces, guide_by_id), written)
    write_page("/snow-village-history", render_history(hub_by_path["/snow-village-history"], pieces), written)
    write_page("/how-to-display-snow-village", render_howto(hub_by_path["/how-to-display-snow-village"]), written)
    write_page("/snow-village-christmas-checklist", render_xmas_checklist(hub_by_path["/snow-village-christmas-checklist"]), written)
    write_page("/precious-moments", render_pm_home(hub_by_path["/precious-moments"], moments), written)
    write_page("/precious-moments-series", render_pm_series(hub_by_path["/precious-moments-series"], moments), written)
    write_page("/precious-moments-annual-marks", render_marks(hub_by_path["/precious-moments-annual-marks"], marks, moments), written)

    halloween = [p for p in pieces if p.get("series") == "Snow Village Halloween"]
    sv_1976 = [p for p in pieces if p.get("series") == "Snow Village" and (year_num(p.get("yearIntro")) or 9999) <= 1989 and (year_num(p.get("yearIntro")) or 0) >= 1976]
    sv_1985 = [p for p in pieces if p.get("series") == "Snow Village" and p.get("yearIntro") == "1985"]
    write_page(
        "/checklist-halloween",
        render_checklist_pieces(hub_by_path["/checklist-halloween"], halloween, "https://guide.snowvillagefinder.com/checklists/halloween.html"),
        written,
    )
    write_page(
        "/checklist-snow-village-1976-1989",
        render_checklist_pieces(
            hub_by_path["/checklist-snow-village-1976-1989"],
            sv_1976,
            "https://guide.snowvillagefinder.com/checklists/snow-village-1976-1989.html",
        ),
        written,
    )
    write_page(
        "/checklist-snow-village-1985",
        render_checklist_pieces(
            hub_by_path["/checklist-snow-village-1985"],
            sv_1985,
            "https://guide.snowvillagefinder.com/checklists/snow-village-1985.html",
        ),
        written,
    )

    for hub in hubs:
        if hub["path"] in specials:
            continue
        view = hub_for_render(hub, moments)
        sections = sections_for_hub(view, pieces, moments)
        write_page(hub["path"], render_list_page(view, sections), written)

    write_page(
        "/404",
        layout(
            "Page not found",
            "That page could not be found.",
            "/404",
            '<section class="winter"><div class="wrap"><h1>Page not found</h1><p>That page could not be found.</p><p><a href="/">Home</a></p></div></section>',
        ),
        written,
    )

    live = set(urls)
    generated = set(written) - {"/404"}
    write_sitemap(generated)
    gaps = sorted(live - generated)
    extras = sorted(generated - live)
    lines = [
        "# URL parity",
        "",
        f"Live sitemap crawled 2026-12-15 from https://www.snowvillagefinder.com/sitemap.xml (sitemap1.xml–sitemap4.xml).",
        "",
        f"- Live URLs: {len(live):,}",
        f"- Generated pages (excluding the preview 404): {len(generated):,}",
        f"- Live URLs with a generated page: {len(live & generated):,}",
        f"- Gaps (in the live sitemap, no generated page): {len(gaps):,}",
        f"- Extra generated pages (in the catalog snapshot, not in the live sitemap): {len(extras):,}",
        "",
        "Piece and Precious Moments paths use the live sitemap slug and Airtable record id, not a freshly invented slug.",
        "Canonical tags point at https://www.snowvillagefinder.com. "
        + (
            "Every preview page is `noindex, nofollow`."
            if NOINDEX
            else "Pages are indexable (`index, follow`) and robots.txt allows crawling."
        ),
        "",
    ]
    if gaps:
        lines.append("## Gaps")
        lines.append("")
        lines.extend(f"- `{path}`" for path in gaps[:200])
        if len(gaps) > 200:
            lines.append(f"- … {len(gaps) - 200} more")
    else:
        lines.append("Every live sitemap URL has a generated page.")
    lines.append("")
    lines.append(f"Department 56 records in the snapshot: {len(pieces):,}. Precious Moments records: {len(moments):,}.")
    lines.append(f"Value-guide links available: {sum(1 for p in pieces if p.get('valueGuide')):,}.")
    (ROOT / "PARITY.md").write_text("\n".join(lines) + "\n")

    doctor_path = DIST / "piece-details/doctor-s-house-51438/r/rec7RJsAL5ubJv88I.html"
    doctor = doctor_path.read_text()
    assert 'rel="canonical" href="https://www.snowvillagefinder.com/piece-details/doctor-s-house-51438/r/rec7RJsAL5ubJv88I"' in doctor
    assert 'rel="sponsored nofollow noopener"' in doctor
    assert "campid=5339226795" in doctor
    assert "customid=svf" in doctor
    assert "G-T9VVFYNX2K" in doctor
    assert "Check current eBay prices" in doctor
    assert "median eBay asking price" in doctor
    assert "sold prices" not in doctor.lower()
    assert (DIST / "piece-details/christmas-carol-cemetery-set-of-3-6000601/r/recK2mNNGZKTQJFQK.html").exists()
    assert not (DIST / "vercel.json").exists()
    assert not any(path == "/values" or path.startswith("/values/") for path in written)
    headers = (DIST / "_headers").read_text()
    robots_txt = (DIST / "robots.txt").read_text()
    if NOINDEX:
        assert 'name="robots" content="noindex, nofollow, noarchive"' in doctor
        assert "Disallow: /" in robots_txt
        assert "noarchive" in headers
        assert "Preview by Red Clay Local" in doctor
    else:
        assert "noindex" not in doctor.lower()
        assert "noindex" not in headers.lower()
        assert robots_txt == "User-agent: *\nAllow: /\n\nSitemap: https://www.snowvillagefinder.com/sitemap.xml\n"
        sitemap = (DIST / "sitemap.xml").read_text()
        assert sitemap.startswith("<?xml")
        assert "<urlset" in sitemap
        assert "https://www.snowvillagefinder.com/" in sitemap
        assert "https://www.snowvillagefinder.com/pieces" in sitemap
        assert "https://www.snowvillagefinder.com/pieces/" not in sitemap
        assert "Built by Red Clay Local" in doctor
        assert "Preview by Red Clay Local" not in doctor
        for page in DIST.rglob("*.html"):
            text = page.read_text(errors="replace").lower()
            if "noindex" in text:
                raise SystemExit(f"noindex leaked into {page}")
    if gaps:
        raise SystemExit(f"{len(gaps)} live URLs were not generated. See www/PARITY.md")
    osv = [p for p in pieces if p.get("series") == "Snow Village"]
    assert len(osv) == 1246
    osv_file = DIST / "original-snow-village.html"
    assert osv_file.is_file() and not (DIST / "original-snow-village").exists()
    osv_html = osv_file.read_text()
    assert osv_html.count('class="pcard"') == 1246
    assert "1,246 pieces" in osv_html
    assert "<title>Original Snow Village Pieces (1976–2026) | Snow Village Finder</title>" in osv_html
    linked = set(re.findall(r'href="(/piece-details/[^"]+)"', osv_html))
    assert linked == {p["path"] for p in osv}
    assert not any(p["path"] in linked and p.get("series") != "Snow Village" for p in pieces)
    for series_name in ("Dickens' Village", "North Pole Series", "Christmas in the City", "Snow Village Halloween"):
        foreign = {p["path"] for p in pieces if p.get("series") == series_name}
        assert not (linked & foreign)
    sitemap = (DIST / "sitemap.xml").read_text()
    assert "https://www.snowvillagefinder.com/original-snow-village</loc>" in sitemap
    assert "https://www.snowvillagefinder.com/original-snow-village/" not in sitemap
    home = (DIST / "index.html").read_text()
    for icon in ("favicon.ico", "favicon-32x32.png", "apple-touch-icon.png"):
        assert (DIST / icon).is_file(), icon
    assert '<link rel="icon" href="/favicon.ico?v=2" sizes="any">' in home
    assert '<link rel="icon" type="image/png" sizes="32x32" href="/favicon-32x32.png?v=2">' in home
    assert '<link rel="apple-touch-icon" sizes="180x180" href="/apple-touch-icon.png?v=2">' in home
    assert '<link rel="icon" href="/homepage/finder.webp">' not in home
    assert 'href="/original-snow-village"><img src="/homepage/0-11.webp"' in home
    assert 'href="/pieces">Department 56</a>' in home
    collections_html = (DIST / "collections.html").read_text()
    card = re.search(
        r'<a class="card" href="([^"]+)"[^>]*>.*?card-name">Snow Village</span><span class="card-meta">([^<]+)',
        collections_html,
    )
    assert card and card.group(1) == "/original-snow-village" and card.group(2).startswith("1,246 pieces")
    pieces_html = (DIST / "pieces.html").read_text()
    assert "10,386 pieces" in pieces_html
    assert "Browse Every Department 56 Village Piece" in pieces_html
    sample = (DIST / (osv[0]["path"].strip("/") + ".html")).read_text()
    assert 'href="/original-snow-village"' in sample
    dickens = next(p for p in pieces if p.get("series") == "Dickens' Village")
    dickens_html = (DIST / (dickens["path"].strip("/") + ".html")).read_text()
    assert 'href="/dickens-village"' in dickens_html
    assert 'href="/original-snow-village"' not in dickens_html
    series_crumbs = [p for p in pieces if p["linePage"].startswith("/search?line=")]
    assert len(series_crumbs) == 271
    unsorted = [p for p in pieces if p.get("series") == "Unsorted"]
    assert len(unsorted) == 9
    assert all(p["crumb"] == "All pieces" and p["lineLabel"] == "All pieces" and p["linePage"] == "/pieces" for p in unsorted)
    unsorted_html = (DIST / (unsorted[0]["path"].strip("/") + ".html")).read_text()
    assert '<a href="/pieces">All pieces</a>' in unsorted_html
    assert '<a class="tag gold" href="/pieces">All pieces</a>' in unsorted_html
    merry = next(p for p in pieces if p.get("series") == "Merry Makers")
    assert merry["linePage"] == "/search?line=Merry+Makers"
    merry_html = (DIST / (merry["path"].strip("/") + ".html")).read_text()
    assert 'href="/search?line=Merry+Makers"' in merry_html
    priced = priced_moments(moments)
    assert len(priced) == 1540
    for worth_path in ("/worth-precious-moments", "/precious-moments-worth"):
        worth_html = (DIST / (worth_path.strip("/") + ".html")).read_text()
        worth_links = set(re.findall(r'href="(/precious-moments-details/[^"]+)"', worth_html))
        assert worth_links == {p["path"] for p in priced}
        assert "/piece-details/" not in worth_html
        assert "No catalog filter is published" not in worth_html
        assert 'href="/precious-moments" aria-current="page"' in worth_html
        assert "These are asking prices on active listings." in worth_html
    groups = retired_2026_sections(pieces)
    assert [label for label, _items in groups] == [
        "Original Snow Village",
        "North Pole Series",
        "Dickens' Village",
        "Christmas in the City",
        "Snow Village Halloween & Harvest",
    ]
    retired_2026_ids = [piece["id"] for _label, items in groups for piece in items]
    assert len(retired_2026_ids) == 64 and len(set(retired_2026_ids)) == 64
    retired_2026_html = (DIST / "retired-2026.html").read_text()
    assert retired_2026_html.count('class="pcard"') == 64
    for label, _items in groups:
        assert f"<h2>{e(label)}</h2>" in retired_2026_html
    assert "<h2>2026 Village Retirements</h2>" not in retired_2026_html
    stray_2025 = [p for p in pieces if p.get("series") == "Snow Village" and p.get("yearRetired") == "2025" and not p.get("retirementList")]
    assert len(stray_2025) == 12
    assert not any(p["path"] in retired_2026_html for p in stray_2025)
    unknown = retired_year_unknown(pieces)
    assert len(unknown) == 218
    retired_html = (DIST / "retired.html").read_text()
    assert "<h2>Retirement year not listed</h2>" in retired_html
    assert all(piece["path"] in retired_html for piece in unknown)
    known_ids = {piece["id"] for label, items in sections_for_hub(hub_by_path["/retired"], pieces, moments) if label != "Retirement year not listed" for piece in items}
    assert not (known_ids & {piece["id"] for piece in unknown})
    search_html = (DIST / "search.html").read_text()
    assert 'href="/search?line=Snow+Village"' in search_html
    assert 'href="/search?line=Precious+Moments"' in search_html
    assert 'href="/search?q=' not in search_html
    assert 'class="piece-grid catalog-results"' in search_html
    assert "Showing " in search_html
    assert "function norm(s)" in search_html
    assert "{worth}" not in doctor
    worth_hits = [str(page.relative_to(DIST)) for page in DIST.rglob("*.html") if "{worth}" in page.read_text(errors="ignore")]
    assert not worth_hits, worth_hits[:5]
    bare = []
    for page in DIST.glob("*.html"):
        if page.name == "index.html":
            continue
        text = page.read_text(errors="ignore")
        main = text.split("<main", 1)[-1].split("</main>", 1)[0]
        if 'class="wrap' not in main:
            bare.append(page.name)
    assert not bare, bare
    for name in (
        "about.html",
        "faq.html",
        "checklists.html",
        "checklist-halloween.html",
        "checklist-snow-village-1976-1989.html",
        "checklist-snow-village-1985.html",
        "precious-moments-annual-marks.html",
        "precious-moments-series.html",
    ):
        text = (DIST / name).read_text()
        assert 'class="winter"' in text and 'class="wrap content' in text, name
    az = (DIST / "a-z-index-a-f.html").read_text()
    assert 'class="az-nav"' in az
    assert 'href="/a-z-index-a-f" aria-current="page"' in az
    assert 'href="/a-z-index-g-m"' in az and 'href="/a-z-index-t-z"' in az
    grammar = re.compile(r"\b1 pieces\b")
    grammar_hits = [str(page.relative_to(DIST)) for page in DIST.rglob("*.html") if grammar.search(page.read_text(errors="ignore"))]
    assert not grammar_hits, grammar_hits[:8]
    lone_range = re.compile(r"Asking range: \$[0-9][0-9,]*(?:\.\d+)?(?![0-9,.]|–)")
    lone_spec = re.compile(r"Asking range</dt><dd>\$[0-9][0-9,]*(?:\.\d+)?</dd>")
    range_hits = []
    for page in DIST.rglob("*.html"):
        text = page.read_text(errors="ignore")
        if lone_range.search(text) or lone_spec.search(text):
            range_hits.append(str(page.relative_to(DIST)))
            if len(range_hits) >= 8:
                break
    assert not range_hits, range_hits
    harley = next(p for p in pieces if p.get("sku") == "4035585")
    harley_html = (DIST / (harley["path"].strip("/") + ".html")).read_text()
    assert "Asking price: $29" in harley_html or "Asking price</dt><dd>$29</dd>" in harley_html
    assert "Asking range: $29" not in harley_html
    search_rows = json.loads((DIST / "assets" / "search.json").read_text())
    assert len(search_rows) == len(pieces) + len(moments)
    for piece, row in zip(pieces + moments, search_rows):
        assert row[5] == search_price(piece)
        assert row[6] == search_photo(piece)
        assert "cdn.shopify.com" not in row[6]
        assert "shopify" not in row[6]
    winter = [row for piece, row in zip(pieces, search_rows) if piece.get("series") == "Winter Silhouette"]
    assert len(winter) == 40 and all(row[6] for row in winter)
    assert any(row[5] for row in search_rows)
    assert any(not row[5] for row in search_rows)
    home_css = (DIST / "homepage" / "style.css").read_text()
    assert ".skip,.visually-hidden" in home_css
    assert "z-index:20" in home_css and "z-index:10" in home_css
    print(f"wrote {len(written):,} pages, 0 sitemap gaps, {len(extras):,} extra catalog pages")


def write_sitemap(paths: set[str]) -> None:
    locs = []
    for path in sorted(paths):
        if path == "/404":
            continue
        loc = "https://www.snowvillagefinder.com/" if path == "/" else "https://www.snowvillagefinder.com" + path
        locs.append(f"  <url><loc>{escape(loc)}</loc></url>")
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + "\n".join(locs)
        + "\n</urlset>\n"
    )
    (DIST / "sitemap.xml").write_text(xml)


if __name__ == "__main__":
    main()
