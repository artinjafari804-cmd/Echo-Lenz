<div align="center">

# Echo Lenz

### Start with what you see.

**Visual discovery through images, language, and an inspectable Python pipeline.**

[Search 10,000 photos in Studio](https://artinjafari804-cmd.github.io/Echo-Lenz/#studio) · [Try the interactive demo](https://artinjafari804-cmd.github.io/Echo-Lenz/demo.html) · [Project website](https://artinjafari804-cmd.github.io/Echo-Lenz/) · [معرفی فارسی اکو لنز](https://artinjafari804-cmd.github.io/Echo-Lenz/fa.html) · [Local setup](SETUP.md) · [فارسی / English guide](https://artinjafari804-cmd.github.io/Echo-Lenz/cheatsheet.html)

[![Watchers](https://img.shields.io/github/watchers/artinjafari804-cmd/Echo-Lenz?style=social)](https://github.com/artinjafari804-cmd/Echo-Lenz/watchers)
![Python](https://img.shields.io/badge/backend-Python-3776AB?logo=python&logoColor=white)
![OpenCLIP](https://img.shields.io/badge/retrieval-OpenCLIP-a9e5d0)
![DINOv2](https://img.shields.io/badge/reranking-DINOv2-cabdff)

![Echo Lenz public experience](docs/assets/project-preview.png)

</div>

You can recognize something without knowing what to call it. Echo Lenz lets you start with a photo, focus on a region, or describe a target in words, then explore related images in a compatible local archive.

This repository includes the application source, indexing and evaluation utilities, and a small public demo that makes the vector-comparison step visible.

## Search the archive in your browser

[Open Studio](https://artinjafari804-cmd.github.io/Echo-Lenz/#studio) or [ورود به استودیوی فارسی](https://artinjafari804-cmd.github.io/Echo-Lenz/?lang=fa#studio). Type a description or select a photo and crop it. Automatic mode uses label and title matching for text and DINOv2 Small for images. The first model download is about 40 MB including the runtime and feature index. Quick search compares colors and spatial layout if the model cannot load. Optional OpenCLIP requires a larger external download.

Images are fetched from the public [Open Images validation set](https://storage.googleapis.com/openimages/web/index.html). Each result links to its source and recorded license. The published index contains labels, attribution metadata and compact numerical descriptors. It excludes user uploads and original dataset photos. See [the hosting guide](deploy/README.md) for differences from the local Python application.

## Try the smaller example in under a minute

1. Open the **[interactive demo](https://artinjafari804-cmd.github.io/Echo-Lenz/demo.html)**. No sign-in or API key is needed.
2. Choose a camera, espresso-machine or observatory description.
3. See four project images reordered by **actual OpenCLIP cosine similarity**.
4. Choose **Search from this image** to compare image vectors instead.

[![Interactive similarity demo](docs/assets/demo-preview.png)](https://artinjafari804-cmd.github.io/Echo-Lenz/demo.html)

**What the demo does:** computes similarities in the browser from real, precomputed 512-dimensional embeddings. The vectors were built locally with the project's OpenCLIP checkpoint; see [the reproducible builder](scripts/build_public_demo.py).

**Its boundary:** four existing project illustrations and three fixed prompts. It does not execute a neural network in the browser, accept arbitrary text, search the full archive, or run the relevance filters and DINO reranker. The full local application has a separate setup.

[Deploy the public demo to Render](https://render.com/deploy?repo=https://github.com/artinjafari804-cmd/Echo-Lenz) · [FastAPI hosting guide](deploy/README.md)

## What the local application supports

| Input / capability | What happens |
|---|---|
| Text description | OpenCLIP encodes the sentence into the image-comparison space |
| Reference photo | Image embeddings retrieve candidate neighbors |
| Selected region | A crop focuses the visual evidence on the subject |
| Image reranking | DINOv2 can reorder the accepted image/region list |
| Multiple references | Blend retrieval combines compatible reference representations |
| Optional online features | Provider-backed web search, captions, composition and other tools |

### Inside the interface

| Home | Studio |
|---|---|
| ![Actual Home interface](docs/assets/app-home.png) | ![Actual Studio interface](docs/assets/app-studio.png) |

These are current frontend captures with network/provider calls blocked. They document the interface, not a successful live search or generation session.

## How search works

```mermaid
flowchart LR
    A[Photo or text] --> B[OpenCLIP encoder]
    B --> C[L2-normalized vector]
    C --> D[Compare stored image vectors]
    D --> E[Candidate relevance rules]
    E --> F[Accepted results]
    F --> G[Image/region: optional DINO rerank]
```

| Component | Representation / role |
|---|---|
| OpenCLIP ViT-B/32 | Shared **512-D** text and image representations; candidate retrieval and selection |
| DINOv2 Small | **384-D** descriptors; reorders accepted image/region results |
| Jina CLIP v2 | Separate hosted embedding route and collection |
| NumPy | Direct normalized-vector scoring for the local index |
| Python HTTP server | Request handling and model/provider orchestration |
| HTML / CSS / JavaScript | User interaction and frontend rendering |

The original local-index configuration describes **10,000 Open Images V7 validation images**. Those data and weights are not bundled. Retrieval starts from up to 40 candidates and returns up to six accepted results. DINO and Jina do not run on every query. Similarity is not a probability of correctness.

## Run the full application locally

Read [SETUP.md](SETUP.md) first. You need Python, dependencies, compatible model weights, collection photographs and matching index metadata.

```powershell
python -m pip install -r scripts/requirements.txt
python -m pip install psutil
Copy-Item .env.example .env
# Fill private settings only for the remote features you need.
# Restore/build the compatible local assets described in SETUP.md.
python scripts/launch.py
```

The launcher prefers `127.0.0.1:8767`. GitHub Pages serves the public guide and example demo; running the full Python application requires its own environment.

## Find your way through the code

```text
models/openclip_local.py       Embeddings, retrieval and relevance rules
models/local_dino.py           Accepted-list visual reranking
models/jina_clip.py            Separate Jina integration
scripts/server.py             Local API and orchestration
scripts/build_public_demo.py   Reproduce the public demo's real vectors
scripts/qa/                    Existing feature and regression checks
site/                          Application frontend and artwork
site/assets/embedded/          Images extracted from embedded data URLs
scripts/qa/vendor/             Third-party DOM test library
```

Some runtime dependencies live under `models/runtime/retrieval-diagnostics/`; these are used by the current Studio despite the directory name.

## What is next

- Evaluate representative queries and publish clearly scoped retrieval measurements.
- Improve Persian/multilingual query handling and English-oriented label rules.
- Make clean-machine setup and local asset provisioning easier to reproduce.
- Inspect false neighbors caused by backgrounds, colors, and spatial relationships.

These are priorities, not delivery-date promises. [Focused feedback is welcome.](https://github.com/artinjafari804-cmd/Echo-Lenz/issues/new/choose)

## Stay in the loop

If this work is relevant to your archive or application, use **Watch → Custom → Releases** at the top of the repository to follow release updates. A star helps you bookmark it. Please share a reproducible question or bug rather than posting private images or provider credentials.

The watcher badge above reflects GitHub's real count; there is no target-count or popularity claim.

## Contributing and limitations

See [CONTRIBUTING.md](CONTRIBUTING.md) for useful bug reports and improvement proposals. Do not include `.env`, keys, model weights, runtime logs with private inputs, or dataset photographs in contributions.

This source publication does not establish a general accuracy score, equal retrieval quality across languages, or live availability of remote providers. Third-party assets and dependencies retain their applicable terms. No blanket project license has been assigned by this publication; review permissions before reuse.

[Download the source ZIP](https://github.com/artinjafari804-cmd/Echo-Lenz/raw/refs/heads/main/EchoLenz-Source.zip) · [Technical guide and defense answers](https://artinjafari804-cmd.github.io/Echo-Lenz/cheatsheet.html)
