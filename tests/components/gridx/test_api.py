"""Tests for the gridX API client."""

from __future__ import annotations

import json
import time
from pathlib import Path

import aiohttp
import pytest
from aioresponses import aioresponses

from custom_components.gridx.api import (
    GridxApi,
    GridxApiError,
    GridxAuthenticationError,
    GridxConnectionError,
    GridxNotFoundError,
)
from custom_components.gridx.const import (
    API_COSTS_KPI_URL,
    API_EV_CONFIGURATION_URL,
    API_EV_PROFILES_URL,
    API_GATEWAY_APPLIANCES_URL,
    API_GATEWAY_FIRMWARE_URL,
    API_GATEWAYS_URL,
    API_HISTORICAL_URL,
    API_LIVE_URL,
    API_TARIFF_PRICES_URL,
    API_TARIFF_URL,
    AUTH0_TOKEN_URL,
)
from custom_components.gridx.models import GridxSystemData

FIXTURES_DIR = Path(__file__).parent / "fixtures"


def load_fixture(name: str) -> dict:
    return json.loads((FIXTURES_DIR / name).read_text())


# ---------------------------------------------------------------------------
# Token response helper
# ---------------------------------------------------------------------------

TOKEN_RESPONSE = {
    "access_token": "access-abc",
    "id_token": "id-token-xyz",
    "refresh_token": "refresh-123",
    "expires_in": 3600,
    "token_type": "Bearer",
}


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


class TestProviderSelection:
    @pytest.mark.asyncio
    async def test_default_provider_sends_eon_home_credentials(self):
        """No provider arg → E.ON Home Manager client_id + realm in payload."""
        async with aiohttp.ClientSession() as session:
            api = GridxApi(session, "user@example.com", "secret")

            with aioresponses() as m:
                m.post(AUTH0_TOKEN_URL, payload=TOKEN_RESPONSE)
                await api.authenticate()

                request = m.requests[("POST", aiohttp.client.URL(AUTH0_TOKEN_URL))][0]
                payload = request.kwargs["json"]

            assert payload["client_id"] == "mG0Phmo7DmnvAqO7p6B0WOYBODppY3cc"
            assert payload["realm"] == "eon-home-authentication-db"

    @pytest.mark.asyncio
    async def test_ibc_homeone_provider_sends_ibc_credentials(self):
        """provider='ibc_homeone' → IBC HomeOne client_id + realm in payload.

        This is the regression test for the IBC HomeOne Hub support request
        (ha-gridx#5). Verifies that picking a non-default provider actually
        routes the Auth0 password-realm grant against the IBC user pool.
        """
        async with aiohttp.ClientSession() as session:
            api = GridxApi(
                session, "user@example.com", "secret", provider="ibc_homeone"
            )

            with aioresponses() as m:
                m.post(AUTH0_TOKEN_URL, payload=TOKEN_RESPONSE)
                await api.authenticate()

                request = m.requests[("POST", aiohttp.client.URL(AUTH0_TOKEN_URL))][0]
                payload = request.kwargs["json"]

            assert payload["client_id"] == "F9aEJdfve0nL65yA0aWSdCwiWqDYIHgm"
            assert payload["realm"] == "ibc-homeone-authentication-db"

    @pytest.mark.asyncio
    async def test_unknown_provider_falls_back_to_default(self):
        """Stale entry data with an unknown provider key uses the default."""
        async with aiohttp.ClientSession() as session:
            api = GridxApi(session, "user@example.com", "secret", provider="bogus")

            with aioresponses() as m:
                m.post(AUTH0_TOKEN_URL, payload=TOKEN_RESPONSE)
                await api.authenticate()

                request = m.requests[("POST", aiohttp.client.URL(AUTH0_TOKEN_URL))][0]
                payload = request.kwargs["json"]

            assert payload["realm"] == "eon-home-authentication-db"


