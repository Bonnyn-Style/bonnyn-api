import unicodedata
from typing import Any, Dict, List

METODOS_PAGO_GLOBALES_DEFAULT: List[Dict[str, str]] = [
    {"id": "binance_pay", "nombre": "Binance Pay"},
    {"id": "airtm", "nombre": "Airtm"},
    {"id": "paypal", "nombre": "PayPal"},
]

CONFIG_PAISES: Dict[str, Dict[str, Any]] = {
    "VE": {
        "codigo": "VE",
        "nombre": "Venezuela",
        "moneda": "VES",
        "moneda_referencia": "USD",
        "simbolo": "Bs.",
        "simbolo_referencia": "$",
        "timezone": "America/Caracas",
        "iva_tasa": 0.16,
        "divisor_iva": 1.16,
        "usa_bcv": True,
        "metodos_pago_locales": [
            {"id": "pago_movil", "nombre": "Pago Móvil"},
            {"id": "transferencia_local", "nombre": "Transferencia Bancaria"},
            {"id": "efectivo_local", "nombre": "Efectivo"},
        ],
        "metodos_pago_globales": list(METODOS_PAGO_GLOBALES_DEFAULT),
    },
    "PE": {
        "codigo": "PE",
        "nombre": "Perú",
        "moneda": "PEN",
        "moneda_referencia": "PEN",
        "simbolo": "S/",
        "simbolo_referencia": "S/",
        "timezone": "America/Lima",
        "iva_tasa": 0.18,
        "divisor_iva": 1.18,
        "usa_bcv": False,
        "metodos_pago_locales": [
            {"id": "yape", "nombre": "Yape"},
            {"id": "plin", "nombre": "Plin"},
            {"id": "transferencia_local", "nombre": "Transferencia Bancaria"},
            {"id": "efectivo_local", "nombre": "Efectivo"},
        ],
        "metodos_pago_globales": list(METODOS_PAGO_GLOBALES_DEFAULT),
    },
    "CO": {
        "codigo": "CO",
        "nombre": "Colombia",
        "moneda": "COP",
        "moneda_referencia": "COP",
        "simbolo": "$",
        "simbolo_referencia": "$",
        "timezone": "America/Bogota",
        "iva_tasa": 0.19,
        "divisor_iva": 1.19,
        "usa_bcv": False,
        "metodos_pago_locales": [
            {"id": "nequi", "nombre": "Nequi"},
            {"id": "daviplata", "nombre": "Daviplata"},
            {"id": "transferencia_local", "nombre": "Transferencia / PSE"},
            {"id": "efectivo_local", "nombre": "Efectivo"},
        ],
        "metodos_pago_globales": list(METODOS_PAGO_GLOBALES_DEFAULT),
    },
    "AR": {
        "codigo": "AR",
        "nombre": "Argentina",
        "moneda": "ARS",
        "moneda_referencia": "ARS",
        "simbolo": "$",
        "simbolo_referencia": "$",
        "timezone": "America/Argentina/Buenos_Aires",
        "iva_tasa": 0.21,
        "divisor_iva": 1.21,
        "usa_bcv": False,
        "metodos_pago_locales": [
            {"id": "transferencia_cbu_cvu", "nombre": "Transferencia CBU / CVU"},
            {"id": "mercado_pago", "nombre": "Mercado Pago"},
            {"id": "efectivo_local", "nombre": "Efectivo"},
        ],
        "metodos_pago_globales": list(METODOS_PAGO_GLOBALES_DEFAULT),
    },
    "CL": {
        "codigo": "CL",
        "nombre": "Chile",
        "moneda": "CLP",
        "moneda_referencia": "CLP",
        "simbolo": "$",
        "simbolo_referencia": "$",
        "timezone": "America/Santiago",
        "iva_tasa": 0.19,
        "divisor_iva": 1.19,
        "usa_bcv": False,
        "metodos_pago_locales": [
            {"id": "transferencia_local", "nombre": "Transferencia Bancaria"},
            {"id": "efectivo_local", "nombre": "Efectivo"},
        ],
        "metodos_pago_globales": list(METODOS_PAGO_GLOBALES_DEFAULT),
    },
    "EC": {
        "codigo": "EC",
        "nombre": "Ecuador",
        "moneda": "USD",
        "moneda_referencia": "USD",
        "simbolo": "$",
        "simbolo_referencia": "$",
        "timezone": "America/Guayaquil",
        "iva_tasa": 0.15,
        "divisor_iva": 1.15,
        "usa_bcv": False,
        "metodos_pago_locales": [
            {"id": "transferencia_local", "nombre": "Transferencia Bancaria"},
            {"id": "efectivo_local", "nombre": "Efectivo"},
        ],
        "metodos_pago_globales": list(METODOS_PAGO_GLOBALES_DEFAULT),
    },
    "PA": {
        "codigo": "PA",
        "nombre": "Panamá",
        "moneda": "USD",
        "moneda_referencia": "USD",
        "simbolo": "$",
        "simbolo_referencia": "$",
        "timezone": "America/Panama",
        "iva_tasa": 0.07,
        "divisor_iva": 1.07,
        "usa_bcv": False,
        "metodos_pago_locales": [
            {"id": "yappy", "nombre": "Yappy"},
            {"id": "transferencia_local", "nombre": "Transferencia Bancaria"},
            {"id": "efectivo_local", "nombre": "Efectivo"},
        ],
        "metodos_pago_globales": list(METODOS_PAGO_GLOBALES_DEFAULT),
    },
    "MX": {
        "codigo": "MX",
        "nombre": "México",
        "moneda": "MXN",
        "moneda_referencia": "MXN",
        "simbolo": "$",
        "simbolo_referencia": "$",
        "timezone": "America/Mexico_City",
        "iva_tasa": 0.16,
        "divisor_iva": 1.16,
        "usa_bcv": False,
        "metodos_pago_locales": [
            {"id": "spei_transferencia", "nombre": "Transferencia SPEI"},
            {"id": "efectivo_local", "nombre": "Efectivo"},
        ],
        "metodos_pago_globales": list(METODOS_PAGO_GLOBALES_DEFAULT),
    },
    "US": {
        "codigo": "US",
        "nombre": "Estados Unidos",
        "moneda": "USD",
        "moneda_referencia": "USD",
        "simbolo": "$",
        "simbolo_referencia": "$",
        "timezone": "America/New_York",
        "iva_tasa": 0.0,
        "divisor_iva": 1.0,
        "usa_bcv": False,
        "metodos_pago_locales": [
            {"id": "zelle_ach", "nombre": "Zelle / Transferencia ACH"},
            {"id": "efectivo_local", "nombre": "Cash / Efectivo"},
        ],
        "metodos_pago_globales": list(METODOS_PAGO_GLOBALES_DEFAULT),
    },
}

