#!/usr/bin/env python3
"""Generate and validate a canonical sitemap for the public research portfolio."""
import argparse
import json
import re
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import quote, unquote, urljoin, urlsplit
from xml.etree import ElementTree as ET

BASE = "https://ahmadspm.github.io/research-info/"
NS = "http://www.sitemaps.org/schemas/sitemap/0.9"
ET.register_namespace("", NS)


def canonical_for(path):
    return BASE + quote(path.removesuffix("index.html") if path == "index.html" or path.endswith("/index.html") else path, safe="/")


class Page(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.meta = {}
        self.canonicals = []
        self.links = []
        self.ids = set()
        self.title = ""
        self.in_title = False
        self.h1 = 0
        self.jsonld = []
        self.in_jsonld = False
        self.jsonld_text = ""
        self.refresh = False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if a.get("id"):
            self.ids.add(a["id"])
        if tag == "a" and a.get("name"):
            self.ids.add(a["name"])
        if tag == "meta":
            name = (a.get("name") or "").lower()
            if name:
                self.meta.setdefault(name, []).append(a.get("content") or "")
            if (a.get("http-equiv") or "").lower() == "refresh":
                self.refresh = True
        if tag == "link" and "canonical" in (a.get("rel") or "").lower().split():
            self.canonicals.append(a.get("href") or "")
        if tag == "title":
            self.in_title = True
        if tag == "h1":
            self.h1 += 1
        if tag == "script" and (a.get("type") or "").lower() == "application/ld+json":
            self.in_jsonld = True
            self.jsonld_text = ""
        for k in ("href", "src"):
            if a.get(k) and not (tag == "link" and "canonical" in (a.get("rel") or "").lower().split()):
                self.links.append(a[k])

    def handle_endtag(self, tag):
        if tag == "title":
            self.in_title = False
        if tag == "script" and self.in_jsonld:
            self.jsonld.append(self.jsonld_text)
            self.in_jsonld = False

    def handle_data(self, data):
        if self.in_title:
            self.title += data
        if self.in_jsonld:
            self.jsonld_text += data

    @property
    def noindex(self):
        directives = self.meta.get("robots", []) + self.meta.get("googlebot", []) + self.meta.get("bingbot", [])
        return any(re.search(r"\b(?:noindex|none)\b", d, re.I) for d in directives)


def is_helper(rel, source):
    # Verification artifacts are not actual research pages.
    return (
        rel == "404.html"
        or bool(re.fullmatch(r"google[0-9a-f]+\.html", rel, re.I))
        or source.lstrip().lower().startswith("google-site-verification:")
        or source.lstrip().lower().startswith("yandex-verification:")
    )


def inventory(root):
    """Return all source HTML pages and excluded helper files."""
    pages, helpers = {}, set()
    for path in sorted(root.rglob("*.html")):
        rel = path.relative_to(root).as_posix()
        if any(p.startswith(".") for p in Path(rel).parts) or path.is_symlink():
            continue
        source = path.read_text(encoding="utf-8")
        if is_helper(rel, source):
            helpers.add(rel)
            continue
        page = Page()
        page.feed(source)
        page.close()
        pages[rel] = page
    return pages, helpers


def check_llms(root, canonical):
    """Validate optional AI discovery guide links within this project only."""
    guide = root / "llms.txt"
    if not guide.exists():
        return []
    errors = []
    for url in re.findall(r"\[[^\]\n]+\]\((https?://[^)\s]+)\)", guide.read_text(encoding="utf-8")):
        if not url.startswith(BASE):
            continue
        if url == BASE + "sitemap.xml":
            # The sitemap is generated and validated by the caller.
            continue
        target = urlsplit(url)
        rel = unquote(target.path[len("/research-info/"):])
        if not rel or rel.endswith("/") or rel.endswith(".html"):
            if url not in canonical:
                errors.append(f"llms.txt: target is not a canonical indexable HTML URL: {url}")
        elif target.query or target.fragment or ".." in Path(rel).parts or not (root / rel).is_file():
            errors.append(f"llms.txt: invalid or missing project resource: {url}")
    return errors


def check_pages(root):
    pages, helpers = inventory(root)
    errors = []
    canonical = {}
    for rel, p in pages.items():
        if p.noindex:
            continue
        url = canonical_for(rel)
        if p.refresh:
            errors.append(f"{rel}: indexable page uses meta-refresh")
        if p.canonicals != [url]:
            errors.append(f"{rel}: expected one canonical {url}, found {p.canonicals}")
        if not p.title.strip():
            errors.append(f"{rel}: missing title")
        if not any(t.strip() for t in p.meta.get("description", [])):
            errors.append(f"{rel}: missing meta description")
        if not p.meta.get("viewport"):
            errors.append(f"{rel}: missing viewport meta")
        if p.h1 != 1:
            errors.append(f"{rel}: expected one H1, got {p.h1}")
        if not p.jsonld:
            errors.append(f"{rel}: missing JSON-LD")
        for raw in p.jsonld:
            try:
                obj = json.loads(raw)
                if not isinstance(obj, (dict, list)):
                    raise ValueError("JSON-LD must be an object or array")
            except ValueError as e:
                errors.append(f"{rel}: invalid JSON-LD: {e}")
        if url in canonical:
            errors.append(f"{rel}: duplicate canonical URL {url}")
        canonical[url] = rel
    for rel, p in pages.items():
        for href in p.links:
            target = urlsplit(urljoin(BASE + quote(rel, safe="/"), href))
            if target.scheme != "https" or target.netloc != "ahmadspm.github.io" or not target.path.startswith("/research-info/"):
                continue
            target_rel = unquote(target.path[len("/research-info/"):])
            if not target_rel or target_rel.endswith("/"):
                target_rel += "index.html"
            if ".." in Path(target_rel).parts:
                errors.append(f"{rel}: invalid project path {href}")
                continue
            target_path = root / target_rel
            if not target_path.is_file():
                errors.append(f"{rel}: missing internal link {href}")
            elif target.fragment and target_rel in pages and unquote(target.fragment) not in pages[target_rel].ids:
                errors.append(f"{rel}: missing static anchor {href}")
    errors.extend(check_llms(root, canonical))
    return canonical, errors


def sitemap_urls(path):
    tree = ET.parse(path)
    if tree.getroot().tag != f"{{{NS}}}urlset":
        raise ValueError("sitemap root must be urlset with the sitemap namespace")
    urls = []
    for item in tree.getroot().findall(f"{{{NS}}}url"):
        loc = item.find(f"{{{NS}}}loc")
        if loc is None or not loc.text or not loc.text.strip():
            raise ValueError("sitemap contains a missing or empty loc")
        urls.append(loc.text.strip())
    if len(urls) != len(set(urls)):
        raise ValueError("duplicate sitemap URLs")
    return set(urls)


def write_sitemap(path, urls):
    root = ET.Element(f"{{{NS}}}urlset")
    for url in sorted(urls):
        item = ET.SubElement(root, f"{{{NS}}}url")
        ET.SubElement(item, f"{{{NS}}}loc").text = url
    ET.indent(root)
    ET.ElementTree(root).write(path, encoding="utf-8", xml_declaration=True)
    with path.open("ab") as out:
        out.write(b"\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["generate", "check"])
    parser.add_argument("--root", type=Path, default=Path.cwd())
    args = parser.parse_args()
    root = args.root.resolve()
    urls, errors = check_pages(root)
    if errors:
        raise SystemExit("\n".join(errors))
    sitemap = root / "sitemap.xml"
    try:
        existing = sitemap_urls(sitemap)
    except (OSError, ET.ParseError, ValueError) as exc:
        if args.mode == "check":
            raise SystemExit(f"Invalid sitemap: {exc}")
        existing = set()
    if set(urls) != existing:
        if args.mode == "generate":
            write_sitemap(sitemap, urls)
            print(f"Regenerated sitemap with {len(urls)} canonical pages.")
        else:
            raise SystemExit(
                "Sitemap differs from canonical source pages.\n"
                + "Missing: " + repr(sorted(set(urls) - existing))
                + "\nUnexpected: " + repr(sorted(existing - set(urls)))
                + "\nRun: python .github/scripts/seo.py generate"
            )
    else:
        print(f"Sitemap contains all {len(urls)} canonical pages; no drift.")
    print("Validated titles, descriptions, viewport, H1, canonical URLs, JSON-LD, static project links and llms.txt project references.")


if __name__ == "__main__":
    main()
