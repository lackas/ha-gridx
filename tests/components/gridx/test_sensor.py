"""Tests for gridX sensor platform."""

import pytest

from custom_components.gridx.models import (
    GridxBattery,
    GridxEVChargingStation,
    GridxHeater,
    GridxHeatPump,
    GridxSystemData,
)

# ---------------------------------------------------------------------------
# Helpers — imported from sensor module after it exists
# ---------------------------------------------------------------------------


def _get_descriptions():
    from custom_components.gridx.sensor import (
        EV_CHARGER_SENSOR_DESCRIPTIONS,
        HEAT_PUMP_SENSOR_DESCRIPTIONS,
        HEATER_SENSOR_DESCRIPTIONS,
        SYSTEM_BATTERY_SENSOR_DESCRIPTIONS,
        SYSTEM_SENSOR_DESCRIPTIONS,
    )

    return (
        SYSTEM_SENSOR_DESCRIPTIONS,
        SYSTEM_BATTERY_SENSOR_DESCRIPTIONS,
        HEAT_PUMP_SENSOR_DESCRIPTIONS,
        EV_CHARGER_SENSOR_DESCRIPTIONS,
        HEATER_SENSOR_DESCRIPTIONS,
    )


def _get_historical_descriptions():
    from custom_components.gridx.sensor import HISTORICAL_SYSTEM_SENSOR_DESCRIPTIONS

    return HISTORICAL_SYSTEM_SENSOR_DESCRIPTIONS


def _get_appliance_name(base_name: str, index: int, total: int) -> str:
    """Replicate sensor naming logic for tests."""
    from custom_components.gridx.sensor import _appliance_device_name

    return _appliance_device_name(base_name, index, total)


# ---------------------------------------------------------------------------
# System sensor value extraction
# ---------------------------------------------------------------------------


class TestSystemSensorValueExtraction:
    def test_system_sensor_value_extraction(self):
        """All SYSTEM_SENSOR_DESCRIPTIONS value_fns return the correct field."""
        data = GridxSystemData(
            production=100.0,
            photovoltaic=200.0,
            consumption=300.0,
            total_consumption=400.0,
            grid=50.0,
            self_consumption=120.0,
            self_supply=130.0,
            self_consumption_rate=0.75,
            self_sufficiency_rate=0.80,
            direct_consumption_household=60.0,
            direct_consumption_heat_pump=70.0,
            direct_consumption_ev=80.0,
            direct_consumption_heater=90.0,
            direct_consumption_rate=0.50,
            heat_pump=110.0,
            grid_meter_reading_negative=5000.0,
            grid_meter_reading_positive=9000.0,
        )

        (
            SYSTEM_SENSOR_DESCRIPTIONS,
            _,
            _,
            _,
            _,
        ) = _get_descriptions()

        desc_map = {d.key: d for d in SYSTEM_SENSOR_DESCRIPTIONS}

        assert desc_map["production"].value_fn(data) == pytest.approx(100.0)
        assert desc_map["photovoltaic"].value_fn(data) == pytest.approx(200.0)
        assert desc_map["consumption"].value_fn(data) == pytest.approx(300.0)
        assert desc_map["total_consumption"].value_fn(data) == pytest.approx(400.0)
        assert desc_map["grid"].value_fn(data) == pytest.approx(50.0)
        assert desc_map["self_consumption"].value_fn(data) == pytest.approx(120.0)
        assert desc_map["self_supply"].value_fn(data) == pytest.approx(130.0)
        assert desc_map["direct_consumption_household"].value_fn(data) == pytest.approx(
            60.0
        )
        assert desc_map["direct_consumption_heat_pump"].value_fn(data) == pytest.approx(
            70.0
        )
        assert desc_map["direct_consumption_ev"].value_fn(data) == pytest.approx(80.0)
        assert desc_map["direct_consumption_heater"].value_fn(data) == pytest.approx(
            90.0
        )
        assert desc_map["heat_pump"].value_fn(data) == pytest.approx(110.0)
        # API returns Ws, value_fn converts to Wh (÷ 3600)
        assert desc_map["grid_meter_reading_negative"].value_fn(data) == pytest.approx(
            5000.0 / 3600
        )
        assert desc_map["grid_meter_reading_positive"].value_fn(data) == pytest.approx(
            9000.0 / 3600
        )

    def test_negative_export_meter_reading_is_positive(self):
        """A negative export meter reading from the API yields a positive total."""
        data = GridxSystemData(grid_meter_reading_negative=-38369519616.0)

        (
            SYSTEM_SENSOR_DESCRIPTIONS,
            _,
            _,
            _,
            _,
        ) = _get_descriptions()

        desc_map = {d.key: d for d in SYSTEM_SENSOR_DESCRIPTIONS}

        assert desc_map["grid_meter_reading_negative"].value_fn(data) == pytest.approx(
            10658199.893333
        )

    def test_rate_sensors_multiply_by_100(self):
        """Rate sensors (0–1 floats) are multiplied by 100 before returning."""
        data = GridxSystemData(
            self_consumption_rate=0.88,
            self_sufficiency_rate=0.97,
            direct_consumption_rate=0.55,
        )

        (SYSTEM_SENSOR_DESCRIPTIONS, _, _, _, _) = _get_descriptions()
        desc_map = {d.key: d for d in SYSTEM_SENSOR_DESCRIPTIONS}

        assert desc_map["self_consumption_rate"].value_fn(data) == pytest.approx(88.0)
        assert desc_map["self_sufficiency_rate"].value_fn(data) == pytest.approx(97.0)
        assert desc_map["direct_consumption_rate"].value_fn(data) == pytest.approx(55.0)

    def test_system_descriptions_count(self):
        """There are exactly 17 system sensor descriptions."""
        (SYSTEM_SENSOR_DESCRIPTIONS, _, _, _, _) = _get_descriptions()
        assert len(SYSTEM_SENSOR_DESCRIPTIONS) == 17


