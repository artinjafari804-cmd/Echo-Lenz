"""Generate the public Studio without private API connections or team content."""
from pathlib import Path
import re
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
SITE = ROOT / "site"
PAGES = "https://artinjafari804-cmd.github.io/Echo-Lenz/"
ENGINE = """<div class="public-engine">
<label id="engineLabel" for="publicEngine">Search method</label>
<select id="publicEngine"><option value="auto">Auto</option><option value="quick">Quick search</option>
<option value="clip">OpenCLIP · AI</option><option value="dino">DINOv2 · Image</option></select>
<small id="engineNote" aria-live="polite"></small></div>"""
LINKS = """<div class="public-links">
<a href="./?lang=fa#studio" lang="fa" dir="rtl">اکو لنز · جست‌وجوی عکس با متن و تصویر</a>
<a href="fa.html" lang="fa">راهنمای فارسی</a>
<a href="about.html">How Echo Lenz works</a><a href="cheatsheet.html">Technical guide</a>
<a href="https://storage.googleapis.com/openimages/web/index.html" rel="noopener">Open Images</a>
</div>"""


def one(source, before, after):
    if source.count(before) != 1:
        raise ValueError(f"Expected one UI marker: {before[:65]}")
    return source.replace(before, after, 1)


def studio():
    source = (SITE / "index.html").read_text("utf-8")
    overview = (DOCS / "index.html").read_text("utf-8")
    meta = overview[overview.index("<title>"):overview.index('<link rel="stylesheet"')]
    meta = meta.replace("Echo Lenz | Image and Text Search with OpenCLIP and DINOv2",
                        "Echo Lenz | اکو لنز · Image and Text Search")
    meta = re.sub(r"Find similar images by photo, crop, or text with Echo Lenz\.[^\"<\n]+",
                  "Search 10,000 images by text, photo or crop in Echo Lenz. اکو لنز برای جست‌وجوی تصویر با متن یا عکس در مرورگر.", meta)
    source = source[:source.index('<meta content="Echo Lenz')] + meta + source[source.index('<style>'):]
    source = re.sub(r'<section class="view" id="team">.*?</section>', '', source, flags=re.S)
    source = re.sub(r'<a [^>]*href="#team"[^>]*>.*?</a>', '', source)
    source = source.replace(",'technology','team'", ",'technology'")
    source = source.replace("['.team-roster',T[code].navTeam],", "")
    team_keys = r"(?:navTeam|team(?:Button|Challenge|K|H|P|[1-3]p?))"
    source = re.sub(r"""["']?""" + team_keys + r"""["']?\s*:\s*(?:"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'),?""", '', source)
    source = source.replace("the project, the team,", "the project,").replace("Projekt, Team oder", "Projekt oder")
    source = source.replace('Echo Lenz — Find What Looks Alike','Echo Lenz | اکو لنز · Image and Text Search')
    source = one(source, '</head>', '<link rel="icon" href="assets/embedded/image-9cafd16df7ddc6af.webp"><link rel="stylesheet" href="assets/studio-web.css"><script src="assets/studio-web.js"></script></head>')
    source = one(source, '</footer>', LINKS+'</footer>')
    source = one(source, '<div class="model-switch">', ENGINE+'<div class="model-switch">')
    source = one(source, '<option value="en">English</option>',
                 '<option value="en">English</option><option value="fa">فارسی</option>')
    source = one(source, "if(!LANGS.includes(activeLang))activeLang='en';",
                 """LANGS.push('fa');visualAltCopy.fa=['لنز دوربین','دوربین','قهوه‌ساز','رصدخانه'];window.echoWeb.localize(T);
if(new URLSearchParams(location.search).get('lang')==='fa')activeLang='fa';
if(!LANGS.includes(activeLang))activeLang='en';""")
    # Keep local processing and usage statistics on this device.
    source = source.replace("http://127.0.0.1:8767", "")
    source = source.replace("fetch(base+", "window.echoWeb.request(base+")
    source = source.replace("fetch(base()+", "window.echoWeb.request(base()+")
    source = one(source, "const allowInternet=!!(consent.checked||photo.isDemo)", "const allowInternet=false")
    source = one(source, "if(!allowInternet){toast(trf('consentRequired'));return true;}", "if(!allowInternet)return true;")
    source = source.replace("localOnly:false", "localOnly:true")
    source = one(source, "let pending=faceOnly?1:2;", "let pending=1;")
    source = one(source, "const faceOnly=window.echoLenzFaceReference?.query===cleaned;", "const faceOnly=false;")
    source = one(source, "window.echoWeb.request(base+'/internet-search'", "if(!state.localOnly)window.echoWeb.request(base+'/internet-search'")
    source = one(source, "state.internal=rows;", "state.internal=rows;state.method=data.method;")
    source = one(source, 'target.innerHTML=webSection+localSection;', 'target.innerHTML=localSection;')
    source = one(source, "const localSection=(internal.length||", "const localSection=(internalReady||internal.length||")
    source = one(source, '$'+'{esc(sectionText[2])}', 'Open Images')
    source = one(source, '<span class="result-source">Echo Lenz Simple</span>',
                 '<span class="result-source">'+ '$' + "{esc(state.method||'Echo Lenz')}</span>")
    source = one(source, "function visualChart(key,state){", "function visualChart(key,state){if(state?.localOnly)return '';")
    source = one(source, "async function requestVisualSimilarity(state,signal){",
                 "async function requestVisualSimilarity(state,signal){if(state?.localOnly)return;")
    source = one(source, 'controller.abort(),150000', 'controller.abort(),220000')
    source = source.replace("recentDemoIds.length>40", "recentDemoIds.length>3")
    # Provider-dependent scripts require a private, authenticated server.
    source = re.sub(r'<script src="/(?:face-presets|extra-face|face-renderer|nearby-places|location-share)\.js[^"]*"(?: defer)?></script>', '', source)
    source = re.sub(r'<link rel="stylesheet" href="/extra-face\.css[^"]*">', '', source)
    source = source.replace('href="/studio-polish.css', 'href="assets/studio-polish.css')
    source = source.replace('src="/search-categories.js', 'src="assets/search-categories.js')
    source = source.replace('src="/assets/', 'src="assets/').replace("url(/assets/", "url(assets/")
    source = source.replace("url('/assets/", "url('assets/").replace('url("/assets/', 'url("assets/')
    if re.search(r'(?i)our team|href="#team"|id="team"|team-\w+\.jpeg|تیم ما|navTeam', source):
        raise ValueError("Team section found in public export")
    return source


