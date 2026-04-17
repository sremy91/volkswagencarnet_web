"""Partenaire Service Volkswagen : clés relation + API dealer."""

from __future__ import annotations

from typing import Any, Optional

# Pays relation (ISO 3166-1 alpha-2) → segment pays API dealer (alpha-3).
ISO2_TO_DEALER_COUNTRY: dict[str, str] = {
    "FR": "FRA",
    "DE": "DEU",
    "ES": "ESP",
    "IT": "ITA",
    "GB": "GBR",
    "UK": "GBR",
    "BE": "BEL",
    "NL": "NLD",
    "AT": "AUT",
    "CH": "CHE",
    "PL": "POL",
    "PT": "PRT",
    "SE": "SWE",
    "NO": "NOR",
    "DK": "DNK",
    "FI": "FIN",
    "IE": "IRL",
    "LU": "LUX",
    "CZ": "CZE",
    "SK": "SVK",
    "HU": "HUN",
    "RO": "ROU",
    "GR": "GRC",
    "SI": "SVN",
    "HR": "HRV",
    "BG": "BGR",
}


def relation_for_vin(relations_data: dict[str, Any], vin: str) -> Optional[dict[str, Any]]:
    want = vin.strip().upper()
    for rel in relations_data.get("relations") or []:
        if not isinstance(rel, dict):
            continue
        veh = rel.get("vehicle") or {}
        v = veh.get("vin")
        if isinstance(v, str) and v.upper() == want:
            return rel
    return None


def dealer_path_segments_from_relation(rel: dict[str, Any]) -> Optional[tuple[str, str, str]]:
    """Retourne (pays_alpha3, lettre_marque, numéro_partenaire) pour ``dealer/v1/dealers/...``."""
    dealer_id = rel.get("dealerId")
    if dealer_id is None or str(dealer_id).strip() == "":
        return None
    dbc = str(rel.get("dealerBrandCode") or "")
    parts = dbc.split(":")
    brand = parts[-1].strip() if parts else ""
    if not brand:
        return None
    cc = str(rel.get("allocatedDealerCountry") or "").strip().upper()
    if len(cc) == 3:
        country_a3 = cc
    elif len(cc) == 2:
        country_a3 = ISO2_TO_DEALER_COUNTRY.get(cc)
        if not country_a3:
            return None
    else:
        return None
    return (country_a3, brand, str(dealer_id).strip())


def partner_payload_from_dealer_api(data: dict[str, Any]) -> dict[str, Any]:
    """Extrait nom + adresse depuis la réponse ``{ \"dealers\": [ ... ] }``."""
    dealers = data.get("dealers")
    if not isinstance(dealers, list) or not dealers:
        raise ValueError("Réponse dealer sans liste « dealers ».")
    d0 = dealers[0]
    if not isinstance(d0, dict):
        raise ValueError("Entrée dealer invalide.")
    addr = d0.get("address") if isinstance(d0.get("address"), dict) else {}
    did = d0.get("dealer_id") if isinstance(d0.get("dealer_id"), dict) else {}
    return {
        "name": d0.get("name"),
        "address": {
            "street": addr.get("street"),
            "postal_code": addr.get("zip"),
            "city": addr.get("city"),
            "country": did.get("country"),
        },
        "dealer_id": did,
    }
