"""Tests for gridX diagnostics."""

from datetime import UTC, datetime
from unittest.mock import MagicMock

import pytest

from custom_components.gridx.const import (
    COORDINATOR_COSTS,
    COORDINATOR_DEVICE_INFO,
    COORDINATOR_LIVE,
)
from custom_components.gridx.diagnostics import (
    REDACT_KEYS,
    async_get_config_entry_diagnostics,
)
from custom_components.gridx.models import (
    GridxBattery,
    GridxEVChargingStation,
    GridxHeater,
    GridxHeatPump,
    GridxSystemData,
)


@pytest.fixture
def mock_system_data():
    """Return a GridxSystemData instance with one of each appliance."""
    return GridxSystemData(
        production=3500.0,
        consumption=2200.0,
        grid=-1300.0,
        photovoltaic=3500.0,
        batteries=[GridxBattery(appliance_id="bat1", state_of_charge=0.8)],
        heat_pumps=[GridxHeatPump(appliance_id="hp1", power=800.0)],
        ev_charging_stations=[GridxEVChargingStation(appliance_id="ev1", power=7400.0)],
        heaters=[GridxHeater(appliance_id="heater1", power=500.0)],
        ev_configurations={"ev1": {"chargeMode": "SURPLUS_EV"}},
    )


@pytest.fixture
def mock_coordinator(mock_system_data):
    """Return a mock coordinator with one system."""
    coordinator = MagicMock()
    coordinator.data = {"system-abc": mock_system_data}
    return coordinator


@pytest.fixture
def mock_entry(mock_coordinator):
    """Return a mock config entry with runtime_data."""
    entry = MagicMock()
    entry.entry_id = "test_entry_id"
    costs = MagicMock()
    costs.data = {
        "system-abc": {
            "offtake_type": "DYNAMIC",
            "period": {
                "from": datetime(2026, 12, 30, tzinfo=UTC),
                "to": datetime(2026, 12, 31, tzinfo=UTC),
                "totalCostActual": 4.19,
            },
        }
    }
    device_info = MagicMock()
    device_info.data = {
        "system-abc": {
            "firmware": {"rbems": "hems_v1.9.2"},
            "appliances": {
                "ev1": {"model": "AM 4You", "serial_number": "EV-SERIAL"},
            },
        }
    }
    entry.runtime_data = {
        COORDINATOR_LIVE: mock_coordinator,
        COORDINATOR_COSTS: costs,
        COORDINATOR_DEVICE_INFO: device_info,
    }
    entry.as_dict.return_value = {
        "entry_id": "test_entry_id",
        "domain": "gridx",
        "data": {
            "email": "user@example.com",
            "password": "secret123",
        },
        "options": {},
        "title": "gridX",
    }
    return entry


@pytest.fixture
def mock_hass():
    """Return a mock hass."""
    return MagicMock()


@pytest.mark.asyncio
async def test_diagnostics_returns_structure(mock_hass, mock_entry):
    """Diagnostics output has config_entry and coordinator_data keys."""
    result = await async_get_config_entry_diagnostics(mock_hass, mock_entry)
    assert "config_entry" in result
    assert "coordinator_data" in result


@pytest.mark.asyncio
async def test_diagnostics_coordinator_data_keys(mock_hass, mock_entry):
    """Each system entry contains expected power-flow keys."""
    result = await async_get_config_entry_diagnostics(mock_hass, mock_entry)
    system_data = result["coordinator_data"]["system-abc"]
    for key in ("production", "consumption", "grid", "photovoltaic"):
        assert key in system_data


@pytest.mark.asyncio
async def test_diagnostics_appliance_counts(mock_hass, mock_entry):
    """Appliance counts are integers, not full objects."""
    result = await async_get_config_entry_diagnostics(mock_hass, mock_entry)
    system_data = result["coordinator_data"]["system-abc"]
    assert system_data["batteries"] == 1
    assert system_data["heat_pumps"] == 1
    assert system_data["ev_charging_stations"] == 1
    assert system_data["heaters"] == 1
    assert system_data["ev_charge_modes"] == ["SURPLUS_EV"]


@pytest.mark.asyncio
async def test_diagnostics_redacts_credentials(mock_hass, mock_entry):
    """Email and password are redacted in config_entry data."""
    result = await async_get_config_entry_diagnostics(mock_hass, mock_entry)
    config_data = result["config_entry"]["data"]
    assert config_data["email"] == "**REDACTED**"
    assert config_data["password"] == "**REDACTED**"


@pytest.mark.asyncio
async def test_diagnostics_preserves_non_sensitive_data(mock_hass, mock_entry):
    """Non-sensitive fields in config_entry are not redacted."""
    result = await async_get_config_entry_diagnostics(mock_hass, mock_entry)
    assert result["config_entry"]["domain"] == "gridx"
    assert result["config_entry"]["title"] == "gridX"


@pytest.mark.asyncio
async def test_diagnostics_costs_and_device_info(mock_hass, mock_entry):
    """Cost period and device facts are included, serial numbers redacted."""
    result = await async_get_config_entry_diagnostics(mock_hass, mock_entry)
    costs = result["costs"]["system-abc"]
    assert costs["offtake_type"] == "DYNAMIC"
    assert costs["period"]["from"] == "2026-12-30T00:00:00+00:00"
    appliance = result["device_info"]["system-abc"]["appliances"]["ev1"]
    assert appliance["model"] == "AM 4You"
    assert appliance["serial_number"] == "**REDACTED**"


@pytest.mark.asyncio
async def test_diagnostics_without_costs_or_device_info(mock_hass, mock_entry):
    """Coordinators whose first refresh failed have no data yet."""
    mock_entry.runtime_data[COORDINATOR_COSTS].data = None
    mock_entry.runtime_data[COORDINATOR_DEVICE_INFO].data = None
    result = await async_get_config_entry_diagnostics(mock_hass, mock_entry)
    assert result["costs"] == {}
    assert result["device_info"] is None


def test_redact_keys_contains_expected_fields():
    """REDACT_KEYS covers all credential-related fields."""
    assert "email" in REDACT_KEYS
    assert "password" in REDACT_KEYS
    assert "access_token" in REDACT_KEYS
    assert "refresh_token" in REDACT_KEYS
    assert "id_token" in REDACT_KEYS
