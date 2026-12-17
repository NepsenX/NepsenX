#!/usr/bin/env python3
"""Mirror legally licensed Google Fonts as immutable Cloudflare Pages assets.

- Downloads CSS from fonts.googleapis.com with a browser User-Agent.
- Requires a recognised licence file in google/fonts before mirroring.
- Downloads only WOFF2 files from fonts.gstatic.com.
- Uses content fingerprints for immutable version directories.
- Keeps old versions; latest.css is a short-cache alias.
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PUBLIC = ROOT / "public"
SOURCES = ROOT / "vendor-sources.json"
CATALOG = PUBLIC / "vendor" / "catalog.json"
UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
TIMEOUT = 35
FONT_URL = re.compile(r"""url\((['"]?)(https://[^)'"]+\.woff2(?:\?[^)'"]*)?)\1\)""", re.I)
FACE_BLOCK = re.compile(r"@font-face\s*\{[^}]*\}", re.I | re.S)

def request(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as response:
        data = response.read()
        if response.status < 200 or response.status >= 300:
            raise RuntimeError(f"HTTP {response.status}: {url}")
        return data

def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()

def find_license(folder: str) -> tuple[str, bytes, str] | None:
    candidates = [
        ("ofl", "OFL.txt"),
        ("apache", "LICENSE.txt"),
        ("apache", "LICENSE"),
        ("ufl", "UFL.txt"),
        ("ufl", "LICENCE.txt"),
        ("ufl", "LICENSE.txt"),
    ]
    accepted = (
        "SIL OPEN FONT LICENSE",
        "APACHE LICENSE",
        "UBUNTU FONT LICENCE",
        "UBUNTU FONT LICENSE",
    )
    for namespace, filename in candidates:
        url = f"https://raw.githubusercontent.com/google/fonts/main/{namespace}/{folder}/{filename}"
        try:
            data = request(url)
            text = data.decode("utf-8", errors="replace").upper()
            if any(marker in text for marker in accepted):
                return url, data, filename
        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError):
            continue
    return None

def mirror_one(item: dict) -> dict:
    slug = item["slug"]
    css_url = item["cssUrl"]
    parsed_css = urllib.parse.urlparse(css_url)
    if parsed_css.scheme != "https" or parsed_css.hostname != "fonts.googleapis.com":
        raise ValueError(f"Rejected non-Google CSS source for {slug}")
    license_result = find_license(item["googleFontsFolder"])
    if not license_result:
        return {
            "slug": slug,
            "label": item["label"],
            "status": "blocked-license-not-verified",
            "sourceCss": css_url,
            "license": "No accepted upstream license file found; not mirrored.",
            "mirror": False,
        }
    license_url, license_bytes, license_name = license_result
    css_bytes = request(css_url)
    css_text = css_bytes.decode("utf-8")
    replacements: dict[str, str] = {}
    files: list[dict] = []

    for block in FACE_BLOCK.findall(css_text):
        urls = FONT_URL.findall(block)
        for _quote, font_url in urls:
            parsed_font = urllib.parse.urlparse(font_url)
            if parsed_font.scheme != "https" or parsed_font.hostname != "fonts.gstatic.com":
                raise ValueError(f"Rejected external font file URL for {slug}: {font_url}")
            if font_url in replacements:
                continue
            font_bytes = request(font_url)
            if len(font_bytes) < 16 or font_bytes[:4] != b"wOF2":
                raise ValueError(f"Downloaded file is not a WOFF2 font: {font_url}")
            digest = sha256(font_bytes)
            original_name = Path(urllib.parse.unquote(parsed_font.path)).name
            safe_name = re.sub(r"[^A-Za-z0-9._-]", "-", original_name)
            local_name = f"{Path(safe_name).stem}-{digest[:10]}.woff2"
            replacements[font_url] = local_name
            files.append({
                "file": local_name,
                "sourceUrl": font_url,
                "sha256": digest,
                "bytes": len(font_bytes),
                "data": font_bytes,
            })
    if not files:
        raise RuntimeError(f"No WOFF2 files found for {slug}")

    source_hash = sha256(css_bytes + b"".join(f["sha256"].encode() for f in files) + sha256(license_bytes).encode())
    version = source_hash[:16]
    family_root = PUBLIC / "vendor" / "fonts" / slug
    version_root = family_root / version
    files_dir = version_root / "files"
    files_dir.mkdir(parents=True, exist_ok=True)

    rewritten = css_text
    public_prefix = f"/public/vendor/fonts/{slug}/{version}/files/"
    for file in files:
        rewritten = rewritten.replace(
            file["sourceUrl"],
            public_prefix + file["file"],
        )
        target = files_dir / file["file"]
        if not target.exists():
            target.write_bytes(file["data"])
    (version_root / "style.css").write_text(rewritten, encoding="utf-8")
    (version_root / "LICENSE.txt").write_bytes(license_bytes)

    alias = family_root / "latest.css"
    alias.parent.mkdir(parents=True, exist_ok=True)
    alias.write_text(
        f"/* Generated from {css_url}; immutable version {version}. */\n"
        f"@import url('/public/vendor/fonts/{slug}/{version}/style.css');\n",
        encoding="utf-8",
    )

    clean_files = [
        {k: v for k, v in file.items() if k != "data"}
        | {"path": f"/public/vendor/fonts/{slug}/{version}/files/{file['file']}"}
        for file in files
    ]
    return {
        "slug": slug,
        "label": item["label"],
        "status": "mirrored",
        "version": version,
        "sourceCss": css_url,
        "license": license_url,
        "licenseType": license_name,
        "licenseSha256": sha256(license_bytes),
        "stylesheet": f"/public/vendor/fonts/{slug}/latest.css",
        "immutableStylesheet": f"/public/vendor/fonts/{slug}/{version}/style.css",
        "files": clean_files,
    }

def main() -> int:
    config = json.loads(SOURCES.read_text(encoding="utf-8"))
    previous = {}
    if CATALOG.exists():
        try:
            previous = json.loads(CATALOG.read_text(encoding="utf-8"))
        except Exception:
            previous = {}
    results = []
    failures = []
    for item in config.get("fonts", []):
        try:
            results.append(mirror_one(item))
            print(f"OK {item['slug']}: {results[-1]['status']}")
        except Exception as exc:
            failures.append({"slug": item.get("slug"), "error": str(exc)})
            results.append({"slug": item.get("slug"), "label": item.get("label"), "status": "failed-sync", "mirror": False, "error": str(exc)})
            print(f"ERROR {item.get('slug')}: {exc}", file=sys.stderr)
    catalog = {
        "schemaVersion": 1,
        "name": "NepsenX immutable vendor asset catalog",
        "origin": "https://content.nepsenx.us.ci",
        "generatedAt": datetime.now(timezone.utc).isoformat(),
        "policy": config.get("mirrorPolicy", {}),
        "fonts": results,
        "externalAssetsNotMirrored": config.get("externalAssetsNotMirrored", []),
        "liveSourcesNeverMirror": config.get("liveSourcesNeverMirror", []),
        "previousCatalogPreserved": bool(previous),
        "failures": failures,
    }
    CATALOG.parent.mkdir(parents=True, exist_ok=True)
    CATALOG.write_text(json.dumps(catalog, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    mirrored_count = sum(1 for x in results if x.get("status") == "mirrored")
    if failures:
        print(f"{len(failures)} font source(s) need review; successful mirrors are preserved and listed in the catalogue.")
    print(f"Mirrored {mirrored_count} / {len(config.get('fonts', []))} font families.")
    return 0 if mirrored_count else 1

if __name__ == "__main__":
    raise SystemExit(main())
