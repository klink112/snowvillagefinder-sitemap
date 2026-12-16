#!/usr/bin/env python3
"""Reapply guide conversion and analytics upgrades.

The guide HTML in this repo is committed output (checklists are generated
from a local export that is not in the repo). Run this after a rebuild so
the eBay CTA, checklist and retirement affiliate links, GA4 tag, and
section-specific EPN customids are preserved.

On each /values/ piece page it also writes a plain answer as the first
paragraph under the H1, using only prices already in that page, and
regenerates values/index.json for the Softr "See value" link. It rebuilds
values/index.html from those same pages: a searchable list (name or item
number), sort, and village-line filters. eBay figures on the hub stay
labeled as current asking prices.

Idempotent: safe to run on pages that already have the upgrades.
"""

from __future__ import annotations

import json
import re
import sys
from collections import Counter
from html import escape, unescape
from pathlib import Path
from urllib.parse import quote_plus

from values_index import parse_hub_piece, write_values_hub

ROOT = Path(__file__).resolve().parents[1]

GA_ID = "G-T9VVFYNX2K"
GA_SNIPPET = f"""<!-- Google tag (gtag.js) -->
<script async src="https://www.googletagmanager.com/gtag/js?id={GA_ID}"></script>
<script>
  window.dataLayer = window.dataLayer || [];
  function gtag(){{dataLayer.push(arguments);}}
  gtag('js', new Date());
  gtag('config', '{GA_ID}');
</script>
"""

# EPN query order used on /values/ pages. customid sits between campid and toolid.
EPN_TAIL = {
    "values": "mkcid=1&amp;mkrid=711-53200-19255-0&amp;siteid=0&amp;campid=5339226795&amp;customid=svf-values&amp;toolid=10001&amp;mkevt=1",
    "checklist": "mkcid=1&amp;mkrid=711-53200-19255-0&amp;siteid=0&amp;campid=5339226795&amp;customid=svf-checklist&amp;toolid=10001&amp;mkevt=1",
    "retired": "mkcid=1&amp;mkrid=711-53200-19255-0&amp;siteid=0&amp;campid=5339226795&amp;customid=svf-retired&amp;toolid=10001&amp;mkevt=1",
}

OLD_PIC = (
    ".pic{display:block;max-width:100%;max-height:420px;height:auto;margin:6px 0 4px;"
    "border:1px solid #e3dccf;border-radius:6px;background:#fff;object-fit:contain}"
)
NEW_PIC = (
    ".pic{display:block;width:auto;max-width:100%;max-height:420px;height:auto;margin:6px 0 4px;"
    "border:1px solid #e3dccf;border-radius:6px;background:#fff;object-fit:contain;object-position:center}"
)
HERO_CSS = (
    ".hero-cta{margin:2px 0 14px}\n"
    ".hero-cta .btn{display:block;box-sizing:border-box;width:100%;margin:0 0 8px;padding:12px 16px;"
    "text-align:center;font-weight:700}\n"
    ".hero-cta .secondary{display:block;width:fit-content;max-width:100%;margin:0;font-weight:600;"
    "text-decoration:underline;overflow-wrap:anywhere}\n"
    ".hero-cta .secondary:hover{color:#182C45}"
)
ALT_BTN = ".btn.alt{background:#fff;color:#182C45;border:2px solid #182C45}"

SOFTR_P = re.compile(
    r'  <p><a class="btn" href="([^"]+)">Photos and details on Snow Village Finder →</a></p>\n'
)
CURRENT_EBAY = re.compile(
    r'href="(https://www\.ebay\.com/sch/i\.html\?_nkw=[^"]+)" rel="sponsored nofollow">Search eBay for #'
)

CHECKLIST_ROW = re.compile(
    r"<tr><td><span class='box'></span></td><td>(.*?)</td><td>(.*?)</td><td>(.*?)</td><td>(.*?)</td></tr>"
)
CHECKLIST_CSS = (
    ".svc a.ebay{font-weight:700;margin-left:.35rem;white-space:nowrap;overflow-wrap:normal}\n"
    "@media print{.svc a.ebay{display:none!important}}"
)
RETIRED_LI = re.compile(
    r"<li><a href=\"([^\"]+)\">([^<]*)</a> \(item ([^)<]+)\)(</li>)"
)
MISSING_ITEMS = {"", "—", "–", "-"}

