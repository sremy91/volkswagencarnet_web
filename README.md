# Volkswagen Carnet Web

Async Python client for the **Volkswagen France web portal** (`www.volkswagen.fr`).
Alternative to the historic Carnet API module for users whose mobile-app API access has expired.
Retrieves vehicle health reports, mileage, exterior images, service partner and contract information
purely via the public web interface.

License: GPLv3. No guarantees -- free to use and contribute.

## Difference with volkswagencarnet (API module)

The reference module [robinostlund/volkswagencarnet](https://github.com/robinostlund/volkswagencarnet)
uses the Volkswagen Carnet / WeConnect REST APIs -- access that requires an active mobile-app subscription.

This module targets the **web portal** exclusively:

- No WeConnect / We Connect API dependency
- Browser-style OAuth flow (authproxy + identity.vwgroup.io)
- A subset of data compared to the full API, but works with a standard web account

## Related repositories

- [HomeAssistant Component](https://github.com/sremy91/homeassistant-volkswagencarnet_web) -- custom component for Home Assistant built on top of this module

The Home Assistant integration currently exposes this module as:
- Sensors (mileage, last report timestamp, contracts count, service partner, system statuses)
- Buttons (`request_update`, `request_history`)
- Camera (`vehicle_images`) and Image entities (one per image)

## Installation

```sh
pip install volkswagencarnet_web
```

Or, for development (see below):

```sh
git clone https://github.com/sremy91/volkswagencarnet_web.git
cd volkswagencarnet_web
pip install -r requirements.txt -r requirements-dev.txt
pip install -e .
```

## CLI usage

```sh
volkswagencarnet-web --email YOUR_EMAIL --password YOUR_PASSWORD --action last
```

Credentials can also be passed via environment variables (recommended for scripts):

```sh
export VW_WEB_EMAIL=your@email.com
export VW_WEB_PASSWORD=yourpassword
volkswagencarnet-web --action last
```

### CLI arguments

| Argument | Default | Description |
|---|---|---|
| `--email` | `VW_WEB_EMAIL` env var | Volkswagen account e-mail |
| `--password` | `VW_WEB_PASSWORD` env var | Password (prefer env var over CLI) |
| `--vin` | `VW_WEB_VIN` env var | Target VIN -- all vehicles if omitted |
| `--action` | `last` | `last` / `history` / `request` / `images` / `partner` / `contracts` |
| `--contracts-locale` | `fr-FR` | Locale for contract labels (`fr-FR`, `en-GB`, `de-DE`, ...) |
| `--saveoutput` | off | Write JSON output to `{action}_YYYYMMDD_HHMMSS.json` |
| `-v` / `--verbose` | off | Enable DEBUG logging |

### Available actions

| Action | Description |
|---|---|
| `last` | Last warninglights report + normalized `vehicle_status` (systems, mileage) |
| `history` | Full warninglights report history |
| `request` | Request a new vehicle health report |
| `images` | Exterior images in base64 (VILMA) |
| `partner` | Service partner / dealer name and address |
| `contracts` | Connected contracts overview with locale display labels |

## Python API

```python
import asyncio
from volkswagencarnet_web import VolkswagenWebConnection

async def main():
    async with VolkswagenWebConnection("your@email.com", "yourpassword") as conn:
        await conn.login()

        # Iterate vehicles
        for vehicle in await conn.list_vehicles():
            print(vehicle.vin, vehicle.nickname, vehicle.license_plate)

            # Raw domain calls
            last = await vehicle.get_warninglights_last()
            contracts = await vehicle.get_contracts()

            # Canonical aggregated state (parallel HTTP calls)
            state = await vehicle.get_state()
            print(state.mileage_km, state.model_name, state.data_timestamp)

            # Dashboard -- HA-ready instrument list
            dashboard = vehicle.dashboard()
            for instrument in dashboard.instruments:
                print(instrument.attr, instrument.component, instrument.unit)
                value = await instrument.state(vehicle)
                print(value)

asyncio.run(main())
```

### Available instruments (dashboard)

| `attr` | Component | Description |
|---|---|---|
| `warninglights_last` | sensor | Full last report payload |
| `warninglights_history` | sensor | Full history payload |
| `request_update` | button | Trigger a new health report |
| `vehicle_status` | sensor | Aggregated status object (portal tiles) |
| `mileage_km` | sensor (km) | Current mileage |
| `last_report_timestamp` | sensor (timestamp) | Last report timestamp from `vehicle_status.data_timestamp` |
| `model_name` | sensor | Commercial model name |
| `license_plate` | sensor | License plate |
| `status_freins` | sensor | Brake system status |
| `status_pneus` | sensor | Tyre system status |
| `status_transmission` | sensor | Transmission system status |
| `status_feux_de_route` | sensor | Lighting system status |
| `status_assistants` | sensor | Driver assistance status |
| `status_confort` | sensor | Comfort system status |
| `vehicle_images` | camera | Exterior images (base64) |
| `service_partner` | sensor | Dealer / service partner info |
| `contracts` | sensor | Connected contracts |

## Architecture

```
volkswagencarnet_web/
+-- connection.py          # OAuth session, HTTP primitives, public API surface
+-- vehicle.py             # VolkswagenWebVehicle, VehicleCapabilities, VehicleState
+-- dashboard.py           # VolkswagenWebDashboard + VolkswagenWebInstrument (HA-ready)
+-- client.py              # Backward-compat shim (re-exports VolkswagenWebConnection)
+-- cli.py                 # Console entrypoint (setuptools entry point)
+-- const.py               # Hosts, paths, query templates, defaults, User-Agent
+-- exceptions.py          # VolkswagenWebError / VolkswagenWebAuthError / VolkswagenWebActionError
+-- services/
    +-- relations.py       # Pure functions: vehicle_briefs_from_relations, vins_from_relations
    +-- warninglights.py   # fetch_last, fetch_history, request_update
    +-- contracts.py       # normalize_locale, load_locale_json, fetch_contracts
    +-- partner.py         # fetch_partner (dealer relation + API payload)
    +-- images.py          # fetch_images_b64 (VILMA exterior images)
```

### Authentication flow

1. GET `/app/authproxy/login` -- portal initiates OAuth
2. Follow redirects to `identity.vwgroup.io` login form
3. POST credentials
4. Return to portal; hydrate `sub` (user identifier) and CSRF token
5. All subsequent requests use a single `aiohttp.ClientSession` with portal-like headers

### Exception hierarchy

| Exception | Raised when |
|---|---|
| `VolkswagenWebError` | Base class |
| `VolkswagenWebAuthError` | Login / session failure |
| `VolkswagenWebActionError` | A domain API call returns an unexpected HTTP status |

## Development

### Prerequisites

```sh
pip install -r requirements.txt -r requirements-dev.txt
```

### Run tests

```sh
python -m pytest -q
```

### Full pre-PR check

```sh
python -m compileall -q volkswagencarnet_web tests
python -m pytest -q
python -m volkswagencarnet_web --help
```

### Test files

| File | Coverage |
|---|---|
| `tests/volkswagencarnet_web_contracts_test.py` | Locale normalization, contract payload mapping, warninglights aggregation |
| `tests/volkswagencarnet_web_vehicle_test.py` | Vehicle API surface, Dashboard instruments, instrument fetcher wiring |

## Thanks

- [robinostlund](https://github.com/robinostlund) for the original `volkswagencarnet` project and inspiration