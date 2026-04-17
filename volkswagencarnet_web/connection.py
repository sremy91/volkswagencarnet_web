"""Connexion web myVolkswagen France — session, auth, HTTP, delegation aux services."""

from __future__ import annotations

import base64
import json
import logging
import re
import uuid
from typing import TYPE_CHECKING, Any, Optional
from urllib.parse import parse_qs, urlencode, urljoin, urlparse

from aiohttp import ClientSession, ClientTimeout
from bs4 import BeautifulSoup
from yarl import URL

from .const import (
    AUTHPROXY_LOGIN_PATH,
    AUTHPROXY_LOGOUT_PATH,
    BASE_HOST,
    CWAT_RESOURCE_HOST_QUERY,
    DEFAULT_REDIRECT_PAGE,
    MAX_VEHICLE_IMAGE_BYTES,
    MAX_VEHICLE_IMAGES,
    PROXY_QUERY,
    USER_AGENT,
    VW_FR_RELATIONS_QUERY,
    VW_FR_USER_RELATIONS_PATH,
)
from .exceptions import VolkswagenWebActionError, VolkswagenWebAuthError
from .services import contracts as svc_contracts
from .services import images as svc_images
from .services import partner as svc_partner
from .services import relations as svc_relations
from .services import warninglights as svc_warninglights

if TYPE_CHECKING:
    from .vehicle import VolkswagenWebVehicle

_LOGGER = logging.getLogger(__name__)

_REDIRECT_STATUSES = frozenset({301, 302, 303, 307, 308})

_BROWSER_HEADERS = {
    "User-Agent": USER_AGENT,
    "Accept-Language": "fr-FR,fr;q=0.9",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}


def _jwt_sub_unverified(token: str) -> Optional[str]:
    parts = token.split(".")
    if len(parts) < 2:
        return None
    payload_b64 = parts[1] + "=" * (-len(parts[1]) % 4)
    try:
        raw = base64.urlsafe_b64decode(payload_b64.encode("ascii"))
        payload = json.loads(raw.decode("utf-8"))
        sub = payload.get("sub")
        return str(sub) if sub else None
    except (ValueError, json.JSONDecodeError, UnicodeDecodeError, OSError):
        return None


def _maybe_capture_user_from_url(url: str, store: dict[str, Optional[str]]) -> None:
    if "login/oauth2/code" not in url or "code=" not in url:
        return
    q = parse_qs(urlparse(url).query)
    codes = q.get("code") or []
    for raw in codes:
        sub = _jwt_sub_unverified(raw)
        if sub:
            store["sub"] = sub