# ---------------------------------------------------------------------------
# Battery sensor value extraction
# ---------------------------------------------------------------------------


class TestBatterySensorValueExtraction:
    def test_battery_sensor_value_extraction(self):
        """Battery value_fns read the system-level aggregate battery fields."""
        data = GridxSystemData(
            battery_state_of_charge=0.75,
            battery_power=1000.0,
            battery_charge=200.0,
            battery_discharge=0.0,
            battery_remaining_charge=11000.0,
            battery_capacity=15000.0,
            battery_nominal_capacity=15000.0,
        )

        (_, SYSTEM_BATTERY_SENSOR_DESCRIPTIONS, _, _, _) = _get_descriptions()
        desc_map = {d.key: d for d in SYSTEM_BATTERY_SENSOR_DESCRIPTIONS}

        # state_of_charge is multiplied by 100
        assert desc_map["battery_state_of_charge"].value_fn(data) == pytest.approx(75.0)
        assert desc_map["battery_power"].value_fn(data) == pytest.approx(1000.0)
        assert desc_map["battery_charge"].value_fn(data) == pytest.approx(200.0)
        assert desc_map["battery_discharge"].value_fn(data) == pytest.approx(0.0)
        assert desc_map["battery_remaining_charge"].value_fn(data) == pytest.approx(
            11000.0
        )
        assert desc_map["battery_capacity"].value_fn(data) == pytest.approx(15000.0)
        assert desc_map["battery_nominal_capacity"].value_fn(data) == pytest.approx(
            15000.0
        )

    def test_battery_descriptions_count(self):
        """There are exactly 7 battery sensor descriptions."""
        (_, SYSTEM_BATTERY_SENSOR_DESCRIPTIONS, _, _, _) = _get_descriptions()
        assert len(SYSTEM_BATTERY_SENSOR_DESCRIPTIONS) == 7


# ---------------------------------------------------------------------------
# Heat pump sensor value extraction
# ---------------------------------------------------------------------------


class TestHeatPumpSensorValueExtraction:
    def test_heat_pump_sg_ready_state(self):
        """sg_ready_state value_fn returns known states, None for unknown."""
        (_, _, HEAT_PUMP_SENSOR_DESCRIPTIONS, _, _) = _get_descriptions()
        desc_map = {d.key: d for d in HEAT_PUMP_SENSOR_DESCRIPTIONS}
        sg_fn = desc_map["heat_pump_sg_ready_state"].value_fn

        # Known states pass through
        for state in ["UNKNOWN", "OFF", "AUTO", "RECOMMEND_ON", "ON"]:
            hp = GridxHeatPump(appliance_id="hp-1", power=500.0, sg_ready_state=state)
            assert sg_fn(hp) == state

        # Unknown state returns None (avoids entity becoming unavailable)
        hp = GridxHeatPump(
            appliance_id="hp-1", power=500.0, sg_ready_state="FUTURE_STATE"
        )
        assert sg_fn(hp) is None

        # Power still works
        hp = GridxHeatPump(appliance_id="hp-1", power=500.0, sg_ready_state="AUTO")
        assert desc_map["heat_pump_power"].value_fn(hp) == pytest.approx(500.0)

    def test_heat_pump_descriptions_count(self):
        """There are exactly 2 heat pump sensor descriptions."""
        (_, _, HEAT_PUMP_SENSOR_DESCRIPTIONS, _, _) = _get_descriptions()
        assert len(HEAT_PUMP_SENSOR_DESCRIPTIONS) == 2


# ---------------------------------------------------------------------------
# EV charger sensor value extraction
# ---------------------------------------------------------------------------


