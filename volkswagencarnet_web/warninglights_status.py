"""Normalisation « État du véhicule » à partir de la réponse ``warninglights/last``."""

from __future__ import annotations

from typing import Any, Optional

# Catégories API (WeConnect / VCF) → id stable + libellé portail FR
_API_ALIASES: tuple[tuple[tuple[str, ...], str, str], ...] = (
    (("ASSISTANCE", "ASSIST", "DRIVER_ASSIST", "DRIVERASSIST"), "assistants", "Assistants"),
    (("LIGHTING", "LIGHTS", "HEADLIGHT", "HEADLIGHTS", "VEHICLE_LIGHT"), "feux_de_route", "Feux de route"),
    (("BRAKE", "BRAKES", "BRAKING"), "freins", "Freins"),
    (("OTHER", "MISC", "UNKNOWN"), "autre", "Autre"),
    (("COMFORT", "CLIMATISATION", "CLIMATE", "CLIMATIZATION"), "confort", "Confort"),
    (("TIRE", "TIRES", "TYRE", "TYRES", "TPMS"), "pneus", "Pneus"),
    (("ENGINE", "TRANSMISSION", "POWERTRAIN", "DRIVETRAIN", "MOTOR"), "transmission", "Transmission"),
)

_SYSTEM_ORDER: tuple[tuple[str, str], ...] = tuple(
    (sid, label) for _, sid, label in _API_ALIASES
)

_STATUS_RANK = {"error": 3, "warning": 2, "unknown": 1, "ok": 0}


def _norm_api_token(s: str) -> str:
    return s.strip().upper().replace(" ", "_").replace("-", "_")


def _api_token_to_system_id(token: str | None) -> Optional[str]:
    if not token:
        return None
    u = _norm_api_token(token)
    for aliases, sid, _ in _API_ALIASES:
        for a in aliases:
            if u == _norm_api_token(a):
                return sid
    return None


def _normalize_row_status(raw: Any) -> str:
    if isinstance(raw, bool):
        return "ok" if raw else "warning"
    s = str(raw or "").lower()
    if s in ("ok", "green", "good", "successful", "success", "normal", "clear", "none", "healthy"):
        return "ok"
    if s in ("warning", "yellow", "warn", "caution", "degraded"):
        return "warning"
    if s in ("error", "red", "critical", "fault", "bad", "failed", "fail"):
        return "error"
    return "unknown"


def _max_status(a: str, b: str) -> str:
    return a if _STATUS_RANK.get(a, 0) >= _STATUS_RANK.get(b, 0) else b


def _value_candidates(raw: dict[str, Any]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    if not isinstance(raw, dict):
        return out
    out.append(raw)
    for key in ("value", "data", "payload", "result"):
        v = raw.get(key)
        if isinstance(v, dict):
            out.append(v)
    return out


def _extract_timestamp(raw: dict[str, Any]) -> Optional[str]:
    keys = (
        "carCapturedTimestamp",
        "reportTimestamp",
        "capturedTimestamp",
        "timestamp",
        "date",
        "reportDate",
    )
    for blob in _value_candidates(raw):
        for k in keys:
            t = blob.get(k)
            if isinstance(t, str) and t.strip():
                return t.strip()
    return None


def _extract_mileage_km(raw: dict[str, Any]) -> Optional[int]:
    for blob in _value_candidates(raw):
        for k in ("mileage_km", "mileageKm", "odometer", "mileage"):
            m = blob.get(k)
            if isinstance(m, (int, float)) and m > 0 and m != 0x7FFFFFFF:
                return int(m)
    return None


def _extract_warning_lights(raw: dict[str, Any]) -> list[dict[str, Any]]:
    for blob in _value_candidates(raw):
        wl = blob.get("warningLights")
        if isinstance(wl, list):
            return [x for x in wl if isinstance(x, dict)]
        if isinstance(wl, dict):
            inner = wl.get("value")
            if isinstance(inner, dict):
                inner_list = inner.get("warningLights")
                if isinstance(inner_list, list):
                    return [x for x in inner_list if isinstance(x, dict)]
    return []


def _light_severity_rank(light: dict[str, Any]) -> int:
    ic = str(light.get("iconColor") or "").upper()
    if "RED" in ic:
        return 2
    if "YELLOW" in ic:
        return 1
    return 0


def _light_to_status(light: dict[str, Any]) -> str:
    r = _light_severity_rank(light)
    if r >= 2:
        return "error"
    if r >= 1:
        return "warning"
    return "ok"


def _try_explicit_system_rows(raw: dict[str, Any]) -> Optional[list[dict[str, Any]]]:
    container_keys = (
        "systemStates",
        "domains",
        "systems",
        "healthDomains",
        "vehicleSystemHealth",
        "subSystems",
        "vehicleSystems",
    )
    for blob in _value_candidates(raw):
        for ck in container_keys:
            rows = blob.get(ck)
            if not isinstance(rows, list) or not rows:
                continue
            parsed: list[dict[str, Any]] = []
            for r in rows:
                if not isinstance(r, dict):
                    continue
                rid = (
                    r.get("domain")
                    or r.get("domainId")
                    or r.get("id")
                    or r.get("system")
                    or r.get("type")
                    or r.get("name")
                    or r.get("key")
                )
                if rid is None:
                    continue
                st_raw = (
                    r.get("status")
                    or r.get("state")
                    or r.get("overallStatus")
                    or r.get("health")
                    or r.get("result")
                )
                norm = _normalize_row_status(st_raw)
                sid = _api_token_to_system_id(str(rid)) or "autre"
                parsed.append({"system_id": sid, "status": norm, "api_id": str(rid)})
            if parsed:
                return parsed
    return None


def build_vehicle_status_payload(raw: dict[str, Any]) -> dict[str, Any]:
    """Construit un objet proche de l’UI « État du véhicule » depuis ``warninglights/last``."""
    systems: dict[str, str] = {sid: "ok" for sid, _ in _SYSTEM_ORDER}

    explicit = _try_explicit_system_rows(raw)
    if explicit:
        for row in explicit:
            sid = row["system_id"]
            if sid not in systems:
                systems[sid] = "ok"
            systems[sid] = _max_status(systems[sid], row["status"])

    lights = _extract_warning_lights(raw)
    for light in lights:
        cat = light.get("category")
        sid = _api_token_to_system_id(str(cat) if cat is not None else "") or "autre"
        if sid not in systems:
            systems[sid] = "ok"
        systems[sid] = _max_status(systems[sid], _light_to_status(light))

    systems_out = [
        {"id": sid, "label": label, "status": systems.get(sid, "ok")}
        for sid, label in _SYSTEM_ORDER
    ]

    warnings_slim: list[dict[str, Any]] = []
    for light in lights:
        slim = {k: v for k, v in light.items() if k != "icon"}
        warnings_slim.append(slim)

    return {
        "title": "État du véhicule",
        "data_timestamp": _extract_timestamp(raw),
        "mileage_km": _extract_mileage_km(raw),
        "systems": systems_out,
        "warning_lights": warnings_slim,
    }
