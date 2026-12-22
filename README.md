# Echo Lenz

Visual search with a reference photo or a text description.

## Architecture

- OpenCLIP ViT-B/32: compatible 512-dimensional text and image embeddings for local retrieval.
- DINOv2 Small: 384-dimensional visual descriptors to rerank accepted image results.
- Separate internet-search and Jina collection paths.
- Python backend with an HTML/CSS/JavaScript interface.

## Source release

The public source release excludes private credentials, model weights and dataset images. Local execution needs compatible model assets and dependencies. Similarity scores are not probabilities of correctness.

Project source, setup instructions and bilingual presentation materials are prepared for publication in this repository.