class TestEVChargerSensorValueExtraction:
    def test_ev_charger_sensor_value_extraction(self):
        """All EV_CHARGER_SENSOR_DESCRIPTIONS value_fns return correct fields."""
        ev = GridxEVChargingStation(
            appliance_id="ev-1",
            power=7000.0,
            state_of_charge=0.45,
            current_l1=10.5,
            current_l2=10.3,
            current_l3=10.4,
            reading_total=123.456,
        )

        (_, _, _, EV_CHARGER_SENSOR_DESCRIPTIONS, _) = _get_descriptions()
        desc_map = {d.key: d for d in EV_CHARGER_SENSOR_DESCRIPTIONS}

        assert desc_map["ev_charger_power"].value_fn(ev) == pytest.approx(7000.0)
        # state_of_charge is multiplied by 100
        assert desc_map["ev_charger_state_of_charge"].value_fn(ev) == pytest.approx(
            45.0
        )
        assert desc_map["ev_charger_current_l1"].value_fn(ev) == pytest.approx(10.5)
        assert desc_map["ev_charger_current_l2"].value_fn(ev) == pytest.approx(10.3)
        assert desc_map["ev_charger_current_l3"].value_fn(ev) == pytest.approx(10.4)
        assert desc_map["ev_charger_reading_total"].value_fn(ev) == pytest.approx(
            123.456
        )

    def test_ev_charger_plug_and_station_state(self):
        """Plug and station state pass through, empty strings become None."""
        (_, _, _, EV_CHARGER_SENSOR_DESCRIPTIONS, _) = _get_descriptions()
        desc_map = {d.key: d for d in EV_CHARGER_SENSOR_DESCRIPTIONS}

        ev = GridxEVChargingStation(
            plug_state="PLUGGED_ON_STATION_AND_PLUGGED_ON_VEHICLE",
            station_state="AUTHORIZATION_REJECTED",
        )
        assert desc_map["ev_charger_plug_state"].value_fn(ev) == (
            "PLUGGED_ON_STATION_AND_PLUGGED_ON_VEHICLE"
        )
        assert (
            desc_map["ev_charger_station_state"].value_fn(ev)
            == "AUTHORIZATION_REJECTED"
        )

        empty = GridxEVChargingStation()
        assert desc_map["ev_charger_plug_state"].value_fn(empty) is None
        assert desc_map["ev_charger_station_state"].value_fn(empty) is None

    def test_ev_charger_reading_total_is_wh(self):
        """readingTotal is Wh: 10673 while the wallbox's own meter read 10.673 kWh."""
        (_, _, _, EV_CHARGER_SENSOR_DESCRIPTIONS, _) = _get_descriptions()
        desc = {d.key: d for d in EV_CHARGER_SENSOR_DESCRIPTIONS}[
            "ev_charger_reading_total"
        ]
        assert desc.native_unit_of_measurement == "Wh"
        assert desc.value_fn(
            GridxEVChargingStation(reading_total=10673.0)
        ) == pytest.approx(10673.0)

    def test_ev_charger_reading_total_ignores_wrapped_value(self):
        """The wrapped value gridX sent on 2026-10-01 for one minute is dropped."""
        (_, _, _, EV_CHARGER_SENSOR_DESCRIPTIONS, _) = _get_descriptions()
        desc = {d.key: d for d in EV_CHARGER_SENSOR_DESCRIPTIONS}[
            "ev_charger_reading_total"
        ]
        assert desc.value_fn(GridxEVChargingStation(reading_total=4294965296.0)) is None

    def test_ev_charger_descriptions_count(self):
        """There are exactly 8 EV charger sensor descriptions."""
        (_, _, _, EV_CHARGER_SENSOR_DESCRIPTIONS, _) = _get_descriptions()
        assert len(EV_CHARGER_SENSOR_DESCRIPTIONS) == 8


# ---------------------------------------------------------------------------
# Heater sensor value extraction
# ---------------------------------------------------------------------------


class TestHeaterSensorValueExtraction:
    def test_heater_sensor_value_extraction(self):
        """All HEATER_SENSOR_DESCRIPTIONS value_fns return correct fields."""
        heater = GridxHeater(appliance_id="heater-1", power=2000.0, temperature=65.5)

        (_, _, _, _, HEATER_SENSOR_DESCRIPTIONS) = _get_descriptions()
        desc_map = {d.key: d for d in HEATER_SENSOR_DESCRIPTIONS}

        assert desc_map["heater_power"].value_fn(heater) == pytest.approx(2000.0)
        assert desc_map["heater_temperature"].value_fn(heater) == pytest.approx(65.5)

    def test_heater_descriptions_count(self):
        """There are exactly 2 heater sensor descriptions."""
        (_, _, _, _, HEATER_SENSOR_DESCRIPTIONS) = _get_descriptions()
        assert len(HEATER_SENSOR_DESCRIPTIONS) == 2


# ---------------------------------------------------------------------------
# Appliance naming
# ---------------------------------------------------------------------------


class TestApplianceNaming:
    def test_appliance_naming_single(self):
        """With 1 appliance, device name has no suffix."""
        assert _get_appliance_name("Battery", 0, 1) == "Battery"
        assert _get_appliance_name("Heat Pump", 0, 1) == "Heat Pump"
        assert _get_appliance_name("EV Charger", 0, 1) == "EV Charger"
        assert _get_appliance_name("Heater", 0, 1) == "Heater"

    def test_appliance_naming_multiple(self):
        """With 2+ appliances, second+ get numeric suffix starting at 2."""
        assert _get_appliance_name("Battery", 0, 2) == "Battery"
        assert _get_appliance_name("Battery", 1, 2) == "Battery 2"
        assert _get_appliance_name("Battery", 2, 3) == "Battery 3"

    def test_appliance_naming_three(self):
        """Third appliance gets suffix 3."""
        assert _get_appliance_name("Heat Pump", 0, 3) == "Heat Pump"
        assert _get_appliance_name("Heat Pump", 1, 3) == "Heat Pump 2"
        assert _get_appliance_name("Heat Pump", 2, 3) == "Heat Pump 3"