class TestAuthenticate:
    @pytest.mark.asyncio
    async def test_authenticate_success(self):
        async with aiohttp.ClientSession() as session:
            api = GridxApi(session, "user@example.com", "secret")

            with aioresponses() as m:
                m.post(AUTH0_TOKEN_URL, payload=TOKEN_RESPONSE)
                await api.authenticate()

            assert api._token is not None
            assert api._token["access_token"] == "access-abc"
            assert api._token["id_token"] == "id-token-xyz"
            assert api._token["refresh_token"] == "refresh-123"
            assert api._token["expires_at"] > time.monotonic()

    @pytest.mark.asyncio
    async def test_authenticate_bad_credentials(self):
        async with aiohttp.ClientSession() as session:
            api = GridxApi(session, "bad@example.com", "wrong")

            with aioresponses() as m:
                m.post(AUTH0_TOKEN_URL, status=401)
                with pytest.raises(GridxAuthenticationError):
                    await api.authenticate()

    @pytest.mark.asyncio
    async def test_authenticate_connection_error(self):
        async with aiohttp.ClientSession() as session:
            api = GridxApi(session, "user@example.com", "secret")

            with aioresponses() as m:
                m.post(AUTH0_TOKEN_URL, exception=aiohttp.ClientError("refused"))
                with pytest.raises(GridxConnectionError):
                    await api.authenticate()


class TestGetGateways:
    @pytest.mark.asyncio
    async def test_get_gateways_success(self):
        gateways_data = load_fixture("gateways.json")

        async with aiohttp.ClientSession() as session:
            api = GridxApi(session, "user@example.com", "secret")

            with aioresponses() as m:
                m.post(AUTH0_TOKEN_URL, payload=TOKEN_RESPONSE)
                m.get(API_GATEWAYS_URL, payload=gateways_data)
                result = await api.async_get_gateways()

            assert result == ["system-id-001"]

    @pytest.mark.asyncio
    async def test_get_gateway_ids(self):
        gateways_data = load_fixture("gateways.json")

        async with aiohttp.ClientSession() as session:
            api = GridxApi(session, "user@example.com", "secret")

            with aioresponses() as m:
                m.post(AUTH0_TOKEN_URL, payload=TOKEN_RESPONSE)
                m.get(API_GATEWAYS_URL, payload=gateways_data)
                result = await api.async_get_gateway_ids()

            assert result == {"system-id-001": "gateway-id-001"}


class TestEVConfiguration:
    URL = API_EV_CONFIGURATION_URL.format("gateway-id-001", "ev-001")

    @pytest.mark.asyncio
    async def test_get_ev_configuration(self):
        config = load_fixture("ev_configuration.json")

        async with aiohttp.ClientSession() as session:
            api = GridxApi(session, "user@example.com", "secret")

            with aioresponses() as m:
                m.post(AUTH0_TOKEN_URL, payload=TOKEN_RESPONSE)
                # gridX answers with its vendor media type, not application/json
                m.get(
                    self.URL,
                    body=json.dumps(config),
                    content_type="application/vnd.gridx.v2+json",
                )
                result = await api.async_get_ev_configuration(
                    "gateway-id-001", "ev-001"
                )
                request = m.requests[("GET", aiohttp.client.URL(self.URL))][0]

            assert result["chargeMode"] == "SURPLUS_EV"
            assert request.kwargs["headers"]["accept"] == (
                "application/vnd.gridx.v2+json"
            )
            assert request.kwargs["headers"]["Authorization"] == "Bearer access-abc"

    @pytest.mark.asyncio
    async def test_get_ev_configuration_invalid_payload(self):
        async with aiohttp.ClientSession() as session:
            api = GridxApi(session, "user@example.com", "secret")

            with aioresponses() as m:
                m.post(AUTH0_TOKEN_URL, payload=TOKEN_RESPONSE)
                m.get(self.URL, payload=[])
                with pytest.raises(GridxApiError):
                    await api.async_get_ev_configuration("gateway-id-001", "ev-001")

    @pytest.mark.asyncio
    async def test_patch_ev_configuration(self):
        config = load_fixture("ev_configuration.json") | {"chargeMode": "FORCED_EV"}

        async with aiohttp.ClientSession() as session:
            api = GridxApi(session, "user@example.com", "secret")

            with aioresponses() as m:
                m.post(AUTH0_TOKEN_URL, payload=TOKEN_RESPONSE)
                m.patch(self.URL, payload=config)
                result = await api.async_patch_ev_configuration(
                    "gateway-id-001", "ev-001", {"chargeMode": "FORCED_EV"}
                )
                request = m.requests[("PATCH", aiohttp.client.URL(self.URL))][0]

            assert result["chargeMode"] == "FORCED_EV"
            assert request.kwargs["json"] == {"chargeMode": "FORCED_EV"}
            assert request.kwargs["headers"]["accept"] == (
                "application/vnd.gridx.v2+json"
            )

    @pytest.mark.asyncio
    async def test_patch_ev_configuration_401_reauths_and_retries(self):
        config = load_fixture("ev_configuration.json")

        async with aiohttp.ClientSession() as session:
            api = GridxApi(session, "user@example.com", "secret")

            with aioresponses() as m:
                m.post(AUTH0_TOKEN_URL, payload=TOKEN_RESPONSE)
                m.patch(self.URL, status=401)
                m.post(AUTH0_TOKEN_URL, payload=TOKEN_RESPONSE)
                m.patch(self.URL, payload=config)
                result = await api.async_patch_ev_configuration(
                    "gateway-id-001", "ev-001", {"chargeMode": "SURPLUS_EV"}
                )
                requests = m.requests[("PATCH", aiohttp.client.URL(self.URL))]

            assert result["chargeMode"] == "SURPLUS_EV"
            assert [r.kwargs["json"] for r in requests] == [
                {"chargeMode": "SURPLUS_EV"},
                {"chargeMode": "SURPLUS_EV"},
            ]

    @pytest.mark.asyncio
    async def test_patch_ev_configuration_bad_request(self):
        async with aiohttp.ClientSession() as session:
            api = GridxApi(session, "user@example.com", "secret")

            with aioresponses() as m:
                m.post(AUTH0_TOKEN_URL, payload=TOKEN_RESPONSE)
                m.patch(self.URL, status=400)
                with pytest.raises(GridxApiError):
                    await api.async_patch_ev_configuration(
                        "gateway-id-001", "ev-001", {"chargeMode": "MIN_EV"}
                    )

    @pytest.mark.asyncio
    async def test_get_ev_profiles(self):
        profiles = load_fixture("ev_profiles.json")
        url = API_EV_PROFILES_URL.format("system-id-001")

        async with aiohttp.ClientSession() as session:
            api = GridxApi(session, "user@example.com", "secret")

            with aioresponses() as m:
                m.post(AUTH0_TOKEN_URL, payload=TOKEN_RESPONSE)
                m.get(url, payload=profiles)
                result = await api.async_get_ev_profiles("system-id-001")

            assert result[0]["capacity"] == 79000
            assert result[0]["chargingStationApplianceIDs"] == ["ev-001"]


