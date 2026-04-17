"""Domaine partner : partenaire service / concession."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Optional

from ..const import VW_FR_DEALER_API_QUERY
from ..exceptions import VolkswagenWebActionError
from ..service_partner import (
    dealer_path_segments_from_relation,
    partner_payload_from_dealer_api,
    relation_for_vin,
)

if TYPE_CHECKING:
    from ..connection import VolkswagenWebConnection


async def fetch_partner(
    conn: "VolkswagenWebConnection",
    vin: str,
    relations_data: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    """Nom + adresse du Partenaire Service depuis la relation VUM + l'API dealer."""
    rel_data = relations_data or await conn.fetch_relations()
    rel = relation_for_vin(rel_data, vin)
    if not rel:
        raise VolkswagenWebActionError(f"Aucune relation pour le VIN {vin}.")
    key = dealer_path_segments_from_relation(rel)
    if not key:
        raise VolkswagenWebActionError(
            "Partenaire service indisponible : relation sans dealerId, "
            "dealerBrandCode ou pays alloue non pris en charge."
        )
    country_a3, brand, partner_no = key
    path = (
        f"/app/authproxy/vw-fr/proxy/dealer/v1/dealers/"
        f"{country_a3}/{brand}/{partner_no}?{VW_FR_DEALER_API_QUERY}"
    )
    raw = await conn._vw_fr_get_json(path)
    try:
        return partner_payload_from_dealer_api(raw)
    except ValueError as err:
        raise VolkswagenWebActionError(str(err)) from err
