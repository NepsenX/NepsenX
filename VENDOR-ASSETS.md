# NepsenX public vendor assets

This repository is the static origin for `https://content.nepsenx.us.ci`. Public static assets are served from `/public/`.

## Asset policy

- Approved fonts are mirrored from Google Fonts into immutable content-hash directories under `public/vendor/fonts/<slug>/<fingerprint>/`.
- `latest.css` is only a short-cache alias. Previous version folders are never overwritten or deleted.
- The sync script verifies the upstream font licence file from the Google Fonts repository and only downloads WOFF2 files from `fonts.gstatic.com`.
- Licence failures cause the workflow to fail visibly and do not create a mirror for the affected family.
- CDNFonts Aquire/Goldrops and the third-party CodePen reset are deliberately not copied until a suitable redistribution/web licence is verified.
- Existing files in `public/` (for example jQuery, Lucide, Marked and Highlight.js) stay at their current paths. Their exact upstream versions/usage status are catalogued separately; no aliases or speculative script tags are added.
- NPM dependencies used by the NepsenX React app are locked in `NepsenX-n/package-lock.json` and bundled by Vite. Do not duplicate those packages as global public scripts.
- Mutable APIs and user-specific JSON (IP/geolocation, weather, exchange rates, prayer times, account/session data, repository listings) must remain live and must never be frozen into this static repository.

## Monthly update

GitHub Actions runs on the first day of each month at 03:17 UTC and can also be started manually. It checks upstream CSS and licences, downloads new WOFF2 files, verifies their magic bytes and SHA-256, writes immutable versioned folders, updates aliases and regenerates `public/vendor/catalog.json`. It commits only when assets change.

Control Room registry: `NepsenX-n/frontend/public/control-room/vendor-assets.json`.