DEFAULT_PAIS_CONFIG: Dict[str, Any] = {
    "codigo": "US",
    "nombre": "Internacional",
    "moneda": "USD",
    "moneda_referencia": "USD",
    "simbolo": "$",
    "simbolo_referencia": "$",
    "timezone": "UTC",
    "iva_tasa": 0.0,
    "divisor_iva": 1.0,
    "usa_bcv": False,
    "metodos_pago_locales": [
        {"id": "transferencia_local", "nombre": "Transferencia Bancaria"},
        {"id": "efectivo_local", "nombre": "Efectivo"},
    ],
    "metodos_pago_globales": list(METODOS_PAGO_GLOBALES_DEFAULT),
}

ALIAS_PAISES: Dict[str, str] = {
    "VE": "VE",
    "VEN": "VE",
    "VENEZUELA": "VE",
    "REPUBLICA BOLIVARIANA DE VENEZUELA": "VE",
    "PE": "PE",
    "PER": "PE",
    "PERU": "PE",
    "CO": "CO",
    "COL": "CO",
    "COLOMBIA": "CO",
    "AR": "AR",
    "ARG": "AR",
    "ARGENTINA": "AR",
    "CL": "CL",
    "CHL": "CL",
    "CHILE": "CL",
    "EC": "EC",
    "ECU": "EC",
    "ECUADOR": "EC",
    "PA": "PA",
    "PAN": "PA",
    "PANAMA": "PA",
    "MX": "MX",
    "MEX": "MX",
    "MEXICO": "MX",
    "US": "US",
    "USA": "US",
    "EEUU": "US",
    "ESTADOS UNIDOS": "US",
    "UNITED STATES": "US",
}


def _quitar_acentos(texto: str) -> str:
    normalizado = unicodedata.normalize("NFKD", texto)
    return "".join(ch for ch in normalizado if not unicodedata.combining(ch))


def normalizar_codigo_pais(pais: str | None) -> str:
    if not pais:
        return "VE"
    limpio = _quitar_acentos(str(pais).strip().upper())
    if limpio in CONFIG_PAISES:
        return limpio
    return ALIAS_PAISES.get(limpio, limpio)


def obtener_config_pais(pais: str | None) -> Dict[str, Any]:
    codigo = normalizar_codigo_pais(pais)
    base = CONFIG_PAISES.get(codigo, DEFAULT_PAIS_CONFIG)
    copia = dict(base)
    copia["metodos_pago_locales"] = [dict(m) for m in base.get("metodos_pago_locales", [])]
    copia["metodos_pago_globales"] = [dict(m) for m in base.get("metodos_pago_globales", [])]
    return copia


def es_venezuela(pais: str | None) -> bool:
    return normalizar_codigo_pais(pais) == "VE"


def obtener_divisor_iva(pais: str | None) -> float:
    cfg = obtener_config_pais(pais)
    divisor = float(cfg.get("divisor_iva") or (1.0 + float(cfg.get("iva_tasa") or 0.0)))
    return divisor if divisor > 0 else 1.0