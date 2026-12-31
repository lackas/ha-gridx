"""Tests for the gridX cost sensors."""

from datetime import UTC, datetime
from unittest.mock import MagicMock

import pytest
from homeassistant.components.sensor import SensorDeviceClass, SensorStateClass

from custom_components.gridx.sensor_costs import (
    COST_SENSOR_DESCRIPTIONS,
    build_cost_entities,
)

PERIOD = {
    "from": datetime(2026, 12, 30, 0, 0, tzinfo=UTC),
    "to": datetime(2026, 12, 31, 0, 0, tzinfo=UTC),
    "currency": "EUR",
    "totalCostActual": 4.1865,
    "totalCostBaseCase": 5.4562,
    "averagePriceActual": 0.1916,
    "averagePriceBaseCase": 0.2497,
    "totalConsumptionActual": 21.85,
    "earningsGridFeedinActual": 0.0035,
}


def _entities(system=None):
    coordinator = MagicMock()
    coordinator.data = {
        "system-1": system
        if system is not None
        else {"period": dict(PERIOD), "offtake_type": "DYNAMIC"}
    }
    return {
        e.entity_description.key: e
        for e in build_cost_entities(coordinator, ["system-1"])
    }


def test_one_sensor_per_description():
    entities = _entities()
    assert set(entities) == {
        "cost_last_day",
        "cost_without_optimization_last_day",
        "savings_last_day",
        "average_price_last_day",
    }
    assert entities["cost_last_day"].unique_id == "system-1_cost_last_day"


def test_all_disabled_by_default():
    """The figures follow the tariff configured in gridX, not the actual bill."""
    assert all(
        d.entity_registry_enabled_default is False for d in COST_SENSOR_DESCRIPTIONS
    )


def test_values():
    entities = _entities()
    assert entities["cost_last_day"].native_value == pytest.approx(4.1865)
    assert entities["cost_without_optimization_last_day"].native_value == (
        pytest.approx(5.4562)
    )
    assert entities["savings_last_day"].native_value == pytest.approx(1.2697)
    assert entities["average_price_last_day"].native_value == pytest.approx(0.1916)


def test_savings_without_base_case_is_unknown():
    period = {**PERIOD, "totalCostBaseCase": None}
    entities = _entities({"period": period, "offtake_type": None})
    assert entities["savings_last_day"].native_value is None


def test_units_and_classes():
    entities = _entities()
    cost = entities["cost_last_day"]
    assert cost.native_unit_of_measurement == "EUR"
    assert cost.device_class == SensorDeviceClass.MONETARY
    assert cost.state_class == SensorStateClass.TOTAL
    assert entities["average_price_last_day"].native_unit_of_measurement == "EUR/kWh"


def test_last_reset_is_period_start_for_totals_only():
    entities = _entities()
    assert entities["cost_last_day"].last_reset == PERIOD["from"]
    assert entities["savings_last_day"].last_reset == PERIOD["from"]
    assert entities["average_price_last_day"].last_reset is None


def test_attributes():
    attributes = _entities()["cost_last_day"].extra_state_attributes
    assert attributes == {
        "period_start": "2026-12-30T00:00:00+00:00",
        "period_end": "2026-12-31T00:00:00+00:00",
        "consumption_kwh": 21.85,
        "feed_in_earnings": 0.0035,
        "average_price_without_optimization": 0.2497,
        "tariff_type": "DYNAMIC",
    }


def test_unavailable_without_period():
    entities = _entities({"period": None, "offtake_type": "DYNAMIC"})
    cost = entities["cost_last_day"]
    assert cost.available is False
    assert cost.native_value is None
    assert cost.last_reset is None
    assert cost.extra_state_attributes is None
    assert cost.native_unit_of_measurement == "EUR"


def test_unavailable_without_coordinator_data():
    coordinator = MagicMock()
    coordinator.data = None
    (cost, *_) = build_cost_entities(coordinator, ["system-1"])
    assert cost.available is False
    assert cost.native_value is None


def test_device_is_the_system():
    info = _entities()["cost_last_day"].device_info
    assert ("gridx", "system-1") in info["identifiers"]
