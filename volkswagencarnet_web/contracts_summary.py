"""Synthèse des contrats / licences (réponse « user/vehicles/overview/{locale} »)."""

from __future__ import annotations

import re
from datetime import date, datetime
from typing import Any, Optional

_ARTICLE_CODE_RE = re.compile(r"^NET_[\d_]+$")

# Libellés de secours si le JSON We Connect n’est pas chargé.
_STATUS_FR: dict[str, str] = {
    "ACTIVE": "Actif",
    "LIFETIME": "Actif",
    "EXPIRED": "Expiré",
    "INACTIVE": "Inactif",
    "ENDING_SOON": "Se termine bientôt",
    "PENDING": "En attente",
    "EXPIRING": "Expire bientôt",
    "TERMINATED": "Terminé",
    "REVOKED": "Révoqué",
}


def _status_code(contract: dict[str, Any]) -> Optional[str]:
    for key in ("simplifiedContractStatus", "contractStatus", "licenseType"):
        v = contract.get(key)
        if v is not None and str(v).strip():
            return str(v).strip().upper()
    return None


def _status_label_fr(code: Optional[str]) -> Optional[str]:
    if not code:
        return None
    return _STATUS_FR.get(code, code.replace("_", " ").title())


def _article_catalog_key(contract: dict[str, Any]) -> Optional[str]:
    """Clé type NET_500_011 pour `default.articles.title` dans fr-FR.json."""
    name = contract.get("name")
    if isinstance(name, str):
        s = name.strip()
        if _ARTICLE_CODE_RE.match(s):
            return s
    for key in (
        "productReference",
        "articleId",
        "productId",
        "catalogArticleId",
        "licensePackageId",
        "salesReference",
    ):
        v = contract.get(key)
        if isinstance(v, str):
            t = v.strip()
            if _ARTICLE_CODE_RE.match(t):
                return t
    return None


def _locale_article_titles(locale_doc: Optional[dict[str, Any]]) -> dict[str, str]:
    if not locale_doc or not isinstance(locale_doc, dict):
        return {}
    root = locale_doc.get("default") or {}
    titles = ((root.get("articles") or {}).get("title")) or {}
    if not isinstance(titles, dict):
        return {}
    return {str(k): str(v) for k, v in titles.items() if isinstance(k, str) and isinstance(v, str)}


def _locale_license_maps(
    locale_doc: Optional[dict[str, Any]],
) -> tuple[dict[str, str], dict[str, str]]:
    """(badges infoBox, sous-titres avec « Expire le {{date}} »)."""
    if not locale_doc or not isinstance(locale_doc, dict):
        return {}, {}
    lm = (locale_doc.get("default") or {}).get("licenseManagement") or {}
    box = ((lm.get("infoBoxText") or {}).get("license")) or {}
    sub = ((lm.get("subtitle") or {}).get("license")) or {}
    badges = {str(k): str(v) for k, v in box.items() if isinstance(k, str) and isinstance(v, str)}
    subs = {str(k): str(v) for k, v in sub.items() if isinstance(k, str) and isinstance(v, str)}
    return badges, subs


def _contract_name_display_fr(
    contract: dict[str, Any], titles: dict[str, str]
) -> Optional[str]:
    key = _article_catalog_key(contract)
    if key and key in titles:
        return titles[key]
    name = contract.get("name")
    if isinstance(name, str) and name.strip():
        return name.strip()
    return None


def _status_display_fr(
    code: Optional[str],
    badge_map: dict[str, str],
) -> Optional[str]:
    if not code:
        return None
    if code in badge_map:
        return badge_map[code]
    return _status_label_fr(code)


def _parse_expiration_date(raw: Any) -> Optional[date]:
    if raw is None or raw == "":
        return None
    if not isinstance(raw, str):
        return None
    s = raw.strip()
    if not s:
        return None
    try:
        if s.endswith("Z"):
            s = s[:-1] + "+00:00"
        return datetime.fromisoformat(s).date()
    except ValueError:
        return None


