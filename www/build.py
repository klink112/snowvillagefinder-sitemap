#!/usr/bin/env python3
"""Build the noindex Snow Village Finder preview.

Reads only files under www/. Writes www/dist/. Does not modify the guide
site, Airtable, DNS, or www.snowvillagefinder.com.

Every page gets a robots noindex meta tag. Canonical URLs point at the live
www paths so a leaked preview cannot become a second indexed copy.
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


def fmt_date(iso: str | None) -> str | None:
    if not iso:
        return None
    dt = datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(
        ZoneInfo("America/New_York")
    )
    return dt.strftime("%b %-d, %Y")


def e(value) -> str:
    return escape("" if value is None else str(value), quote=True)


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


def affiliate(url: str | None, fallback: str) -> str:
    if url and "campid=5339226795" in url:
        return url
    return fallback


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
        "lineLabel": raw.get("Line Label") or raw.get("Series") or "",
        "linePage": raw.get("Line Page URL") or "/pieces",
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
        "crumb": raw.get("Crumb Label") or raw.get("Line Label") or raw.get("Series") or "Catalog",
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
    rel = "index.html" if path == "/" else path.strip("/") + "/index.html"
    dest = DIST / rel
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(html)
    written[path] = rel


def canonical(path: str) -> str:
    return WWW + "/" if path == "/" else WWW + path


def shell(title: str, description: str, path: str, body: str, json_ld: list | None = None) -> str:
    ld = ""
    if json_ld:
        payload = json.dumps(json_ld, ensure_ascii=False).replace("<", "\\u003c")
        ld = f'<script type="application/ld+json">{payload}</script>'
    desc = re.sub(r"\s+", " ", description).strip()
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(title)}</title>
<meta name="description" content="{e(desc)}">
<meta name="robots" content="noindex, nofollow">
<link rel="canonical" href="{e(canonical(path))}">
<link rel="icon" href="/favicon.ico">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;600;700&amp;family=Shrikhand&amp;display=swap" rel="stylesheet">
<link rel="stylesheet" href="/assets/site.css">
{ld}
</head>
<body>
<p class="preview">Preview for review only. This is not the live site, and search engines are asked not to index it.</p>
<header class="site-header">
  <a class="logo" href="/"><img src="/assets/logo.png" alt="Snow Village Finder"></a>
  <nav class="nav" aria-label="Primary">
    <a href="/pieces">Pieces</a>
    <a href="/collections">Collections</a>
    <a href="/retired">Retirements</a>
    <a href="/snow-village-value-guide">Value Guide</a>
    <a href="/precious-moments">Precious Moments</a>
    <a href="/search">Search</a>
  </nav>
</header>
{body}
<footer class="site-footer">
  <nav aria-label="Footer">
    <a href="/about">About</a>
    <a href="/faq">FAQ</a>
    <a href="/feedback">Feedback</a>
    <a href="/privacy">Privacy</a>
    <a href="/checklists">Checklists</a>
    <a href="{GUIDE_VALUES}">Value Guide</a>
  </nav>
  <p>© 2026 Snow Village Finder. Snow Village Finder is an independent collector site and is not affiliated with Department 56 or Enesco. As an eBay Partner, we may earn a commission from qualifying purchases.</p>
</footer>
</body>
</html>
"""


def layout(title, description, path, inner, json_ld=None) -> str:
    body = f'<main>\n{inner}\n</main>'
    return shell(title, description, path, body, json_ld)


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
            f"with a {median} median ask{when}. These are asking prices on active listings, not sales."
        )
    if span:
        return (
            f"The catalog has no median eBay asking price for {name}{sku}. "
            f"Active asking prices on file run {span}{count}{when}. These are asking prices, not sales."
        )
    if median:
        return (
            f"The median eBay asking price for {name}{sku} is {median}{count}{when}. "
            "This is an asking price on active listings, not a sale."
        )
    return (
        f"No current eBay asking prices are on file for {name}{sku}. "
        "Check eBay for active listings. Prices there are asking prices, not sales."
    )


def meta_description(piece: dict) -> str:
    sentence = asking_sentence(piece)
    if len(sentence) <= 180:
        return sentence
    return sentence[:177].rsplit(" ", 1)[0] + "…"