class TestGetLiveData:
    @pytest.mark.asyncio
    async def test_get_live_data_success(self):
        live_data = load_fixture("live_data.json")
        system_id = "system-id-001"
        url = API_LIVE_URL.format(system_id)

        async with aiohttp.ClientSession() as session:
            api = GridxApi(session, "user@example.com", "secret")

            with aioresponses() as m:
                m.post(AUTH0_TOKEN_URL, payload=TOKEN_RESPONSE)
                m.get(url, payload=live_data)
                result = await api.async_get_live_data(system_id)

            assert isinstance(result, GridxSystemData)
            assert result.consumption == pytest.approx(1728.769)
            assert result.battery_state_of_charge == pytest.approx(0.58)

    @pytest.mark.asyncio
    async def test_get_live_data_server_error(self):
        system_id = "system-id-001"
        url = API_LIVE_URL.format(system_id)

        async with aiohttp.ClientSession() as session:
            api = GridxApi(session, "user@example.com", "secret")

            with aioresponses() as m:
                m.post(AUTH0_TOKEN_URL, payload=TOKEN_RESPONSE)
                m.get(url, status=500)
                with pytest.raises(GridxApiError):
                    await api.async_get_live_data(system_id)

    @pytest.mark.asyncio
    async def test_get_live_data_not_found(self):
        system_id = "system-id-001"
        url = API_LIVE_URL.format(system_id)

        async with aiohttp.ClientSession() as session:
            api = GridxApi(session, "user@example.com", "secret")

            with aioresponses() as m:
                m.post(AUTH0_TOKEN_URL, payload=TOKEN_RESPONSE)
                m.get(url, status=404)
                with pytest.raises(GridxNotFoundError):
                    await api.async_get_live_data(system_id)

    @pytest.mark.asyncio
    async def test_get_live_data_invalid_payload_raises_api_error(self):
        system_id = "system-id-001"
        url = API_LIVE_URL.format(system_id)

        async with aiohttp.ClientSession() as session:
            api = GridxApi(session, "user@example.com", "secret")

            with aioresponses() as m:
                m.post(AUTH0_TOKEN_URL, payload=TOKEN_RESPONSE)
                m.get(url, payload=[])
                with pytest.raises(GridxApiError, match="Unexpected live data payload"):
                    await api.async_get_live_data(system_id)