GUIDE_ORIGIN = "https://guide.snowvillagefinder.com"
# Numbers come only from the existing eBay paragraph. Asking and sold stay distinct.
ASKING_RE = re.compile(
    r"^Current eBay asking prices for .+ run \$([0-9][0-9,]*(?:\.\d+)?)–\$([0-9][0-9,]*(?:\.\d+)?) "
    r"across (\d+) listings, with a \$([0-9][0-9,]*(?:\.\d+)?) median ask \(checked [^)]+\)\. "
    r"These are asking prices, not sold prices;"
)
SOLD_RE = re.compile(
    r"^(?:Recent|Current) eBay sold prices for .+ run \$([0-9][0-9,]*(?:\.\d+)?)–\$([0-9][0-9,]*(?:\.\d+)?) "
    r"across \d+ sales, with a \$([0-9][0-9,]*(?:\.\d+)?) median (?:sale|sold price)"
)
EBAY_P = re.compile(r"<h2>eBay prices</h2>\s*<p>(.*?)</p>", re.S)
LDJSON_RE = re.compile(r'<script type="application/ld\+json">(.*?)</script>', re.S)
LINE1_RE = re.compile(r'\n  <p class="line1">.*?</p>')
META_DESC_RE = re.compile(r'<meta name="description" content="[^"]*">')
CANON_RE = re.compile(r'<link rel="canonical" href="([^"]+)">')
ANSWER_SLOT_RE = re.compile(
    r'</h1>\n  <p class="line1">.*?</p>\n  <div class="hero-cta">', re.S
)


def epn_href(query: str, section: str) -> str:
    nkw = quote_plus(query)
    return f"https://www.ebay.com/sch/i.html?_nkw={nkw}&amp;{EPN_TAIL[section]}"


def ensure_ga(text: str) -> str:
    if GA_ID in text:
        return text
    if "<head>" not in text:
        raise SystemExit("HTML page is missing <head>, cannot install GA4")
    return text.replace("<head>", "<head>\n" + GA_SNIPPET, 1)


def retarget_customid(text: str, customid: str) -> str:
    """Replace bare customid=svf, leaving svf-values / svf-checklist / svf-retired alone."""
    return re.sub(r"customid=svf(?=&)", f"customid={customid}", text)


def is_value_piece(path: Path) -> bool:
    rel = path.relative_to(ROOT).as_posix()
    return rel.startswith("values/") and path.name != "index.html"


def product_node(text: str) -> dict:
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


def record_id_from(prod: dict) -> str:
    url = str(prod.get("url") or "")
    match = re.search(r"/r/(rec[A-Za-z0-9]+)(?:/|$)", url)
    if not match:
        raise RuntimeError(f"no Airtable record id in {url}")
    return match.group(1)


def ebay_plain(text: str) -> str:
    match = EBAY_P.search(text)
    if not match:
        raise RuntimeError("missing eBay prices section")
    return unescape(re.sub(r"<[^>]+>", "", match.group(1))).strip()


def direct_answer(text: str) -> tuple[str, str]:
    """Return (sentence, basis). basis is 'asking', 'sold', or 'none'.

    Dollar amounts are copied from the page's eBay paragraph. Asking prices
    are never described as sales.
    """
    prod = product_node(text)
    name = str(prod.get("name") or "").strip()
    sku = str(prod.get("sku") or "").strip()
    if not name or not sku:
        raise RuntimeError("missing product name or item number")
    para = ebay_plain(text)
    asking = ASKING_RE.match(para)
    if asking:
        low, high, median = asking.group(1), asking.group(2), asking.group(4)
        sentence = (
            f"{name} #{sku} is worth about ${median} based on the median eBay asking price; "
            f"current listings run ${low}–${high}."
        )
        return sentence, "asking"
    sold = SOLD_RE.match(para)
    if sold:
        low, high, median = sold.group(1), sold.group(2), sold.group(3)
        sentence = (
            f"{name} #{sku} is worth about ${median}; "
            f"recent eBay sales ${low}–${high}."
        )
        return sentence, "sold"
    if "$" in para or re.search(r"\bsold prices\b", para, re.I):
        raise RuntimeError(f"unparsed price paragraph: {para[:200]}")
    sentence = f"{name} #{sku} does not have a current eBay price listed in this guide."
    return sentence, "none"


