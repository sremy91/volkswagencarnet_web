"""Tests pour l'API objet vehicule/dashboard du module web."""

from __future__ import annotations

import asyncio

from volkswagencarnet_web.dashboard import VolkswagenWebDashboard
from volkswagencarnet_web.vehicle import VolkswagenWebVehicle


class DummyConnection:
    """Connexion factice pour tests unitaires sans reseau."""

    async def enrich_vehicle_display(self, brief):
        return {
            "vin": brief["vin"],
            "vehicle_nickname": brief.get("vehicle_nickname"),
            "license_plate": brief.get("license_plate"),
            "model_name": "Golf",
        }

    async def get_warninglights_last(self, vin):
        return {"vin": vin, "kind": "last"}

    async def get_warninglights_history(self, vin):
        return {"vin": vin, "kind": "history"}

    async def request_new_report(self, vin):
        return 204

    async def collect_vehicle_images_b64(self, vin):
        return [{"source_url": f"https://example.test/{vin}.png"}]

    async def get_service_partner(self, vin, relations_data=None):
        return {"vin": vin, "name": "Dealer"}

    async def get_vehicle_contracts(self, vin, *, locale=None):
        return {"vin": vin, "locale": locale or "fr-FR"}


def test_vehicle_api_and_dashboard():
    async def scenario():
        vehicle = VolkswagenWebVehicle(
            DummyConnection(),
            {
                "vin": "WVWTESTVIN0000001",
                "vehicle_nickname": "Mon vehicule",
                "license_plate": "AA-000-AA",
            },
        )

        display = await vehicle.display()
        last = await vehicle.get_warninglights_last()
        request = await vehicle.request_new_report()
        dashboard = vehicle.dashboard()

        assert display["model_name"] == "Golf"
        assert last == {"vin": "WVWTESTVIN0000001", "kind": "last"}
        assert request == {"ok": True, "http_status": 204}
        assert isinstance(dashboard, VolkswagenWebDashboard)
        instrument_attrs = {instrument.attr for instrument in dashboard.instruments}
        # Les 6 instruments de base sont toujours presents
        assert instrument_attrs >= {
            "warninglights_last",
            "warninglights_history",
            "request_update",
            "vehicle_images",
            "service_partner",
            "contracts",
        }
        # Les instruments granulaires sont egalement presents
        assert instrument_attrs >= {
            "vehicle_status",
            "mileage_km",
            "last_report_timestamp",
            "model_name",
            "license_plate",
            "status_freins",
            "status_pneus",
            "status_transmission",
            "status_feux_de_route",
            "status_assistants",
            "status_confort",
        }

    asyncio.run(scenario())


def test_dashboard_instrument_fetcher_uses_vehicle_api():
    async def scenario():
        vehicle = VolkswagenWebVehicle(DummyConnection(), {"vin": "WVWTESTVIN0000002"})
        dashboard = vehicle.dashboard()

        instrument = dashboard.instrument("contracts")

        assert instrument is not None
        assert await instrument.state(vehicle) == {
            "vin": "WVWTESTVIN0000002",
            "locale": "fr-FR",
        }

    asyncio.run(scenario())
