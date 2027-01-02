"""Tests for the gridX DataUpdateCoordinator."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, MagicMock

import pytest
from homeassistant.helpers.update_coordinator import UpdateFailed

from custom_components.gridx.api import (
    GridxApiError,
    GridxAuthenticationError,
    GridxConnectionError,
    GridxNotFoundError,
)
from custom_components.gridx.const import (
    DEFAULT_SCAN_INTERVAL,
    ERROR_SCAN_INTERVAL_MAX,
)
from custom_components.gridx.models import GridxSystemData


@pytest.fixture
def set_now(monkeypatch):
    """Set the time the coordinator sees."""

    def _set(now: datetime) -> None:
        monkeypatch.setattr(
            "custom_components.gridx.coordinator.dt_util.now", lambda: now
        )

    return _set


def make_hass():
    """Create a minimal mock hass object."""
    hass = MagicMock()
    hass.bus = MagicMock()
    hass.bus.async_listen = MagicMock(return_value=lambda: None)
    hass.data = {}
    # Provide a real asyncio loop so the coordinator can schedule tasks
    import asyncio

    hass.loop = asyncio.get_event_loop()
    return hass


def make_config_entry(system_ids=None):
    """Create a minimal mock ConfigEntry."""
    if system_ids is None:
        system_ids = ["system-id-001"]
    entry = MagicMock()
    entry.data = {
        "system_ids": system_ids,
        "email": "test@test.com",
        "password": "pass",
    }
    entry.async_start_reauth = MagicMock()
    return entry


def make_api(live_data=None):
    """Create a mock GridxApi."""
    api = MagicMock()
    api._ensure_token = AsyncMock()
    if live_data is None:
        live_data = GridxSystemData(consumption=1500.0)
    api.async_get_live_data = AsyncMock(return_value=live_data)
    return api


def make_historical_api(total_data=None):
    """Create a mock GridxApi with historical data."""
    api = MagicMock()
    if total_data is None:
        total_data = {"battery": {"charge": 1200.0}, "heatPump": 3400.0}
    api.async_get_historical_data = AsyncMock(return_value={"total": total_data})
    return api


# ---------------------------------------------------------------------------
# Import coordinator here (after helpers so failures are obvious)
# ---------------------------------------------------------------------------
from custom_components.gridx.coordinator import (  # noqa: E402
    HISTORICAL_SCAN_INTERVAL,
    GridxCoordinator,
    GridxCostsCoordinator,
    GridxDeviceInfoCoordinator,
    GridxHistoricalCoordinator,
    GridxTariffCoordinator,
)

# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_coordinator_update_success():
    """Successful update returns correct data for each system ID."""
    system_data = GridxSystemData(consumption=1500.0, photovoltaic=3000.0)
    api = make_api(live_data=system_data)
    hass = make_hass()
    entry = make_config_entry(system_ids=["system-id-001"])

    coordinator = GridxCoordinator(hass, api, entry)

    result = await coordinator._async_update_data()

    assert "system-id-001" in result
    assert result["system-id-001"].consumption == 1500.0
    assert result["system-id-001"].photovoltaic == 3000.0
    api.async_get_live_data.assert_awaited_once_with("system-id-001")

    # Interval should be reset to default
    assert coordinator.update_interval == timedelta(seconds=DEFAULT_SCAN_INTERVAL)
    # Error counter reset
    assert coordinator._consecutive_errors == 0


@pytest.mark.asyncio
async def test_coordinator_connection_error():
    """GridxConnectionError → UpdateFailed is raised."""
    api = make_api()
    api.async_get_live_data = AsyncMock(side_effect=GridxConnectionError("timeout"))
    hass = make_hass()
    entry = make_config_entry()

    coordinator = GridxCoordinator(hass, api, entry)

    with pytest.raises(UpdateFailed, match="Error fetching data"):
        await coordinator._async_update_data()


@pytest.mark.asyncio
async def test_coordinator_api_error():
    """GridxApiError → UpdateFailed is raised."""
    api = make_api()
    api.async_get_live_data = AsyncMock(side_effect=GridxApiError("server error"))
    hass = make_hass()
    entry = make_config_entry()

    coordinator = GridxCoordinator(hass, api, entry)

    with pytest.raises(UpdateFailed, match="Error fetching data"):
        await coordinator._async_update_data()


@pytest.mark.asyncio
async def test_coordinator_auth_error():
    """GridxAuthenticationError → UpdateFailed raised + reauth triggered."""
    api = make_api()
    api.async_get_live_data = AsyncMock(
        side_effect=GridxAuthenticationError("bad token")
    )
    hass = make_hass()
    entry = make_config_entry()

    coordinator = GridxCoordinator(hass, api, entry)

    with pytest.raises(UpdateFailed, match="Authentication failed"):
        await coordinator._async_update_data()

    entry.async_start_reauth.assert_called_once_with(hass)


@pytest.mark.asyncio
async def test_coordinator_backoff_increases():
    """After errors, update_interval increases: 120s → 240s."""
    api = make_api()
    api.async_get_live_data = AsyncMock(side_effect=GridxConnectionError("timeout"))
    hass = make_hass()
    entry = make_config_entry()

    coordinator = GridxCoordinator(hass, api, entry)

    # First error → backoff = 120 * 2^0 = 120s
    with pytest.raises(UpdateFailed):
        await coordinator._async_update_data()

    assert coordinator._consecutive_errors == 1
    assert coordinator.update_interval == timedelta(seconds=120)

    # Second error → backoff = 120 * 2^1 = 240s
    with pytest.raises(UpdateFailed):
        await coordinator._async_update_data()

    assert coordinator._consecutive_errors == 2
    assert coordinator.update_interval == timedelta(seconds=240)


@pytest.mark.asyncio
async def test_coordinator_backoff_capped():
    """Backoff is capped at ERROR_SCAN_INTERVAL_MAX (900s)."""
    api = make_api()
    api.async_get_live_data = AsyncMock(side_effect=GridxConnectionError("timeout"))
    hass = make_hass()
    entry = make_config_entry()

    coordinator = GridxCoordinator(hass, api, entry)
    # Force many consecutive errors
    coordinator._consecutive_errors = 10

    with pytest.raises(UpdateFailed):
        await coordinator._async_update_data()

    assert coordinator.update_interval == timedelta(seconds=ERROR_SCAN_INTERVAL_MAX)


@pytest.mark.asyncio
async def test_coordinator_backoff_reset():
    """After a successful update following errors, interval resets to 60s."""
    api = make_api()
    hass = make_hass()
    entry = make_config_entry()

    coordinator = GridxCoordinator(hass, api, entry)
    # Simulate prior errors
    coordinator._consecutive_errors = 3
    coordinator.update_interval = timedelta(seconds=480)

    result = await coordinator._async_update_data()

    assert result is not None
    assert coordinator._consecutive_errors == 0
    assert coordinator.update_interval == timedelta(seconds=DEFAULT_SCAN_INTERVAL)


@pytest.mark.asyncio
async def test_coordinator_multiple_systems():
    """Multiple system IDs are all fetched and returned."""
    system_a = GridxSystemData(consumption=1000.0)
    system_b = GridxSystemData(consumption=2000.0)

    api = make_api()
    api.async_get_live_data = AsyncMock(side_effect=[system_a, system_b])
    hass = make_hass()
    entry = make_config_entry(system_ids=["sys-a", "sys-b"])

    coordinator = GridxCoordinator(hass, api, entry)

    result = await coordinator._async_update_data()

    assert result["sys-a"].consumption == 1000.0
    assert result["sys-b"].consumption == 2000.0
    assert api.async_get_live_data.await_count == 2


@pytest.mark.asyncio
async def test_historical_coordinator_update_success(set_now):
    """Historical coordinator returns the total object per system."""
    set_now(datetime(2026, 12, 29, 12, 0, tzinfo=UTC))
    api = make_historical_api(
        total_data={
            "battery": {"charge": 4820.0, "discharge": 4175.0},
            "heatPump": 9630.0,
            "directConsumptionHeatPump": 2310.0,
        }
    )
    hass = make_hass()
    entry = make_config_entry(system_ids=["system-id-001"])

    coordinator = GridxHistoricalCoordinator(hass, api, entry)

    result = await coordinator._async_update_data()

    assert result["system-id-001"]["battery"]["charge"] == pytest.approx(4820.0)
    assert result["system-id-001"]["heatPump"] == pytest.approx(9630.0)
    assert coordinator.update_interval == HISTORICAL_SCAN_INTERVAL
    api.async_get_historical_data.assert_awaited_once()


@pytest.mark.asyncio
@pytest.mark.parametrize("hour", [0, 1, 2])
async def test_historical_coordinator_no_data_after_midnight(set_now, hour):
    """A 404 in the first hours of the day means there is no data yet."""
    api = make_historical_api(total_data={"photovoltaic": 5132.0})
    coordinator = GridxHistoricalCoordinator(
        make_hass(), api, make_config_entry(system_ids=["system-id-001"])
    )

    set_now(datetime(2026, 12, 29, 23, 4, tzinfo=UTC))
    assert await coordinator._async_update_data() == {
        "system-id-001": {"photovoltaic": 5132.0}
    }
    assert coordinator.last_reset == datetime(2026, 12, 29, tzinfo=UTC)

    api.async_get_historical_data.side_effect = GridxNotFoundError("404")
    set_now(datetime(2026, 12, 30, hour, 4, tzinfo=UTC))
    assert await coordinator._async_update_data() == {"system-id-001": {}}
    assert coordinator.last_reset == datetime(2026, 12, 30, tzinfo=UTC)


@pytest.mark.asyncio
async def test_historical_coordinator_not_found_later_in_the_day(set_now):
    """A 404 later in the day is an error."""
    api = make_historical_api()
    api.async_get_historical_data.side_effect = GridxNotFoundError("404")
    coordinator = GridxHistoricalCoordinator(make_hass(), api, make_config_entry())

    set_now(datetime(2026, 12, 30, 3, 4, tzinfo=UTC))
    with pytest.raises(UpdateFailed):
        await coordinator._async_update_data()


@pytest.mark.asyncio
async def test_historical_coordinator_keeps_last_reset_on_error(set_now):
    """The reset time stays with the data when a fetch fails."""
    api = make_historical_api()
    coordinator = GridxHistoricalCoordinator(make_hass(), api, make_config_entry())

    set_now(datetime(2026, 12, 29, 23, 30, tzinfo=UTC))
    await coordinator._async_update_data()

    set_now(datetime(2026, 12, 30, 1, 30, tzinfo=UTC))
    api.async_get_historical_data.side_effect = GridxApiError("500")
    with pytest.raises(UpdateFailed):
        await coordinator._async_update_data()
    assert coordinator.last_reset == datetime(2026, 12, 29, tzinfo=UTC)


@pytest.mark.asyncio
async def test_historical_coordinator_auth_error(set_now):
    """Historical auth errors trigger reauth like the live coordinator."""
    set_now(datetime(2026, 12, 29, 12, 0, tzinfo=UTC))
    api = make_historical_api()
    api.async_get_historical_data = AsyncMock(
        side_effect=GridxAuthenticationError("bad token")
    )
    hass = make_hass()
    entry = make_config_entry()

    coordinator = GridxHistoricalCoordinator(hass, api, entry)

    with pytest.raises(UpdateFailed, match="Authentication failed"):
        await coordinator._async_update_data()

    entry.async_start_reauth.assert_called_once_with(hass)


@pytest.mark.asyncio
async def test_tariff_coordinator_parses_periods():
    """Tariff periods get datetime bounds, sorted, for today and tomorrow."""
    import json
    from pathlib import Path
    from unittest.mock import patch

    raw = json.loads(
        (Path(__file__).parent / "fixtures" / "tariff_prices.json").read_text()
    )
    raw["periods"].reverse()
    api = MagicMock()
    api.async_get_tariff_prices = AsyncMock(return_value=raw)
    hass = make_hass()
    entry = make_config_entry()
    coordinator = GridxTariffCoordinator(hass, api, entry)

    with patch(
        "custom_components.gridx.coordinator.dt_util.start_of_local_day",
        return_value=datetime(2026, 11, 29, 23, 0, tzinfo=UTC),
    ):
        result = await coordinator._async_update_data()

    api.async_get_tariff_prices.assert_awaited_once_with(
        "system-id-001", "2026-11-29T23:00:00Z", "2026-12-01T23:00:00Z"
    )
    tariff = result["system-id-001"]
    assert tariff["currency"] == "EUR"
    assert [p["from"] for p in tariff["periods"]][:2] == [
        datetime(2026, 11, 30, 0, 0, tzinfo=UTC),
        datetime(2026, 11, 30, 0, 15, tzinfo=UTC),
    ]
    assert tariff["periods"][0]["offtakePrice"] == pytest.approx(0.363)


# ---------------------------------------------------------------------------
# EV configuration
# ---------------------------------------------------------------------------


def make_ev_api(config=None):
    """Create a mock GridxApi for a system with one EV charging station."""
    from custom_components.gridx.models import GridxEVChargingStation

    api = make_api()
    api.async_get_live_data = AsyncMock(
        side_effect=lambda _: GridxSystemData(
            ev_charging_stations=[GridxEVChargingStation(appliance_id="ev-001")]
        )
    )
    api.async_get_gateway_ids = AsyncMock(
        return_value={"system-id-001": "gateway-id-001"}
    )
    api.async_get_ev_configuration = AsyncMock(
        return_value=config or {"chargeMode": "SURPLUS_EV"}
    )
    return api


@pytest.mark.asyncio
async def test_coordinator_fetches_ev_configuration():
    """EV configurations are attached per station, gateway IDs resolved once."""
    api = make_ev_api()
    coordinator = GridxCoordinator(make_hass(), api, make_config_entry())

    await coordinator._async_update_data()
    result = await coordinator._async_update_data()

    assert result["system-id-001"].ev_configurations == {
        "ev-001": {"chargeMode": "SURPLUS_EV"}
    }
    api.async_get_gateway_ids.assert_awaited_once()
    api.async_get_ev_configuration.assert_awaited_with("gateway-id-001", "ev-001")


@pytest.mark.asyncio
async def test_coordinator_skips_ev_configuration_without_stations():
    """No EV station, no extra requests."""
    api = make_api()
    api.async_get_gateway_ids = AsyncMock()
    coordinator = GridxCoordinator(make_hass(), api, make_config_entry())

    await coordinator._async_update_data()

    api.async_get_gateway_ids.assert_not_awaited()


@pytest.mark.asyncio
async def test_coordinator_ev_configuration_failure_keeps_live_data():
    """A failing EV configuration call leaves the config out, live data stays."""
    api = make_ev_api()
    api.async_get_ev_configuration = AsyncMock(
        side_effect=GridxConnectionError("timeout")
    )
    coordinator = GridxCoordinator(make_hass(), api, make_config_entry())

    result = await coordinator._async_update_data()

    assert len(result["system-id-001"].ev_charging_stations) == 1
    assert result["system-id-001"].ev_configurations == {}
    assert coordinator._consecutive_errors == 0


@pytest.mark.asyncio
async def test_coordinator_set_ev_configuration_stores_response():
    """The PATCH response replaces the stored configuration right away."""
    api = make_ev_api()
    api.async_patch_ev_configuration = AsyncMock(
        return_value={"chargeMode": "FORCED_EV"}
    )
    coordinator = GridxCoordinator(make_hass(), api, make_config_entry())
    coordinator.data = await coordinator._async_update_data()
    listener = MagicMock()
    coordinator._listeners[object()] = (listener, None)

    await coordinator.async_set_ev_configuration(
        "system-id-001", "ev-001", {"chargeMode": "FORCED_EV"}
    )

    api.async_patch_ev_configuration.assert_awaited_once_with(
        "gateway-id-001", "ev-001", {"chargeMode": "FORCED_EV"}
    )
    assert coordinator.data["system-id-001"].ev_configurations["ev-001"] == {
        "chargeMode": "FORCED_EV"
    }
    listener.assert_called_once()


@pytest.mark.asyncio
async def test_coordinator_ev_capacity_from_profile():
    """The EV profile linked to the station provides the capacity."""
    api = make_ev_api()
    api.async_get_ev_profiles = AsyncMock(
        return_value=[
            {"capacity": 50000, "chargingStationApplianceIDs": ["other"]},
            {"capacity": 79000, "chargingStationApplianceIDs": ["ev-001"]},
        ]
    )
    coordinator = GridxCoordinator(make_hass(), api, make_config_entry())

    assert await coordinator.async_get_ev_capacity("system-id-001", "ev-001") == 79000
    assert await coordinator.async_get_ev_capacity("system-id-001", "ev-x") is None


# ---------------------------------------------------------------------------
# Cost KPIs
# ---------------------------------------------------------------------------


def _load(name: str):
    import json
    from pathlib import Path

    return json.loads((Path(__file__).parent / "fixtures" / name).read_text())


def make_costs_api(costs=None, tariff=None):
    """Create a mock GridxApi with cost KPIs and a tariff."""
    api = MagicMock()
    api.async_get_costs_kpi = AsyncMock(
        return_value=costs if costs is not None else _load("costs_kpi.json")
    )
    if isinstance(tariff, Exception):
        api.async_get_tariff = AsyncMock(side_effect=tariff)
    else:
        api.async_get_tariff = AsyncMock(
            return_value=tariff if tariff is not None else _load("tariff.json")
        )
    return api


@pytest.fixture
def set_utcnow(monkeypatch):
    """Set the UTC time the coordinator sees."""

    def _set(now: datetime) -> None:
        monkeypatch.setattr(
            "custom_components.gridx.coordinator.dt_util.utcnow", lambda: now
        )

    return _set


@pytest.mark.asyncio
async def test_costs_coordinator_keeps_latest_period(set_utcnow):
    """The latest completed day wins, requested on UTC day boundaries."""
    set_utcnow(datetime(2026, 12, 31, 13, 30, tzinfo=UTC))
    api = make_costs_api()
    coordinator = GridxCostsCoordinator(make_hass(), api, make_config_entry())

    result = await coordinator._async_update_data()

    api.async_get_costs_kpi.assert_awaited_once_with(
        "system-id-001", "2026-12-28T00:00:00Z", "2027-01-01T00:00:00Z"
    )
    system = result["system-id-001"]
    assert system["offtake_type"] == "DYNAMIC"
    period = system["period"]
    assert period["from"] == datetime(2026, 12, 30, 0, 0, tzinfo=UTC)
    assert period["to"] == datetime(2026, 12, 31, 0, 0, tzinfo=UTC)
    assert period["totalCostActual"] == pytest.approx(4.1865)
    assert period["totalCostBaseCase"] == pytest.approx(5.4562)
    assert period["currency"] == "EUR"


@pytest.mark.asyncio
async def test_costs_coordinator_without_periods(set_utcnow):
    """No completed day yet leaves the period empty."""
    set_utcnow(datetime(2026, 12, 31, 13, 30, tzinfo=UTC))
    api = make_costs_api(costs={"periods": []})
    coordinator = GridxCostsCoordinator(make_hass(), api, make_config_entry())

    result = await coordinator._async_update_data()

    assert result["system-id-001"]["period"] is None


@pytest.mark.asyncio
async def test_costs_coordinator_skips_malformed_periods(set_utcnow):
    """Periods without bounds or without an actual cost are ignored."""
    set_utcnow(datetime(2026, 12, 31, 13, 30, tzinfo=UTC))
    costs = _load("costs_kpi.json")
    costs["periods"] += [
        "garbage",
        {"from": "2026-12-31T00:00:00Z", "totalCostActual": 1.0},
        {"from": "2027-01-01T00:00:00Z", "to": "2027-01-02T00:00:00Z"},
    ]
    api = make_costs_api(costs=costs)
    coordinator = GridxCostsCoordinator(make_hass(), api, make_config_entry())

    result = await coordinator._async_update_data()

    assert result["system-id-001"]["period"]["from"] == datetime(
        2026, 12, 30, 0, 0, tzinfo=UTC
    )


@pytest.mark.asyncio
async def test_costs_coordinator_tolerates_tariff_failure(set_utcnow):
    """A failing tariff call only drops the tariff type."""
    set_utcnow(datetime(2026, 12, 31, 13, 30, tzinfo=UTC))
    api = make_costs_api(tariff=GridxApiError("HTTP 404"))
    coordinator = GridxCostsCoordinator(make_hass(), api, make_config_entry())

    result = await coordinator._async_update_data()

    assert result["system-id-001"]["offtake_type"] is None
    assert result["system-id-001"]["period"] is not None


@pytest.mark.asyncio
async def test_costs_coordinator_api_error_raises_update_failed(set_utcnow):
    """A failing cost call fails the update."""
    set_utcnow(datetime(2026, 12, 31, 13, 30, tzinfo=UTC))
    api = make_costs_api()
    api.async_get_costs_kpi = AsyncMock(side_effect=GridxApiError("HTTP 403"))
    coordinator = GridxCostsCoordinator(make_hass(), api, make_config_entry())

    with pytest.raises(UpdateFailed):
        await coordinator._async_update_data()


# ---------------------------------------------------------------------------
# Device info
# ---------------------------------------------------------------------------


def make_device_info_api():
    """Create a mock GridxApi with gateway appliances and firmware."""
    api = MagicMock()
    api.async_get_gateway_ids = AsyncMock(
        return_value={"system-id-001": "gateway-id-001"}
    )
    appliances = [a for a in _load("gateway_appliances.json") if isinstance(a, dict)]
    api.async_get_gateway_appliances = AsyncMock(return_value=appliances)
    api.async_get_gateway_firmware = AsyncMock(
        return_value={"integrations": "v0.33.1-hotfix.2", "rbems": "hems_v1.9.2"}
    )
    return api


@pytest.mark.asyncio
async def test_device_info_coordinator_keeps_device_facts_only():
    """Appliance facts are kept, network and crypto data are dropped."""
    api = make_device_info_api()
    coordinator = GridxDeviceInfoCoordinator(make_hass(), api, make_config_entry())

    result = await coordinator._async_update_data()

    system = result["system-id-001"]
    assert system["firmware"]["rbems"] == "hems_v1.9.2"
    assert set(system["appliances"]) == {"inverter-001", "heatpump-001", "ev-001"}
    assert system["appliances"]["ev-001"] == {
        "type": "EVSTATION",
        "manufacturer": "Mennekes",
        "model": "AM 4You 510 11 C2",
        "serial_number": "EV-SERIAL-1",
        "firmware": "1.5.41",
        "gateway_type": "GRIDBOX",
        "connection_status": "UNAVAILABLE",
    }
    assert system["appliances"]["heatpump-001"]["firmware"] is None
    assert "network" not in system["appliances"]["inverter-001"]
    assert "cryptoSettings" not in system["appliances"]["inverter-001"]


@pytest.mark.asyncio
async def test_device_info_coordinator_skips_system_without_gateway():
    """A configured system without a gateway is left out."""
    api = make_device_info_api()
    api.async_get_gateway_ids = AsyncMock(return_value={})
    coordinator = GridxDeviceInfoCoordinator(make_hass(), api, make_config_entry())

    assert await coordinator._async_update_data() == {}
    api.async_get_gateway_appliances.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "coordinator_class", [GridxCostsCoordinator, GridxDeviceInfoCoordinator]
)
async def test_forbidden_optional_endpoint_does_not_start_reauth(coordinator_class):
    """A 403 from an endpoint the account cannot use asks for no new login."""
    api = MagicMock()
    error = GridxAuthenticationError("403")
    api.async_get_costs_kpi = AsyncMock(side_effect=error)
    api.async_get_gateway_ids = AsyncMock(return_value={"system-id-001": "gateway"})
    api.async_get_gateway_appliances = AsyncMock(side_effect=error)
    entry = make_config_entry()

    with pytest.raises(UpdateFailed):
        await coordinator_class(make_hass(), api, entry)._async_update_data()
    entry.async_start_reauth.assert_not_called()