def ebay_buttons(piece: dict) -> str:
    customid = "pmf" if piece["kind"] == "pm" else "svf"
    query = piece["sku"] or piece["name"]
    if piece["kind"] == "sv" and piece.get("sku"):
        query = f"Department 56 {piece['sku']}"
    elif piece["kind"] == "pm" and piece.get("sku"):
        query = f"Precious Moments {piece['sku']}"
    ask = affiliate(piece.get("ebayLink"), epn_search(query, customid))
    sold = affiliate(piece.get("ebaySoldLink"), epn_sold(query, customid))
    return (
        f'<p class="actions"><a class="btn" href="{href_attr(ask)}" {REL} target="_blank">'
        "Check current eBay prices</a>"
        f'<a class="btn alt" href="{href_attr(sold)}" {REL} target="_blank">'
        "See completed eBay listings</a></p>"
    )


def photo_block(piece: dict) -> str:
    alt = piece.get("alt") or f"{piece['name']} {piece.get('sku', '')}".strip()
    if piece.get("photo"):
        cap = piece.get("photoCaption") or "Photo: eBay listing"
        credit = ""
        if piece.get("photoListing"):
            credit = (
                f' <a href="{href_attr(piece["photoListing"])}" {REL} target="_blank">View the eBay listing</a>'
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


def render_piece(piece: dict, guide_by_id: dict) -> str:
    sku = piece.get("sku") or ""
    title = piece.get("seoTitle") or f"{piece['name']} {sku}".strip()
    facts = []
    rows = [
        ("Item number", sku),
        ("Line", piece.get("lineLabel") or piece.get("series")),
        ("Type", piece.get("pieceType")),
        ("Sub-series", piece.get("subseries")),
        ("Introduced", piece.get("yearIntro")),
        ("Retired", piece.get("yearRetired")),
        ("Made", piece.get("made")),
        ("Status", piece.get("statusChip") or piece.get("status")),
        ("Original retail", f"${piece['retail']}" if piece.get("retail") else ""),
        ("Annual mark", piece.get("annualMark")),
    ]
    for label, value in rows:
        if value:
            facts.append(f"<li><strong>{e(label)}:</strong> {e(value)}</li>")
    median = money(piece.get("median"))
    span = money_range(piece.get("low"), piece.get("high"))
    stats = []
    if median:
        stats.append(f"<li><strong>Median asking price:</strong> {e(median)}</li>")
    if span:
        stats.append(f"<li><strong>Asking range:</strong> {e(span)}</li>")
    if piece.get("listings") not in (None, ""):
        stats.append(f"<li><strong>Active listings in the last refresh:</strong> {e(int(piece['listings']))}</li>")
    checked = fmt_date(piece.get("marketUpdated"))
    if checked:
        stats.append(f"<li><strong>Asking prices checked:</strong> {e(checked)}</li>")
    line = piece.get("linePage") or "/pieces"
    crumb = (
        f'<p class="crumb"><a href="/">Home</a> · <a href="{e(line)}">{e(piece.get("crumb") or "Catalog")}</a>'
        f" · {e(piece['name'])}</p>"
    )
    series = ""
    if piece.get("seriesPage") and piece.get("seriesPageLabel"):
        series = (
            f'<p><a href="{e(piece["seriesPage"])}">{e(piece["seriesPageLabel"])}</a></p>'
        )
    desc = f"<p>{e(piece['description'])}</p>" if piece.get("description") else ""
    official = ""
    if piece.get("officialUrl"):
        official = f'<p><a href="{href_attr(piece["officialUrl"])}">Official product page</a></p>'
    inner = f"""
{crumb}
<h1>{e(piece['name'])}{(' ' + e(sku)) if sku else ''}</h1>
<p class="line1">{e(asking_sentence(piece))}</p>
{ebay_buttons(piece)}
{photo_block(piece)}
<h2>About this piece</h2>
{desc}
<ul class="facts">{''.join(facts)}</ul>
{series}
{official}
<h2>eBay asking prices</h2>
<p>{e(asking_sentence(piece))}</p>
<ul class="facts">{''.join(stats)}</ul>
{ebay_buttons(piece)}
{guide_link(piece, guide_by_id)}
<p class="note">Years, item number, and original retail come from the Snow Village Finder catalog. eBay figures are asking prices from active listings, excluding shipping. They are not sold prices. eBay links may earn a commission.</p>
"""
    return layout(title, meta_description(piece), piece["path"], inner, product_ld(piece))


def row(piece: dict) -> str:
    sku = f" <span class='sku'>#{e(piece['sku'])}</span>" if piece.get("sku") else ""
    years = piece.get("made") or "–".join(x for x in (piece.get("yearIntro"), piece.get("yearRetired")) if x)
    year = f" <span class='years'>{e(years)}</span>" if years else ""
    status = f" <span class='chip'>{e(piece.get('statusChip') or piece.get('status'))}</span>" if piece.get("status") or piece.get("statusChip") else ""
    price = ""
    median = money(piece.get("median"))
    if median:
        price = f" <span class='ask'>Median ask {e(median)}</span>"
    elif money_range(piece.get("low"), piece.get("high")):
        price = f" <span class='ask'>Asking {e(money_range(piece.get('low'), piece.get('high')))}</span>"
    return f'<li><a href="{e(piece["path"])}">{e(piece["name"])}</a>{sku}{year}{status}{price}</li>'


def piece_list(items: list[dict], heading: str | None = None) -> str:
    if not items:
        body = "<p>No pieces in the current snapshot match this list.</p>"
    else:
        body = '<ul class="pieces">' + "".join(row(p) for p in items) + "</ul>"
    if heading:
        return f"<h2>{e(heading)}</h2><p>{len(items):,} pieces.</p>{body}"
    return f"<p>{len(items):,} pieces.</p>{body}"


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


def h1_from(hub: dict) -> str:
    title = hub.get("title") or hub["path"]
    return re.sub(r"\s+\|\s+Snow Village Finder\s*$", "", title).strip() or title


def render_list_page(hub: dict, sections: list[tuple[str, list[dict]]]) -> str:
    title = hub.get("title") or h1_from(hub)
    desc = hub.get("description") or f"{h1_from(hub)}. eBay figures on these pages are asking prices, not sales."
    if re.search(r"\bsold price", desc, re.I):
        desc = re.sub(r"sold[- ]price[s]?", "asking prices", desc, flags=re.I)
    blocks = []
    if len(sections) == 1:
        label, items = sections[0]
        blocks.append(piece_list(items))
    else:
        for label, items in sections:
            blocks.append(piece_list(items, label))
    if not blocks:
        blocks.append("<p>No catalog filter is published for this page in the current snapshot.</p>")
    inner = f"<h1>{e(h1_from(hub))}</h1><p>{e(desc)}</p>" + "".join(blocks)
    return layout(title, desc, hub["path"], inner)


def card_grid(groups: list[dict], counts: dict[str, int]) -> str:
    html = []
    for group in groups:
        cards = []
        for item in group["items"]:
            count = counts.get(item["href"])
            if item.get("name") == "Snow Village" and item.get("href") == "/pieces":
                count = counts.get("series:Snow Village", count)
            count_bit = f"{count:,} pieces" if count is not None else "Open"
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
        '<p class="note">Prices in these lists are eBay asking prices from active listings, not sales.</p>'
    )


