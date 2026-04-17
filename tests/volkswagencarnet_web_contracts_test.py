"""Tests de robustesse pour le module volkswagencarnet_web (contracts/locale/status)."""

from __future__ import annotations

from volkswagencarnet_web.client import MyVolkswagenWebClient
from volkswagencarnet_web.contracts_summary import build_contracts_payload
from volkswagencarnet_web.warninglights_status import build_vehicle_status_payload


def test_contract_locale_normalization():
    """Normalise des locales courtes et variantes usuelles."""
    assert MyVolkswagenWebClient.normalize_contract_locale(None) == "fr-FR"
    assert MyVolkswagenWebClient.normalize_contract_locale("") == "fr-FR"
    assert MyVolkswagenWebClient.normalize_contract_locale("FR") == "fr-FR"
    assert MyVolkswagenWebClient.normalize_contract_locale("en") == "en-GB"
    assert MyVolkswagenWebClient.normalize_contract_locale("de_de") == "de-DE"
    assert MyVolkswagenWebClient.normalize_contract_locale("es-ES") == "es-ES"


def test_build_contracts_payload_with_locale_labels():
    """Conserve le mapping métier et applique les libellés issus du JSON de langue."""
    overview = {
        "vehicleOverviews": [
            {
                "vin": "WVWTESTVIN0000001",
                "vehicleNickname": "Mon véhicule",
                "licensePlate": "AA-000-AA",
                "contracts": [
                    {
                        "name": "NET_500_011",
                        "simplifiedContractStatus": "ACTIVE",
                        "expirationDate": "2027-08-29T00:00:00Z",
                        "masterSalesPartNumber": "MSPN-1",
                    },
                    {
                        "name": "NET_500_003",
                        "simplifiedContractStatus": "EXPIRED",
                        "expirationDate": "2020-08-29T00:00:00Z",
                    },
                ],
            }
        ]
    }
    locale_doc = {
        "default": {
            "articles": {
                "title": {
                    "NET_500_011": "Security & Service Basic",
                    "NET_500_003": "Guide & Inform Plus",
                }
            },
            "licenseManagement": {
                "infoBoxText": {"license": {"ACTIVE": "Actif", "EXPIRED": "Expiré"}},
                "subtitle": {
                    "license": {"ACTIVE": "Expire le {{date}}", "EXPIRED": "A expiré"}
                },
            },
        }
    }

    payload = build_contracts_payload(
        overview,
        "WVWTESTVIN0000001",
        locale_doc=locale_doc,
    )
    contracts = payload["contracts"]

    assert contracts[0]["name_display_fr"] == "Security & Service Basic"
    assert contracts[0]["status_display_fr"] == "Actif"
    assert contracts[0]["expiry_line_fr"] == "Expire le 29/08/2027"

    assert contracts[1]["name_display_fr"] == "Guide & Inform Plus"
    assert contracts[1]["status_display_fr"] == "Expiré"
    assert contracts[1]["expiry_line_fr"] == "A expiré"


def test_warninglights_status_aggregation():
    """Agrège correctement explicit systems + warning lights."""
    raw = {
        "carCapturedTimestamp": "2026-04-15T12:00:00Z",
        "odometer": 12345,
        "systems": [
            {"domain": "BRAKE", "status": "warning"},
            {"domain": "ENGINE", "status": "ok"},
        ],
        "warningLights": [
            {"category": "LIGHTING", "iconColor": "RED"},
            {"category": "OTHER", "iconColor": "YELLOW"},
        ],
    }

    out = build_vehicle_status_payload(raw)
    by_id = {row["id"]: row["status"] for row in out["systems"]}

    assert out["data_timestamp"] == "2026-04-15T12:00:00Z"
    assert out["mileage_km"] == 12345
    assert by_id["freins"] == "warning"
    assert by_id["transmission"] == "ok"
    assert by_id["feux_de_route"] == "error"
    assert by_id["autre"] == "warning"
