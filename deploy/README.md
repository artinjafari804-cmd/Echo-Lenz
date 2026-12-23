# Public FastAPI site

[Deploy Echo Lenz to Render](https://render.com/deploy?repo=https://github.com/artinjafari804-cmd/Echo-Lenz)

The Blueprint creates one free Python web service for the English and Persian pages, the guide and the four-image demo. It does not expose the local Studio server, accept image uploads or need API keys. Render assigns the HTTPS hostname. The web service reads `RENDER_EXTERNAL_URL` to build canonical links, alternate-language links, social previews, the sitemap and the robots file.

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