class TestGetHistoricalData:
    @pytest.mark.asyncio
    async def test_get_historical_data_success(self):
        historical_data = load_fixture("historical_data.json")
        system_id = "system-id-001"
        start = "2026-03-31T00:00:00+02:00"
        end = "2026-03-31T15:30:00+02:00"
        url = (
            f"{API_HISTORICAL_URL.format(system_id)}"
            f"?interval={start}/{end}&resolution=1h"
        )

        async with aiohttp.ClientSession() as session:
            api = GridxApi(session, "user@example.com", "secret")

            with aioresponses() as m:
                m.post(AUTH0_TOKEN_URL, payload=TOKEN_RESPONSE)
                m.get(url, payload=historical_data)
                result = await api.async_get_historical_data(
                    system_id, start, end, resolution="1h"
                )

            assert result["total"]["battery"]["charge"] == pytest.approx(4820.0)
            assert result["total"]["heatPump"] == pytest.approx(9630.0)

    @pytest.mark.asyncio
    async def test_get_historical_data_invalid_payload_raises_api_error(self):
        system_id = "system-id-001"
        start = "2026-03-31T00:00:00+02:00"
        end = "2026-03-31T15:30:00+02:00"
        url = (
            f"{API_HISTORICAL_URL.format(system_id)}"
            f"?interval={start}/{end}&resolution=1h"
        )

        async with aiohttp.ClientSession() as session:
            api = GridxApi(session, "user@example.com", "secret")

            with aioresponses() as m:
                m.post(AUTH0_TOKEN_URL, payload=TOKEN_RESPONSE)
                m.get(url, payload=[])
                with pytest.raises(
                    GridxApiError, match="Unexpected historical data payload"
                ):
                    await api.async_get_historical_data(
                        system_id, start, end, resolution="1h"
                    )


class TestGetTariffPrices:
    @pytest.mark.asyncio
    async def test_get_tariff_prices_success(self):
        system_id = "system-id-001"
        start = "2026-11-30T00:00:00Z"
        end = "2026-11-30T01:00:00Z"
        url = f"{API_TARIFF_PRICES_URL.format(system_id)}?interval={start}/{end}"

        async with aiohttp.ClientSession() as session:
            api = GridxApi(session, "user@example.com", "secret")

            with aioresponses() as m:
                m.post(AUTH0_TOKEN_URL, payload=TOKEN_RESPONSE)
                m.get(url, payload=load_fixture("tariff_prices.json"))
                result = await api.async_get_tariff_prices(system_id, start, end)

            assert result["currency"] == "EUR"
            assert result["periods"][0]["offtakePrice"] == pytest.approx(0.363)

    @pytest.mark.asyncio
    async def test_get_tariff_prices_invalid_payload_raises_api_error(self):
        system_id = "system-id-001"
        start = "2026-11-30T00:00:00Z"
        end = "2026-11-30T01:00:00Z"
        url = f"{API_TARIFF_PRICES_URL.format(system_id)}?interval={start}/{end}"

        async with aiohttp.ClientSession() as session:
            api = GridxApi(session, "user@example.com", "secret")

            with aioresponses() as m:
                m.post(AUTH0_TOKEN_URL, payload=TOKEN_RESPONSE)
                m.get(url, payload={"currency": "EUR"})
                with pytest.raises(
                    GridxApiError, match="Unexpected tariff prices payload"
                ):
                    await api.async_get_tariff_prices(system_id, start, end)


async def _get_with(url: str, payload, call):
    """Run an API call against a single mocked GET response."""
    async with aiohttp.ClientSession() as session:
        api = GridxApi(session, "user@example.com", "secret")
        with aioresponses() as m:
            m.post(AUTH0_TOKEN_URL, payload=TOKEN_RESPONSE)
            m.get(url, payload=payload)
            return await call(api)


