"""Async client for the Infrared remotes catalog."""

from typing import Any
from urllib.parse import urlsplit

from aiohttp import ClientError, ClientSession, ClientTimeout

__all__ = [
    "DEFAULT_URL",
    "SCHEMA_VERSION",
    "CatalogAuthError",
    "CatalogClient",
    "CatalogError",
    "catalog_url",
]

DEFAULT_URL = "https://ir.jcisio.com"
SCHEMA_VERSION = 2
_REQUEST_TIMEOUT = ClientTimeout(total=10)
_MATCH_STATUSES = ("matched", "ambiguous", "no_match", "insufficient_evidence")


class CatalogError(Exception):
    """The catalog request failed or the response was unusable."""


class CatalogAuthError(CatalogError):
    """The catalog rejected authentication."""


def catalog_url(url: str) -> str:
    """Normalize an HTTPS origin for use with the catalog."""
    origin = url.strip().rstrip("/")
    if any(char.isspace() or ord(char) < 32 or ord(char) == 127 for char in origin):
        raise ValueError("Invalid catalog URL")
    try:
        parts = urlsplit(origin)
        port = parts.port
    except ValueError:
        raise ValueError("Invalid catalog URL") from None
    if (
        parts.scheme != "https"
        or not parts.hostname
        or parts.username is not None
        or parts.path
        or port == 0
        or any(char in origin for char in "?#\\")
    ):
        raise ValueError("Invalid catalog URL")
    return origin


def _check_catalog(data: Any) -> None:
    if (
        not isinstance(data, dict)
        or type(data.get("schema_version")) is not int
        or data["schema_version"] != SCHEMA_VERSION
        or not isinstance(data.get("archive_revision"), str)
        or not data["archive_revision"]
    ):
        raise CatalogError("Missing or unsupported catalog metadata")


class CatalogClient:
    """Use a caller-owned aiohttp session to query the catalog."""

    def __init__(
        self, session: ClientSession, url: str = DEFAULT_URL, token: str | None = None
    ) -> None:
        self._session = session
        self._url = catalog_url(url)
        self._headers = {"Authorization": f"Bearer {token}"} if token else {}

    async def _request(
        self, method: str, path: str, **kwargs: Any
    ) -> dict[str, Any]:
        try:
            async with self._session.request(
                method,
                f"{self._url}/v1/{path}",
                headers=self._headers,
                timeout=_REQUEST_TIMEOUT,
                allow_redirects=False,
                raise_for_status=False,
                **kwargs,
            ) as response:
                if response.status in (401, 403):
                    raise CatalogAuthError(
                        f"Catalog rejected authentication (HTTP {response.status})"
                    )
                if response.status != 200:
                    raise CatalogError(f"Catalog returned HTTP {response.status}")
                data = await response.json()
        except (ClientError, TimeoutError, ValueError) as err:
            raise CatalogError("Unable to read the catalog response") from err
        if not isinstance(data, dict):
            raise CatalogError("Expected a JSON object from the catalog")
        return data

    async def metadata(self) -> dict[str, Any]:
        """Get the catalog schema version and archive revision."""
        data = await self._request("GET", "catalog")
        _check_catalog(data)
        return data

    async def suggest_brands(self, query: str) -> dict[str, Any]:
        """Get brand names containing the query."""
        data = await self._request("GET", "brands", params={"q": query})
        brands = data.get("brands")
        if not isinstance(brands, list) or not all(isinstance(brand, str) for brand in brands):
            raise CatalogError("Invalid catalog brand suggestions")
        return data

    async def device_types(self) -> dict[str, Any]:
        """Get device type IDs and their display labels."""
        data = await self._request("GET", "device-types")
        types = data.get("device_types")
        if not isinstance(types, list) or not all(
            isinstance(device_type, dict)
            and type(device_type.get("id")) is int
            and isinstance(device_type.get("label"), str)
            for device_type in types
        ):
            raise CatalogError("Invalid catalog device types")
        return data

    async def search(
        self,
        query: str | None = None,
        offset: int = 0,
        *,
        brand: str | None = None,
        model: str | None = None,
        device_type: int | None = None,
    ) -> dict[str, Any]:
        """Get one page of devices; query is an alias for model."""
        if query is not None and model is not None:
            raise ValueError("Pass either query or model")
        params = {
            key: value
            for key, value in (
                ("brand", brand),
                ("model", model if model is not None else query),
                ("device_type", device_type),
                ("offset", offset),
            )
            if value is not None
        }
        data = await self._request("GET", "devices", params=params)
        if not isinstance(data.get("devices"), list):
            raise CatalogError("Invalid catalog search results")
        next_offset = data.get("next_offset")
        if "next_offset" not in data or (
            next_offset is not None
            and (type(next_offset) is not int or not offset < next_offset <= 9999)
        ):
            raise CatalogError("Invalid catalog search page offset")
        return data

    async def match(self, captures: list[dict[str, Any]]) -> dict[str, Any]:
        """Match signed microsecond timings, optionally with command names."""
        data = await self._request("POST", "matches", json={"captures": captures})
        _check_catalog(data.get("catalog"))
        if data.get("status") not in _MATCH_STATUSES or not isinstance(
            data.get("candidates"), list
        ):
            raise CatalogError("Invalid catalog match results")
        return data

    async def profile(self, device_id: int) -> dict[str, Any]:
        """Get the catalog metadata and device profile for a numeric ID."""
        if type(device_id) is not int or not 1 <= device_id <= 9_999_999_999:
            raise ValueError("Expected a positive device ID of up to ten digits")
        data = await self._request("GET", f"devices/{device_id}/profile")
        _check_catalog(data.get("catalog"))
        device = data.get("device")
        if (
            not isinstance(device, dict)
            or type(device.get("id")) is not int
            or device["id"] != device_id
            or not isinstance(device.get("commands"), list)
        ):
            raise CatalogError("Invalid catalog device profile")
        return data
