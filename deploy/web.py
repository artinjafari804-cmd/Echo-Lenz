"""Serve the public site and interactive examples independently of the local Studio."""

import os
from pathlib import Path
import re
import tempfile

from scripts.build_web import build, PAGES

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse, PlainTextResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles

_public = tempfile.TemporaryDirectory(prefix="echo-lenz-web-")
DOCS = Path(_public.name)
build(DOCS)
PUBLIC_PAGES = {"index.html", "about.html", "fa.html", "demo.html", "cheatsheet.html"}


def create_app() -> FastAPI:
    # Only deployment configuration controls canonical URLs, never a request's Host.
    origin = os.environ.get("RENDER_EXTERNAL_URL", "http://127.0.0.1:8000").rstrip("/")
    if origin != "http://127.0.0.1:8000" and not re.fullmatch(r"https://[A-Za-z0-9.-]+", origin):
        raise ValueError("Expected an HTTPS origin for RENDER_EXTERNAL_URL")
    token = os.environ.get("GOOGLE_SITE_VERIFICATION", "").strip()
    if token and not re.fullmatch(r"[a-zA-Z0-9_-]+", token):
        raise ValueError("Set GOOGLE_SITE_VERIFICATION to the HTML tag's content value only")

    def render(filename: str) -> str:
        source = (DOCS / filename).read_text(encoding="utf-8")
        return source.replace(PAGES, origin + "/")

    pages = {name: render(name) for name in PUBLIC_PAGES}
    if token:
        tag = f'<meta name="google-site-verification" content="{token}">'
        pages["index.html"] = pages["index.html"].replace("</head>", tag + "\n</head>", 1)
    sitemap = render("sitemap.xml")
    site = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    site.mount("/assets", StaticFiles(directory=DOCS / "assets"), name="assets")

    @site.api_route("/healthz", methods=["GET", "HEAD"])
    def health():
        return PlainTextResponse("ok", headers={"X-Robots-Tag": "noindex"})

    @site.api_route("/robots.txt", methods=["GET", "HEAD"])
    def robots():
        return PlainTextResponse(f"User-agent: *\nAllow: /\nSitemap: {origin}/sitemap.xml\n")

    @site.api_route("/sitemap.xml", methods=["GET", "HEAD"])
    def locations():
        return Response(sitemap, media_type="application/xml")

    @site.api_route("/", methods=["GET", "HEAD"])
    def home():
        return HTMLResponse(pages["index.html"])

    @site.api_route("/{filename}", methods=["GET", "HEAD"])
    def page(filename: str):
        if filename == "index.html":
            return RedirectResponse("/", status_code=301)
        if filename not in pages:
            raise HTTPException(404)
        return HTMLResponse(pages[filename])

    return site


app = create_app()