class TestCostsAndTariff:
    START = "2026-12-28T00:00:00Z"
    END = "2027-01-01T00:00:00Z"

    def _costs_url(self) -> str:
        base = API_COSTS_KPI_URL.format("system-id-001")
        return f"{base}?interval={self.START}/{self.END}"

    @pytest.mark.asyncio
    async def test_get_costs_kpi_success(self):
        result = await _get_with(
            self._costs_url(),
            load_fixture("costs_kpi.json"),
            lambda api: api.async_get_costs_kpi("system-id-001", self.START, self.END),
        )
        assert len(result["periods"]) == 3

    @pytest.mark.asyncio
    async def test_get_costs_kpi_invalid_payload_raises_api_error(self):
        with pytest.raises(GridxApiError, match="Unexpected costs KPI payload"):
            await _get_with(
                self._costs_url(),
                {"total": {}},
                lambda api: api.async_get_costs_kpi(
                    "system-id-001", self.START, self.END
                ),
            )

    @pytest.mark.asyncio
    async def test_get_tariff_success(self):
        result = await _get_with(
            API_TARIFF_URL.format("system-id-001"),
            load_fixture("tariff.json"),
            lambda api: api.async_get_tariff("system-id-001"),
        )
        assert result["offtakeType"] == "DYNAMIC"

    @pytest.mark.asyncio
    async def test_get_tariff_invalid_payload_raises_api_error(self):
        with pytest.raises(GridxApiError, match="Unexpected tariff payload"):
            await _get_with(
                API_TARIFF_URL.format("system-id-001"),
                [],
                lambda api: api.async_get_tariff("system-id-001"),
            )


class TestGatewayDetails:
    @pytest.mark.asyncio
    async def test_get_gateway_appliances_drops_non_objects(self):
        result = await _get_with(
            API_GATEWAY_APPLIANCES_URL.format("gateway-id-001"),
            load_fixture("gateway_appliances.json"),
            lambda api: api.async_get_gateway_appliances("gateway-id-001"),
        )
        assert [a.get("type") for a in result] == [
            "INVERTER",
            "HEAT_PUMP",
            "EVSTATION",
            "METER",
        ]

    @pytest.mark.asyncio
    async def test_get_gateway_appliances_invalid_payload_raises_api_error(self):
        with pytest.raises(GridxApiError, match="Unexpected gateway appliances"):
            await _get_with(
                API_GATEWAY_APPLIANCES_URL.format("gateway-id-001"),
                {"appliances": []},
                lambda api: api.async_get_gateway_appliances("gateway-id-001"),
            )

    @pytest.mark.asyncio
    async def test_get_gateway_firmware_maps_components(self):
        result = await _get_with(
            API_GATEWAY_FIRMWARE_URL.format("gateway-id-001"),
            load_fixture("gateway_firmware.json"),
            lambda api: api.async_get_gateway_firmware("gateway-id-001"),
        )
        assert result == {
            "integrations": "v0.33.1-hotfix.2",
            "rbems": "hems_v1.9.2",
        }

    @pytest.mark.asyncio
    async def test_get_gateway_firmware_invalid_payload_raises_api_error(self):
        with pytest.raises(GridxApiError, match="Unexpected gateway firmware"):
            await _get_with(
                API_GATEWAY_FIRMWARE_URL.format("gateway-id-001"),
                {"versions": []},
                lambda api: api.async_get_gateway_firmware("gateway-id-001"),
            )


class TestTokenRefresh:
    @pytest.mark.asyncio
    async def test_token_auto_refresh(self):
        """Token near-expiry should trigger re-auth before the API call."""
        live_data = load_fixture("live_data.json")
        system_id = "system-id-001"
        url = API_LIVE_URL.format(system_id)

        async with aiohttp.ClientSession() as session:
            api = GridxApi(session, "user@example.com", "secret")

            # Pre-seed token that expires in 30s (within the 60s threshold)
            api._token = {
                "access_token": "old-access",
                "id_token": "old-id-token",
                "refresh_token": "old-refresh",
                "expires_at": time.monotonic() + 30,
            }
            # Allow auth (no cooldown)
            api._last_auth_attempt = 0

            new_token = {**TOKEN_RESPONSE, "id_token": "new-id-token"}

            with aioresponses() as m:
                # Refresh token call
                m.post(AUTH0_TOKEN_URL, payload=new_token)
                # Actual API call
                m.get(url, payload=live_data)
                result = await api.async_get_live_data(system_id)

            # Should have used the refreshed token
            assert api._token["id_token"] == "new-id-token"
            assert isinstance(result, GridxSystemData)