def median_of(values: list[float]) -> float | None:
    if not values:
        return None
    return statistics.median(values)


def render_home(pieces, moments, rare, counts, collections) -> str:
    n_lines = len({p["series"] for p in pieces if p.get("series")})
    intro = (
        f"Snow Village Finder is a free catalog of Department 56 village pieces. "
        f"This snapshot has {len(pieces):,} Department 56 pieces across {n_lines} series values "
        f"and {len(moments):,} Precious Moments figurines."
    )
    rare_html = piece_list(rare[:12], "Rare finds") if rare else ""
    inner = f"""
<section class="hero">
  <h1>Snow Village Finder</h1>
  <p>{e(intro)} Pick a line to see every piece, its years, and eBay asking prices, or search them all at once.</p>
  <form class="search" action="/search" method="get">
    <label class="visually-hidden" for="q">Search pieces</label>
    <input id="q" name="q" type="search" placeholder="Search by name or item number">
    <button class="btn" type="submit">Search every piece</button>
  </form>
</section>
{card_grid(collections["lineGroups"], counts)}
{theme_links()}
{rare_html}
"""
    return layout(
        "Snow Village Finder – Free Department 56 Village Catalog & Price Guide",
        intro + " eBay prices shown are asking prices, not sales.",
        "/",
        inner,
    )


