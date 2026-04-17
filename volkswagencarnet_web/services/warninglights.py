"""Domaine warninglights : lecture et demande de rapport vehicule."""

from __future__ import annotations

import json
import logging
from typing import TYPE_CHECKING, Any

from ..exceptions import VolkswagenWebActionError
from ..warninglights_status import build_vehicle_status_payload

if TYPE_CHECKING:
    from ..connection import VolkswagenWebConnection

_LOGGER = logging.getLogger(__name__)


async def fetch_last(conn: "VolkswagenWebConnection", vin: str) -> dict[str, Any]:
    """GET warninglights/last + enrichissement vehicle_status."""
    url = conn._vehicle_proxy_url(vin, "warninglights/last")
    session = conn._require_session()
    resp = await session.get(url, headers=conn._proxy_headers())
    try:
        if resp.status != 200:
            text = await resp.text()
            raise VolkswagenWebActionError(
                f"warninglights/last HTTP {resp.status}: {text[:500]}"
            )
        raw = await resp.json()
    finally:
        await resp.release()
    if isinstance(raw, dict):
        merged: dict[str, Any] = dict(raw)
        merged["vehicle_status"] = build_vehicle_status_payload(raw)
        return merged
    return {"warninglights_last": raw, "vehicle_status": build_vehicle_status_payload({})}


async def fetch_history(conn: "VolkswagenWebConnection", vin: str) -> dict[str, Any]:
    """GET warninglights (historique)."""
    url = conn._vehicle_proxy_url(vin, "warninglights")
    session = conn._require_session()
    resp = await session.get(url, headers=conn._proxy_headers())
    try:
        if resp.status != 200:
            text = await resp.text()
            raise VolkswagenWebActionError(
                f"warninglights HTTP {resp.status}: {text[:500]}"
            )
        return await resp.json()
    finally:
        await resp.release()


async def request_update(conn: "VolkswagenWebConnection", vin: str) -> int:
    """POST warninglights/update — retourne le code HTTP (204 typique)."""
    url = conn._vehicle_proxy_url(vin, "warninglights/update")
    session = conn._require_session()
    headers = {**conn._proxy_headers(), "Content-Type": "application/json"}
    resp = await session.post(url, headers=headers, data=json.dumps({}))
    try:
        status = resp.status
        if status not in (200, 201, 202, 204):
            text = await resp.text()
            raise VolkswagenWebActionError(
                f"warninglights/update HTTP {status}: {text[:500]}"
            )
        return status
    finally:
        await resp.release()
