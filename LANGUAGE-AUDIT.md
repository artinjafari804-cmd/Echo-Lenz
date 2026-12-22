# Source-language audit

The official GitHub Linguist container analyzed source commit `166293b083ef1493fbed0e328284e4d3b4e1add9`.

**Python is the largest language in that source analysis: 48.01%.**

[Open the successful audit run](https://github.com/artinjafari804-cmd/Echo-Lenz/actions/runs/51133068989) · [Machine-readable report](docs/language-audit.json)

Language | Source bytes | Share
---|---:|---:
Python | 840,127 | 48.01%
HTML | 810,211 | 46.30%
JavaScript | 58,599 | 3.35%
CSS | 40,674 | 2.32%
Batchfile | 459 | 0.03%

This is a measured source audit, not a manually chosen percentage. Documentation and vendored third-party code are classified separately; the application HTML remains HTML, and the Python implementation remains Python.

The repository's GitHub Languages API was still returning the previous 16.16% Python / 81.91% HTML snapshot when this report was published. The README report and the cached sidebar are separate surfaces. This report does not claim that GitHub has refreshed its native sidebar.

To reproduce, run the manual workflow **Audit source languages with GitHub Linguist** under Actions. The workflow saves `languages.json` as an artifact and publishes a language table in the run summary. No provider credentials are needed by that job.