def apply_direct_answer(text: str) -> str:
    sentence, _basis = direct_answer(text)
    text = LINE1_RE.sub("", text, count=1)
    if 'class="line1"' in text:
        raise RuntimeError("more than one lead paragraph")
    block = f'\n  <p class="line1">{escape(sentence, quote=False)}</p>'
    marker = "</h1>\n"
    if marker not in text:
        raise RuntimeError("missing </h1>")
    text = text.replace(marker, "</h1>" + block + "\n", 1)
    if not ANSWER_SLOT_RE.search(text):
        raise RuntimeError("answer paragraph is not the first block under the h1")
    desc = escape(sentence, quote=True)
    text, n = META_DESC_RE.subn(
        f'<meta name="description" content="{desc}">',
        text,
        count=1,
    )
    if n != 1:
        raise RuntimeError("missing meta description")
    return text


def value_map_entry(text: str) -> dict:
    prod = product_node(text)
    canon = CANON_RE.search(text)
    if not canon:
        raise RuntimeError("missing canonical")
    url = canon.group(1)
    if not url.startswith(f"{GUIDE_ORIGIN}/values/") or not url.endswith(".html"):
        raise RuntimeError(f"unexpected canonical {url}")
    return {
        "itemNumber": str(prod["sku"]).strip(),
        "name": str(prod["name"]).strip(),
        "url": url,
        "recordId": record_id_from(prod),
    }


def write_value_index(entries: list[dict]) -> None:
    entries = sorted(entries, key=lambda row: (row["name"].casefold(), row["itemNumber"]))
    payload = {"pieces": entries}
    rendered = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    path = ROOT / "values" / "index.json"
    if not path.is_file() or path.read_text(encoding="utf-8") != rendered:
        path.write_text(rendered, encoding="utf-8")


def upgrade_value(text: str) -> str:
    text = retarget_customid(text, "svf-values")
    if 'class="hero-cta"' in text:
        if OLD_PIC in text:
            text = text.replace(OLD_PIC, NEW_PIC, 1)
        return text
    softr = SOFTR_P.search(text)
    ebay = CURRENT_EBAY.search(text)
    if not softr or not ebay:
        raise RuntimeError("missing the Softr button or current eBay link")
    if OLD_PIC not in text or ALT_BTN not in text:
        raise RuntimeError("CSS does not match the expected template")
    text = text.replace(OLD_PIC, NEW_PIC, 1)
    text = text.replace(ALT_BTN, ALT_BTN + "\n" + HERO_CSS, 1)
    hero = (
        '  <div class="hero-cta">\n'
        f'    <a class="btn" href="{ebay.group(1)}" rel="sponsored nofollow">Check current eBay prices</a>\n'
        f'    <a class="secondary" href="{softr.group(1)}">Photos and details on Snow Village Finder →</a>\n'
        "  </div>\n"
    )
    text = text.replace("</h1>\n", "</h1>\n" + hero, 1)
    text = SOFTR_P.sub("", text, count=1)
    return text


def checklist_link(item: str, piece_html: str) -> str:
    name = unescape(re.sub(r"<[^>]+>", "", piece_html)).strip()
    if item.strip() not in MISSING_ITEMS:
        query = f"Department 56 {item.strip()}"
    else:
        query = f"Department 56 {name}"
    title = escape(f"Check current eBay prices for {name}", quote=True)
    href = epn_href(query, "checklist")
    return (
        f' <a class="ebay noprint" href="{href}" rel="sponsored nofollow" title="{title}">eBay</a>'
    )


def upgrade_checklist(text: str) -> str:
    if ".svc a.ebay{" not in text:
        text = text.replace("</style>", CHECKLIST_CSS + "\n</style>", 1)

    def repl(match: re.Match[str]) -> str:
        piece, item, intro, retired = match.groups()
        if 'class="ebay' in piece:
            return match.group(0)
        link = checklist_link(item, piece)
        return (
            "<tr><td><span class='box'></span></td><td>"
            f"{piece}{link}</td><td>{item}</td><td>{intro}</td><td>{retired}</td></tr>"
        )

    expected = text.count("<tr><td>")
    new, n = CHECKLIST_ROW.subn(repl, text)
    if n == 0 or n != expected:
        raise RuntimeError(f"piece-row rewrite matched {n} of {expected} rows")
    return new


