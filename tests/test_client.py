"""Exercise the API fixture contract without a network or live credentials."""

import json
from pathlib import Path
import unittest
from unittest.mock import AsyncMock, MagicMock

from aiohttp import ClientConnectionError, ClientSession

from infrared_remotes_client import (
    DEFAULT_URL,
    CatalogAuthError,
    CatalogClient,
    CatalogError,
    catalog_url,
)

FIXTURES = Path(__file__).parent / "fixtures"
CAPTURES = json.loads((FIXTURES / "captures.json").read_text())
RESPONSES = json.loads((FIXTURES / "responses.json").read_text())
TOKEN = "fixture-only-token"


class CatalogClientTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.session = MagicMock(spec=ClientSession)
        self.response = self.session.request.return_value.__aenter__.return_value
        self.response.status = 200
        self.response.json = AsyncMock()
        self.client = CatalogClient(self.session, f" {DEFAULT_URL}/ ", TOKEN)

    def assert_request(self, method, path, **expected):
        request = self.session.request.call_args
        self.assertEqual(request.args, (method, f"{DEFAULT_URL}/v1/{path}"))
        self.assertEqual(request.kwargs["headers"], expected.pop("headers", {"Authorization": f"Bearer {TOKEN}"}))
        self.assertEqual(request.kwargs["timeout"].total, 10)
        self.assertFalse(request.kwargs["allow_redirects"])
        self.assertFalse(request.kwargs["raise_for_status"])
        for name, value in expected.items():
            self.assertEqual(request.kwargs[name], value)

    async def test_metadata_uses_the_caller_session(self):
        self.response.json.return_value = RESPONSES["catalog"]
        self.assertEqual(await self.client.metadata(), RESPONSES["catalog"])
        self.assert_request("GET", "catalog")
        self.session.request.return_value.__aexit__.assert_awaited_once()
        self.session.close.assert_not_called()

    async def test_default_client_requests_the_public_catalog_without_authentication(self):
        self.response.json.return_value = RESPONSES["catalog"]
        self.assertEqual(await CatalogClient(self.session).metadata(), RESPONSES["catalog"])
        self.assert_request("GET", "catalog", headers={})

    async def test_brand_suggestions(self):
        for result in ({"brands": ["Fixture"]}, {"brands": []}):
            self.response.json.return_value = result
            self.assertEqual(await self.client.suggest_brands("IXTURE"), result)
            self.assert_request("GET", "brands", params={"q": "IXTURE"})

    async def test_device_types(self):
        result = {"device_types": [{"id": 19, "label": "Amplifier"}]}
        self.response.json.return_value = result
        self.assertEqual(await self.client.device_types(), result)
        self.assert_request("GET", "device-types")

    async def test_search_pagination_and_empty_results(self):
        # The upstream fixture has four models. Add synthetic rows to fill page one.
        devices = [
            {**RESPONSES["speaker"], "id": index, "model": f"Speaker {index:02d}", "device_type": 19}
            for index in range(10, 35)
        ]
        first = {"devices": devices, "next_offset": 25}
        last = {"devices": [RESPONSES["alias"]], "next_offset": None}
        empty = {"devices": [], "next_offset": None}
        self.response.json.side_effect = [first, last, empty]
        filters = {"brand": "IXt", "model": "eak", "device_type": 19}
        self.assertEqual(await self.client.search(**filters), first)
        self.assert_request("GET", "devices", params={**filters, "offset": 0})
        self.assertEqual(await self.client.search(offset=first["next_offset"], **filters), last)
        self.assert_request("GET", "devices", params={**filters, "offset": 25})
        self.assertEqual(await self.client.search("no such model"), empty)
        self.assert_request("GET", "devices", params={"model": "no such model", "offset": 0})

    async def test_search_by_device_type_only(self):
        result = {"devices": [], "next_offset": None}
        self.response.json.return_value = result
        self.assertEqual(await self.client.search(device_type=0), result)
        self.assert_request("GET", "devices", params={"device_type": 0, "offset": 0})

    async def test_search_rejects_two_model_filters(self):
        with self.assertRaises(ValueError):
            await self.client.search("Speaker", model="Receiver")
        self.session.request.assert_not_called()

    async def test_matching_outcomes(self):
        speaker = {
            "distance": 0.01,
            "models": [
                {key: model[key] for key in ("id", "brand", "model")}
                for model in (RESPONSES["speaker"], RESPONSES["alias"])
            ],
            "more_models": False,
        }
        receiver = {
            "distance": 0.01,
            "models": [{
                key: RESPONSES["receiver"][key] for key in ("id", "brand", "model")
            }],
            "more_models": False,
        }
        cases = (
            ("ambiguous", ["initial"], [speaker, receiver], "Mute"),
            ("matched", ["initial", "followup"], [speaker], None),
            ("no_match", ["unknown"], [], None),
            ("insufficient_evidence", ["repeat_only"], [], None),
        )
        for status, signals, candidates, next_command in cases:
            with self.subTest(status=status):
                captures = [CAPTURES[signal] for signal in signals]
                result = {
                    "catalog": RESPONSES["catalog"],
                    "status": status,
                    "candidates": candidates,
                    "next_command": next_command,
                }
                self.response.json.return_value = result
                self.assertEqual(await self.client.match(captures), result)
                self.assert_request("POST", "matches", json={"captures": captures})

    async def test_profile_preserves_pronto_and_missing_coverage(self):
        for model, commands in (
            (RESPONSES["speaker"], RESPONSES["commands"]),
            (RESPONSES["missing"], []),
        ):
            with self.subTest(device=model["id"]):
                profile = {
                    "catalog": RESPONSES["catalog"],
                    "device": {**model, "metadata": {}, "commands": commands},
                }
                self.response.json.return_value = profile
                self.assertEqual(await self.client.profile(model["id"]), profile)
                self.assert_request("GET", f"devices/{model['id']}/profile")

    async def test_authentication_redirect_and_http_failures(self):
        for status, error in (
            (401, CatalogAuthError),
            (403, CatalogAuthError),
            (302, CatalogError),
            (400, CatalogError),
            (404, CatalogError),
            (503, CatalogError),
        ):
            with self.subTest(status=status):
                self.response.status = status
                with self.assertRaisesRegex(error, f"HTTP {status}") as caught:
                    await self.client.profile(1)
                self.assertIs(type(caught.exception), error)
                self.assertNotIn(TOKEN, str(caught.exception))
        self.response.json.assert_not_awaited()

    async def test_transport_timeout_and_bad_json(self):
        for error in (
            ClientConnectionError(),
            TimeoutError(),
            json.JSONDecodeError("invalid JSON", "", 0),
        ):
            with self.subTest(error=type(error)):
                self.response.json.side_effect = error
                with self.assertRaises(CatalogError):
                    await self.client.metadata()

    async def test_rejects_unusable_catalog_data(self):
        cases = (
            (self.client.metadata, (), []),
            (self.client.metadata, (), {"schema_version": 1, "archive_revision": "old"}),
            (self.client.metadata, (), {"schema_version": 2}),
            (self.client.suggest_brands, ("Fixture",), {"brands": [1]}),
            (self.client.device_types, (), {"device_types": [{"id": True, "label": "Type"}]}),
            (self.client.search, ("Speaker",), {"devices": [], "next_offset": 0}),
            (self.client.search, ("Speaker",), {"devices": {}}),
            (self.client.match, ([],), {"catalog": RESPONSES["catalog"], "status": []}),
            (
                self.client.profile,
                (1,),
                {"catalog": RESPONSES["catalog"], "device": {"id": 2, "commands": []}},
            ),
        )
        for method, args, data in cases:
            with self.subTest(method=method.__name__, data=data):
                self.response.json.return_value = data
                with self.assertRaises(CatalogError):
                    await method(*args)

    async def test_invalid_profile_ids_never_reach_the_session(self):
        for device_id in (0, -1, True, 10_000_000_000, "1/profile"):
            with self.subTest(device_id=device_id), self.assertRaises(ValueError):
                await self.client.profile(device_id)
        self.session.request.assert_not_called()


class CatalogUrlTests(unittest.TestCase):
    def test_https_origins(self):
        self.assertEqual(catalog_url(f" {DEFAULT_URL}/ "), DEFAULT_URL)
        self.assertEqual(catalog_url("https://[::1]:8443/"), "https://[::1]:8443")

    def test_rejects_unsafe_or_malformed_urls_before_request(self):
        for url in (
            "http://example.test",
            "https://",
            "https://u:p@example.test",
            "https://example.test/api",
            "https://example.test?",
            "https://example.test#",
            "https://example.test:99999",
            "https://example.test:abc",
            "https://example.test\\other",
            "https://example.test\n.evil.test",
        ):
            with self.subTest(url=url), self.assertRaises(ValueError):
                CatalogClient(MagicMock(spec=ClientSession), url, TOKEN)