class VolkswagenWebConnection:
    """Session www.volkswagen.fr + authproxy + appels VCF warninglights."""

    def __init__(
        self,
        *,
        redirect_after_login: str = DEFAULT_REDIRECT_PAGE,
        timeout_s: float = 60.0,
    ) -> None:
        self._redirect_after_login = redirect_after_login
        self._timeout = ClientTimeout(total=timeout_s)
        self._session: Optional[ClientSession] = None
        self._user_sub: Optional[str] = None
        self._csrf_token: Optional[str] = None
        self._contracts_locale_doc_cache: dict[str, Optional[dict[str, Any]]] = {}
        self._relations_cache: Optional[dict[str, Any]] = None

    async def __aenter__(self) -> VolkswagenWebConnection:
        self._session = ClientSession(timeout=self._timeout)
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:
        if self._session:
            await self._session.close()
            self._session = None
        self._contracts_locale_doc_cache.clear()
        self._relations_cache = None

    def _require_session(self) -> ClientSession:
        if not self._session:
            raise VolkswagenWebAuthError("Session non initialisee (utiliser async with).")
        return self._session

    def _login_entry_url(self) -> str:
        params = {
            "fag": "vw-fr,vwag-weconnect",
            "scope-vw-fr": (
                "profile,address,phone,carConfigurations,dealers,cars,vin,profession"
            ),
            "scope-vwag-weconnect": "openid,mbb",
            "prompt-vw-fr": "login",
            "prompt-vwag-weconnect": "none",
            "redirectUrl": self._redirect_after_login,
            "sessionTimeout": "1800",
            "ui_locales": "fr-FR+fr",
        }
        return f"{BASE_HOST}{AUTHPROXY_LOGIN_PATH}?{urlencode(params)}"

    @staticmethod
    def _is_identity_login_html(url: str, body: str) -> bool:
        if "identity.vwgroup.io" not in url:
            return False
        low = body.lower()
        if 'type="password"' not in low and "type='password'" not in low:
            return False
        return "email" in low or "username" in low or "password" in low

    @staticmethod
    def _looks_logged_in_volkswagen(url: str, body: str) -> bool:
        if "www.volkswagen.fr" not in url:
            return False
        if "myvolkswagen" not in url.lower():
            return False
        low = body.lower()
        if len(body) < 2000 and "feature-app" not in low and "reactspa" not in low:
            return False
        return True

    def _parse_login_form(self, page_url: str, html: str) -> tuple[str, dict[str, str]]:
        soup = BeautifulSoup(html, "html.parser")
        form = None
        for candidate in soup.find_all("form"):
            if candidate.find("input", {"type": "password"}):
                form = candidate
                break
        if not form:
            form = soup.find("form")
        if not form:
            raise VolkswagenWebAuthError("Formulaire de login Identity introuvable.")
        action = (form.get("action") or "").strip()
        post_url = urljoin(page_url, action) if action else page_url
        data: dict[str, str] = {}
        for inp in form.find_all("input"):
            name = inp.get("name")
            if not name:
                continue
            data[name] = inp.get("value") or ""
        return post_url, data

    def _apply_credentials(
        self, fields: dict[str, str], username: str, password: str
    ) -> dict[str, str]:
        out = dict(fields)
        if "password" in out or any(k.lower() == "password" for k in out):
            for key in list(out.keys()):
                if key.lower() == "password":
                    out[key] = password
                    break
        else:
            out["password"] = password
        if "username" in out:
            out["username"] = username
        elif "email" in out:
            out["email"] = username
        else:
            out["username"] = username
        return out

    async def login(self, username: str, password: str) -> None:
        session = self._require_session()
        url = self._login_entry_url()
        method = "GET"
        post_data: Optional[dict[str, str]] = None
        headers = dict(_BROWSER_HEADERS)
        user_capture: dict[str, Optional[str]] = {"sub": None}

        for step in range(60):
            _LOGGER.debug("Auth step %s %s", step, url)
            kw: dict[str, Any] = {"allow_redirects": False, "headers": headers}
            if method == "POST" and post_data is not None:
                kw["data"] = post_data
                headers = {
                    **_BROWSER_HEADERS,
                    "Content-Type": "application/x-www-form-urlencoded",
                    "Origin": "https://identity.vwgroup.io",
                    "Referer": url if "identity" in url else url,
                }
                kw["headers"] = headers

            resp = await session.request(method, url, **kw)

            if resp.status in _REDIRECT_STATUSES:
                loc = resp.headers.get("Location")
                await resp.release()
                if not loc:
                    raise VolkswagenWebAuthError(
                        f"Redirection HTTP {resp.status} sans en-tete Location."
                    )
                joined = urljoin(url, loc)
                _maybe_capture_user_from_url(joined, user_capture)
                url = joined
                method = "GET"
                post_data = None
                headers = dict(_BROWSER_HEADERS)
                continue

            body = await resp.text()
            final_url = str(resp.url)

            if resp.status != 200:
                raise VolkswagenWebAuthError(
                    f"Reponse inattendue {resp.status} sur {final_url!r}."
                )

            if self._is_identity_login_html(final_url, body):
                post_url, hidden = self._parse_login_form(final_url, body)
                post_data = self._apply_credentials(hidden, username, password)
                url = post_url
                method = "POST"
                headers = {
                    **_BROWSER_HEADERS,
                    "Content-Type": "application/x-www-form-urlencoded",
                    "Origin": "https://identity.vwgroup.io",
                    "Referer": final_url,
                }
                continue

            if self._looks_logged_in_volkswagen(final_url, body):
                self._user_sub = user_capture.get("sub")
                await self._hydrate_csrf_and_user(final_url, body)
                return

            if "login/oauth2/code" in final_url:
                _maybe_capture_user_from_url(final_url, user_capture)
                raise VolkswagenWebAuthError(
                    "Page code OAuth en 200 sans redirection automatique ; flux inattendu."
                )

            raise VolkswagenWebAuthError(
                f"Etape d'authentification non reconnue (url={final_url!r})."
            )

        raise VolkswagenWebAuthError("Trop d'etapes dans le flux de login.")

    async def _hydrate_csrf_and_user(self, page_url: str, html: str) -> None:
        self._csrf_token = self._extract_csrf_from_html(html) or self._csrf_token
        self._csrf_token = self._csrf_token or self._extract_csrf_from_cookies()
        if not self._user_sub:
            self._user_sub = self._extract_sub_from_html(html)
        if not self._user_sub:
            raise VolkswagenWebAuthError(
                "Impossible de determiner l'identifiant utilisateur (sub) apres login."
            )
        if not self._csrf_token:
            root = urljoin(page_url, "/")
            resp = await self._require_session().get(
                root, headers=_BROWSER_HEADERS, allow_redirects=True
            )
            text = await resp.text()
            self._csrf_token = self._extract_csrf_from_html(text)
            self._csrf_token = self._csrf_token or self._extract_csrf_from_cookies()
        if not self._csrf_token:
            raise VolkswagenWebAuthError(
                "Jeton CSRF introuvable (cookies / HTML). Recharger la page ou mettre a jour les parseurs."
            )

    def _extract_csrf_from_cookies(self) -> Optional[str]:
        session = self._require_session()
        jar = session.cookie_jar
        filtered = jar.filter_cookies(URL("https://www.volkswagen.fr/"))
        for name, morsel in filtered.items():
            name_u = name.upper()
            if name_u in ("XSRF-TOKEN", "X-XSRF-TOKEN", "_CSRF", "CSRF"):
                return morsel.value
            if "CSRF" in name_u:
                return morsel.value
        return None

    @staticmethod
    def _extract_csrf_from_html(html: str) -> Optional[str]:
        patterns = (
            r'"csrfToken"\s*:\s*"([0-9a-fA-F-]{36})"',
            r'"_csrf"\s*:\s*"([0-9a-fA-F-]{36})"',
            r'<meta\s+name="_csrf"\s+content="([0-9a-fA-F-]{36})"',
            r'csrf["\']?\s*[:=]\s*["\']([0-9a-fA-F-]{36})["\']',
        )
        for pat in patterns:
            match = re.search(pat, html)
            if match:
                return match.group(1)
        return None

    @staticmethod
    def _extract_sub_from_html(html: str) -> Optional[str]:
        match = re.search(
            r'"userId"\s*:\s*"([0-9a-fA-F-]{36})"|"sub"\s*:\s*"([0-9a-fA-F-]{36})"',
            html,
        )
        if not match:
            return None
        return match.group(1) or match.group(2)

    def _proxy_headers(self) -> dict[str, str]:
        return {
            **_BROWSER_HEADERS,
            "Accept": "*/*",
            "user-id": self._user_sub or "",
            "x-csrf-token": self._csrf_token or "",
            "Origin": BASE_HOST,
        }

    def _vehicle_proxy_url(self, vin: str, suffix: str) -> str:
        path = f"/app/authproxy/vwag-weconnect/proxy/vehicles/{vin}/{suffix}"
        return f"{BASE_HOST}{path}?{PROXY_QUERY}"

    def _vw_fr_relations_url(self) -> str:
        return f"{BASE_HOST}{VW_FR_USER_RELATIONS_PATH}?{VW_FR_RELATIONS_QUERY}"

    def _vw_fr_headers_json(self) -> dict[str, str]:
        return {
            **_BROWSER_HEADERS,
            "Accept": "*/*",
            "Content-Type": "application/json;charset=UTF-8",
            "user-id": self._user_sub or "",
            "x-csrf-token": self._csrf_token or "",
            "Origin": BASE_HOST,
            "traceId": str(uuid.uuid4()),
        }

    async def fetch_relations(self, *, force: bool = False) -> dict[str, Any]:
        """Reponse JSON v2/users/me/relations."""
        if self._relations_cache is not None and not force:
            return self._relations_cache
        url = self._vw_fr_relations_url()
        session = self._require_session()
        resp = await session.get(url, headers=self._vw_fr_headers_json())
        try:
            if resp.status != 200:
                text = await resp.text()
                raise VolkswagenWebActionError(
                    f"users/me/relations HTTP {resp.status}: {text[:500]}"
                )
            data = await resp.json()
        finally:
            await resp.release()
        self._relations_cache = data
        return data

    async def get_vehicle_data_fr(self, vin: str) -> dict[str, Any]:
        path = f"/app/authproxy/vw-fr/proxy/vehicles/{vin}/data/fr-FR?{CWAT_RESOURCE_HOST_QUERY}"
        return await self._vw_fr_get_json(path)

    async def get_vehicle_details_fr(self, vin: str) -> dict[str, Any]:
        path = f"/app/authproxy/vw-fr/proxy/vehicles/{vin}/details/fr-FR?{CWAT_RESOURCE_HOST_QUERY}"
        return await self._vw_fr_get_json(path)

    async def _vw_fr_get_json(
        self,
        path_with_leading_slash_and_query: str,
        *,
        extra_headers: Optional[dict[str, str]] = None,
    ) -> dict[str, Any]:
        url = f"{BASE_HOST}{path_with_leading_slash_and_query}"
        session = self._require_session()
        headers = self._vw_fr_headers_json()
        if extra_headers:
            headers = {**headers, **extra_headers}
        resp = await session.get(url, headers=headers)
        try:
            if resp.status != 200:
                text = await resp.text()
                raise VolkswagenWebActionError(
                    f"GET {path_with_leading_slash_and_query[:80]}... HTTP {resp.status}: {text[:400]}"
                )
            return await resp.json()
        finally:
            await resp.release()

    async def enrich_vehicle_display(self, brief: dict[str, Any]) -> dict[str, Any]:
        vin = str(brief.get("vin") or "").upper()
        out: dict[str, Any] = {
            "vin": vin,
            "vehicle_nickname": brief.get("vehicle_nickname"),
            "license_plate": brief.get("license_plate"),
            "model_name": None,
            "engine": None,
            "model_year": None,
            "exterior_color": None,
            "exterior_color_code": None,
        }
        try:
            det = await self.get_vehicle_details_fr(vin)
            out["model_name"] = det.get("modelName")
            out["engine"] = det.get("engine")
            out["model_year"] = det.get("modelYear")
            out["exterior_color"] = det.get("exteriorColorText")
        except VolkswagenWebActionError:
            _LOGGER.debug("Details vehicule indisponibles pour %s", vin)
        try:
            data_fr = await self.get_vehicle_data_fr(vin)
            code = data_fr.get("exteriorColor")
            if code is not None:
                out["exterior_color_code"] = code
            if not out["model_name"] and data_fr.get("modelName"):
                out["model_name"] = data_fr.get("modelName")
        except VolkswagenWebActionError:
            _LOGGER.debug("Donnees vehicule /data indisponibles pour %s", vin)
        return out

    async def logout(self) -> None:
        if not self._csrf_token:
            raise VolkswagenWebAuthError("CSRF requis pour logout.")
        query = urlencode(
            {"_csrf": self._csrf_token, "redirectUrl": self._redirect_after_login},
            safe="",
        )
        url = f"{BASE_HOST}{AUTHPROXY_LOGOUT_PATH}?{query}"
        session = self._require_session()
        resp = await session.get(url, headers=_BROWSER_HEADERS, allow_redirects=True)
        await resp.release()

    # ------------------------------------------------------------------ #
    # Delegation vers les modules de service par domaine                   #
    # ------------------------------------------------------------------ #

    @staticmethod
    def vehicle_briefs_from_relations(data: dict[str, Any]) -> list[dict[str, Any]]:
        return svc_relations.vehicle_briefs_from_relations(data)

    @staticmethod
    def vins_from_relations(data: dict[str, Any]) -> list[str]:
        return svc_relations.vins_from_relations(data)

    async def fetch_vehicle_briefs(self, *, force: bool = False) -> list[dict[str, Any]]:
        data = await self.fetch_relations(force=force)
        return svc_relations.vehicle_briefs_from_relations(data)

    async def list_vehicle_vins(self) -> list[str]:
        vins = svc_relations.vins_from_relations(await self.fetch_relations())
        if not vins:
            raise VolkswagenWebActionError(
                "Aucun VIN trouve pour ce compte (relations vides ou sans vehicule)."
            )
        return vins

    async def list_vehicles(self, *, force: bool = False) -> list[VolkswagenWebVehicle]:
        from .vehicle import VolkswagenWebVehicle

        briefs = await self.fetch_vehicle_briefs(force=force)
        relations = await self.fetch_relations(force=force)
        return [VolkswagenWebVehicle(self, brief, relations) for brief in briefs]

    async def get_vehicle(self, vin: str, *, force: bool = False) -> VolkswagenWebVehicle:
        from .vehicle import VolkswagenWebVehicle

        vin_upper = vin.strip().upper()
        relations = await self.fetch_relations(force=force)
        for brief in svc_relations.vehicle_briefs_from_relations(relations):
            if brief["vin"] == vin_upper:
                return VolkswagenWebVehicle(self, brief, relations)
        return VolkswagenWebVehicle(
            self,
            {"vin": vin_upper, "vehicle_nickname": None, "license_plate": None},
            relations,
        )

    async def get_warninglights_last(self, vin: str) -> dict[str, Any]:
        return await svc_warninglights.fetch_last(self, vin)

    async def get_warninglights_history(self, vin: str) -> dict[str, Any]:
        return await svc_warninglights.fetch_history(self, vin)

    async def request_new_report(self, vin: str) -> int:
        return await svc_warninglights.request_update(self, vin)

    @staticmethod
    def normalize_contract_locale(locale: Optional[str]) -> str:
        return svc_contracts.normalize_locale(locale)

    async def get_vehicle_contracts(
        self, vin: str, *, locale: Optional[str] = None
    ) -> dict[str, Any]:
        return await svc_contracts.fetch_contracts(self, vin, locale=locale)

    async def get_service_partner(
        self, vin: str, relations_data: Optional[dict[str, Any]] = None
    ) -> dict[str, Any]:
        return await svc_partner.fetch_partner(self, vin, relations_data)

    async def collect_vehicle_images_b64(
        self,
        vin: str,
        *,
        max_images: int = MAX_VEHICLE_IMAGES,
        max_bytes: int = MAX_VEHICLE_IMAGE_BYTES,
    ) -> list[dict[str, str]]:
        return await svc_images.fetch_images_b64(
            self, vin, max_images=max_images, max_bytes=max_bytes
        )


MyVolkswagenWebClient = VolkswagenWebConnection