def upgrade_retired(text: str) -> str:
    if text.count('customid=svf-retired') >= 64 and 'class="ebay"' in text:
        return text
    text = text.replace(
        "main{max-width:760px;margin:0 auto;padding:32px 20px 48px}",
        "main{max-width:760px;margin:0 auto;padding:32px 20px 48px;overflow-wrap:anywhere}\n"
        "li{overflow-wrap:anywhere}\n"
        "a.ebay{font-weight:600;white-space:nowrap}",
        1,
    ) if "a.ebay{font-weight:600" not in text else text

    def repl(match: re.Match[str]) -> str:
        href, name_html, item, close = match.groups()
        if "class=\"ebay\"" in match.group(0):
            return match.group(0)
        name = unescape(name_html).strip()
        title = escape(f"Check current eBay prices for {name}", quote=True)
        ebay = epn_href(f"Department 56 {item.strip()}", "retired")
        return (
            f'<li><a href="{href}">{name_html}</a> (item {item})'
            f' · <a class="ebay" href="{ebay}" rel="sponsored nofollow" title="{title}">eBay</a>{close}'
        )

    new, n = RETIRED_LI.subn(repl, text)
    if n != 64:
        raise RuntimeError(f"expected 64 piece rows, updated {n}")
    return new


def transform(path: Path, text: str) -> str:
    rel = path.relative_to(ROOT).as_posix()
    if is_value_piece(path):
        text = upgrade_value(text)
        text = apply_direct_answer(text)
    elif rel.startswith("checklists/") and path.name != "index.html":
        text = upgrade_checklist(text)
    elif path.name == "retired-2026.html":
        text = upgrade_retired(text)
    return ensure_ga(text)


def main() -> None:
    pages = sorted(ROOT.rglob("*.html"))
    changed = 0
    entries: list[dict] = []
    hub_pieces: list[dict] = []
    bases = {"asking": 0, "sold": 0, "none": 0}
    for path in pages:
        if path.name == "googlea706a827e6ffab04.html":
            continue
        original = path.read_text(encoding="utf-8")
        try:
            updated = transform(path, original)
            if is_value_piece(path):
                if updated.count("customid=svf-values") != original.count("customid=svf-values"):
                    raise RuntimeError("eBay customid=svf-values count changed")
                if updated.count(GA_ID) < original.count(GA_ID) or GA_ID not in updated:
                    raise RuntimeError("GA4 tag missing after upgrade")
                if 'class="hero-cta"' not in updated:
                    raise RuntimeError("above-the-fold eBay CTA missing")
                _sentence, basis = direct_answer(updated)
                bases[basis] += 1
                entries.append(value_map_entry(updated))
                hub_pieces.append(parse_hub_piece(updated))
        except RuntimeError as exc:
            raise SystemExit(f"{path.relative_to(ROOT)}: {exc}") from exc
        if updated != original:
            path.write_text(updated, encoding="utf-8")
            changed += 1
    if len(entries) != 304:
        raise SystemExit(f"expected 304 value pages, mapped {len(entries)}")
    urls = [row["url"] for row in entries]
    if len(set(urls)) != 304 or len({row["recordId"] for row in entries}) != 304:
        raise SystemExit("value map urls or record ids are not unique")
    sitemap = (ROOT / "sitemap.xml").read_text(encoding="utf-8")
    missing = [url for url in urls if url not in sitemap]
    hub = f"{GUIDE_ORIGIN}/values/"
    if missing or f"<loc>{hub}</loc>" not in sitemap:
        raise SystemExit(f"sitemap is missing {len(missing)} value pages or the values hub")
    if {piece["canonical"] for piece in hub_pieces} != set(urls):
        raise SystemExit("values hub urls do not match index.json")
    write_value_index(entries)
    try:
        if write_values_hub(hub_pieces):
            changed += 1
    except RuntimeError as exc:
        raise SystemExit(f"values/index.html: {exc}") from exc
    print(
        f"updated {changed} html files; "
        f"values/index.json has {len(entries)} pieces "
        f"({bases['asking']} asking, {bases['sold']} sold, {bases['none']} no price); "
        f"values/index.html lists {len(hub_pieces)} pieces"
    )


if __name__ == "__main__":
    try:
        main()
    except SystemExit as exc:
        print(exc, file=sys.stderr)
        raise
