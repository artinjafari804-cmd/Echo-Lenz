# Contributing to Echo Lenz

Useful contributions start with a specific observation.

## Report a problem

Include the feature and route, local environment, expected behavior, actual behavior, and minimal steps to reproduce it. Mention whether the issue occurs with local retrieval, a provider-backed feature, or the public fixed-example demo. Share a small synthetic example if possible. Do not attach API keys, `.env`, private photographs, or personal location data.

## Propose an improvement

Explain the user need, the relevant current code, and how you would measure improvement. For a model change, compare retrieval quality, latency and resource use on consistent queries. Avoid unsupported accuracy claims.

## Keep scope clear

The public demo uses actual precomputed CLIP vectors for fixed examples. The full application requires weights, photos and metadata that are not in the repository. Some runtime modules live under diagnostic-named directories and are active dependencies.

No blanket project license is currently assigned. Discuss permissions with the maintainer before assuming broad reuse rights.
