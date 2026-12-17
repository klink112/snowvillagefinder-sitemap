# Catalog snapshot format

`python3 build.py` reads only this directory. It does not call Airtable or eBay.

## catalog.json

```json
{
  "meta": {"exportedAt": "2026-12-15T03:50:00Z", "catalogCount": 10386},
  "pieces": [
    {
      "id": "rec7RJsAL5ubJv88I",
      "Name": "Doctor's House",
      "SKU": "51438",
      "Series": "Snow Village",
      "Status": "Retired",
      "Year Introduced": "1989",
      "Year Retired": "1992",
      "Piece Type": "Lighted Building",
      "Description": "… Original retail price: $56.00.",
      "SEO:Slug": "doctor-s-house-51438",
      "SEO:Title": "Doctor's House 51438 – Snow Village Value & Retirement Info",
      "Line Label": "Snow Village",
      "Line Page URL": "/pieces",
      "eBay Low Ask": 48.99,
      "eBay High Ask": 55,
      "eBay Listings Now": 2,
      "Market Updated": "2026-12-14T08:29:54.000Z",
      "eBay Link": "https://www.ebay.com/sch/i.html?…&campid=5339226795&customid=svf&…",
      "eBay Photo URL": "https://i.ebayimg.com/…",
      "Search Aliases": "theme_churches",
      "Value Guide URL": "https://guide.snowvillagefinder.com/values/….html"
    }
  ]
}
```

`id` is the Airtable record id and is part of the public URL. Select fields are plain strings (the choice name), not Airtable choice objects. Omit empty fields. Do not include Source Note, subscriber links, or photo-submission emails.

The URL path comes from `www/data/live-urls.txt` when that file has `/piece-details/<slug>/r/<id>`. The slug in the sitemap wins over `SEO:Slug`.

## precious-moments.json

Same wrapper, with `Item Number`, `Name`, `Slug`, `Status`, `Year Introduced`, `Year Retired`, `Series`, `eBay Median Ask`, `eBay Link` (customid `pmf`), and `Photo URL`. Paths look like `/precious-moments-details/<slug>/r/<id>`.

## Other files

- `hubs.json` — one object per live hub URL: `path`, `title`, `description`, `conditions` (Softr `logicalOperator` plus `expressions` of field / op / value).
- `live-urls.txt` — one path per line, no host, no trailing slash except `/`.
- `value-guide.json` — `{recordId, itemNumber, name, url}` for guide pages.
- `collections.json` — homepage and `/collections` cards (href, label, photo). Counts are recomputed at build time.
- `faq.json`, `annual-marks.json` — editorial lists copied from the live pages.

A CSV is fine as a follow-up if it has a `Record ID` column plus the field names above. Convert it to this JSON before building; the generator does not read CSV itself.
