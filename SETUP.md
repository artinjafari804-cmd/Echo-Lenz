# Local setup

1. Install Python and the dependencies declared in `scripts/requirements.txt`. Some modules also import `psutil`, which may need to be installed separately.
2. Copy `.env.example` to `.env` and provide credentials only for features you use. Never publish `.env`.
3. Obtain compatible model weights, photos and metadata under their applicable terms. Inspect the download/index tools before running them: `download_open_images_v7.py`, `index_openclip_full.py`, `download_dinov2.py`, `index_dinov2.py` and the separate Jina indexer. A clean-machine installation has not been validated by this publication.
4. Populate the matching local data layout below. A checkpoint and preprocessing change may require rebuilding vectors.
5. Run `python scripts/launch.py` or `START.cmd` on Windows.

```text
data/open_images/images/validation/
data/local-clip/openclip-vit-b32-laion2b/weights/
data/local-clip/openclip-vit-b32-laion2b/full/
data/local-dinov2/weights/
data/local-dinov2/candidate.npy
data/local-dinov2/ids.json
data/local-dinov2/approved-fusion.json
data/jina-clip-v2/
models/runtime/visual-similarity-analysis/weights/
```

OpenCLIP's full index includes `vectors.npy`, `images.jsonl`, `manifest.json` and `validation.json`. The advanced full-image Studio helper also expects identity and annotation metadata referenced by its resolver. Restore those inputs for that branch; weights alone are not sufficient.

The public Pages site is documentation only. Running model inference requires the local backend and model assets. Do not expose a credentialed local development server as a production service without suitable deployment work.

## Try the public fixed-example demo locally

The example does not need model weights or provider keys:

```powershell
python -m http.server 8000 --directory docs
```

Open `http://127.0.0.1:8000/demo.html`. It scores real precomputed CLIP vectors for four project illustrations and three fixed descriptions. It does not execute the full model pipeline in the browser. To rebuild those vectors from the original compatible checkpoint, run `python scripts/build_public_demo.py --weights PATH_TO_CHECKPOINT`.