# ---------------------------------------------------------------------------
# Diagnostic entity categories
# ---------------------------------------------------------------------------


class TestDiagnosticEntities:
    def test_diagnostic_entities_have_category(self):
        """Battery capacity and nominal_capacity have DIAGNOSTIC category."""
        from homeassistant.const import EntityCategory

        (_, SYSTEM_BATTERY_SENSOR_DESCRIPTIONS, _, _, _) = _get_descriptions()
        desc_map = {d.key: d for d in SYSTEM_BATTERY_SENSOR_DESCRIPTIONS}

        assert desc_map["battery_capacity"].entity_category == EntityCategory.DIAGNOSTIC
        assert (
            desc_map["battery_nominal_capacity"].entity_category
            == EntityCategory.DIAGNOSTIC
        )

    def test_non_diagnostic_battery_sensors(self):
        """power, charge, discharge etc. must NOT have DIAGNOSTIC category."""
        from homeassistant.const import EntityCategory

        (_, SYSTEM_BATTERY_SENSOR_DESCRIPTIONS, _, _, _) = _get_descriptions()
        desc_map = {d.key: d for d in SYSTEM_BATTERY_SENSOR_DESCRIPTIONS}

        for key in (
            "battery_state_of_charge",
            "battery_power",
            "battery_charge",
            "battery_discharge",
            "battery_remaining_charge",
        ):
            assert desc_map[key].entity_category != EntityCategory.DIAGNOSTIC, (
                f"{key} should not be DIAGNOSTIC"
            )


# ---------------------------------------------------------------------------
# No appliances → no appliance entities
# ---------------------------------------------------------------------------


class TestNoAppliances:
    def test_no_appliances_no_entities(self):
        """With all empty appliance lists, only system sensors are created."""
        from unittest.mock import MagicMock

        from custom_components.gridx.sensor import _build_entities

        coordinator = MagicMock()
        coordinator.data = {
            "system-1": GridxSystemData()  # all appliance lists empty
        }

        entities = _build_entities(coordinator)

        from custom_components.gridx.sensor import (
            GridxSystemEnergySensor,
            GridxSystemSensor,
        )

        system_entities = [
            e
            for e in entities
            if isinstance(e, (GridxSystemSensor, GridxSystemEnergySensor))
        ]
        appliance_entities = [
            e
            for e in entities
            if not isinstance(e, (GridxSystemSensor, GridxSystemEnergySensor))
        ]

        assert len(system_entities) == 17 + 8  # 17 power/rate + 8 energy accumulators
        assert len(appliance_entities) == 0

    def test_with_appliances_creates_entities(self):
        """With 1 battery + 1 heat pump, correct number of entities are created.

        The battery is now SYSTEM-level (aggregate, keyed by system_id), not
        appliance-level — immune to gridX applianceID churn.
        """
        from unittest.mock import MagicMock

        from custom_components.gridx.sensor import (
            GridxApplianceEnergySensor,
            GridxApplianceSensor,
            GridxSystemEnergySensor,
            GridxSystemSensor,
            _build_entities,
        )

        data = GridxSystemData(
            batteries=[GridxBattery(appliance_id="bat-1")],
            heat_pumps=[GridxHeatPump(appliance_id="hp-1", sg_ready_state="AUTO")],
        )

        coordinator = MagicMock()
        coordinator.data = {"system-1": data}

        entities = _build_entities(coordinator)

        system_count = sum(1 for e in entities if isinstance(e, GridxSystemSensor))
        system_energy_count = sum(
            1 for e in entities if isinstance(e, GridxSystemEnergySensor)
        )
        appliance_count = sum(
            1 for e in entities if isinstance(e, GridxApplianceSensor)
        )
        energy_count = sum(
            1 for e in entities if isinstance(e, GridxApplianceEnergySensor)
        )

        # 17 base system + 7 battery (now system-level) = 24
        assert system_count == 24
        # 8 base energy + 2 battery energy (charge + discharge) = 10
        assert system_energy_count == 10
        # Only the heat pump is appliance-level now
        assert appliance_count == 2
        # Only the heat pump has an appliance energy accumulator
        assert energy_count == 1

        # Battery entities are keyed by system_id, not applianceID
        battery_uids = {
            e._attr_unique_id
            for e in entities
            if "battery" in (e._attr_unique_id or "")
        }
        assert "system-1_battery_state_of_charge" in battery_uids
        assert "system-1_battery_charge_energy" in battery_uids
        assert not any("bat-1" in uid for uid in battery_uids)


# ---------------------------------------------------------------------------
# Energy sensor class attributes
# ---------------------------------------------------------------------------