def render_collections(hub, counts, collections) -> str:
    inner = (
        f"<h1>{e(h1_from(hub))}</h1>"
        f"<p>{e(hub.get('description') or 'Pick a Department 56 village to see every piece.')}</p>"
        + card_grid(collections["lineGroups"], counts)
        + "<h2>Snow Village collections</h2>"
        + card_grid([{"label": "Inside Snow Village", "items": collections["snowVillage"]}], counts)
        + "<h2>Snow Village Halloween</h2>"
        + card_grid([{"label": "Halloween groupings", "items": collections["halloween"]}], counts)
        + theme_links()
    )
    return layout(hub["title"], hub.get("description") or h1_from(hub), hub["path"], inner)


def render_search(pieces, moments) -> str:
    index = []
    for piece in pieces + moments:
        index.append([piece["name"], piece.get("sku") or "", piece["path"], piece.get("series") or piece.get("lineLabel") or ""])
    (DIST / "assets").mkdir(parents=True, exist_ok=True)
    (DIST / "assets" / "search.json").write_text(json.dumps(index, ensure_ascii=False, separators=(",", ":")))
    lines = sorted({p["series"] for p in pieces if p.get("series")})
    line_html = "".join(
        f'<li><a href="/search?q={quote_plus(name)}">{e(name)}</a></li>' for name in lines
    )
    inner = """
<h1>Search every piece</h1>
<p>Search Department 56 village pieces and Precious Moments figurines by name or item number. Results link to catalog pages. Prices on those pages are eBay asking prices, not sales.</p>
<form class="search" action="/search" method="get">
  <label class="visually-hidden" for="q">Search</label>
  <input id="q" name="q" type="search" placeholder="Name or item number">
  <button class="btn" type="submit">Search</button>
</form>
<ul id="results" class="pieces"></ul>
<h2>Lines</h2>
<ul class="plain">""" + line_html + """</ul>
<script>
(function () {
  var input = document.getElementById("q");
  var list = document.getElementById("results");
  var data = [];
  function show(items) {
    list.innerHTML = items.slice(0, 80).map(function (row) {
      var sku = row[1] ? " <span class='sku'>#" + row[1].replace(/[&<>]/g, "") + "</span>" : "";
      return "<li><a href='" + row[2] + "'>" + row[0].replace(/[&<>]/g, "") + "</a>" + sku +
        " <span class='years'>" + row[3].replace(/[&<>]/g, "") + "</span></li>";
    }).join("") || "<li>No matches in this snapshot.</li>";
  }
  function apply() {
    var q = (input.value || "").trim().toLowerCase();
    if (!q) { list.innerHTML = ""; return; }
    show(data.filter(function (row) {
      return row[0].toLowerCase().indexOf(q) !== -1 || String(row[1]).toLowerCase().indexOf(q) !== -1;
    }));
  }
  var params = new URLSearchParams(location.search);
  if (params.get("q")) input.value = params.get("q");
  fetch("/assets/search.json").then(function (r) { return r.json(); }).then(function (rows) {
    data = rows;
    apply();
    input.addEventListener("input", apply);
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
    inner = f"""
<h1>About Snow Village Finder</h1>
<p>A free, independent catalog for collectors of Department 56 village pieces. Snow Village Finder covers every Department 56 village line — Dickens' Village, Christmas in the City, North Pole, Alpine, Halloween, the licensed villages and more.</p>
<p>This snapshot lists {len(pieces):,} Department 56 pieces in {lines} series values and {len(moments):,} Precious Moments figurines. Snow Village Finder is not affiliated with or endorsed by Department 56 or Enesco.</p>
<p>eBay buttons use the eBay Partner Network. Prices shown on piece pages are asking prices from active listings, not sales.</p>
<p><a href="/pieces">Browse every piece</a> · <a href="/collections">Collections</a> · <a href="{GUIDE_VALUES}">Value guide</a></p>
"""
    return layout(hub["title"], hub.get("description") or "About Snow Village Finder", "/about", inner)


def render_faq(hub, faqs) -> str:
    blocks = []
    entities = []
    for item in faqs:
        href = item.get("href") or ""
        if href.startswith(WWW):
            href = href[len(WWW):] or "/"
        link = f' <a href="{e(href)}">Related page</a>' if href else ""
        blocks.append(f"<h2>{e(item['q'])}</h2><p>{e(item['a'])}{link}</p>")
        entities.append({
            "@type": "Question",
            "name": item["q"],
            "acceptedAnswer": {"@type": "Answer", "text": item["a"]},
        })
    ld = [{"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": entities}]
    inner = "<h1>Original Snow Village FAQ</h1>" + "".join(blocks)
    inner += '<p class="note">Where an answer mentions completed eBay listings, those are separate from the asking prices this catalog displays.</p>'
    return layout(hub["title"], hub.get("description") or "Snow Village FAQ", "/faq", inner, ld)


def render_privacy(hub) -> str:
    inner = """