def _expiry_comment_fr(contract: dict[str, Any], code: Optional[str]) -> Optional[str]:
    """Texte « Expire le jj/mm/aaaa » sans fichier de langue."""
    if code not in ("EXPIRED", "EXPIRING", "ENDING_SOON", "INACTIVE"):
        return None
    d = _parse_expiration_date(contract.get("expirationDate"))
    if not d:
        return None
    return f"Expire le {d.day:02d}/{d.month:02d}/{d.year}"


def _expiry_line_fr(
    contract: dict[str, Any],
    code: Optional[str],
    subtitle_map: dict[str, str],
) -> Optional[str]:
    """Sous-titre portail (licenseManagement.subtitle.license) avec remplacement {{date}}."""
    if not code:
        return _expiry_comment_fr(contract, None)
    tpl = subtitle_map.get(code)
    exp_d = _parse_expiration_date(contract.get("expirationDate"))
    if tpl and "{{date}}" in tpl and exp_d:
        return tpl.replace(
            "{{date}}", f"{exp_d.day:02d}/{exp_d.month:02d}/{exp_d.year}"
        )
    if tpl and "{{date}}" not in tpl:
        return tpl
    return _expiry_comment_fr(contract, code)


def _pick_overview(overviews: list[Any], vin: str) -> Optional[dict[str, Any]]:
    want = vin.strip().upper()
    for vo in overviews:
        if not isinstance(vo, dict):
            continue
        v = vo.get("vin")
        if isinstance(v, str) and v.upper() == want:
            return vo
    if len(overviews) == 1 and isinstance(overviews[0], dict):
        return overviews[0]
    return None


def build_contracts_payload(
    overview_response: dict[str, Any],
    vin: str,
    *,
    locale_doc: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    """Extrait véhicule + contrats ; enrichit libellés comme le portail si `locale_doc` est fourni."""
    titles = _locale_article_titles(locale_doc)
    badge_map, subtitle_map = _locale_license_maps(locale_doc)

    raw_list = overview_response.get("vehicleOverviews")
    if not isinstance(raw_list, list):
        raw_list = []

    ov = _pick_overview(raw_list, vin)
    if not ov:
        ov = {}

    contracts_in = ov.get("contracts")
    if not isinstance(contracts_in, list):
        contracts_in = []

    contracts_out: list[dict[str, Any]] = []
    for c in contracts_in:
        if not isinstance(c, dict):
            continue
        code = _status_code(c)
        name_display_fr = _contract_name_display_fr(c, titles)
        status_display_fr = _status_display_fr(code, badge_map)
        expiry_line_fr = (
            _expiry_line_fr(c, code, subtitle_map)
            if subtitle_map
            else _expiry_comment_fr(c, code)
        )
        contracts_out.append(
            {
                "name": c.get("name"),
                "name_display_fr": name_display_fr,
                "master_sales_part_number": c.get("masterSalesPartNumber"),
                "is_subscription_license": c.get("isSubscriptionLicense"),
                "license_type": c.get("licenseType"),
                "contract_status": c.get("contractStatus"),
                "simplified_contract_status": c.get("simplifiedContractStatus"),
                "status": code,
                "status_label_fr": _status_label_fr(code),
                "status_display_fr": status_display_fr,
                "expiration_date": c.get("expirationDate"),
                "expiry_comment_fr": _expiry_comment_fr(c, code),
                "expiry_line_fr": expiry_line_fr,
                "termination_date": c.get("terminationDate"),
                "lifetime_license": c.get("lifetimeLicense"),
            }
        )

    return {
        "vin": ov.get("vin") or vin.upper(),
        "vehicle_nickname": ov.get("vehicleNickname"),
        "license_plate": ov.get("licensePlate"),
        "model_name": ov.get("modelName"),
        "mod_generation": ov.get("modGeneration"),
        "contracts": contracts_out,
    }
