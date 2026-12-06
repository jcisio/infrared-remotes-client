# Infrared remotes client

`infrared-remotes-client` is an async Python 3.11+ client for schema v2 of
the Infrared remotes catalog. It takes an existing `aiohttp.ClientSession`.
The caller manages the session and supplies the catalog bearer token. This package connects the [Home Assistant integration](https://github.com/jcisio/infrared-remotes-integration) to the [PHP catalog API](https://github.com/jcisio/infrared-remotes-api).

## Usage

```sh
python -m pip install infrared-remotes-client
```

```python
import asyncio
import os

from aiohttp import ClientSession
from infrared_remotes_client import DEFAULT_URL, CatalogClient


async def main():
    async with ClientSession() as session:
        client = CatalogClient(session, DEFAULT_URL, os.environ["IR_CATALOG_TOKEN"])
        metadata = await client.metadata()
        print(metadata["archive_revision"])

        page = await client.search("Sony")
        while True:
            for model in page["devices"]:
                print(model["id"], model["brand"], model["model"])
            if page["next_offset"] is None:
                break
            page = await client.search("Sony", offset=page["next_offset"])


asyncio.run(main())
```

- `metadata()` returns the catalog schema version and archive revision.
- `search(query, offset=0)` returns up to 25 prefix matches. Use the same query
  and the returned `next_offset` to fetch the next page. A null offset ends
  pagination.
- `match(captures)` posts a list of capture dictionaries. Use signed integer
  microseconds in `timings`, with positive pulses alternating with negative
  spaces. An optional `command` is the exact archive command name prompted
  for that capture. A supported capture may also carry a `decoded` object
  with `protocol`, integer `address`, and integer `code`. The client forwards
  those fields alongside the raw timings. The response includes the catalog revision, ranked
  candidates and model aliases, and a suggested `next_command` when available.
  The possible statuses are `matched`, `ambiguous`, `no_match`, and
  `insufficient_evidence`.
- `profile(device_id)` returns the catalog metadata and device profile,
  including archived Pronto commands when available.

The client preserves JSON field names and values. It sends a bearer token
only to the configured HTTPS origin, uses standard session TLS verification,
disables redirects and applies a 10-second timeout per request.
`CatalogAuthError` reports HTTP 401 or 403 and is a subclass of
`CatalogError`. Other HTTP failures, transport failures, and unusable
responses raise `CatalogError`. Malformed origins and invalid device IDs
raise `ValueError`.

## Home Assistant integration

Pin the released version in the integration's `manifest.json` under
`requirements`.

```json
{
  "requirements": ["infrared-remotes-client==0.1.0"]
}
```

Instantiate the client using Home Assistant's shared session. Home Assistant
owns that session.

```python
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from infrared_remotes_client import DEFAULT_URL, CatalogClient

client = CatalogClient(async_get_clientsession(hass), DEFAULT_URL, token)
```

For Home Assistant Core, a dependency needs a PyPI source distribution,
a public repository with a tag for each PyPI release, automated publishing,
an issue tracker for API libraries, and an OSI-approved license declared in
the package metadata. Dependencies must also have OSI-approved licenses.

[Home Assistant Python library requirements](https://contributors.home-assistant.io/core/integrations/api-library/#requirements) ·
[Home Assistant manifest requirements](https://contributors.home-assistant.io/core/integrations/manifest/#requirements)

## Build and test locally

Run from the project directory. The test suite reuses the upstream API's
synthetic timing captures and models responses after its fixture contract.

```sh
python -m pip install .
python -m unittest discover -s tests -v
python -m pip install build
python -m build --outdir ../dist
```

To smoke-test the built wheel in a fresh virtual environment, install
`../dist/infrared_remotes_client-0.1.0-py3-none-any.whl` and rerun the same
test suite using that environment's Python.


## Release process

[PyPI version 0.1.0](https://pypi.org/project/infrared-remotes-client/0.1.0/) is the first published release. A `vX.Y.Z` tag triggers `.github/workflows/publish.yml`. The workflow builds and checks the wheel and source distribution, runs the client tests from the wheel, and uploads through PyPI Trusted Publishing in the `release` environment. Match the tag to the version in `pyproject.toml`.

Before updating the integration pin, confirm that the new version installs in a fresh environment from the public PyPI index and run both test suites against that version.
