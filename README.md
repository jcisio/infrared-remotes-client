# Infrared remotes client

An async Python 3.11+ client for the [Infrared remotes catalog API](https://github.com/jcisio/infrared-remotes-api). The public catalog needs no token. The caller manages the `aiohttp.ClientSession`.

```sh
python -m pip install infrared-remotes-client
```

```python
import asyncio

from aiohttp import ClientSession
from infrared_remotes_client import CatalogClient


async def main():
    async with ClientSession() as session:
        client = CatalogClient(session)
        page = await client.search(brand="Samsung", model="H750")
        for device in page["devices"]:
            print(device["id"], device["brand"], device["model"])


asyncio.run(main())
```

- `metadata()` returns the catalog schema version and archive revision.
- `suggest_brands(query)` returns up to seven names in `brands`.
- `device_types()` returns ID and label pairs in `device_types`.
- `search(brand=..., model=..., device_type=..., offset=0)` returns up to 25 devices. Supply at least one filter. Brand and model match substrings. The positional `query` argument is an alias for `model`. For the next page, reuse the filters and pass `next_offset` as `offset` until it is `None`.
- `profile(device_id)` returns device metadata and archived Pronto commands when available.
- `match(captures)` submits signed microsecond timings with optional `command` and `decoded` fields and returns ranked matches and any suggested next command.

Requests use HTTPS and a 10-second timeout. For a private HTTPS endpoint, pass `url` and an optional `token` to `CatalogClient`. Request and response failures raise `CatalogError`, with `CatalogAuthError` for HTTP 401 or 403.

## Test locally

```sh
python -m pip install .
python -m unittest discover -s tests
```