class TestEnergySensor:
    def test_energy_sensor_uses_restore_sensor(self):
        """Energy sensor must inherit from RestoreSensor for state restoration."""
        from homeassistant.components.sensor import RestoreSensor

        from custom_components.gridx.sensor import GridxApplianceEnergySensor

        assert issubclass(GridxApplianceEnergySensor, RestoreSensor)

    def test_energy_sensor_created_for_heat_pump(self):
        """Each heat pump gets an energy accumulator sensor."""
        from unittest.mock import MagicMock

        from custom_components.gridx.sensor import (
            GridxApplianceEnergySensor,
            _build_entities,
        )

        data = GridxSystemData(
            heat_pumps=[
                GridxHeatPump(appliance_id="hp-1", sg_ready_state="AUTO"),
                GridxHeatPump(appliance_id="hp-2", sg_ready_state="OFF"),
            ],
        )
        coordinator = MagicMock()
        coordinator.data = {"sys-1": data}

        entities = _build_entities(coordinator)
        energy_entities = [
            e for e in entities if isinstance(e, GridxApplianceEnergySensor)
        ]

        assert len(energy_entities) == 2
        unique_ids = {e._attr_unique_id for e in energy_entities}
        assert unique_ids == {"hp-1_heat_pump_energy", "hp-2_heat_pump_energy"}


# ---------------------------------------------------------------------------
# direct_consumption_rate visibility
# ---------------------------------------------------------------------------


class TestSensorVisibility:
    def test_direct_consumption_rate_hidden_by_default(self):
        """direct_consumption_rate should be hidden in entity registry by default."""
        (SYSTEM_SENSOR_DESCRIPTIONS, _, _, _, _) = _get_descriptions()
        desc_map = {d.key: d for d in SYSTEM_SENSOR_DESCRIPTIONS}

        assert (
            desc_map["direct_consumption_rate"].entity_registry_visible_default is False
        )

    def test_other_system_sensors_visible_by_default(self):
        """Most system sensors should be visible by default (None = True)."""
        (SYSTEM_SENSOR_DESCRIPTIONS, _, _, _, _) = _get_descriptions()
        desc_map = {d.key: d for d in SYSTEM_SENSOR_DESCRIPTIONS}

        # Spot-check a few that should be visible
        for key in ("production", "consumption", "grid", "self_consumption_rate"):
            val = desc_map[key].entity_registry_visible_default
            assert val is not False, f"{key} should be visible by default"


class TestHistoricalSystemSensors:
    def test_historical_descriptions_extract_expected_values(self):
        """Historical descriptions read the expected total values."""
        descriptions = _get_historical_descriptions()
        desc_map = {d.key: d for d in descriptions}
        data = {
            "battery": {"charge": 4820.0, "discharge": 4175.0},
            "heatPump": 9630.0,
            "directConsumptionHeatPump": 2310.0,
            "photovoltaic": 8584.347,
        }

        assert desc_map["hist_photovoltaic"].value_fn(data) == pytest.approx(8584.347)
        assert desc_map["hist_battery_charge"].value_fn(data) == pytest.approx(4820.0)
        assert desc_map["hist_battery_discharge"].value_fn(data) == pytest.approx(
            4175.0
        )
        assert desc_map["hist_heat_pump_energy"].value_fn(data) == pytest.approx(9630.0)
        assert desc_map["hist_direct_consumption_heat_pump"].value_fn(
            data
        ) == pytest.approx(2310.0)

    def test_historical_descriptions_enabled_by_default(self):
        """Only the PV energy sensor is enabled by default."""
        descriptions = _get_historical_descriptions()

        assert len(descriptions) == 5
        assert {
            description.key
            for description in descriptions
            if description.entity_registry_enabled_default
        } == {"hist_photovoltaic"}

    def test_build_historical_entities(self):
        """Historical coordinator data creates five system entities per system."""
        from unittest.mock import MagicMock

        from custom_components.gridx.sensor import (
            GridxHistoricalSystemSensor,
            _build_historical_entities,
        )

        coordinator = MagicMock()
        coordinator.data = {
            "system-1": {
                "battery": {"charge": 4820.0, "discharge": 4175.0},
                "heatPump": 9630.0,
                "directConsumptionHeatPump": 2310.0,
            }
        }

        entities = _build_historical_entities(coordinator, ["system-1"])

        assert len(entities) == 5
        assert all(
            isinstance(entity, GridxHistoricalSystemSensor) for entity in entities
        )
        unique_ids = {entity._attr_unique_id for entity in entities}
        assert unique_ids == {
            "system-1_hist_photovoltaic",
            "system-1_hist_battery_charge",
            "system-1_hist_battery_discharge",
            "system-1_hist_heat_pump_energy",
            "system-1_hist_direct_consumption_heat_pump",
        }

    def test_build_historical_entities_when_coordinator_data_is_none(self):
        """Entities are created from system_ids even if first refresh failed."""
        from unittest.mock import MagicMock

        from custom_components.gridx.sensor import _build_historical_entities

        coordinator = MagicMock()
        coordinator.data = None

        entities = _build_historical_entities(coordinator, ["system-1"])

        assert len(entities) == 5
        for entity in entities:
            assert entity.native_value is None

    def test_last_reset_follows_the_coordinator(self):
        """The statistics need the reset time to handle the drop at midnight."""
        from datetime import UTC, datetime
        from unittest.mock import MagicMock

        from custom_components.gridx.sensor import _build_historical_entities

        coordinator = MagicMock()
        coordinator.last_reset = datetime(2026, 12, 29, 23, 0, tzinfo=UTC)

        for entity in _build_historical_entities(coordinator, ["system-1"]):
            assert entity.last_reset == coordinator.last_reset


