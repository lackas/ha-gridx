"""Write the gridX device facts (model, serial, firmware) into the device registry."""

from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr

from .const import DOMAIN

# Firmware component of the gateway that runs the energy management
GATEWAY_FIRMWARE_COMPONENT = "rbems"


def async_apply_device_info(
    hass: HomeAssistant, entry: ConfigEntry, data: dict[str, dict[str, Any]] | None
) -> None:
    """Update this entry's gridX devices with the fetched device facts.

    This goes through the registry instead of the entities' DeviceInfo: an
    entity's DeviceInfo only reaches the registry when the entity is added, so a
    firmware update would never show up. Appliances without an HA device
    (inverters, meters) are skipped, and so are facts gridX does not report.
    """
    if not data:
        return
    device_registry = dr.async_get(hass)

    def _update(identifier: str, **changes: str | None) -> None:
        device = device_registry.async_get_device(identifiers={(DOMAIN, identifier)})
        if device is None or entry.entry_id not in device.config_entries:
            return
        changes = {key: value for key, value in changes.items() if value is not None}
        if changes:
            device_registry.async_update_device(device.id, **changes)

    for system_id, system in data.items():
        _update(
            system_id,
            sw_version=system.get("firmware", {}).get(GATEWAY_FIRMWARE_COMPONENT),
        )
        for appliance_id, appliance in system.get("appliances", {}).items():
            _update(
                appliance_id,
                manufacturer=appliance.get("manufacturer"),
                model=appliance.get("model"),
                serial_number=appliance.get("serial_number"),
                sw_version=appliance.get("firmware"),
            )
