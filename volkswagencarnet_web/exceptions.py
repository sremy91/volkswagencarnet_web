"""Erreurs spécifiques au client web myVolkswagen."""


class VolkswagenWebError(Exception):
    """Erreur de base."""


class VolkswagenWebAuthError(VolkswagenWebError):
    """Échec d'authentification ou flux OAuth inattendu."""


class VolkswagenWebActionError(VolkswagenWebError):
    """Échec d'un appel API (rapport santé / warning lights)."""