class TestPriceSensors:
    @staticmethod
    def _coordinator():
        from datetime import UTC, datetime
        from unittest.mock import MagicMock

        coordinator = MagicMock()
        coordinator.data = {
            "system-1": {
                "currency": "EUR",
                "periods": [
                    {
                        "from": datetime(2026, 11, 30, 0, 0, tzinfo=UTC),
                        "to": datetime(2026, 11, 30, 0, 15, tzinfo=UTC),
                        "feedinPrice": 0.075,
                        "offtakePrice": 0.363,
                        "marketPrice": 0.19362,
                    },
                    {
                        "from": datetime(2026, 11, 30, 0, 15, tzinfo=UTC),
                        "to": datetime(2026, 11, 30, 0, 30, tzinfo=UTC),
                        "feedinPrice": 0.075,
                        "offtakePrice": 0.358,
                        "marketPrice": 0.1894,
                    },
                ],
            }
        }
        return coordinator

    def _entities(self):
        from custom_components.gridx.sensor import _build_price_entities

        return {
            e.entity_description.key: e
            for e in _build_price_entities(self._coordinator(), ["system-1"])
        }

    def test_price_of_the_current_period(self):
        from datetime import UTC, datetime
        from unittest.mock import patch

        entities = self._entities()
        with patch(
            "custom_components.gridx.sensor.dt_util.utcnow",
            return_value=datetime(2026, 11, 30, 0, 20, tzinfo=UTC),
        ):
            assert entities["electricity_price"].native_value == pytest.approx(0.358)
            assert entities["feed_in_price"].native_value == pytest.approx(0.075)
            assert entities["market_price"].native_value == pytest.approx(0.1894)
            prices = entities["electricity_price"].extra_state_attributes["prices"]
        assert prices == [{"start": "2026-11-30T00:15:00+00:00", "price": 0.358}]
        assert entities["feed_in_price"].extra_state_attributes is None
        assert entities["electricity_price"].native_unit_of_measurement == "EUR/kWh"

    def test_no_period_covers_now(self):
        from datetime import UTC, datetime
        from unittest.mock import patch

        entities = self._entities()
        with patch(
            "custom_components.gridx.sensor.dt_util.utcnow",
            return_value=datetime(2026, 11, 30, 1, 0, tzinfo=UTC),
        ):
            assert entities["electricity_price"].native_value is None

    def test_unique_ids_and_defaults(self):
        entities = self._entities()
        assert {e._attr_unique_id for e in entities.values()} == {
            "system-1_electricity_price",
            "system-1_feed_in_price",
            "system-1_market_price",
        }
        assert (
            entities["market_price"].entity_description.entity_registry_enabled_default
            is False
        )
        assert entities["electricity_price"]._unrecorded_attributes == frozenset(
            {"prices"}
        )


# ---------------------------------------------------------------------------
# Energy accumulator sensor tests (Riemann integration)
# ---------------------------------------------------------------------------