<h1>Privacy</h1>
<p>How Snow Village Finder handles your email and links.</p>
<p>Snow Village Finder is a free, independent catalog of Department 56 village pieces. It is not affiliated with Department 56.</p>
<p>On the live site, signing up for the retirement list stores an email address, a first name if one is given, the topics requested, and the page the signup came from. That list is used only to send the updates someone asked for. Those email addresses are not sold.</p>
<p>This preview copy does not run that signup, does not set analytics cookies, and does not ask for an email address. eBay links are affiliate links and are marked sponsored.</p>
<p>Questions about a catalog fact can go through the <a href="https://www.snowvillagefinder.com/feedback">live feedback page</a>. This preview does not store corrections.</p>
"""
    return layout(hub["title"], hub.get("description") or "Privacy Policy", "/privacy", inner)


def render_feedback(hub) -> str:
    inner = """
<h1>Report a correction</h1>
<p>Spot a wrong item number, retirement year, or photo? The live Snow Village Finder feedback form is still the place to send it. This preview does not write to the catalog.</p>
<p><a class="btn" href="https://www.snowvillagefinder.com/feedback">Open the live feedback page</a></p>
"""
    return layout(hub["title"], hub.get("description") or "Report a correction", "/feedback", inner)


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
    inner = (
        "<h1>Printable checklists</h1>"
        "<p>The printable Department 56 checklists stay on the guide site. Catalog lists at the same topics are linked beside them.</p>"
        f"<ul>{''.join(items)}</ul>"
        '<p><a href="https://guide.snowvillagefinder.com/checklists/">All printable checklists</a></p>'
    )
    return layout(hub.get("title") or "Checklists", "Printable Department 56 checklists and catalog lists.", "/checklists", inner)


def year_num(value: str) -> int | None:
    if value and re.fullmatch(r"\d{4}", str(value)):
        return int(value)
    return None


def render_checklist_pieces(hub, items: list[dict], guide_href: str) -> str:
    items = sorted(items, key=lambda p: p.get("sortName") or "")
    inner = (
        f"<h1>{e(h1_from(hub))}</h1>"
        f"<p>{e(hub.get('description') or '')}</p>"
        f'<p><a href="{e(guide_href)}">Open the printable checklist</a></p>'
        + piece_list(items)
    )
    return layout(hub["title"], hub.get("description") or h1_from(hub), hub["path"], inner)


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
    inner = f"""
<h1>What is my Department 56 Snow Village piece worth?</h1>
<p>These figures are eBay <strong>asking</strong> prices on active listings in the catalog snapshot, not sold prices. Shipping is excluded. Condition, the original box, and working lights change what a seller asks.</p>
<p>Original Snow Village pieces with a median ask in this snapshot: {len(snow):,}. The median of those median asks is {e(money(median_of(overall)))}.</p>
<table>
  <thead><tr><th>Introduced</th><th>Pieces with a median ask</th><th>Median of median asks</th><th>Lowest to highest median ask</th></tr></thead>
  <tbody>{''.join(rows)}</tbody>
</table>
<h2>Highest median asks in Original Snow Village</h2>
<ul>{top_html}</ul>
<p>{linked:,} pieces also have a page on the <a href="{GUIDE_VALUES}">Snow Village value guide</a>. Each piece page links to its guide page when one exists.</p>
<p><a href="/worth-snow-village">All Original Snow Village pieces with a median ask</a></p>
"""
    desc = "Original Snow Village eBay asking prices by era. These are asking prices on active listings, not sales."
    return layout(hub.get("title") or "Snow Village value guide", desc, "/snow-village-value-guide", inner)


def render_history(hub, pieces) -> str:
    snow = [p for p in pieces if p.get("series") == "Snow Village"]
    early = [p for p in snow if year_num(p.get("yearIntro")) == 1976]
    inner = f"""
