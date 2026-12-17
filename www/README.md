# Snow Village Finder preview

Static replacement for www.snowvillagefinder.com. It is not wired to DNS, Softr, or the guide site.

```bash
python3 build.py
```

Output is `dist/` (gitignored). Open `dist/index.html` with any static server. Every page is `noindex, nofollow`. Canonical URLs point at www.snowvillagefinder.com.

`PARITY.md` is rewritten by the build. A live sitemap URL with no page fails the build.

See `CUTOVER.md` before any launch, and `DATA.md` for the snapshot format. Do not merge this tree onto `main` while GitHub Pages publishes the repository root: that would add `/www/…` URLs on guide.snowvillagefinder.com.
