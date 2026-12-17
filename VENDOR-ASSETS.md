# NepsenX public vendor assets

This repository is the static origin for `https://content.nepsenx.us.ci`. Public static assets are served from `/public/`.

## Asset policy

- Approved fonts are mirrored from Google Fonts into immutable content-hash directories under `public/vendor/fonts/<slug>/<fingerprint>/`.
- `latest.css` is only a short-cache alias. Previous version folders are never overwritten or deleted.
- The sync script verifies the upstream font licence file from the Google Fonts repository and only downloads WOFF2 files from `fonts.gstatic.com`.
- A source whose licence or file cannot be verified is recorded as `failed-sync` and is not mirrored. Successfully verified sources continue; the generated catalogue records each failed source explicitly.
- CDNFonts Aquire/Goldrops and the third-party CodePen reset are deliberately not copied until a suitable redistribution/web licence is verified.
- Existing files in `public/` (for example jQuery 3.3.1, Lucide, Marked, Highlight.js, `tw.js`, `animations.js`, `universal.css`, reset CSS and SVG art) stay at their current paths. Their exact upstream versions/usage status are catalogued separately; no aliases or speculative script tags are added.
- The verified static mirror currently includes 25 Google Fonts families, World Atlas `countries-110m` TopoJSON `2.0.2`, Parallax.js `3.1.0`, jQuery `2.1.3`, 34 files from Windows 11 Cursors Concept v2, 11 MIT-licensed Meteocons weather SVGs and QRCode.js `1.0.0`. All 49 static assets are version-pinned and have SHA-256/source/licence metadata. Cursor files are pinned to upstream commit `909ef793494c36d016c06c7a736a02530f71c750` under `public/vendor/cursors/windows-11-cursors-concept-v2/<commit>/`; the creator's agreement and attribution are included. That agreement permits free distribution without remuneration and requires clear credit; paid/monetized distribution needs separate permission. QRCode.js generates homepage QR images locally without calling a QR server. See `public/vendor/catalog.json` for exact paths and digests.
- NPM dependencies used by the NepsenX React app are locked in `NepsenX-n/package-lock.json` and bundled by Vite. Do not duplicate those packages as global public scripts.
- Mutable APIs and user-specific JSON (IP/geolocation, weather, exchange rates, prayer times, account/session data, repository listings) must remain live and must never be frozen into this static repository. Cursor pointer movement and cursor-state changes are browser-native events and must not require an API. The cursor configuration is live Control Room JSON; the React cursor component subscribes to Control Room updates and the active app polls the pack every 60 seconds and on focus/visibility.

## Monthly update

GitHub Actions runs on the first day of each month at 03:17 UTC and can also be started manually. It checks upstream CSS, files and licences, downloads WOFF2/static JS/data/cursor/weather/QR files, verifies formats and SHA-256, writes immutable versioned folders, updates aliases and regenerates `public/vendor/catalog.json`. It commits only when assets change and rebases its generated commit if `main` changed concurrently.

Control Room registry: `NepsenX-n/frontend/public/control-room/vendor-assets.json`.


## Live verification and Control Room

- Canonical origin: `https://content.nepsenx.us.ci`.
- Generated catalogue: `https://content.nepsenx.us.ci/public/vendor/catalog.json`.
- Source registry: `vendor-sources.json`.
- Mirroring workflow: `.github/workflows/mirror-static-assets.yml`.
- The Control Room inventory lives in `NepsenX-n/frontend/public/control-room/vendor-assets.json` and includes all 25 verified fonts, the three pinned static files, 89 direct NPM dependencies / 1,039 package-lock entries, existing public vendor files, and a policy that leaves 167 registered API entries live.