<h1>Snow Village history</h1>
<p>From six little buildings to a village of hundreds. The Original Snow Village started in 1976. This catalog records {len(snow):,} Snow Village pieces, including {len(early):,} with 1976 as the year introduced.</p>
<p>Introduced and retired years on each piece page come from the catalog. A copyright year on the bottom of a piece is not always the year it was introduced.</p>
<p><a href="/pieces">Browse the catalog</a> · <a href="/snow-village-retirements">Snow Village retirements</a> · <a href="/faq">FAQ</a></p>
"""
    return layout(hub["title"], hub.get("description") or "Snow Village history", hub["path"], inner)


def render_howto(hub) -> str:
    inner = """
<h1>How to set up a Department 56 Snow Village display</h1>
<p>Whether you have a few houses on a mantel or a whole town across a table, a bit of planning makes setup easier and keeps your pieces safe for years.</p>
<h2>Before you unbox</h2>
<ul>
  <li>Decide where the display will live, and measure it. Lighted buildings need a little space around the cord.</li>
  <li>Keep original boxes nearby until each piece is placed. The box is part of how collectors judge a piece later.</li>
</ul>
<h2>Layout</h2>
<ul>
  <li>Put taller buildings toward the back and smaller accessories in front so the lights stay visible.</li>
  <li>Leave a path for the cords, and don’t pinch a cord under a building.</li>
</ul>
<h2>Lights and packing away</h2>
<ul>
  <li>Use the bulb or cord the piece was made for, and unplug the display when you leave the house.</li>
  <li>When the season ends, pack buildings back in their sleeves and boxes rather than stacking them loose.</li>
</ul>
<p class="note">This is a short collector checklist, not a Department 56 instruction manual.</p>
<p><a href="/pieces">Find a piece</a> · <a href="/snow-village-christmas-checklist">Christmas setup checklist</a></p>
"""
    return layout(hub["title"], hub.get("description") or h1_from(hub), hub["path"], inner)


def render_xmas_checklist(hub) -> str:
    inner = """
<h1>Christmas setup checklist</h1>
<p>Setting up the village is one of the best parts of the season. Here's a simple checklist to make it go smoothly and keep your pieces safe for years to come.</p>
<ul>
  <li>Clear and measure the table, mantel, or shelf.</li>
  <li>Unbox lighted buildings first and test each cord before you add accessories.</li>
  <li>Place buildings, then people, trees, and vehicles.</li>
  <li>Hide cords along the back edge.</li>
  <li>Keep boxes until the display comes down.</li>
</ul>
<p><a href="/how-to-display-snow-village">Display notes</a> · <a href="/checklists">Printable piece checklists</a></p>
"""
    return layout(hub["title"], hub.get("description") or h1_from(hub), hub["path"], inner)


def render_pm_home(hub, moments) -> str:
    series = sorted({p["series"] for p in moments if p.get("series")})
    inner = (
        "<h1>Precious Moments</h1>"
        f"<p>This snapshot includes {len(moments):,} Precious Moments figurines with item numbers, years, and eBay asking prices when the catalog has them. "
        "Snow Village Finder is not affiliated with Enesco or Precious Moments.</p>"
        "<ul>"
        '<li><a href="/precious-moments-series">Series</a></li>'
        '<li><a href="/precious-moments-annual-marks">Annual marks</a></li>'
        '<li><a href="/precious-moments-retired">Retired</a></li>'
        '<li><a href="/precious-moments-worth">Median asking prices</a></li>'
        "</ul>"
        f"<p>{len(series):,} series names are filled in.</p>"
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
    inner = f"<h1>{e(h1_from(hub))}</h1><p>{len(groups):,} series in this snapshot.</p>" + "".join(blocks)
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
    inner = f"""
<h1>Precious Moments annual marks</h1>
<p>The annual mark identifies the production year of a figurine. Pieces made before the Triangle mark of 1981 are generally unmarked. The same mark name can appear in more than one year, so the symbol and the year go together.</p>
<table>
  <thead><tr><th>Year</th><th>Mark</th><th>Meaning</th><th>Figurines introduced that year in this snapshot</th></tr></thead>
  <tbody>{''.join(rows)}</tbody>
