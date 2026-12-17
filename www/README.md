# Snow Village Finder

Static site for https://www.snowvillagefinder.com. `NOINDEX` in `build.py` is `False`.

```bash
python3 build.py
```

Output is `dist/` (gitignored). Canonical URLs point at www.snowvillagefinder.com.

`PARITY.md` is rewritten by the build. A live sitemap URL with no page fails the build.

See `DATA.md` for the snapshot format. GitHub Pages for the guide must not publish this tree. `.github/workflows/guide-pages.yml` copies the guide files and leaves `www/` out, and the repository Pages source has to be GitHub Actions rather than the `main` branch root.
