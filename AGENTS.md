# Agent guidance

- This repository owns the async HTTP client for the [Infrared remotes API](https://github.com/jcisio/infrared-remotes-api). The [Home Assistant integration](https://github.com/jcisio/infrared-remotes-integration) pins the released version and supplies its own `aiohttp.ClientSession`.
- Keep the session caller-owned. Preserve bearer authentication to the configured HTTPS origin, disabled redirects, the existing exception types, and schema v2 compatibility.
- Pass capture dictionaries through unchanged, including optional decoded keys. The API owns matching logic. Check the API contract and integration call sites before changing request fields or response validation.
- Run `python -m unittest discover -s tests` from an environment with the package installed. Use synthetic fixtures and tokens in tests.
- Release only when requested. Match the version in `pyproject.toml` to the `vX.Y.Z` tag. The active PyPI trusted publisher uses `publish.yml` and the GitHub `release` environment. Verify installation from public PyPI before updating the integration pin.