def public_pages():
    pages = {f.name: f.read_text("utf-8") for f in DOCS.glob("*.html")}
    overview = pages["index.html"]
    about = re.sub(r'<link rel="alternate".*?\n', '', overview)
    for attr in ['href="', 'content="', '"url": "']:
        about = about.replace(attr+PAGES+'"', attr+PAGES+'about.html"')
    about = about.replace('href="demo.html">Try the interactive demo ↗', 'href="./#studio">Open Studio ↗')
    pages["about.html"] = about
    pages["index.html"] = studio()
    sitemap = (DOCS / "sitemap.xml").read_text("utf-8")
    pages["sitemap.xml"] = sitemap.replace("</urlset>", "  <url><loc>"+PAGES+"about.html</loc></url>\n</urlset>")
    return pages


def build(path):
    path.mkdir(exist_ok=True, parents=True)
    assets = path / "assets"
    shutil.copytree(DOCS / "assets", assets, dirs_exist_ok=True)
    shutil.copyfile(SITE / "search-categories.js", assets / "search-categories.js")
    css = (SITE / "studio-polish.css").read_text("utf-8").replace("/assets/echo-display.ttf", "echo-display.ttf")
    (assets / "studio-polish.css").write_text(css, encoding="utf-8", newline="\n")
    for name in ("echo-display.ttf", "echo-display-OFL.txt", "studio-transparent-art.png",
                 "search-soft-calm-v7.mp3", "camera-lens-photoreal-v1.png"):
        shutil.copyfile(SITE / "assets" / name, assets / name)
    shutil.copytree(SITE / "assets/embedded", assets / "embedded", dirs_exist_ok=True)
    for name, content in public_pages().items():
        (path / name).write_text(content, encoding="utf-8", newline="\n")
    if list(assets.rglob("team-*")):
        raise ValueError("Unexpected team photo")


if __name__ == "__main__":
    build(Path(sys.argv[1]))
