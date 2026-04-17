"""Dashboard web, inspire du modele vw_dashboard sans couplage Home Assistant.

Chaque VolkswagenWebInstrument represente une entite Home Assistant potentielle :
- component : sensor / binary_sensor / button / camera
- attr       : identifiant stable utilise comme entity_id slug
- fetcher    : coroutine qui retourne l'etat courant via l'objet Vehicle
- support_rule : verifie si le vehicule supporte cet instrument (capacites web)

Les instruments granulaires (vehicle_status_*, mileage, last_report_ts, model_name)
sont derives des donnees warninglights/last et du display vehicle pour eviter
des appels HTTP supplementaires cote Home Assistant.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Awaitable, Callable, Optional

if TYPE_CHECKING:
    from .vehicle import VolkswagenWebVehicle

Fetcher = Callable[["VolkswagenWebVehicle"], Awaitable[object]]
SupportRule = Callable[["VolkswagenWebVehicle"], bool]


@dataclass(frozen=True)
class VolkswagenWebInstrument:
    """Description d'un instrument expose par le backend web."""

    attr: str
    name: str
    component: str
    fetcher: Fetcher
    support_rule: SupportRule
    unit: Optional[str] = None
    device_class: Optional[str] = None
    icon: Optional[str] = None

    @property
    def slug_attr(self) -> str:
        return self.attr

    @property
    def full_name(self) -> str:
        return self.name

    def is_supported(self, vehicle: "VolkswagenWebVehicle") -> bool:
        return self.support_rule(vehicle)

    async def state(self, vehicle: "VolkswagenWebVehicle") -> object:
        return await self.fetcher(vehicle)


# -----------------------------------------------------------------------
# Fetchers — acces au modele Vehicle (pas d'HTTP direct ici)
# -----------------------------------------------------------------------

async def _warninglights_last(vehicle: "VolkswagenWebVehicle") -> object:
    return await vehicle.get_warninglights_last()


async def _warninglights_history(vehicle: "VolkswagenWebVehicle") -> object:
    return await vehicle.get_warninglights_history()


async def _request_update(vehicle: "VolkswagenWebVehicle") -> object:
    return await vehicle.request_new_report()


async def _images(vehicle: "VolkswagenWebVehicle") -> object:
    return await vehicle.get_images()


async def _service_partner(vehicle: "VolkswagenWebVehicle") -> object:
    return await vehicle.get_service_partner()


async def _contracts(vehicle: "VolkswagenWebVehicle") -> object:
    return await vehicle.get_contracts()


async def _vehicle_status(vehicle: "VolkswagenWebVehicle") -> object:
    """Resume global de l'etat du vehicule (tuiles portail)."""
    data = await vehicle.get_warninglights_last()
    return data.get("vehicle_status")


async def _mileage_km(vehicle: "VolkswagenWebVehicle") -> object:
    data = await vehicle.get_warninglights_last()
    vs = data.get("vehicle_status") or {}
    return vs.get("mileage_km")


async def _last_report_timestamp(vehicle: "VolkswagenWebVehicle") -> object:
    data = await vehicle.get_warninglights_last()
    vs = data.get("vehicle_status") or {}
    return vs.get("data_timestamp")


async def _model_name(vehicle: "VolkswagenWebVehicle") -> object:
    disp = await vehicle.display()
    return disp.get("model_name")


async def _license_plate(vehicle: "VolkswagenWebVehicle") -> object:
    disp = await vehicle.display()
    return disp.get("license_plate")


def _make_system_fetcher(system_id: str) -> Fetcher:
    """Cree un fetcher pour l'etat d'un systeme specifique (freins, pneus, etc.)."""
    async def _fetch(vehicle: "VolkswagenWebVehicle") -> object:
        data = await vehicle.get_warninglights_last()
        systems: list[dict[str, Any]] = (
            (data.get("vehicle_status") or {}).get("systems") or []
        )
        for sys in systems:
            if sys.get("id") == system_id:
                return sys.get("status")
        return None
    return _fetch


# -----------------------------------------------------------------------
# Definition stable des instruments
# -----------------------------------------------------------------------

