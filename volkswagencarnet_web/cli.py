"""Point d'entrée console (setuptools) — ne pas utiliser `package.__main__:obj` (refusé par setuptools)."""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import sys
from datetime import datetime
from pathlib import Path

from .connection import VolkswagenWebConnection
from .const import DEFAULT_REDIRECT_PAGE
from .exceptions import VolkswagenWebActionError, VolkswagenWebAuthError

_LOGGER = logging.getLogger(__name__)


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description=(
            "myVolkswagen (www.volkswagen.fr) — warninglights "
            "(last / history / request), images, partner, contrats (contracts)."
        )
    )
    p.add_argument(
        "--email",
        default=os.environ.get("VW_WEB_EMAIL"),
        help="Adresse e-mail du compte (ou variable VW_WEB_EMAIL).",
    )
    p.add_argument(
        "--password",
        default=os.environ.get("VW_WEB_PASSWORD"),
        help="Mot de passe (ou variable VW_WEB_PASSWORD ; éviter en ligne de commande).",
    )
    p.add_argument(
        "--vin",
        default=os.environ.get("VW_WEB_VIN"),
        help="VIN ciblé (ou VW_WEB_VIN). Si omis, tous les VIN du compte sont traités.",
    )
    p.add_argument(
        "--action",
        choices=("last", "history", "request", "images", "partner", "contracts"),
        default="last",
        help=(
            "last=dernier rapport + vehicle_status (tuiles) ; history=liste ; "
            "request=nouvelle demande ; images=PNG VILMA (payload.images) ; "
            "partner=nom + adresse partenaire ; "
            "contracts=contrats (overview/{locale} + résumé + libellés locale)."
        ),
    )
    p.add_argument(
        "--contracts-locale",
        default="fr-FR",
        help=(
            "Locale utilisée pour l'action contracts (ex: fr-FR, en-GB, de-DE, FR, EN). "
            "Défaut : fr-FR."
        ),
    )
    p.add_argument(
        "--redirect-url",
        default=DEFAULT_REDIRECT_PAGE,
        help="URL de retour après OAuth (défaut : page myVolkswagen FR).",
    )
    p.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="Logs détaillés (DEBUG).",
    )
    p.add_argument(
        "--saveoutput",
        action="store_true",
        help=(
            "Écrit la sortie JSON dans un fichier « {action}_YYYYMMDD_HHMMSS.json » "
            "(répertoire courant), en plus de l'affichage sur stdout."
        ),
    )
    return p


async def _async_main() -> int:
    args = _build_parser().parse_args()
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.WARNING,
        format="%(levelname)s %(name)s: %(message)s",
    )

    if not args.email or not args.password:
        print(
            "Erreur : --email et --password sont requis "
            "(ou VW_WEB_EMAIL / VW_WEB_PASSWORD).",
            file=sys.stderr,
        )
        return 2

    try:
        async with VolkswagenWebConnection(redirect_after_login=args.redirect_url) as conn:
            await conn.login(args.email, args.password)

            action_error: VolkswagenWebActionError | None = None
            output: dict | None = None
            try:
                vin_arg = (args.vin or "").strip()
                if vin_arg:
                    to_process = [await conn.get_vehicle(vin_arg)]
                else:
                    to_process = await conn.list_vehicles()

                if not to_process:
                    raise VolkswagenWebActionError(
                        "Aucun véhicule associé au compte (relations vides)."
                    )

                results: list[dict] = []
                for vehicle in to_process:
                    vehicle_display = await vehicle.display()
                    row: dict = {
                        "vin": vehicle.vin,
                        "vehicle": vehicle_display,
                        "capabilities": vehicle.capabilities.as_dict(),
                        "ok": False,
                        "payload": None,
                        "error": None,
                    }
                    try:
                        if args.action == "last":
                            row["payload"] = await vehicle.get_warninglights_last()
                        elif args.action == "history":
                            row["payload"] = await vehicle.get_warninglights_history()
                        elif args.action == "request":
                            row["payload"] = await vehicle.request_new_report()
                        elif args.action == "images":
                            row["payload"] = await vehicle.get_images()
                        elif args.action == "partner":
                            row["payload"] = await vehicle.get_service_partner()
                        elif args.action == "contracts":
                            row["payload"] = await vehicle.get_contracts(locale=args.contracts_locale)
                        row["ok"] = True
                    except VolkswagenWebActionError as err:
                        row["error"] = str(err)
                    results.append(row)

                output = {"action": args.action, "results": results}
            except VolkswagenWebActionError as e:
                action_error = e
            finally:
                try:
                    await conn.logout()
                except Exception as exc:  # pylint: disable=broad-exception-caught
                    _LOGGER.debug("Déconnexion ignorée ou impossible : %s", exc)

            if action_error is not None:
                print(
                    json.dumps(
                        {"error": "api", "message": str(action_error)},
                        ensure_ascii=False,
                    ),
                    file=sys.stderr,
                )
                return 4

            assert output is not None
            text = json.dumps(output, ensure_ascii=False, indent=2)
            if args.saveoutput:
                ts = datetime.now().strftime("%Y%m%d_%H%M%S")
                out_path = Path(f"{args.action}_{ts}.json")
                try:
                    out_path.write_text(text, encoding="utf-8")
                except OSError as exc:
                    print(
                        json.dumps(
                            {
                                "error": "io",
                                "message": f"Écriture impossible : {out_path} ({exc})",
                            },
                            ensure_ascii=False,
                        ),
                        file=sys.stderr,
                    )
                    print(text)
                    return 5
                print(f"Sortie enregistrée : {out_path.resolve()}", file=sys.stderr)
            print(text)
            if any(not r["ok"] for r in output["results"]):
                return 4
            return 0

    except VolkswagenWebAuthError as e:
        print(json.dumps({"error": "auth", "message": str(e)}, ensure_ascii=False), file=sys.stderr)
        return 3


def main() -> None:
    raise SystemExit(asyncio.run(_async_main()))
