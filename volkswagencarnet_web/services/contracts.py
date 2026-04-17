"""Domaine contracts : contrats connectes (CWAT contract-center)."""

from __future__ import annotations

import logging
from asyncio import TimeoutError as AsyncTimeoutError
from json import JSONDecodeError
from typing import TYPE_CHECKING, Any, Optional

from aiohttp import ClientError, ContentTypeError

from ..const import (
    CONTRACT_UI_LOCALE_JSON_URL_TEMPLATES,
    CWAT_CONTRACT_CENTER_LOCALE,
    CWAT_CONTRACT_CENTER_QUERY,
    USER_AGENT,
    BASE_HOST,
)
from ..contracts_summary import build_contracts_payload
from ..exceptions import VolkswagenWebActionError

if TYPE_CHECKING:
    from ..connection import VolkswagenWebConnection

_LOGGER = logging.getLogger(__name__)


def normalize_locale(locale: Optional[str]) -> str:
    """Normalise une locale CLI (FR/EN/fr_FR/...) en forme ll-CC."""
    raw = (locale or "").strip()
    if not raw:
        return CWAT_CONTRACT_CENTER_LOCALE
    token = raw.replace("_", "-")
    aliases = {
        "fr": "fr-FR",
        "en": "en-GB",
        "de": "de-DE",
        "es": "es-ES",
        "it": "it-IT",
        "nl": "nl-NL",
        "pt": "pt-PT",
    }
    low = token.lower()
    if low in aliases:
        return aliases[low]
    parts = token.split("-")
    if len(parts) == 2 and parts[0] and parts[1]:
        return f"{parts[0].lower()}-{parts[1].upper()}"
    return token


async def load_locale_json(
    conn: "VolkswagenWebConnection",
    locale: str,
) -> Optional[dict[str, Any]]:
    """Charge et met en cache le JSON CloudFront des libelles produits."""
    if locale in conn._contracts_locale_doc_cache:
        return conn._contracts_locale_doc_cache[locale]
    session = conn._require_session()
    headers = {"User-Agent": USER_AGENT, "Accept": "*/*", "Origin": BASE_HOST}
    for template in CONTRACT_UI_LOCALE_JSON_URL_TEMPLATES:
        locale_url = template.format(locale=locale)
        try:
            resp = await session.get(locale_url, headers=headers)
        except (ClientError, AsyncTimeoutError) as err:
            _LOGGER.warning("Locale UI contrats indisponible (%s): %s", locale_url, err)
            continue
        try:
            if resp.status != 200:
                _LOGGER.debug("Locale UI HTTP %s pour %s", resp.status, locale_url)
                continue
            try:
                data = await resp.json()
            except (ContentTypeError, JSONDecodeError) as err:
                _LOGGER.warning("Locale UI non JSON (%s): %s", locale_url, err)
                continue
            if isinstance(data, dict):
                conn._contracts_locale_doc_cache[locale] = data
                return data
        finally:
            await resp.release()
    conn._contracts_locale_doc_cache[locale] = None
    return None


async def fetch_contracts(
    conn: "VolkswagenWebConnection",
    vin: str,
    *,
    locale: Optional[str] = None,
) -> dict[str, Any]:
    """Contrats vehicule : JSON brut + resume normalise."""
    contracts_locale = normalize_locale(locale)
    path = (
        f"/app/authproxy/vw-fr/proxy/user/vehicles/overview/{contracts_locale}"
        f"?{CWAT_CONTRACT_CENTER_QUERY}"
    )
    raw = await conn._vw_fr_get_json(path)
    locale_doc = await load_locale_json(conn, contracts_locale)
    return {
        "overview": raw,
        "summary": build_contracts_payload(raw, vin, locale_doc=locale_doc),
    }
