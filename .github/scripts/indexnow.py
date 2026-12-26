#!/usr/bin/env python3
"""Notify IndexNow after a confirmed successful GitHub Pages deployment."""
import argparse
import json
import re
import subprocess
import time
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen
from xml.etree import ElementTree as ET
from seo import BASE, NS, Page, check_pages, sitemap_urls

ENDPOINT = "https://api.indexnow.org/indexnow"


def safe_url(url):
    u = urlsplit(url)
    return (
        url.startswith(BASE) and u.scheme == "https"
        and u.netloc == urlsplit(BASE).netloc and not u.fragment and not u.query
        and ".." not in u.path.split("/")
    )


def changes(previous, current, urls):
    """Use deployed git commit differences, not pending main changes."""
    if not previous:
        return set(urls)
    result = subprocess.run(
        ["git", "show", f"{previous}:sitemap.xml"],
        capture_output=True, text=True, check=False,
    )
    if result.returncode:
        return set(urls)
    try:
        old = {
            e.text.strip() for e in ET.fromstring(result.stdout).findall(f".//{{{NS}}}loc")
            if e.text and safe_url(e.text.strip())
        }
    except ET.ParseError:
        return set(urls)
    diff = subprocess.run(
        ["git", "diff", "--name-only", previous, current],
        capture_output=True, text=True, check=True,
    ).stdout.splitlines()
    return (old ^ set(urls)) | {url for url, rel in urls.items() if rel in diff}


def request(url, data=None):
    return urlopen(Request(url, data=data, headers={
        "User-Agent": "AcademicPortfolioSEO/1.0",
        "Content-Type": "application/json; charset=utf-8",
        "Accept": "*/*",
    }), timeout=20)


def verify_live(sitemap, key, key_url, selected, current):
    with request(BASE + "sitemap.xml") as response:
        root = ET.fromstring(response.read())
        live = {e.text.strip() for e in root.findall(f".//{{{NS}}}loc") if e.text}
    if live != sitemap:
        raise ValueError("Deployed sitemap does not match the successful deployment commit")
    with request(key_url) as response:
        if response.read().decode("utf-8").strip() != key:
            raise ValueError("Published IndexNow key does not match repository key")
    for url in sorted(selected & set(current)):
        with request(url) as response:
            if response.status != 200 or response.geturl() != url:
                raise ValueError(f"Canonical URL not directly available: {url}")
            page = Page()
            page.feed(response.read().decode("utf-8", errors="replace"))
            if page.noindex or page.canonicals != [url]:
                raise ValueError(f"Live page is not self-canonical/indexable: {url}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--key-file", type=Path, required=True)
    parser.add_argument("--previous", default="")
    parser.add_argument("--current", default="HEAD")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    key = args.key_file.read_text().strip()
    if not re.fullmatch("[A-Za-z0-9-]{8,128}", key) or args.key_file.name != f"{key}.txt":
        raise SystemExit("Key file must be named <key>.txt and contain the matching public key")
    key_url = BASE + args.key_file.name
    urls, errors = check_pages(Path.cwd())
    if errors:
        raise SystemExit("\n".join(errors))
    sitemap = sitemap_urls(Path("sitemap.xml"))
    if sitemap != set(urls):
        raise SystemExit("Source sitemap is stale; wait for the corrected deployment before submitting")
    chosen = changes(args.previous, args.current, urls)
    if not all(safe_url(u) for u in chosen):
        raise SystemExit("Unexpected URL outside the project: refusing submission")
    if not chosen:
        print("No changed canonical URLs to notify.")
        return
    if args.dry_run:
        print(json.dumps({"host": urlsplit(BASE).hostname, "keyLocation": key_url, "urlList": sorted(chosen)}, indent=2))
        return
    for attempt in range(3):
        try:
            verify_live(sitemap, key, key_url, chosen, urls)
            break
        except (OSError, ValueError, ET.ParseError) as exc:
            if attempt == 2:
                raise SystemExit(f"Live deployment verification failed: {exc}")
            print(f"Waiting for Pages propagation: {exc}")
            time.sleep(15)
    payload = json.dumps({"host": urlsplit(BASE).hostname, "key": key,
                          "keyLocation": key_url, "urlList": sorted(chosen)}).encode("utf-8")
    try:
        with request(ENDPOINT, payload) as response:
            if response.status not in (200, 202):
                raise SystemExit(f"Unexpected IndexNow response {response.status}")
            print(f"IndexNow accepted {len(chosen)} URL notifications (HTTP {response.status}). This does not guarantee indexing.")
    except HTTPError as exc:
        raise SystemExit(f"IndexNow submission failed with HTTP {exc.code}; no automatic retry or resubmission.")


if __name__ == "__main__":
    main()
