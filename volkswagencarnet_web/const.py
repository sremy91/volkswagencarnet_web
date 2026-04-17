"""Constantes pour l'accès myVolkswagen via www.volkswagen.fr (authproxy)."""

BASE_HOST = "https://www.volkswagen.fr"

AUTHPROXY_LOGIN_PATH = "/app/authproxy/login"
AUTHPROXY_LOGOUT_PATH = "/app/authproxy/logout"

DEFAULT_REDIRECT_PAGE = (
    f"{BASE_HOST}/fr/entretenir-ma-volkswagen/myvolkswagen.html"
)

PROXY_QUERY = "gdc=myvw-mbb-prod&resourceHost=myvw-vcf-prod"

# Liste des véhicules (relations utilisateur) — proxy portail vw-fr.
VW_FR_USER_RELATIONS_PATH = "/app/authproxy/vw-fr/proxy/v2/users/me/relations"
VW_FR_RELATIONS_QUERY = "resourceHost=myvw-vum-prod"

CWAT_RESOURCE_HOST_QUERY = "resourceHost=cwat-group-vehicle-file-service-prod"

# Centre de contrats :
# GET …/proxy/user/vehicles/overview/{locale}?resourceHost=cwat-contract-center-service-prod
# Le segment d’URL est la locale UI (fr-FR), pas le VIN ; le filtre VIN se fait côté JSON.
CWAT_CONTRACT_CENTER_QUERY = "resourceHost=cwat-contract-center-service-prod"
CWAT_CONTRACT_CENTER_LOCALE = "fr-FR"
# Libellés produits (NET_500_*) + badges « Durées et contrats ».
# Plusieurs sources sont essayées (versionnée puis générique) pour limiter les régressions
# quand la version du feature-app évolue.
CONTRACT_UI_LOCALE_JSON_URL_TEMPLATES: tuple[str, ...] = (
    "https://d1h0ekhw0xj4fu.cloudfront.net/feature-apps/weconnect_weupgrade/f0a4554/locales/{locale}.json",
    "https://d1h0ekhw0xj4fu.cloudfront.net/locales/prod/{locale}.json",
)
VILMA_IMAGES_QUERY = "resourceHost=myvw-vilma-proxy-prod"

# Concession / partenaire service (dealer API).
VW_FR_DEALER_API_QUERY = "gdc=myvw-mbb-prod&resourceHost=myvw-dealer-api-prod"

# Limite taille JSON (images en base64).
MAX_VEHICLE_IMAGE_BYTES = 900_000
MAX_VEHICLE_IMAGES = 5

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