_INSTRUMENT_DEFS: tuple[VolkswagenWebInstrument, ...] = (
    # -- Rapports warninglights bruts ---------------------------------- #
    VolkswagenWebInstrument(
        attr="warninglights_last",
        name="Warninglights Last",
        component="sensor",
        fetcher=_warninglights_last,
        support_rule=lambda v: v.capabilities.supports_warninglights_last,
        icon="mdi:car-wrench",
    ),
    VolkswagenWebInstrument(
        attr="warninglights_history",
        name="Warninglights History",
        component="sensor",
        fetcher=_warninglights_history,
        support_rule=lambda v: v.capabilities.supports_warninglights_history,
        icon="mdi:history",
    ),
    # -- Action : demande de mise a jour ------------------------------- #
    VolkswagenWebInstrument(
        attr="request_update",
        name="Request Vehicle Report",
        component="button",
        fetcher=_request_update,
        support_rule=lambda v: v.capabilities.supports_request_update,
        icon="mdi:refresh",
    ),
    # -- Etat global du vehicule --------------------------------------- #
    VolkswagenWebInstrument(
        attr="vehicle_status",
        name="Vehicle Status",
        component="sensor",
        fetcher=_vehicle_status,
        support_rule=lambda v: v.capabilities.supports_warninglights_last,
        icon="mdi:shield-car",
    ),
    # -- Kilometrage --------------------------------------------------- #
    VolkswagenWebInstrument(
        attr="mileage_km",
        name="Mileage",
        component="sensor",
        fetcher=_mileage_km,
        support_rule=lambda v: v.capabilities.supports_warninglights_last,
        unit="km",
        device_class="distance",
        icon="mdi:counter",
    ),
    # -- Timestamp dernier rapport ------------------------------------- #
    VolkswagenWebInstrument(
        attr="last_report_timestamp",
        name="Last Report Timestamp",
        component="sensor",
        fetcher=_last_report_timestamp,
        support_rule=lambda v: v.capabilities.supports_warninglights_last,
        device_class="timestamp",
        icon="mdi:clock-outline",
    ),
    # -- Systemes par domaine (etat individual) ------------------------ #
    VolkswagenWebInstrument(
        attr="status_freins",
        name="Brake Status",
        component="sensor",
        fetcher=_make_system_fetcher("freins"),
        support_rule=lambda v: v.capabilities.supports_warninglights_last,
        icon="mdi:car-brake-alert",
    ),
    VolkswagenWebInstrument(
        attr="status_pneus",
        name="Tire Status",
        component="sensor",
        fetcher=_make_system_fetcher("pneus"),
        support_rule=lambda v: v.capabilities.supports_warninglights_last,
        icon="mdi:tire",
    ),
    VolkswagenWebInstrument(
        attr="status_transmission",
        name="Transmission Status",
        component="sensor",
        fetcher=_make_system_fetcher("transmission"),
        support_rule=lambda v: v.capabilities.supports_warninglights_last,
        icon="mdi:engine",
    ),
    VolkswagenWebInstrument(
        attr="status_feux_de_route",
        name="Lighting Status",
        component="sensor",
        fetcher=_make_system_fetcher("feux_de_route"),
        support_rule=lambda v: v.capabilities.supports_warninglights_last,
        icon="mdi:car-light-high",
    ),
    VolkswagenWebInstrument(
        attr="status_assistants",
        name="Assistants Status",
        component="sensor",
        fetcher=_make_system_fetcher("assistants"),
        support_rule=lambda v: v.capabilities.supports_warninglights_last,
        icon="mdi:car-cruise-control",
    ),
    VolkswagenWebInstrument(
        attr="status_confort",
        name="Comfort Status",
        component="sensor",
        fetcher=_make_system_fetcher("confort"),
        support_rule=lambda v: v.capabilities.supports_warninglights_last,
        icon="mdi:car-seat",
    ),
    # -- Identite vehicule --------------------------------------------- #
    VolkswagenWebInstrument(
        attr="model_name",
        name="Model Name",
        component="sensor",
        fetcher=_model_name,
        support_rule=lambda v: True,
        icon="mdi:car-info",
    ),
    VolkswagenWebInstrument(
        attr="license_plate",
        name="License Plate",
        component="sensor",
        fetcher=_license_plate,
        support_rule=lambda v: True,
        icon="mdi:car",
    ),
    # -- Images -------------------------------------------------------- #
    VolkswagenWebInstrument(
        attr="vehicle_images",
        name="Vehicle Images",
        component="camera",
        fetcher=_images,
        support_rule=lambda v: v.capabilities.supports_images,
        icon="mdi:image-multiple",
    ),
    # -- Partenaire service -------------------------------------------- #
    VolkswagenWebInstrument(
        attr="service_partner",
        name="Service Partner",
        component="sensor",
        fetcher=_service_partner,
        support_rule=lambda v: v.capabilities.supports_service_partner,
        icon="mdi:garage",
    ),
    # -- Contrats connectes -------------------------------------------- #
    VolkswagenWebInstrument(
        attr="contracts",
        name="Contracts",
        component="sensor",
        fetcher=_contracts,
        support_rule=lambda v: v.capabilities.supports_contracts,
        icon="mdi:file-document-multiple",
    ),
)


class VolkswagenWebDashboard:
    """Vue des instruments exposes pour un vehicule, compatible usage HA."""

    def __init__(self, vehicle: "VolkswagenWebVehicle") -> None:
        self.vehicle = vehicle
        self.instruments = [
            instrument for instrument in _INSTRUMENT_DEFS if instrument.is_supported(vehicle)
        ]

    def instrument(self, attr: str) -> Optional[VolkswagenWebInstrument]:
        return next((item for item in self.instruments if item.attr == attr), None)

    def instruments_for_component(self, component: str) -> list[VolkswagenWebInstrument]:
        """Retourne les instruments filtres par type de composant HA."""
        return [i for i in self.instruments if i.component == component]
