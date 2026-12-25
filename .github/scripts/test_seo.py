import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from seo import BASE, canonical_for, check_pages, sitemap_urls, write_sitemap
from indexnow import changes, safe_url


def page(rel):
    return (
        '<html><head><title>Research</title>'
        '<meta name="description" content="Research page">'
        '<meta name="viewport" content="width=device-width">'
        f'<link rel="canonical" href="{canonical_for(rel)}">'
        '<script type="application/ld+json">{"@context":"https://schema.org","@type":"WebPage"}</script>'
        '</head><body><h1>Research</h1></body></html>'
    )


class SeoTests(unittest.TestCase):
    def test_inventory_excludes_redirect_verification(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "index.html").write_text(page("index.html"))
            (root / "lab").mkdir()
            (root / "lab/index.html").write_text(page("lab/index.html"))
            (root / "legacy.html").write_text('<meta name="robots" content="noindex, follow"><meta http-equiv="refresh" content="0; url=./">')
            (root / "googleabc123.html").write_text("google-site-verification: googleabc123.html")
            (root / ".github").mkdir()
            (root / ".github/hidden.html").write_text("not a public file")
            urls, errors = check_pages(root)
            self.assertEqual(errors, [])
            self.assertEqual(set(urls), {BASE, BASE+"lab/"})
            write_sitemap(root/"sitemap.xml", urls)
            self.assertEqual(sitemap_urls(root/"sitemap.xml"), set(urls))

    def test_llms_requires_current_canonical_urls(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "index.html").write_text(page("index.html"))
            (root / "expertise").mkdir()
            (root / "expertise/index.html").write_text(page("expertise/index.html"))
            (root / "legacy.html").write_text('<meta name="robots" content="noindex">')
            (root / "llms.txt").write_text(f"[Hub]({BASE}expertise/)\n[External](https://example.com/)\n[Sitemap]({BASE}sitemap.xml)")
            _, errors = check_pages(root)
            self.assertEqual(errors, [])
            (root / "llms.txt").write_text(f"[Alias]({BASE}legacy.html)\n[Unpublished]({BASE}expertise/new.html)\n")
            _, errors = check_pages(root)
            self.assertEqual(len([e for e in errors if e.startswith("llms.txt:")]), 2)

    def test_invalid_page_and_missing_anchor(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "index.html").write_text(page("index.html").replace("Research</h1>", 'Research</h1><a href="#missing">link</a>'))
            (root / "bad.html").write_text("<h1>Bad</h1>")
            _, errors = check_pages(root)
            self.assertTrue(any("bad.html: expected one canonical" in e for e in errors))
            self.assertTrue(any("missing static anchor" in e for e in errors))

    def test_indexnow_scope_and_initial_urls(self):
        self.assertTrue(safe_url(BASE+"pages/about.html"))
        self.assertFalse(safe_url("https://ahmadspm.github.io/other/"))
        self.assertFalse(safe_url(BASE+"?query=1"))
        self.assertFalse(safe_url(BASE+"../another"))
        urls = {BASE: "index.html", BASE+"lab/": "lab/index.html"}
        self.assertEqual(changes("", "HEAD", urls), set(urls))

    def test_changed_urls_and_removals(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            write_sitemap(root/"sitemap.xml", {BASE+"old.html", BASE})
            xml = (root/"sitemap.xml").read_text()
            with patch("indexnow.subprocess.run") as run:
                run.side_effect = [
                    type("Result", (), {"returncode": 0, "stdout": xml})(),
                    type("Result", (), {"stdout": "index.html\n"})(),
                ]
                urls = {BASE: "index.html", BASE+"lab/": "lab/index.html"}
                self.assertEqual(changes("old", "new", urls), {BASE, BASE+"lab/", BASE+"old.html"})


if __name__ == "__main__":
    unittest.main()