class TestTokenRetryOn401:
    @pytest.mark.asyncio
    async def test_401_triggers_reauth_and_retry(self):
        """A 401 on an API call should re-authenticate and retry once."""
        live_data = load_fixture("live_data.json")
        system_id = "system-id-001"
        url = API_LIVE_URL.format(system_id)

        async with aiohttp.ClientSession() as session:
            api = GridxApi(session, "user@example.com", "secret")

            with aioresponses() as m:
                # Initial auth
                m.post(AUTH0_TOKEN_URL, payload=TOKEN_RESPONSE)
                # First API call returns 401 (token expired server-side)
                m.get(url, status=401)
                # Re-auth after clearing token
                m.post(AUTH0_TOKEN_URL, payload=TOKEN_RESPONSE)
                # Retry succeeds
                m.get(url, payload=live_data)

                result = await api.async_get_live_data(system_id)

            assert isinstance(result, GridxSystemData)

    @pytest.mark.asyncio
    async def test_401_after_retry_raises(self):
        """A 401 on retry should raise GridxAuthenticationError."""
        system_id = "system-id-001"
        url = API_LIVE_URL.format(system_id)

        async with aiohttp.ClientSession() as session:
            api = GridxApi(session, "user@example.com", "secret")

            with aioresponses() as m:
                # Initial auth
                m.post(AUTH0_TOKEN_URL, payload=TOKEN_RESPONSE)
                # First API call returns 401
                m.get(url, status=401)
                # Re-auth succeeds but API still returns 401
                m.post(AUTH0_TOKEN_URL, payload=TOKEN_RESPONSE)
                m.get(url, status=401)

                with pytest.raises(GridxAuthenticationError):
                    await api.async_get_live_data(system_id)


class TestAuthCooldown:
    @pytest.mark.asyncio
    async def test_auth_cooldown(self):
        """Second authenticate() call within cooldown window must not hit Auth0."""
        async with aiohttp.ClientSession() as session:
            api = GridxApi(session, "user@example.com", "secret")

            with aioresponses() as m:
                # Only one POST should happen; if two happen aioresponses raises
                m.post(AUTH0_TOKEN_URL, payload=TOKEN_RESPONSE)

                await api.authenticate()
                # Second call within cooldown — must be a no-op
                await api.authenticate()

            # Token from first call is still there
            assert api._token is not None
            assert api._token["id_token"] == "id-token-xyz"

    @pytest.mark.asyncio
    async def test_auth_cooldown_does_not_hide_missing_token(self):
        """A failed auth attempt must not leave later calls without a token."""
        async with aiohttp.ClientSession() as session:
            api = GridxApi(session, "user@example.com", "secret")

            with aioresponses() as m:
                m.post(
                    AUTH0_TOKEN_URL,
                    exception=aiohttp.ClientError("temporary auth failure"),
                )
                with pytest.raises(GridxConnectionError):
                    await api.authenticate()

                m.post(AUTH0_TOKEN_URL, payload=TOKEN_RESPONSE)
                await api.authenticate()

            assert api._token is not None
            assert api._token["id_token"] == "id-token-xyz"


# ---------------------------------------------------------------------------
# Transient connection retry
# ---------------------------------------------------------------------------


@pytest.fixture
def no_sleep(monkeypatch):
    """Replace asyncio.sleep with an instant no-op so retries don't slow tests."""
    import asyncio as _asyncio

    async def _noop(_seconds):
        return None

    monkeypatch.setattr(_asyncio, "sleep", _noop)


