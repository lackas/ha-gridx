"""Cost sensors for the last completed day, from the gridX cost KPIs.

gridX computes these from the tariff configured in gridX, not from the actual
electricity bill. They only match the bill when that tariff is right, so they are
disabled by default and expose the configured tariff type.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import UnitOfEnergy
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.typing import StateType
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import GridxCostsCoordinator


def _difference(period: dict[str, Any]) -> float | None:
    if period["totalCostBaseCase"] is None:
        return None
    return period["totalCostBaseCase"] - period["totalCostActual"]


@dataclass(frozen=True, kw_only=True)
class GridxCostSensorDescription(SensorEntityDescription):
    """Describes a gridX cost sensor."""

    value_fn: Callable[[dict[str, Any]], float | None]
    per_kwh: bool = False


COST_SENSOR_DESCRIPTIONS: tuple[GridxCostSensorDescription, ...] = (
    GridxCostSensorDescription(
        key="cost_last_day",
        translation_key="cost_last_day",
        value_fn=lambda p: p["totalCostActual"],
        device_class=SensorDeviceClass.MONETARY,
        state_class=SensorStateClass.TOTAL,
        suggested_display_precision=2,
        entity_registry_enabled_default=False,
    ),
    GridxCostSensorDescription(
        key="cost_without_optimization_last_day",
        translation_key="cost_without_optimization_last_day",
        value_fn=lambda p: p["totalCostBaseCase"],
        device_class=SensorDeviceClass.MONETARY,
        state_class=SensorStateClass.TOTAL,
        suggested_display_precision=2,
        entity_registry_enabled_default=False,
    ),
    GridxCostSensorDescription(
        key="savings_last_day",
        translation_key="savings_last_day",
        value_fn=_difference,
        device_class=SensorDeviceClass.MONETARY,
        state_class=SensorStateClass.TOTAL,
        suggested_display_precision=2,
        entity_registry_enabled_default=False,
    ),
    GridxCostSensorDescription(
        key="average_price_last_day",
        translation_key="average_price_last_day",
        value_fn=lambda p: p["averagePriceActual"],
        per_kwh=True,
        suggested_display_precision=3,
        entity_registry_enabled_default=False,
    ),
)


class GridxCostSensor(CoordinatorEntity[GridxCostsCoordinator], SensorEntity):
    """A cost figure of the last day gridX has completed."""

    _attr_has_entity_name = True
    entity_description: GridxCostSensorDescription

    def __init__(
        self,
        coordinator: GridxCostsCoordinator,
        system_id: str,
        description: GridxCostSensorDescription,
    ) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        self._system_id = system_id
        self._attr_unique_id = f"{system_id}_{description.key}"

    def _system(self) -> dict[str, Any] | None:
        if self.coordinator.data is None:
            return None
        return self.coordinator.data.get(self._system_id)

    def _period(self) -> dict[str, Any] | None:
        system = self._system()
        return system["period"] if system else None

    @property
    def available(self) -> bool:
        return super().available and self._period() is not None

    @property
    def native_unit_of_measurement(self) -> str | None:
        period = self._period()
        currency = period["currency"] if period else "EUR"
        if self.entity_description.per_kwh:
            return f"{currency}/{UnitOfEnergy.KILO_WATT_HOUR}"
        return currency

    @property
    def native_value(self) -> StateType:
        if (period := self._period()) is None:
            return None
        return self.entity_description.value_fn(period)

    @property
    def last_reset(self) -> datetime | None:
        if self.entity_description.state_class != SensorStateClass.TOTAL:
            return None
        period = self._period()
        return period["from"] if period else None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        if (period := self._period()) is None:
            return None
        system = self._system() or {}
        return {
            "period_start": period["from"].isoformat(),
            "period_end": period["to"].isoformat(),
            "consumption_kwh": period["totalConsumptionActual"],
            "feed_in_earnings": period["earningsGridFeedinActual"],
            "average_price_without_optimization": period["averagePriceBaseCase"],
            "tariff_type": system.get("offtake_type"),
        }

    @property
    def device_info(self) -> DeviceInfo:
        return DeviceInfo(
            identifiers={(DOMAIN, self._system_id)},
            name="gridX",
            manufacturer="gridX",
            model="Gateway",
        )


def build_cost_entities(
    coordinator: GridxCostsCoordinator, system_ids: list[str]
) -> list[GridxCostSensor]:
    """Build the cost sensors for the configured systems."""
    return [
        GridxCostSensor(coordinator, system_id, description)
        for system_id in system_ids
        for description in COST_SENSOR_DESCRIPTIONS
    ]
