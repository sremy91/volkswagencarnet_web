"""Domaine images : photos exterieures du vehicule (VILMA)."""

from __future__ import annotations

import base64
import logging
from typing import TYPE_CHECKING

from ..const import (
    BASE_HOST,
    MAX_VEHICLE_IMAGE_BYTES,
    MAX_VEHICLE_IMAGES,
    USER_AGENT,
    VILMA_IMAGES_QUERY,
)
from ..exceptions import VolkswagenWebActionError

if TYPE_CHECKING:
    from ..connection import VolkswagenWebConnection

_LOGGER = logging.getLogger(__name__)


async def _download_bytes(conn: "VolkswagenWebConnection", url: str) -> tuple[bytes, str]:
    session = conn._require_session()
    headers = {
        "User-Agent": USER_AGENT,
        "Accept": "image/avif,image/webp,image/apng,image/*,*/*;q=0.8",
        "Referer": f"{BASE_HOST}/",
    }
    resp = await session.get(url, headers=headers, allow_redirects=True)
    try:
        if resp.status != 200:
            raise VolkswagenWebActionError(
                f"Telechargement image HTTP {resp.status} pour {url[:80]}..."
            )
        body = await resp.read()
        ctype = resp.headers.get("Content-Type", "application/octet-stream")
        return body, ctype.split(";")[0].strip()
    finally:
        await resp.release()


async def fetch_images_b64(
    conn: "VolkswagenWebConnection",
    vin: str,
    *,
    max_images: int = MAX_VEHICLE_IMAGES,
    max_bytes: int = MAX_VEHICLE_IMAGE_BYTES,
) -> list[dict[str, str]]:
    """Images exterieures du vehicule encodees en base64."""
    path = (
        f"/app/authproxy/vw-fr/proxy/vehicleimages/exterior/{vin}"
        f"?viewDirection=side&angle=left&{VILMA_IMAGES_QUERY}"
    )
    meta = await conn._vw_fr_get_json(path)
    urls = list(meta.get("imageUrls") or [])
    out: list[dict[str, str]] = []
    for url in urls[:max_images]:
        if not isinstance(url, str) or not url.startswith("http"):
            continue
        try:
            raw, ctype = await _download_bytes(conn, url)
        except VolkswagenWebActionError as err:
            _LOGGER.debug("Image ignoree %s: %s", url[:60], err)
            continue
        if len(raw) > max_bytes:
            _LOGGER.debug("Image trop volumineuse (%s octets)", len(raw))
            continue
        out.append(
            {
                "source_url": url,
                "content_type": ctype,
                "base64": base64.standard_b64encode(raw).decode("ascii"),
            }
        )
    return out
