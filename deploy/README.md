# Public FastAPI site

[Deploy Echo Lenz to Render](https://render.com/deploy?repo=https://github.com/artinjafari804-cmd/Echo-Lenz)

The Blueprint serves the browser Studio, guide, project overview and four-image teaching demo. The GitHub Pages build uses the same public Studio. Visitors can select photos on their devices. The public server does not receive them or expose the local Studio API. Render assigns the HTTPS hostname. The web service reads `RENDER_EXTERNAL_URL` to build canonical links, alternate-language links, social previews, the sitemap and the robots file.

The public version uses the original interface with browser search, local collage creation and a built-in help guide. Provider-backed image generation, internet reverse lookup, face services, location services and hosted chat require separate infrastructure and are unavailable here. The Python archive filters and reranking logic are specific to the local application.

The browser index comes from `scripts/export_web_index.py` using the existing local data directory. `scripts/export_web_dino.py` converts [DINOv2 Small](https://huggingface.co/facebook/dinov2-small) to a fixed-size 224 × 224 quantized ONNX encoder. See [model and runtime notices](../docs/assets/catalog/NOTICE.txt). To generate the static site use `python scripts/build_web.py _public` from the repository root.

## Run locally

From the repository root in an isolated Python environment, run

```sh
python -m pip install -r deploy/requirements.txt
python scripts/check_public_demo.py
python -m uvicorn deploy.web:app --host 127.0.0.1 --port 8000
```

Open [the local homepage](http://127.0.0.1:8000/). To run the deployment tests, install `httpx` in the same environment and run `python -m unittest discover -s tests -p test_public_site.py`.

## Verify the public deployment

- Confirm that `/healthz`, `/fa.html`, `/demo.html`, `/robots.txt` and `/sitemap.xml` return HTTP 200 on the assigned hostname.
- In [Search Console](https://search.google.com/search-console), add the HTTPS URL as a URL-prefix property. For HTML tag verification, set the Render environment variable `GOOGLE_SITE_VERIFICATION` to the public content value provided by Google. Save and deploy, then verify the property. Leave the tag in place.
- Submit `sitemap.xml` for that property and use URL Inspection to check the homepage and Persian page. Google determines crawling and indexing.
- The Blueprint uses manual deploys. After updating the repository, deploy the latest commit from the Render dashboard.
