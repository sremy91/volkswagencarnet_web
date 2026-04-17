"""Objet vehicule web oriente domaine pour myVolkswagen France."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional

from .dashboard import VolkswagenWebDashboard


@dataclass(frozen=True)
class VehicleCapabilities:
    """Capacites actuellement supportees par le backend web."""

    supports_warninglights_last: bool = True
    supports_warninglights_history: bool = True
    supports_request_update: bool = True
    supports_images: bool = True
    supports_service_partner: bool = True
    supports_contracts: bool = True

    def as_dict(self) -> dict[str, bool]:
        return {
            "supports_warninglights_last": self.supports_warninglights_last,
            "supports_warninglights_history": self.supports_warninglights_history,
            "supports_request_update": self.supports_request_update,
            "supports_images": self.supports_images,
            "supports_service_partner": self.supports_service_partner,
            "supports_contracts": self.supports_contracts,
        }


@dataclass
class VehicleState:
    """Etat canonique du vehicule agregant les donnees des differentes API web.

    Attributes:
        data_timestamp:  Horodatage ISO du dernier rapport telematique.
        mileage_km:      Kilometrage actuel (entier, km).
        systems:         Liste de dicts ``{id, label, status}`` — etat des systemes
                         (freins, pneus, transmission, etc.).
        warning_lights:  Liste de feux d'alerte actifs.
        model_name:      Nom commercial du modele (ex. "Golf 8 1.5 eTSI").
        contracts:       Contrats connectes actifs.
        service_partner: Informations sur le concessionnaire partenaire.
    """

    data_timestamp: Optional[str] = None
    mileage_km: Optional[int] = None
    systems: list[dict[str, Any]] = field(default_factory=list)
    warning_lights: list[dict[str, Any]] = field(default_factory=list)
    model_name: Optional[str] = None
    contracts: list[dict[str, Any]] = field(default_factory=list)
    service_partner: Optional[dict[str, Any]] = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "data_timestamp": self.data_timestamp,
            "mileage_km": self.mileage_km,
            "systems": self.systems,
            "warning_lights": self.warning_lights,
            "model_name": self.model_name,
            "contracts": self.contracts,
            "service_partner": self.service_partner,
        }


class VolkswagenWebVehicle:
    """Representation stable d'un vehicule accessible via le portail web."""

    def __init__(
        self,
        connection,
        brief: dict[str, Any],
        relations_data: Optional[dict[str, Any]] = None,
    ) -> None:
        self._connection = connection
        self._brief = {
            "vin": str(brief.get("vin") or "").upper(),
            "vehicle_nickname": brief.get("vehicle_nickname"),
            "license_plate": brief.get("license_plate"),
        }
        self._relations_data = relations_data
        self._display_cache: Optional[dict[str, Any]] = None

    @property
    def vin(self) -> str:
        return self._brief["vin"]

    @property
    def unique_id(self) -> str:
        return self.vin

    @property
    def nickname(self) -> Optional[str]:
        value = self._brief.get("vehicle_nickname")
        return str(value) if value else None

    @property
    def license_plate(self) -> Optional[str]:
        value = self._brief.get("license_plate")
        return str(value) if value else None

    @property
    def brief(self) -> dict[str, Any]:
        return dict(self._brief)

    @property
    def capabilities(self) -> VehicleCapabilities:
        return VehicleCapabilities()

    async def refresh_display(self) -> dict[str, Any]:
        self._display_cache = await self._connection.enrich_vehicle_display(self._brief)
        return dict(self._display_cache)

    async def display(self, *, refresh: bool = False) -> dict[str, Any]:
        if self._display_cache is None or refresh:
            return await self.refresh_display()
        return dict(self._display_cache)

    async def get_warninglights_last(self) -> dict[str, Any]:
        return await self._connection.get_warninglights_last(self.vin)

    async def get_warninglights_history(self) -> dict[str, Any]:
        return await self._connection.get_warninglights_history(self.vin)

    async def request_new_report(self) -> dict[str, Any]:
        status = await self._connection.request_new_report(self.vin)
        return {"ok": True, "http_status": status}

    async def get_images(self) -> dict[str, Any]:
        return {"images": await self._connection.collect_vehicle_images_b64(self.vin)}

    async def get_service_partner(self) -> dict[str, Any]:
        return await self._connection.get_service_partner(self.vin, self._relations_data)

    async def get_contracts(self, *, locale: Optional[str] = None) -> dict[str, Any]:
        return await self._connection.get_vehicle_contracts(self.vin, locale=locale)

    def dashboard(self) -> VolkswagenWebDashboard:
        return VolkswagenWebDashboard(self)

    async def get_state(self) -> VehicleState:
        """Construit un VehicleState canonique en parallelisant les appels HTTP."""
        import asyncio

        wl_task = asyncio.create_task(self.get_warninglights_last())
        disp_task = asyncio.create_task(self.display())
        contracts_task = asyncio.create_task(self.get_contracts())
        partner_task = asyncio.create_task(self.get_service_partner())

        wl_data, disp_data, contracts_data, partner_data = await asyncio.gather(
            wl_task, disp_task, contracts_task, partner_task, return_exceptions=True
        )

        vehicle_status: dict[str, Any] = {}
        warning_lights: list[dict[str, Any]] = []
        if isinstance(wl_data, dict):
            vehicle_status = wl_data.get("vehicle_status") or {}
            warning_lights = wl_data.get("warning_lights") or []

        return VehicleState(
            data_timestamp=vehicle_status.get("data_timestamp"),
            mileage_km=vehicle_status.get("mileage_km"),
            systems=vehicle_status.get("systems") or [],
            warning_lights=warning_lights,
            model_name=(disp_data.get("model_name") if isinstance(disp_data, dict) else None),
            contracts=(contracts_data if isinstance(contracts_data, list) else []),
            service_partner=(partner_data if isinstance(partner_data, dict) else None),
        )

    def as_dict(self) -> dict[str, Any]:
        return {
            "vin": self.vin,
            "vehicle_nickname": self.nickname,
            "license_plate": self.license_plate,
            "capabilities": self.capabilities.as_dict(),
        }
