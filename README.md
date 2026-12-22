# Echo Lenz

**Visual search using a reference image or a text description.**

Echo Lenz combines a local image archive, learned representations and a web interface. This public repository contains the actual project source with its folder structure. Download the source ZIP from the repository root or use GitHub's **Code > Download ZIP**.

## Explore

**Public website: https://artinjafari804-cmd.github.io/Echo-Lenz/**

- [Project overview](docs/index.html)
- [Bilingual presentation guide and answered questions](docs/cheatsheet.html)
- [Setup and local data requirements](SETUP.md)

## Architecture

| Component | Role |
|---|---|
| OpenCLIP ViT-B/32 | Shared 512-dimensional text and image representations; candidate retrieval and relevance rules |
| DINOv2 Small | 384-dimensional visual descriptors to rerank accepted image/region results |
| Jina CLIP v2 | Separate hosted embedding route and collection |
| NumPy | Direct scoring against stored local vectors |
| Python HTTP server | Local API and model/provider orchestration |
| HTML, CSS and JavaScript | Browser interface |

The local configuration targets 10,000 indexed Open Images V7 validation images. Initial retrieval selects up to 40 candidates and returns up to six accepted results. DINO and Jina do not run on every query. Similarity scores are not probabilities of correctness.

## Files

```text
site/     Browser interface and project assets
scripts/  Launcher, server, indexing and verification tools
models/   Encoders, selectors, provider adapters and analysis modules
tests/    Browser checks
docs/     Public introduction and bilingual guide
```

Some runtime dependencies live under `models/runtime/retrieval-diagnostics/`; these are part of the current source path.

## Run locally

See [SETUP.md](SETUP.md). The application requires Python, compatible model weights, collection images and matching indices. External services also need valid private configuration and network access. The launcher prefers port 8767.

## Public release

Private `.env`, provider credentials, runtime logs, large model weights and indexed dataset photos are excluded. The code is published, but those local assets must be provisioned separately. GitHub Pages serves static documentation; it does not execute this application's Python backend. This publication makes no new benchmark or live-provider availability claim. Third-party assets and dependencies retain their applicable terms; no blanket license has been assigned by this export.