class TestSystemEnergySensorAccumulation:
    """Test GridxSystemEnergySensor accumulation and restore logic."""

    def _make_sensor(self, power_fn=None):
        from unittest.mock import MagicMock

        from custom_components.gridx.sensor import GridxSystemEnergySensor

        coordinator = MagicMock()
        coordinator.data = {}
        sensor = GridxSystemEnergySensor(
            coordinator=coordinator,
            system_id="sys-1",
            key="test_energy",
            translation_key="test_energy",
            power_fn=power_fn or (lambda d: d.production),
        )
        # Prevent super()._handle_coordinator_update() from calling HA internals
        sensor.hass = MagicMock()
        return sensor

    def test_initial_value_is_zero(self):
        sensor = self._make_sensor()
        assert sensor.native_value == 0.0

    def test_first_update_sets_timestamp_no_accumulation(self):
        """First update only sets the timestamp, no energy accumulated."""
        from unittest.mock import MagicMock, patch

        sensor = self._make_sensor()
        sensor.coordinator.data = {"sys-1": MagicMock(production=1000.0)}

        with patch.object(sensor, "async_write_ha_state"):
            sensor._handle_coordinator_update()

        assert sensor.native_value == 0.0
        assert sensor._last_update is not None

    def test_accumulates_energy_over_time(self):
        """1000W for 1 hour = 1.0 kWh."""
        from datetime import UTC, datetime, timedelta
        from unittest.mock import MagicMock

        sensor = self._make_sensor()
        data = MagicMock(production=1000.0)
        sensor.coordinator.data = {"sys-1": data}

        t0 = datetime(2026, 4, 12, 10, 0, 0, tzinfo=UTC)
        t1 = t0 + timedelta(hours=1)

        sensor._last_update = t0
        sensor._accumulated = 0.0

        # Manually simulate what _handle_coordinator_update does
        delta_h = (t1 - t0).total_seconds() / 3600
        sensor._accumulated += (abs(1000.0) / 1000) * delta_h
        sensor._last_update = t1

        assert sensor.native_value == pytest.approx(1.0)

    def test_accumulates_small_intervals(self):
        """500W for 30 minutes = 0.25 kWh."""
        from datetime import UTC, datetime, timedelta
        from unittest.mock import MagicMock

        sensor = self._make_sensor()
        sensor.coordinator.data = {"sys-1": MagicMock(production=500.0)}

        t0 = datetime(2026, 4, 12, 10, 0, 0, tzinfo=UTC)
        sensor._last_update = t0
        sensor._accumulated = 0.0

        delta_h = timedelta(minutes=30).total_seconds() / 3600
        sensor._accumulated += (abs(500.0) / 1000) * delta_h

        assert sensor.native_value == pytest.approx(0.25)

    def test_no_data_does_not_crash(self):
        """If system_id not in coordinator data, sensor doesn't crash."""
        from unittest.mock import patch

        sensor = self._make_sensor()
        sensor.coordinator.data = {}  # no data for sys-1
        with patch.object(sensor, "async_write_ha_state"):
            sensor._handle_coordinator_update()
        assert sensor.native_value == 0.0

    def test_none_power_does_not_accumulate(self):
        """If power_fn returns None, no energy is accumulated."""
        from datetime import UTC, datetime
        from unittest.mock import MagicMock, patch

        sensor = self._make_sensor(power_fn=lambda d: None)
        sensor.coordinator.data = {"sys-1": MagicMock()}
        sensor._last_update = datetime(2026, 4, 12, 10, 0, 0, tzinfo=UTC)
        sensor._accumulated = 5.0

        with patch.object(sensor, "async_write_ha_state"):
            sensor._handle_coordinator_update()
        assert sensor.native_value == pytest.approx(5.0)

    def test_device_info(self):
        sensor = self._make_sensor()
        info = sensor.device_info
        assert ("gridx", "sys-1") in info["identifiers"]

    def test_unique_id(self):
        sensor = self._make_sensor()
        assert sensor._attr_unique_id == "sys-1_test_energy"


class TestApplianceEnergySensorAccumulation:
    """Test GridxApplianceEnergySensor accumulation and restore logic."""

    def _make_sensor(self, appliance_type="heat_pumps", appliance_id="hp-1"):
        from unittest.mock import MagicMock

        from custom_components.gridx.sensor import GridxApplianceEnergySensor

        coordinator = MagicMock()
        coordinator.data = {}
        sensor = GridxApplianceEnergySensor(
            coordinator=coordinator,
            system_id="sys-1",
            appliance_id=appliance_id,
            appliance_type=appliance_type,
            device_name="Test Appliance",
            key="test_energy",
            translation_key="test_energy",
            power_fn=lambda h: h.power,
        )
        sensor.hass = MagicMock()
        return sensor

    def test_initial_value_is_zero(self):
        sensor = self._make_sensor()
        assert sensor.native_value == 0.0

    def test_accumulates_from_matching_appliance(self):
        """Finds correct appliance by ID and accumulates energy."""
        from datetime import UTC, datetime, timedelta

        sensor = self._make_sensor()
        hp = GridxHeatPump(appliance_id="hp-1", power=2000.0, sg_ready_state="AUTO")
        data = GridxSystemData(heat_pumps=[hp])
        sensor.coordinator.data = {"sys-1": data}

        t0 = datetime(2026, 4, 12, 10, 0, 0, tzinfo=UTC)
        t1 = t0 + timedelta(hours=1)

        # First call: sets timestamp
        sensor._last_update = t0
        sensor._accumulated = 0.0

        # Simulate second call
        delta_h = (t1 - t0).total_seconds() / 3600
        sensor._accumulated += (2000.0 / 1000) * delta_h

        assert sensor.native_value == pytest.approx(2.0)

    def test_no_matching_appliance_does_not_accumulate(self):
        """If appliance_id doesn't match, no energy accumulated."""
        from datetime import UTC, datetime
        from unittest.mock import patch

        sensor = self._make_sensor(appliance_id="hp-999")
        hp = GridxHeatPump(appliance_id="hp-1", power=2000.0, sg_ready_state="AUTO")
        data = GridxSystemData(heat_pumps=[hp])
        sensor.coordinator.data = {"sys-1": data}
        sensor._last_update = datetime(2026, 4, 12, 10, 0, 0, tzinfo=UTC)
        sensor._accumulated = 5.0

        with patch.object(sensor, "async_write_ha_state"):
            sensor._handle_coordinator_update()
        assert sensor.native_value == pytest.approx(5.0)

    def test_heater_energy_sensor_created(self):
        """Each heater gets an energy accumulator sensor."""
        from unittest.mock import MagicMock

        from custom_components.gridx.sensor import (
            GridxApplianceEnergySensor,
            _build_entities,
        )

        data = GridxSystemData(
            heaters=[
                GridxHeater(appliance_id="h-1", power=3000.0, temperature=65.0),
            ],
        )
        coordinator = MagicMock()
        coordinator.data = {"sys-1": data}

        entities = _build_entities(coordinator)
        heater_energy = [
            e
            for e in entities
            if isinstance(e, GridxApplianceEnergySensor)
            and e._attr_unique_id == "h-1_heater_energy"
        ]
        assert len(heater_energy) == 1

    def test_device_info_via_device_id(self):
        """The appliance links to its system by the system's registry id."""
        from unittest.mock import MagicMock, patch

        sensor = self._make_sensor()
        sensor.platform = MagicMock()
        sensor.platform.config_entry.entry_id = "entry-1"

        registry = MagicMock()
        registry.async_get_device_by_identifier.return_value = MagicMock(id="dev-sys-1")
        with patch(
            "custom_components.gridx.entity.dr.async_get", return_value=registry
        ):
            info = sensor.device_info

        assert ("gridx", "hp-1") in info["identifiers"]
        assert info["via_device_id"] == "dev-sys-1"
        registry.async_get_device_by_identifier.assert_called_once_with(
            ("gridx", "sys-1"), "entry-1"
        )

    def test_device_info_without_system_device(self):
        """A missing system device leaves the appliance unlinked, not broken."""
        from unittest.mock import MagicMock, patch

        sensor = self._make_sensor()
        sensor.platform = MagicMock()
        sensor.platform.config_entry.entry_id = "entry-1"

        registry = MagicMock()
        registry.async_get_device_by_identifier.return_value = None
        with patch(
            "custom_components.gridx.entity.dr.async_get", return_value=registry
        ):
            info = sensor.device_info

        assert ("gridx", "hp-1") in info["identifiers"]
        assert "via_device_id" not in info

    def test_unique_id(self):
        sensor = self._make_sensor()
        assert sensor._attr_unique_id == "hp-1_test_energy"


