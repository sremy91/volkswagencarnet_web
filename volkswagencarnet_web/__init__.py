"""Acces web myVolkswagen (France) oriente domaine et compatible CLI."""

from .client import MyVolkswagenWebClient
from .connection import VolkswagenWebConnection
from .dashboard import VolkswagenWebDashboard, VolkswagenWebInstrument
from .exceptions import (
    VolkswagenWebActionError,
    VolkswagenWebAuthError,
    VolkswagenWebError,
)
from .vehicle import VehicleCapabilities, VehicleState, VolkswagenWebVehicle

__all__ = [
    "MyVolkswagenWebClient",
    "VolkswagenWebConnection",
    "VolkswagenWebDashboard",
    "VolkswagenWebInstrument",
    "VolkswagenWebVehicle",
    "VehicleCapabilities",
    "VehicleState",
    "VolkswagenWebActionError",
    "VolkswagenWebAuthError",
    "VolkswagenWebError",
]
