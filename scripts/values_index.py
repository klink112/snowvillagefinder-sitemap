#!/usr/bin/env python3
"""Rebuild values/index.html from the committed value pages.

The hub is static HTML plus a short inline script. Every piece link is in
the raw markup. Search matches the piece name or item number in the browser;
it does not call a CDN or a framework. eBay dollars on the page are asking
prices copied from each piece page, never sold prices.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from html import escape, unescape
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GUIDE_ORIGIN = "https://guide.snowvillagefinder.com"
GA_ID = "G-T9VVFYNX2K"
EN = "\u2013"
CATALOG_SEARCH = "https://www.snowvillagefinder.com/search"

LINE_ORDER = (
    "Snow Village",
    "Snow Village Halloween",
    "North Pole Series",
    "Village Accessories",
)

CANON_RE = re.compile(r'<link rel="canonical" href="([^"]+)">')
LDJSON_RE = re.compile(r'<script type="application/ld\+json">(.*?)</script>', re.S)
ABOUT_UL_RE = re.compile(r"<h2>About this piece</h2>.*?<ul>(.*?)</ul>", re.S)
FACT_RE = re.compile(r"<li>([^<:]+):\s*([^<]*)</li>")
EBAY_P_RE = re.compile(r"<h2>eBay prices</h2>\s*<p>(.*?)</p>", re.S)
ASKING_RE = re.compile(
    r"^Current eBay asking prices for .+ run \$([0-9][0-9,]*(?:\.\d+)?)–\$([0-9][0-9,]*(?:\.\d+)?) "
    r"across (\d+) listings, with a \$([0-9][0-9,]*(?:\.\d+)?) median ask \(checked [^)]+\)\. "
    r"These are asking prices, not sold prices;"
)
SOLD_RE = re.compile(
    r"^(?:Recent|Current) eBay sold prices for .+ run \$([0-9][0-9,]*(?:\.\d+)?)–\$([0-9][0-9,]*(?:\.\d+)?) "
    r"across \d+ sales, with a \$([0-9][0-9,]*(?:\.\d+)?) median (?:sale|sold price)"
)

HUB_CSS = """
[hidden]{display:none !important}
body{margin:0;background:#FBF8F3;color:#182C45;font-family:Inter,system-ui,sans-serif}
main{max-width:960px;margin:0 auto;padding:32px 20px 48px}
h1{font-family:"Shrikhand",Inter,system-ui,sans-serif;font-weight:400;font-size:2rem;margin:0 0 8px;line-height:1.2}
h2{font-size:1.2rem;margin:22px 0 8px}
p{line-height:1.5;margin:0 0 10px}
hr{border:0;border-top:2px solid #9E7B40;margin:16px 0}
a{color:#9E7B40;text-decoration:none}
a:hover{text-decoration:underline}
.note{font-size:.92rem;color:#4a5568}
.crumb{font-size:.9rem;margin:0 0 14px}
.finder{display:grid;grid-template-columns:minmax(0,1fr) minmax(16rem,22rem);gap:12px 16px;align-items:end;margin:0 0 12px}
.field label{display:block;font-weight:700;margin:0 0 4px}
.finder input,.finder select{box-sizing:border-box;width:100%;margin:0;padding:12px 14px;border:2px solid #182C45;border-radius:6px;background:#fff;color:#182C45;font:inherit;font-size:17px}
.finder input:focus,.finder select:focus,.lines a:focus-visible,.name:focus-visible{outline:3px solid #9E7B40;outline-offset:2px}
.lines{display:flex;flex-wrap:wrap;gap:8px;margin:0 0 8px}
.lines a{display:inline-flex;align-items:center;min-height:44px;padding:8px 12px;border:1px solid #182C45;border-radius:999px;background:#fff;color:#182C45;font-weight:600;font-size:.9rem;box-sizing:border-box}
.lines a .n{margin-left:6px;font-weight:400;opacity:.8}
.lines a[aria-current="true"]{background:#182C45;color:#FBF8F3}
.lines a[aria-current="true"]:hover{background:#182C45;color:#FBF8F3;text-decoration:none}
.lines a:hover{text-decoration:none;background:#f6f0e6}
.count{font-weight:700;margin:8px 0}
#results{scroll-margin-top:12px}
.empty{margin:0 0 14px;padding:14px 16px;background:#fff;border:1px solid #e3dccf;border-radius:8px}
.cols,.piece{display:grid;grid-template-columns:minmax(0,1.8fr) 6.75rem 7.6rem 7.25rem minmax(8.5rem,1fr);column-gap:12px;align-items:start}
.cols{padding:8px 12px;background:#182C45;color:#FBF8F3;font-weight:600;font-size:.82rem;border-radius:8px 8px 0 0}
.pieces{list-style:none;margin:0;padding:0}
.piece{margin:0;padding:10px 12px;border-bottom:1px solid #e3dccf;background:#fff;font-size:.95rem}
.piece:nth-child(even){background:#FBF8F3}
.piece:hover{background:#f6f0e6}
.name{font-weight:700;overflow-wrap:anywhere}
.lbl{display:none}
.median{display:block;margin-top:2px;font-size:.82rem;font-weight:400;color:#4a5568}
.val{overflow-wrap:anywhere}
@media (max-width:760px){
  main{padding:20px 16px 40px}
  .finder{grid-template-columns:1fr}
  .cols{display:none}
  .piece,.piece:nth-child(even){grid-template-columns:1fr 1fr;gap:6px 12px;margin:0 0 10px;padding:12px;border:1px solid #e3dccf;border-radius:8px;background:#fff}
  .name{grid-column:1 / -1;font-size:1.05rem}
  .lbl{display:block;margin:0 0 1px;font-size:.72rem;font-weight:700;letter-spacing:.04em;text-transform:uppercase;color:#4a5568}
}
""".strip() + "\n"

# Raw string so the JS unicode escapes survive. Links are hidden, never removed.
HUB_JS = r"""
(function () {
  var form = document.getElementById("finder");
  var input = document.getElementById("q");
  var sort = document.getElementById("sort");
  var list = document.getElementById("pieces");
  var countEl = document.getElementById("count");
  var empty = document.getElementById("empty");
  var emptyQ = document.getElementById("empty-q");
  var cols = document.getElementById("cols");
  var rows = Array.prototype.slice.call(list.children);
  var lineLinks = Array.prototype.slice.call(document.querySelectorAll(".lines a"));
  var allowedSort = {name: true, item: true, median: true};
  var line = "";

  function norm(value) {
    return String(value || "")
      .toLowerCase()
      .replace(/\u00bd/g, " 1 2 ")
      .replace(/[^a-z0-9]+/g, " ")
      .replace(/ +/g, " ")
      .trim();
  }

  function itemKey(item) {
    var parts = String(item).split(".");
    var last = parts[parts.length - 1].replace(/[^0-9]/g, "");
    var n = parseInt(last, 10);
    return isNaN(n) ? 0 : n;
  }

  function medianOf(row) {
    var raw = row.getAttribute("data-median");
    if (!raw) return -1;
    var n = parseFloat(raw);
    return isNaN(n) ? -1 : n;
  }

  function knownLine(value) {
    if (!value) return "";
    if (value === "most") return "most";
    for (var i = 0; i < rows.length; i++) {
      if (rows[i].getAttribute("data-line") === value) return value;
    }
    return "";
  }

  function matches(row, needle) {
    if (line === "most") {
      if (row.getAttribute("data-top") !== "1") return false;
    } else if (line && row.getAttribute("data-line") !== line) {
      return false;
    }
    if (!needle) return true;
    var name = norm(row.getAttribute("data-name"));
    var item = norm(row.getAttribute("data-item"));
    return name.indexOf(needle) !== -1 || item.indexOf(needle) !== -1;
  }

  function compare(a, b) {
    var mode = sort.value;
    if (mode === "item") {
      var delta = itemKey(a.getAttribute("data-item")) - itemKey(b.getAttribute("data-item"));
      if (delta) return delta;
    } else if (mode === "median") {
      var am = medianOf(a);
      var bm = medianOf(b);
      var aMissing = am < 0;
      var bMissing = bm < 0;
      if (aMissing !== bMissing) return aMissing ? 1 : -1;
      if (am !== bm) return bm - am;
    }
    var an = a.getAttribute("data-name");
    var bn = b.getAttribute("data-name");
    if (an < bn) return -1;
    if (an > bn) return 1;
    var ai = a.getAttribute("data-item");
    var bi = b.getAttribute("data-item");
    if (ai < bi) return -1;
    if (ai > bi) return 1;
    return 0;
  }

  function readParams() {
    return new URLSearchParams(window.location.search);
  }

  function applyUrl() {
    var params = readParams();
    input.value = params.get("q") || "";
    var requested = params.get("sort") || "name";
    sort.value = allowedSort[requested] ? requested : "name";
    line = knownLine(params.get("line") || "");
  }

  function syncUrl() {
    var url = new URL(window.location.href);
    var q = input.value.trim();
    if (q) url.searchParams.set("q", q);
    else url.searchParams.delete("q");
    if (sort.value && sort.value !== "name") url.searchParams.set("sort", sort.value);
    else url.searchParams.delete("sort");
    if (line) url.searchParams.set("line", line);
    else url.searchParams.delete("line");
    var next = url.pathname + url.search + url.hash;
    var current = window.location.pathname + window.location.search + window.location.hash;
    if (next !== current) window.history.replaceState(null, "", next);
  }

  function paintLines() {
    for (var i = 0; i < lineLinks.length; i++) {
      var selected = (lineLinks[i].getAttribute("data-line") || "") === line;
      if (selected) lineLinks[i].setAttribute("aria-current", "true");
      else lineLinks[i].removeAttribute("aria-current");
    }
  }

  function apply(writeUrl) {
    var needle = norm(input.value);
    var shown = 0;
    for (var i = 0; i < rows.length; i++) {
      var ok = matches(rows[i], needle);
      rows[i].hidden = !ok;
      if (ok) shown += 1;
    }
    var ranked = rows.slice().sort(compare);
    for (var j = 0; j < ranked.length; j++) list.appendChild(ranked[j]);
    var total = rows.length;
    countEl.textContent = shown === total
      ? total + " pieces"
      : "Showing " + shown + " of " + total + " pieces";
    empty.hidden = shown !== 0;
    cols.hidden = shown === 0;
    if (!shown) {
      var typed = input.value.trim();
      emptyQ.textContent = typed ? '"' + typed + '"' : "that filter";
    }
    paintLines();
    if (writeUrl) syncUrl();
  }

  input.addEventListener("input", function () { apply(true); });
  sort.addEventListener("change", function () { apply(true); });
  form.addEventListener("submit", function (event) {
    event.preventDefault();
    apply(true);
  });
  for (var n = 0; n < lineLinks.length; n++) {
    lineLinks[n].addEventListener("click", function (event) {
      event.preventDefault();
      line = this.getAttribute("data-line") || "";
      apply(true);
      var dest = document.getElementById("results");
      var top = dest.getBoundingClientRect().top;
      if (top < 0 || top > window.innerHeight * 0.35) dest.scrollIntoView({block: "start"});
    });
  }
  window.addEventListener("pageshow", function (event) {
    if (!event.persisted) return;
    applyUrl();
    apply(false);
  });
  applyUrl();
  apply(false);
})();
""".strip() + "\n"


def _product(text: str) -> dict:
    raw = LDJSON_RE.search(text)
    if not raw:
        raise RuntimeError("missing ld+json")
    data = json.loads(raw.group(1))
    if isinstance(data, dict):
        data = [data]
    for node in data:
        if isinstance(node, dict) and node.get("@type") == "Product":
            return node
    raise RuntimeError("missing Product node")


def _plain_ebay(text: str) -> str:
    match = EBAY_P_RE.search(text)
    if not match:
        raise RuntimeError("missing eBay prices section")
    return unescape(re.sub(r"<[^>]+>", "", match.group(1))).strip()


def _years(facts: dict[str, str]) -> str:
    intro = facts.get("Introduced", "")
    retired = facts.get("Retired", "")
    status = facts.get("Status", "")
    if status == "Current" or retired in ("", "Current", "—"):
        if not intro:
            raise RuntimeError("current piece is missing an introduced year")
        return f"{intro}{EN}Current"
    if intro and retired:
        if intro == retired:
            return intro
        return f"{intro}{EN}{retired}"
    raise RuntimeError(f"cannot build years from {facts!r}")


def parse_hub_piece(text: str) -> dict:
    """Read one value page. Dollars come only from its asking-price sentence."""
    prod = _product(text)
    canon = CANON_RE.search(text)
    if not canon:
        raise RuntimeError("missing canonical")
    canonical = canon.group(1)
    if not canonical.startswith(f"{GUIDE_ORIGIN}/values/") or not canonical.endswith(".html"):
        raise RuntimeError(f"unexpected canonical {canonical}")
    about = ABOUT_UL_RE.search(text)
    if not about:
        raise RuntimeError("missing about list")
    facts = {key.strip(): unescape(value).strip() for key, value in FACT_RE.findall(about.group(1))}
    name = str(prod.get("name") or "").strip()
    item = str(prod.get("sku") or "").strip()
    line = facts.get("Line", "").strip()
    if not name or not item or not line:
        raise RuntimeError("missing name, item number, or line")
    if facts.get("Item number") and facts["Item number"] != item:
        raise RuntimeError(f"item number {facts['Item number']} != sku {item}")
    para = _plain_ebay(text)
    asking = ASKING_RE.match(para)
    if asking:
        low, high, listings, median = (
            asking.group(1),
            asking.group(2),
            int(asking.group(3)),
            asking.group(4),
        )
    elif SOLD_RE.match(para) or "$" not in para:
        # Sold prices are never copied into the asking column.
        low = high = median = ""
        listings = 0
    else:
        raise RuntimeError(f"unparsed eBay paragraph: {para[:180]}")
    return {
        "name": name,
        "item": item,
        "line": line,
        "years": _years(facts),
        "retail": facts.get("Original retail", "").strip(),
        "low": low,
        "high": high,
        "median": median,
        "listings": listings,
        "href": canonical[len(GUIDE_ORIGIN):],
        "canonical": canonical,
    }


def _mark_most_listed(pieces: list[dict]) -> None:
    ranked = sorted(
        pieces,
        key=lambda piece: (-piece["listings"], piece["name"].casefold(), piece["item"]),
    )
    chosen: list[str] = []
    for piece in ranked:
        if piece["listings"] <= 0:
            continue
        chosen.append(piece["item"])
        if len(chosen) == 25:
            break
    top = set(chosen)
    for piece in pieces:
        piece["top"] = piece["item"] in top


def _row(piece: dict) -> str:
    name = escape(piece["name"])
    item = escape(piece["item"], quote=True)
    line = escape(piece["line"], quote=True)
    years = escape(piece["years"])
    retail = escape(piece["retail"] or "Not listed")
    href = escape(piece["href"], quote=True)
    data_name = escape(piece["name"].casefold(), quote=True)
    median_attr = escape(piece["median"].replace(",", ""), quote=True)
    if piece["low"]:
        asking = escape(f"${piece['low']}{EN}${piece['high']}")
        median_html = f'<span class="median">median ask ${escape(piece["median"])}</span>'
    else:
        asking = "Not listed"
        median_html = ""
    top = "1" if piece.get("top") else "0"
    return (
        f'      <li class="piece" data-name="{data_name}" data-item="{item}" '
        f'data-line="{line}" data-median="{median_attr}" data-listings="{piece["listings"]}" '
        f'data-top="{top}">\n'
        f'        <a class="name" href="{href}">{name}</a>\n'
        f'        <span class="item"><span class="lbl">Item</span> <span class="val">{item}</span></span>\n'
        f'        <span class="made"><span class="lbl">Made</span> <span class="val">{years}</span></span>\n'
        f'        <span class="retail"><span class="lbl">Retail</span> <span class="val">{retail}</span></span>\n'
        f'        <span class="ask"><span class="lbl">eBay asking</span> <span class="val">{asking}</span>{median_html}</span>\n'
        f"      </li>"
    )


def _line_nav(pieces: list[dict]) -> str:
    counts = Counter(piece["line"] for piece in pieces)
    ordered = [name for name in LINE_ORDER if name in counts]
    ordered.extend(sorted(set(counts) - set(ordered), key=str.casefold))
    top_count = sum(1 for piece in pieces if piece.get("top"))
    links = [
        f'<a href="#results" data-line="" aria-current="true">All <span class="n">{len(pieces)}</span></a>'
    ]
    for name in ordered:
        links.append(
            f'<a href="#results" data-line="{escape(name, quote=True)}">{escape(name)} '
            f'<span class="n">{counts[name]}</span></a>'
        )
    links.append(
        '<a href="#results" data-line="most" '
        'title="The 25 pieces with the most current eBay listings">'
        f'Most listed <span class="n">{top_count}</span></a>'
    )
    return "\n    ".join(links)


def _item_list(pieces: list[dict]) -> str:
    elements = []
    for index, piece in enumerate(pieces, start=1):
        elements.append(
            {
                "@type": "ListItem",
                "position": index,
                "name": f"{piece['name']} (item {piece['item']})",
                "url": piece["canonical"],
            }
        )
    payload = {
        "@context": "https://schema.org",
        "@type": "ItemList",
        "name": "Snow Village value index",
        "numberOfItems": len(pieces),
        "itemListElement": elements,
    }
    rendered = json.dumps(payload, ensure_ascii=False, separators=(", ", ": "))
    return rendered.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")


def _ga_snippet() -> str:
    return (
        "<!-- Google tag (gtag.js) -->\n"
        f'<script async src="https://www.googletagmanager.com/gtag/js?id={GA_ID}"></script>\n'
        "<script>\n"
        "  window.dataLayer = window.dataLayer || [];\n"
        "  function gtag(){dataLayer.push(arguments);}\n"
        "  gtag('js', new Date());\n"
        f"  gtag('config', '{GA_ID}');\n"
        "</script>\n"
    )


def render_values_hub(pieces: list[dict]) -> str:
    count = len(pieces)
    description = escape(
        f"{count} Department 56 Snow Village pieces by item number with original retail, "
        "years made and recent eBay asking price ranges, from the Snow Village Finder catalog.",
        quote=True,
    )
    intro = (
        "Department 56 Snow Village pieces by item number, with original retail price, "
        "the years each piece was made and its recent eBay asking price range. "
        "Years and retail prices come from Department 56 history data in the "
        '<a href="https://www.snowvillagefinder.com/">Snow Village Finder</a> catalog. '
        "eBay ranges are current asking prices, not sold prices. "
        "The median ask is the middle of those asking prices, not a sold price."
    )
    note = (
        "Years and original retail come from Department 56 history in the "
        '<a href="https://www.snowvillagefinder.com/">Snow Village Finder</a> catalog. '
        "eBay ranges and median asks are current asking prices, not sold prices. "
        "Pieces without a guide page are on "
        f'<a href="{CATALOG_SEARCH}">the full catalog search</a>. '
        "Do not treat any single number as an appraisal."
    )
    rows = "\n".join(_row(piece) for piece in pieces)
    return (
        "<!doctype html>\n"
        '<html lang="en">\n'
        "<head>\n"
        f"{_ga_snippet()}\n"
        '<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width,initial-scale=1">\n'
        "<title>Snow Village Value Index: Dept 56 Original Retail vs eBay Prices</title>\n"
        f'<meta name="description" content="{description}">\n'
        '<meta name="robots" content="index,follow">\n'
        f'<link rel="canonical" href="{GUIDE_ORIGIN}/values/">\n'
        '<link rel="preconnect" href="https://fonts.googleapis.com">\n'
        '<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>\n'
        '<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;600;700&family=Shrikhand&display=swap" rel="stylesheet">\n'
        f"<style>\n{HUB_CSS}</style>\n"
        f'<script type="application/ld+json">{_item_list(pieces)}</script>\n'
        "</head>\n"
        "<body>\n"
        "<main>\n"
        '  <p class="crumb"><a href="/">Snow Village Finder Guide</a></p>\n'
        "  <h1>Snow Village value index</h1>\n"
        f"  <p>{intro}</p>\n"
        "  <hr>\n"
        '  <form id="finder" class="finder" role="search" action="/values/" method="get">\n'
        '    <div class="field">\n'
        '      <label for="q">Search by piece name or item number</label>\n'
        '      <input id="q" name="q" type="search" placeholder="Name or item number" autocomplete="off" autocorrect="off" spellcheck="false" enterkeyhint="search">\n'
        "    </div>\n"
        '    <div class="field">\n'
        '      <label for="sort">Sort</label>\n'
        '      <select id="sort" name="sort">\n'
        '        <option value="name">Name A–Z</option>\n'
        '        <option value="item">Item number</option>\n'
        '        <option value="median">Highest median asking price</option>\n'
        "      </select>\n"
        "    </div>\n"
        "  </form>\n"
        '  <nav class="lines" aria-label="Filter by village line">\n'
        f"    {_line_nav(pieces)}\n"
        "  </nav>\n"
        '  <noscript><p class="note">Search and sort use JavaScript. Every piece is still listed below.</p></noscript>\n'
        '  <div id="results">\n'
        f'    <h2>All pieces</h2>\n'
        f'    <p id="count" class="count" role="status" aria-live="polite">{count} pieces</p>\n'
        '    <p id="empty" class="empty" hidden>No pieces match <strong id="empty-q">that search</strong>. '
        "Try another name or item number, or "
        f'<a href="{CATALOG_SEARCH}">search the full Snow Village Finder catalog</a>.</p>\n'
        '    <div id="cols" class="cols" aria-hidden="true"><span>Piece</span><span>Item #</span><span>Made</span><span>Original retail</span><span>eBay asking</span></div>\n'
        '    <ul id="pieces" class="pieces">\n'
        f"{rows}\n"
        "    </ul>\n"
        "  </div>\n"
        f'  <p class="note">{note}</p>\n'
        "  <hr>\n"
        '  <p><a href="/">Snow Village Finder Guide</a> · <a href="/value-guide-faq.html">Snow Village value FAQ</a> · <a href="https://www.snowvillagefinder.com/">Snow Village Finder</a></p>\n'
        "</main>\n"
        f"<script>\n{HUB_JS}</script>\n"
        "</body>\n"
        "</html>\n"
    )


def validate_hub(html: str, pieces: list[dict]) -> None:
    if GA_ID not in html:
        raise RuntimeError("values hub missing GA4")
    if f'<link rel="canonical" href="{GUIDE_ORIGIN}/values/">' not in html:
        raise RuntimeError("values hub canonical changed")
    if 'content="index,follow"' not in html:
        raise RuntimeError("values hub robots changed")
    if html.count('class="piece"') != len(pieces):
        raise RuntimeError("piece row count does not match the value pages")
    if "not sold prices" not in html or "not a sold price" not in html:
        raise RuntimeError("asking-price wording missing")
    if html.count(CATALOG_SEARCH) < 2:
        raise RuntimeError("catalog search link missing")
    if "document.write" in html or 'createElement("a")' in html or "createElement('a')" in html:
        raise RuntimeError("piece links must stay in the raw HTML")
    external_scripts = re.findall(r'<script[^>]+src="([^"]+)"', html)
    allowed = {f"https://www.googletagmanager.com/gtag/js?id={GA_ID}"}
    if set(external_scripts) != allowed:
        raise RuntimeError(f"unexpected script src {external_scripts}")
    for piece in pieces:
        href = escape(piece["href"], quote=True)
        if f'href="{href}"' not in html:
            raise RuntimeError(f"missing link {piece['href']}")
        if piece["low"] and "sold" in f"${piece['low']}{EN}${piece['high']}".lower():
            raise RuntimeError("asking range was labeled as a sale")


def write_values_hub(pieces: list[dict]) -> bool:
    ordered = sorted(pieces, key=lambda piece: (piece["name"].casefold(), piece["item"]))
    _mark_most_listed(ordered)
    html = render_values_hub(ordered)
    validate_hub(html, ordered)
    path = ROOT / "values" / "index.html"
    if path.is_file() and path.read_text(encoding="utf-8") == html:
        return False
    path.write_text(html, encoding="utf-8")
    return True