class TestTransientRetry:
    """Connection-level retry on TimeoutError / ClientConnectionError."""

    @pytest.mark.asyncio
    async def test_auth_retries_on_transient_error_and_recovers(self, no_sleep):
        """First 2 auth attempts fail with conn error, 3rd succeeds."""
        async with aiohttp.ClientSession() as session:
            api = GridxApi(session, "user@example.com", "secret")

            with aioresponses() as m:
                # aioresponses queues responses — first 2 fail, then success
                m.post(
                    AUTH0_TOKEN_URL,
                    exception=aiohttp.ClientConnectionError("dns timeout"),
                )
                m.post(
                    AUTH0_TOKEN_URL,
                    exception=aiohttp.ClientConnectionError("dns timeout"),
                )
                m.post(AUTH0_TOKEN_URL, payload=TOKEN_RESPONSE)

                await api.authenticate()

            assert api._token is not None
            assert api._token["id_token"] == "id-token-xyz"

    @pytest.mark.asyncio
    async def test_auth_retries_exhausted_raises_connection_error(self, no_sleep):
        """All retry attempts fail → GridxConnectionError bubbles up."""
        async with aiohttp.ClientSession() as session:
            api = GridxApi(session, "user@example.com", "secret")

            with aioresponses() as m:
                # 4 attempts total (1 + 3 retries) — all fail
                for _ in range(4):
                    m.post(
                        AUTH0_TOKEN_URL,
                        exception=aiohttp.ClientConnectionError("dns timeout"),
                    )

                with pytest.raises(GridxConnectionError):
                    await api.authenticate()

    @pytest.mark.asyncio
    async def test_get_retries_on_transient_error_and_recovers(self, no_sleep):
        """Live data GET fails twice with conn error, succeeds on 3rd."""
        live_data = load_fixture("live_data.json")
        system_id = "system-id-001"
        url = API_LIVE_URL.format(system_id)

        async with aiohttp.ClientSession() as session:
            api = GridxApi(session, "user@example.com", "secret")

            with aioresponses() as m:
                m.post(AUTH0_TOKEN_URL, payload=TOKEN_RESPONSE)
                m.get(url, exception=TimeoutError("read timeout"))
                m.get(url, exception=aiohttp.ClientConnectionError("dns"))
                m.get(url, payload=live_data)

                result = await api.async_get_live_data(system_id)

            assert isinstance(result, GridxSystemData)

    @pytest.mark.asyncio
    async def test_get_http_5xx_not_retried(self, no_sleep):
        """Server errors (HTTP-level) should NOT trigger retry."""
        system_id = "system-id-001"
        url = API_LIVE_URL.format(system_id)

        async with aiohttp.ClientSession() as session:
            api = GridxApi(session, "user@example.com", "secret")

            with aioresponses() as m:
                m.post(AUTH0_TOKEN_URL, payload=TOKEN_RESPONSE)
                # Only ONE 500 — if retry kicked in, the test would need more
                m.get(url, status=503)

                with pytest.raises(GridxApiError):
                    await api.async_get_live_data(system_id)

    @pytest.mark.asyncio
    async def test_get_401_triggers_reauth_not_transient_retry(self, no_sleep):
        """401 must trigger token refresh path, not connection-retry loop."""
        live_data = load_fixture("live_data.json")
        system_id = "system-id-001"
        url = API_LIVE_URL.format(system_id)

        async with aiohttp.ClientSession() as session:
            api = GridxApi(session, "user@example.com", "secret")

            with aioresponses() as m:
                m.post(AUTH0_TOKEN_URL, payload=TOKEN_RESPONSE)
                m.get(url, status=401)  # first attempt → reauth path
                m.post(AUTH0_TOKEN_URL, payload=TOKEN_RESPONSE)
                m.get(url, payload=live_data)  # second attempt → succeeds

                result = await api.async_get_live_data(system_id)

            assert isinstance(result, GridxSystemData)

    @pytest.mark.asyncio
    async def test_refresh_token_not_retried_falls_back_to_full_auth(self, no_sleep):
        """Refresh-token must NOT retry — Auth0 rotation would treat the replay
        as token-reuse and invalidate the family. On any failure, _ensure_token
        falls back to a full password re-auth (which IS retried)."""
        async with aiohttp.ClientSession() as session:
            api = GridxApi(session, "user@example.com", "secret")

            # Plant an expiring token so _ensure_token triggers refresh
            api._token = {
                "access_token": "old",
                "id_token": "old-id",
                "refresh_token": "old-refresh",
                "expires_at": time.monotonic() - 1,  # already expired
            }
            api._last_auth_attempt = time.monotonic() - 999  # bypass cooldown

            live_data = load_fixture("live_data.json")
            system_id = "system-id-001"
            url = API_LIVE_URL.format(system_id)

            with aioresponses() as m:
                # Single refresh attempt (NO retry expected) → conn error
                m.post(
                    AUTH0_TOKEN_URL,
                    exception=aiohttp.ClientConnectionError("dns timeout"),
                )
                # Fallback path: full password auth (retry IS allowed here,
                # but provide one success — no extra attempts needed)
                m.post(AUTH0_TOKEN_URL, payload=TOKEN_RESPONSE)
                m.get(url, payload=live_data)

                result = await api.async_get_live_data(system_id)

            assert isinstance(result, GridxSystemData)
            # Token was replaced — id_token from the fresh auth, not old
            assert api._token["id_token"] == "id-token-xyz"