</table>
"""
    return layout(hub.get("title") or "Annual marks", hub.get("description") or "Precious Moments annual marks.", hub["path"], inner)


def render_pieces_index(hub, pieces) -> str:
    items = sorted(pieces, key=lambda p: p.get("sortName") or "")
    inner = f"<h1>{e(h1_from(hub))}</h1><p>{e(hub.get('description') or '')}</p>" + piece_list(items)
    return layout(hub["title"], hub.get("description") or "Every Department 56 piece", "/pieces", inner)


CSS = """
:root { --bg:#F7ECD8; --paper:#FBF8F3; --navy:#1F2A44; --gold:#9E7B40; --burgundy:#6A2425; --ink:#1F2A44; }
* { box-sizing:border-box; }
body { margin:0; background:var(--bg); color:var(--ink); font-family:Inter,system-ui,sans-serif; line-height:1.5; }
a { color:var(--burgundy); }
a:hover { text-decoration:none; }
.preview { margin:0; padding:8px 16px; background:#6A2425; color:#F7ECD8; text-align:center; font-size:.92rem; }
.site-header { display:flex; flex-wrap:wrap; align-items:center; gap:12px 20px; padding:12px 20px; background:var(--navy); }
.logo img { height:46px; width:auto; display:block; }
.nav { display:flex; flex-wrap:wrap; gap:10px 16px; }
.nav a { color:#F7ECD8; font-weight:600; text-decoration:none; }
.nav a:hover { color:#F2D38C; }
main { max-width:1110px; margin:0 auto; padding:28px 20px 48px; }
h1 { font-family:Shrikhand,serif; font-weight:400; font-size:clamp(2rem,4vw,3rem); line-height:1.15; margin:0 0 12px; color:var(--navy); }
h2 { font-family:Shrikhand,serif; font-weight:400; font-size:1.7rem; margin:28px 0 8px; color:var(--navy); }
.hero { background:var(--navy); color:#F7ECD8; margin:-28px -20px 24px; padding:36px 20px 28px; }
.hero h1 { color:#F7ECD8; text-shadow:1px 1px 0 #6A2425, 2px 2px 0 #0F1626; }
.hero p { max-width:720px; }
.line1 { font-size:1.15rem; font-weight:600; }
.crumb,.note,.cap { color:#4a4032; font-size:.92rem; }
.pic { display:block; width:auto; max-width:100%; max-height:460px; height:auto; margin:8px 0; background:#fff; border:1px solid #e3dccf; border-radius:8px; object-fit:contain; }
.btn { display:inline-block; margin:4px 8px 8px 0; padding:12px 16px; background:var(--burgundy); color:#F7ECD8; border:2px solid var(--navy); border-radius:999px; font-weight:700; text-decoration:none; }
.btn.alt { background:#fff; color:var(--navy); }
.actions { margin:8px 0 14px; }
ul.facts, ul.pieces, ul.plain { padding-left:1.15rem; }
ul.pieces li { margin:0 0 6px; }
.sku,.years,.ask { color:#4a4032; font-size:.92rem; }
.chip { display:inline-block; margin-left:4px; padding:0 6px; border:1px solid var(--gold); border-radius:999px; font-size:.8rem; }
.cards { display:grid; grid-template-columns:repeat(auto-fill,minmax(180px,1fr)); gap:12px; }
.card { display:flex; flex-direction:column; background:var(--paper); border:1.5px solid var(--gold); border-radius:10px; padding:8px; text-decoration:none; color:var(--burgundy); min-height:72px; }
.card img { width:100%; aspect-ratio:16/10; object-fit:cover; border-radius:6px; background:#fff; }
.card-name { font-weight:700; margin-top:6px; }
.card-meta { color:var(--ink); font-size:.85rem; font-weight:400; }
.chips { display:flex; flex-wrap:wrap; gap:8px; }
.chip-link { display:inline-block; padding:6px 12px; border-radius:999px; background:var(--paper); border:1.5px solid var(--gold); color:var(--burgundy); font-weight:600; text-decoration:none; }
table { border-collapse:collapse; width:100%; background:#fff; }
th,td { text-align:left; padding:8px; border-bottom:1px solid #e3dccf; vertical-align:top; }
th { background:var(--navy); color:#F7ECD8; }
.search { display:flex; flex-wrap:wrap; gap:8px; margin:12px 0 18px; }
.search input { flex:1 1 220px; padding:12px 14px; border:1.5px solid var(--gold); border-radius:999px; font:inherit; background:#fff; }
.site-footer { background:var(--navy); color:#F7ECD8; padding:22px 20px 32px; }
.site-footer a { color:#F2D38C; margin-right:14px; }
.site-footer p { max-width:1110px; margin:10px auto 0; }
.site-footer nav { max-width:1110px; margin:0 auto; }
.visually-hidden { position:absolute; width:1px; height:1px; overflow:hidden; clip:rect(0 0 0 0); }
"""


def section_counts(pieces: list[dict], hubs: list[dict]) -> dict[str, int]:
    counts = {}
    by_path = {h["path"]: h for h in hubs}
    for hub in hubs:
        if not hub["path"].startswith("/precious"):
            sections = sections_for(hub, pieces, SV_FIELDS)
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
    shutil.copy(ROOT / "vercel.json", DIST / "vercel.json")
    shutil.copy(STATIC / "logo.png", DIST / "assets" / "logo.png")
    shutil.copy(STATIC / "photo-coming-soon-1x1.png", DIST / "assets" / "photo-coming-soon-1x1.png")
    shutil.copy(STATIC / "photo-coming-soon-16x9.png", DIST / "assets" / "photo-coming-soon-16x9.png")
    (DIST / "assets" / "site.css").write_text(CSS)
    (DIST / "robots.txt").write_text("User-agent: *\nDisallow: /\n")
    (DIST / "_headers").write_text("/*\n  X-Robots-Tag: noindex, nofollow\n")

    catalog = load_json("catalog.json")
    pm = load_json("precious-moments.json")
    hubs = load_json("hubs.json")
    faqs = load_json("faq.json")
    marks = load_json("annual-marks.json")
    collections = load_json("collections.json")
    guide_rows = load_json("value-guide.json")
    guide_by_id = {row["recordId"]: row["url"] for row in guide_rows}
    pieces = [norm_sv(raw) for raw in catalog["pieces"]]
    moments = [norm_pm(raw) for raw in pm["pieces"]]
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
    counts = section_counts(pieces, hubs)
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
        dataset = moments if hub["path"].startswith("/precious-moments") else pieces
        fields = PM_FIELDS if dataset is moments else SV_FIELDS
        sections = sections_for(hub, dataset, fields)
        write_page(hub["path"], render_list_page(hub, sections), written)

    write_page(
        "/404",
        layout("Page not found", "That page is not in this preview.", "/404", "<h1>Page not found</h1><p><a href='/'>Home</a></p>"),
        written,
    )
    shutil.copy(DIST / "404" / "index.html", DIST / "404.html")

    live = set(urls)
    generated = set(written) - {"/404"}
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
        "Canonical tags point at https://www.snowvillagefinder.com. Every preview page is `noindex, nofollow`.",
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

    # Self-check a known high-traffic URL and the noindex contract.
    doctor = (DIST / "piece-details/doctor-s-house-51438/r/rec7RJsAL5ubJv88I/index.html").read_text()
    assert 'name="robots" content="noindex, nofollow"' in doctor
    assert 'rel="canonical" href="https://www.snowvillagefinder.com/piece-details/doctor-s-house-51438/r/rec7RJsAL5ubJv88I"' in doctor
    assert 'rel="sponsored nofollow noopener"' in doctor
    assert "Check current eBay prices" in doctor
    assert "asking" in doctor.lower()
    assert "not sales" in doctor.lower()
    assert "median sale" not in doctor.lower()
    assert (DIST / "piece-details/christmas-carol-cemetery-set-of-3-6000601/r/recK2mNNGZKTQJFQK/index.html").exists()
    assert (DIST / "robots.txt").read_text().strip().endswith("Disallow: /")
    if gaps:
        raise SystemExit(f"{len(gaps)} live URLs were not generated. See www/PARITY.md")
    print(f"wrote {len(written):,} pages, 0 sitemap gaps, {len(extras):,} extra catalog pages")


if __name__ == "__main__":
    main()
