"""Domaine relations : liste des vehicules lies au compte."""

from __future__ import annotations

from typing import Any


def vehicle_briefs_from_relations(data: dict[str, Any]) -> list[dict[str, Any]]:
    """Extrait VIN + surnom + plaque depuis la reponse relations, sans doublon."""
    seen: set[str] = set()
    rows: list[dict[str, Any]] = []
    for rel in data.get("relations") or []:
        if not isinstance(rel, dict):
            continue
        veh = rel.get("vehicle") or {}
        vin = veh.get("vin")
        if not isinstance(vin, str) or len(vin) < 11:
            continue
        vin_upper = vin.upper()
        if vin_upper in seen:
            continue
        seen.add(vin_upper)
        rows.append(
            {
                "vin": vin_upper,
                "vehicle_nickname": rel.get("vehicleNickname"),
                "license_plate": rel.get("licensePlate"),
            }
        )
    return rows


def vins_from_relations(data: dict[str, Any]) -> list[str]:
    return [row["vin"] for row in vehicle_briefs_from_relations(data)]
