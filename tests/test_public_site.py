"""Check the Render site without a network connection or model weights."""

import os
import unittest
from unittest.mock import patch
from xml.etree import ElementTree

from fastapi.testclient import TestClient

from deploy.web import create_app, PAGES


class PublicSiteTest(unittest.TestCase):
    def setUp(self):
        self.origin = "https://example.onrender.com"
        with patch.dict(os.environ, RENDER_EXTERNAL_URL=self.origin, GOOGLE_SITE_VERIFICATION=""):
            self.client = TestClient(create_app())

    def test_sitemap_and_canonical_links(self):
        robots = self.client.get("/robots.txt")
        self.assertIn(f"Sitemap: {self.origin}/sitemap.xml", robots.text)
        sitemap = self.client.get("/sitemap.xml")
        urls = {e.text for e in ElementTree.fromstring(sitemap.content).findall(".//{*}loc")}
        self.assertEqual(urls, {self.origin + p for p in ("/", "/about.html", "/fa.html", "/demo.html", "/cheatsheet.html")})
        for url in urls:
            path = url.removeprefix(self.origin)
            page = self.client.get(path, headers={"Host": "not-the-site.invalid"})
            self.assertEqual(page.status_code, 200)
            self.assertIn(f'<link rel="canonical" href="{url}">', page.text)
            self.assertNotIn(PAGES, page.text)
            self.assertNotIn("google-site-verification", page.text)
            self.assertEqual(self.client.head(path).status_code, 200)

    def test_demo_and_private_files(self):
        self.assertEqual(self.client.get("/healthz").text, "ok")
        self.assertEqual(self.client.get("/index.html", follow_redirects=False).status_code, 301)
        self.assertEqual(self.client.get("/assets/demo-vectors.json").json()["dimensions"], 512)
        for path in ("/.env", "/.git/config", "/scripts/server.py", "/deploy/web.py",
                     "/assets/%2e%2e/index.html", "/docs", "/openapi.json", "/missing.html"):
            self.assertEqual(self.client.get(path).status_code, 404, path)

    def test_public_studio(self):
        html = self.client.get("/").text
        for marker in ('id="searchBtn"', 'id="textQuery"', 'id="fileInput"', 'id="publicEngine"'):
            self.assertIn(marker, html)
        self.assertNotRegex(html, r'(?i)our team|href="#team"|id="team"|team-\w+\.jpeg|127\.0\.0\.1:8767')
        self.assertEqual(self.client.get("/assets/team-artin.jpeg").status_code, 404)
        catalog = self.client.get("/assets/catalog/index.json").json()
        self.assertEqual(len(catalog["rows"]), 10000)
        for key, width in [("clip", 512), ("dino", 384), ("visual", 192)]:
            data = self.client.get("/assets/catalog/" + key + ".dat")
            self.assertEqual(len(data.content), 10000 * width)

    def test_optional_google_tag(self):
        with patch.dict(os.environ, GOOGLE_SITE_VERIFICATION="public-test_value"):
            client = TestClient(create_app())
            self.assertIn('name="google-site-verification" content="public-test_value"',
                          client.get("/").text.split("</head>")[0])
        with patch.dict(os.environ, GOOGLE_SITE_VERIFICATION="<invalid>"):
            with self.assertRaises(ValueError):
                create_app()
