# Cutover plan (do not execute yet)

Nothing in this folder changes www.snowvillagefinder.com, its DNS, Softr, or Airtable. The guide site at guide.snowvillagefinder.com is still GitHub Pages from the repository root. Do not merge this branch to `main` until the publishing note below is handled. Cutover waits for an explicit yes.

## Hosting

Use **Cloudflare Pages** (free) for the replacement.

- About 12,200 HTML files. Cloudflare Pages allows 20,000 files per deployment, unlimited bandwidth, and commercial use. Five hundred builds a month is enough for a nightly price refresh.
- This repository’s GitHub Pages already serves the guide from the repo root, and `.nojekyll` publishes every file on `main`. Merging `www/` onto `main` would add new URLs on guide.snowvillagefinder.com (the catalog JSON at `/www/data/catalog.json`, and source files). Generated HTML is gitignored, so piece pages would not appear there, but the extra URLs are still a change. Keep this work on the preview branch, or move GitHub Pages to a branch/workflow that publishes only the guide files, before merging.
- Vercel Hobby is a poor production home for this site. Hobby is for non-commercial use, and an eBay Partner Network site earns commissions. A deployment of this size also sits close to Vercel’s file-count ceiling. A Vercel preview URL is only for review.

The preview deploy is a separate hostname. It sends `noindex, nofollow` three ways: a robots meta tag on every page, `robots.txt` with `Disallow: /`, and an `X-Robots-Tag` header (`www/vercel.json` and `www/dist/_headers`). Canonical tags point at the live www URLs. Do not submit the preview to Google Search Console or Bing.

## DNS, only after approval

1. Create a Cloudflare Pages project whose build command is `python3 build.py`, root directory `www`, output `dist`. Confirm the preview hostname.
2. On that project, remove the preview banner, the robots meta `noindex`, the `Disallow: /`, and the `X-Robots-Tag` header. Leave canonical tags as `https://www.snowvillagefinder.com` plus the path.
3. Add `www.snowvillagefinder.com` as a custom domain in Cloudflare Pages and copy the DNS record it asks for. Do not change the live DNS record until the Pages deployment looks right.
4. Lower the www record TTL a day ahead, then point www at Cloudflare Pages. Paths match the live site, so no redirects are required for `/`, `/collections`, `/piece-details/…/r/…`, `/precious-moments-details/…/r/…`, or the hub URLs.
5. Leave guide.snowvillagefinder.com on GitHub Pages. Leave Softr running until www answers from Pages and a sample of piece URLs return 200.
6. Only then add the sitemap in Search Console. This phase does not submit anything.

## Data layer (replacing Airtable)

The site builds from JSON committed under `www/data/`, snapshotted read-only on 2026-12-15:

- `catalog.json` — 10,386 Snow Village Catalog records (public fields only)
- `precious-moments.json` — 1,702 Precious Moments records
- `hubs.json` — titles, descriptions, and Softr filters for the 145 hub URLs
- `value-guide.json` — the 304 guide links already in `values/index.json`
- `live-urls.txt` — the 11,770 live sitemap paths used for the parity check

No subscriber, lookup, or photo-submission emails were exported. Airtable was not modified.

A later GitHub Action can refresh asking prices and rebuild. It is not in this phase. It needs a production eBay Browse API app (client-credentials grant):

- Secret `EBAY_CLIENT_ID`
- Secret `EBAY_CLIENT_SECRET`

Marketplace is `EBAY_US`. The Partner Network campaign `5339226795` and custom ids `svf` (Department 56) and `pmf` (Precious Moments) are already in the page links; they are not secrets. The action should write median / low / high ask, listing count, and the check time back into `catalog.json`, then run `python3 www/build.py`. Asking prices only. Do not store those figures as sales.

Original retail is not its own Airtable column. The generator reads `Original retail price: $…` out of the description when that sentence is present.

To replace the snapshot later, drop a file of the same shape (see `www/DATA.md`) in place and rebuild. A full Airtable export is no longer required for the pages that exist today.

## Rankings

The traffic is on the exact paths. Those paths are generated 1:1 with the live sitemap (0 gaps; see `www/PARITY.md`). Titles stay on the current SEO titles. Canonicals stay on www. Prices are labeled as eBay asking prices.

Risks and what keeps them small:

- A preview getting indexed as a duplicate. Mitigated by noindex, `Disallow: /`, `X-Robots-Tag`, and canonicals pointing at www. Do not submit the preview.
- A merge onto `main` publishing `/www/…` on the guide domain. Do not merge until Pages stops publishing the whole repo root.
- Title or body copy drifting from what Google already ranks. Piece titles come from the catalog SEO title. Do not 301 these URLs; the paths are unchanged.
- DNS downtime. Switch only after the Pages hostname is correct, with a low TTL, and leave Softr in place until www responds.
- Asking prices described as sales. The templates say asking prices, not sales. Completed-listing links are a separate button and are not shown as the price.

## What is still manual before launch

- Remove the preview banner and the noindex controls in the same change as the DNS cutover.
- Paste any long Softr essays you want word-for-word (the display guide and the history narrative are short pages here, not a full copy of those custom blocks).
- Turn on the eBay refresh only after the two secrets exist.
- Say so before anyone touches DNS, Softr, or Airtable.
