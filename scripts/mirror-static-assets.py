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
FONT_URL = re.compile(r"""(https://fonts\.gstatic\.com/[^)'"\s]+\.woff2(?:\?[^)'"\s]*)?)""", re.I)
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

    # Scan the complete stylesheet rather than depending on one exact @font-face
    # formatting style. Google Fonts can change CSS formatting between families.
    font_urls = list(dict.fromkeys(FONT_URL.findall(css_text)))
    for font_url in font_urls:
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


def mirror_static_file(item: dict) -> dict:
    """Mirror an explicitly pinned static JS/data file after checking its licence."""
    source_url = item["url"]
    license_url = item["licenseUrl"]
    source = urllib.parse.urlparse(source_url)
    license_source = urllib.parse.urlparse(license_url)
    allowed_asset_hosts = {"cdn.jsdelivr.net", "cdnjs.cloudflare.com", "raw.githubusercontent.com"}
    allowed_license_hosts = {"cdn.jsdelivr.net", "cdnjs.cloudflare.com", "raw.githubusercontent.com"}
    if source.scheme != "https" or source.hostname not in allowed_asset_hosts:
        raise ValueError(f"Rejected static asset source: {source_url}")
    if license_source.scheme != "https" or license_source.hostname not in allowed_license_hosts:
        raise ValueError(f"Rejected license source: {license_url}")

    license_bytes = request(license_url)
    license_text = " ".join(license_bytes.decode("utf-8", errors="replace").split()).lower()
    marker = " ".join(str(item.get("licenseMarker") or "").split()).lower()
    if not marker or marker not in license_text:
        raise RuntimeError(f"Upstream licence marker missing for {item['id']}; static file not mirrored.")

    asset_bytes = request(source_url)
    if not asset_bytes:
        raise RuntimeError(f"Empty static asset: {source_url}")
    asset_hash = sha256(asset_bytes)
    license_hash = sha256(license_bytes)
    fingerprint = sha256(
        (str(item["version"]) + asset_hash + license_hash).encode("utf-8")
    )[:16]

    base = Path(item["destination"])
    if base.is_absolute() or ".." in base.parts:
        raise ValueError(f"Rejected unsafe destination for {item['id']}: {base}")
    filename = str(item["filename"])
    fixed_version_path = bool(item.get("immutableVersionPath"))
    target_relative = base / filename if fixed_version_path else base / fingerprint / filename
    target_dir = PUBLIC / target_relative.parent
    target_dir.mkdir(parents=True, exist_ok=True)
    target = PUBLIC / target_relative

    license_destination = Path(item.get("licenseDestination", str(base / fingerprint)))
    if license_destination.is_absolute() or ".." in license_destination.parts:
        raise ValueError(f"Rejected unsafe licence destination for {item['id']}: {license_destination}")
    license_filename = str(item.get("licenseFilename", "LICENSE.txt"))
    license_relative = license_destination / license_filename
    licence_target = PUBLIC / license_relative
    licence_target.parent.mkdir(parents=True, exist_ok=True)

    # Source-commit paths and content-fingerprint paths are immutable: never silently overwrite different bytes.
    if target.exists() and sha256(target.read_bytes()) != asset_hash:
        raise RuntimeError(f"Immutable asset path collision: {target}")
    if not target.exists():
        target.write_bytes(asset_bytes)
    if licence_target.exists() and sha256(licence_target.read_bytes()) != license_hash:
        raise RuntimeError(f"Immutable licence path collision: {licence_target}")
    if not licence_target.exists():
        licence_target.write_bytes(license_bytes)

    relative = "/public/" + target_relative.as_posix()
    return {
        "id": item["id"],
        "label": item.get("label", item["id"]),
        "status": "mirrored",
        "version": str(item["version"]),
        "sourceUrl": source_url,
        "path": relative,
        "sha256": asset_hash,
        "bytes": len(asset_bytes),
        "contentType": item.get("contentType", "application/octet-stream"),
        "licenseUrl": license_url,
        "licenseSha256": license_hash,
        "licensePath": "/public/" + license_relative.as_posix(),
        "fingerprint": fingerprint,
        "pathMode": "source-commit" if fixed_version_path else "content-fingerprint",
        "dataLicenseUrl": item.get("dataLicenseUrl"),
        "dataLicense": item.get("dataLicense"),
        "purpose": item.get("purpose", ""),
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
    static_results = []
    for item in config.get("staticFiles", []):
        try:
            static_results.append(mirror_static_file(item))
            print(f"OK {item['id']}: static file mirrored")
        except Exception as exc:
            failures.append({"slug": item.get("id"), "error": str(exc)})
            static_results.append({"id": item.get("id"), "label": item.get("label"), "status": "failed-sync", "error": str(exc)})
            print(f"ERROR {item.get('id')}: {exc}", file=sys.stderr)

    catalog = {
        "schemaVersion": 1,
        "name": "NepsenX immutable vendor asset catalog",
        "origin": "https://content.nepsenx.us.ci",
        "generatedAt": datetime.now(timezone.utc).isoformat(),
        "policy": config.get("mirrorPolicy", {}),
        "fonts": results,
        "staticFiles": static_results,
        "cursorPack": config.get("cursorPack"),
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
    static_count = sum(1 for x in static_results if x.get("status") == "mirrored")
    print(f"Mirrored {mirrored_count} / {len(config.get('fonts', []))} font families and {static_count} / {len(config.get('staticFiles', []))} static files.")
    return 0 if mirrored_count or static_count else 1

if __name__ == "__main__":
    raise SystemExit(main())