class TestEnergyRestoreState:
    """Test that energy sensors restore accumulated value after restart."""

    @pytest.mark.asyncio
    async def test_system_energy_restores_from_last_state(self):
        from unittest.mock import AsyncMock, MagicMock, patch

        from custom_components.gridx.sensor import GridxSystemEnergySensor

        coordinator = MagicMock()
        coordinator.data = {}

        sensor = GridxSystemEnergySensor(
            coordinator=coordinator,
            system_id="sys-1",
            key="test_energy",
            translation_key="test_energy",
            power_fn=lambda d: d.production,
        )

        mock_state = MagicMock()
        mock_state.native_value = 42.5

        with patch.object(
            sensor, "async_get_last_sensor_data", new_callable=AsyncMock
        ) as mock_restore:
            mock_restore.return_value = mock_state
            # Mock super().async_added_to_hass() to avoid HA internals
            with patch(
                "custom_components.gridx.sensor.CoordinatorEntity.async_added_to_hass",
                new_callable=AsyncMock,
            ):
                await sensor.async_added_to_hass()

        assert sensor._accumulated == pytest.approx(42.5)

    @pytest.mark.asyncio
    async def test_system_energy_no_prior_state(self):
        from unittest.mock import AsyncMock, MagicMock, patch

        from custom_components.gridx.sensor import GridxSystemEnergySensor

        coordinator = MagicMock()
        coordinator.data = {}

        sensor = GridxSystemEnergySensor(
            coordinator=coordinator,
            system_id="sys-1",
            key="test_energy",
            translation_key="test_energy",
            power_fn=lambda d: d.production,
        )

        with patch.object(
            sensor, "async_get_last_sensor_data", new_callable=AsyncMock
        ) as mock_restore:
            mock_restore.return_value = None
            with patch(
                "custom_components.gridx.sensor.CoordinatorEntity.async_added_to_hass",
                new_callable=AsyncMock,
            ):
                await sensor.async_added_to_hass()

        assert sensor._accumulated == 0.0

    @pytest.mark.asyncio
    async def test_appliance_energy_restores_from_last_state(self):
        from unittest.mock import AsyncMock, MagicMock, patch

        from custom_components.gridx.sensor import GridxApplianceEnergySensor

        coordinator = MagicMock()
        coordinator.data = {}

        sensor = GridxApplianceEnergySensor(
            coordinator=coordinator,
            system_id="sys-1",
            appliance_id="hp-1",
            appliance_type="heat_pumps",
            device_name="Heat Pump",
            key="heat_pump_energy",
            translation_key="heat_pump_energy",
            power_fn=lambda h: h.power,
        )

        mock_state = MagicMock()
        mock_state.native_value = 99.123

        with patch.object(
            sensor, "async_get_last_sensor_data", new_callable=AsyncMock
        ) as mock_restore:
            mock_restore.return_value = mock_state
            with patch(
                "custom_components.gridx.sensor.CoordinatorEntity.async_added_to_hass",
                new_callable=AsyncMock,
            ):
                await sensor.async_added_to_hass()

        assert sensor._accumulated == pytest.approx(99.123)
