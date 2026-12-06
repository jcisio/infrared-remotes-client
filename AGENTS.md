# Agent guidance

- This repository owns the async HTTP client for the [Infrared remotes API](https://github.com/jcisio/infrared-remotes-api). Check the API routes and HTTP fixtures before changing request fields or response validation.
- Keep the `aiohttp.ClientSession` caller-owned. Default to the public HTTPS catalog without credentials. Send an explicit bearer token only to the configured HTTPS origin. Keep redirects disabled, preserve the existing exception types, and support schema v2.
- Device search uses `brand`, `model`, `device_type`, and `offset`. The positional `query` argument maps to `model`. The brand suggestions endpoint takes `q`.
- Pass capture dictionaries through unchanged, including optional decoded keys. The API owns matching logic.
- Run `python -m unittest discover -s tests` from an environment with the package installed. Use synthetic fixtures and tokens in tests.
- Release only when requested. Match the version in `pyproject.toml` to the `vX.Y.Z` tag. The active PyPI trusted publisher uses `publish.yml` and the GitHub `release` environment.
