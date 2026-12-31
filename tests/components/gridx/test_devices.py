"""Tests for writing gridX device facts into the device registry."""

from unittest.mock import MagicMock, patch

from custom_components.gridx.devices import async_apply_device_info

DATA = {
    "system-1": {
        "firmware": {"integrations": "v0.33.1", "rbems": "hems_v1.9.2"},
        "appliances": {
            "ev-1": {
                "type": "EVSTATION",
                "manufacturer": "Mennekes",
                "model": "AM 4You",
                "serial_number": "EV-SERIAL",
                "firmware": "1.5.41",
            },
            "hp-1": {
                "type": "HEAT_PUMP",
                "manufacturer": "Viessmann",
                "model": "OptolinkHeatpumpAdapter",
                "serial_number": None,
                "firmware": None,
            },
            "inverter-1": {"type": "INVERTER", "manufacturer": "SMA", "model": "STP"},
        },
    }
}


def _registry(devices):
    """A registry mock that knows the given identifier -> config entries."""
    registry = MagicMock()

    def _get_device(identifiers):
        ((_, identifier),) = identifiers
        if identifier not in devices:
            return None
        return MagicMock(id=f"dev-{identifier}", config_entries=devices[identifier])

    registry.async_get_device.side_effect = _get_device
    return registry


def _apply(registry, data=DATA):
    entry = MagicMock(entry_id="entry-1")
    with patch("custom_components.gridx.devices.dr.async_get", return_value=registry):
        async_apply_device_info(MagicMock(), entry, data)


def test_updates_system_and_appliance_devices():
    registry = _registry(
        {"system-1": {"entry-1"}, "ev-1": {"entry-1"}, "hp-1": {"entry-1"}}
    )
    _apply(registry)

    calls = {c.args[0]: c.kwargs for c in registry.async_update_device.call_args_list}
    assert calls == {
        "dev-system-1": {"sw_version": "hems_v1.9.2"},
        "dev-ev-1": {
            "manufacturer": "Mennekes",
            "model": "AM 4You",
            "serial_number": "EV-SERIAL",
            "sw_version": "1.5.41",
        },
        "dev-hp-1": {"manufacturer": "Viessmann", "model": "OptolinkHeatpumpAdapter"},
    }


def test_skips_appliances_without_device_and_foreign_devices():
    registry = _registry({"system-1": {"other-entry"}, "ev-1": {"entry-1"}})
    _apply(registry)

    updated = [c.args[0] for c in registry.async_update_device.call_args_list]
    assert updated == ["dev-ev-1"]


def test_no_data_is_a_noop():
    registry = _registry({"system-1": {"entry-1"}})
    _apply(registry, data=None)
    _apply(registry, data={})
    registry.async_update_device.assert_not_called()
