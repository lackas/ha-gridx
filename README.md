# ha-gridx

Home Assistant integration for gridX-based energy management systems.

## Supported brands

The gridX platform powers energy managers sold under many white-label brands. This integration works with all of them — pick your portal in the config flow:

**1KOMMA5°**, **Bdl Next**, **EFA-Home**, **EGS**, **empavo**, **enviaM**, **E.ON FEH** (Netherlands), **E.ON Home Manager** (default), **EVM** (Energieversorgung Mittelrhein), **EWV** (Energie- und Wasser-Versorgung), **Giedorf**, **Greenblocks**, **Heimwatt**, **hemos**, **IBC HomeOne Hub** (IBC Solar), **KlarSolar**, **LEW** (Lechwerke), **Octopus Energy**, **PV Green**, **sonnen**, **Stadtwerke Norderstedt**, **upVolt**, **Viessmann GridBox** (legacy — Viessmann realm shut down end of 2025), **Zero 1**.

All portals share the same `api.gridx.de` backend; only the Auth0 `client_id` / `realm` differs per OEM. New portals are auto-detected weekly by CI from the live gridX SPA bundle.

**E.ON Home Comfort** accounts are not supported, they cannot sign in at eon.gridx.de.

## Features

- Live energy data polling (60s intervals)
- Automatic device creation for batteries, heat pumps, EV chargers, and heaters
- Proper state_class metadata for HA Energy dashboard compatibility
- SG Ready state monitoring for heat pumps
- EV charge mode, target SoC and departure time control
- Cumulative grid meter readings (import/export)
- Electricity, feed-in and market price of the current 15 minutes from the gridX tariff, with today's and tomorrow's prices as an attribute
- Electricity cost, cost without optimization and savings of the previous day, as gridX calculates them (disabled by default, see below)
- Manufacturer, model, serial number and firmware on the device pages, refreshed daily
- Exponential backoff on API errors (respects the API)

## Installation

### HACS (recommended)

1. Open HACS in Home Assistant
2. Search for "gridX Energy Management"
3. Click "Download"
4. Restart Home Assistant

### Manual

Copy the `custom_components/gridx` folder to your Home Assistant `custom_components` directory.

## Configuration

1. Go to Settings → Devices & Services → Add Integration
2. Search for "gridX"
3. Pick your portal from the **Provider** dropdown, then enter your email and password

## Updating

1. Open HACS → Integrations → gridX Energy Management
2. Click "Update information" to refresh repository data
3. Click "Redownload" and confirm
4. Go to Settings → System → a "Restart required" repair will appear — click Restart

## Devices & Entities

The integration creates devices based on your system:

| Device | Entities | Created when |
|--------|---------|-------------|
| gridX | 17 sensors (power flows, rates, meter readings), 3 price sensors (market price disabled by default), PV energy today, 4 more daily energy sensors for battery and heat pump (disabled by default), 4 cost sensors (disabled by default) | Always |
| gridX Battery | 7 sensors (SoC, power, charge/discharge, capacity) | If battery present |
| gridX Heat Pump | 2 sensors (power, SG Ready state) | If heat pump present |
| gridX EV Charger | 8 sensors (power, SoC, currents, total energy, plug and station state), charge mode select, minimum SoC and max charge power (disabled by default) numbers, departure time | If EV charger present |
| gridX Heater | 2 sensors (power, temperature) | If heater present |

Multiple appliances of the same type are supported (e.g., "gridX Battery" and "gridX Battery 2").

### Cost sensors

The cost sensors show gridX's own calculation for the previous day: what the
electricity cost, what it would have cost without gridX optimizing, the
difference between the two, and the average price paid.

- gridX calculates them from the tariff **configured in gridX**, not from your
  electricity bill. If that tariff is wrong (for example a dynamic tariff on a
  fixed-price contract), the figures are wrong too. The `tariff_type` attribute
  shows which tariff type gridX uses. That is why the sensors are disabled by
  default.
- A "day" is a UTC day, so in Germany it runs from 01:00 to 01:00 (02:00 to
  02:00 in summer). The `period_start` and `period_end` attributes show the
  exact period.
- gridX publishes a day only after it has ended, some time during the
  following day.

## Energy Sensors (Wh) via HA Helpers

The gridX live API provides **power values (W)** for battery charge/discharge and heat pump consumption. If you need cumulative **energy sensors (Wh/kWh)** — e.g. for custom dashboards or tracking daily usage — you can derive them using Home Assistant's built-in [Riemann Sum Integral helper](https://www.home-assistant.io/integrations/integration/).

Add the following to your `configuration.yaml`:

```yaml
sensor:
  - platform: integration
    source: sensor.gridx_battery_charge
    name: "Battery Charge Energy"
    unit_prefix: k
    round: 2
    method: trapezoidal

  - platform: integration
    source: sensor.gridx_battery_discharge
    name: "Battery Discharge Energy"
    unit_prefix: k
    round: 2
    method: trapezoidal

  - platform: integration
    source: sensor.gridx_heat_pump_power
    name: "Heat Pump Energy Consumption"
    unit_prefix: k
    round: 2
    method: trapezoidal
```

> **Note:** Replace the `source` entity IDs with the actual entity IDs from your setup (visible in Settings → Devices & Services → gridX). The sensors above assume default entity naming.

If you want daily/monthly totals that reset at midnight, add a [Utility Meter helper](https://www.home-assistant.io/integrations/utility_meter/) on top of each integration sensor.

> **Why not built into the integration?** The gridX live API only exposes instantaneous power (W) for these values — not cumulative energy meters. Only the grid import/export (`gridMeterReadingPositive`/`gridMeterReadingNegative`) are true hardware meter readings. The daily energy sensors come from the historical API and update once an hour.

## Disclaimer

This is an unofficial, community-maintained integration. It is not affiliated with, endorsed by, or supported by gridX GmbH or E.ON SE.

## License

Apache License 2.0 — see [LICENSE](LICENSE)
