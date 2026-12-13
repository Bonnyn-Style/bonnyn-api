import datetime
import re
from typing import Literal, Optional, List
from pydantic import BaseModel, field_validator, model_validator

try:
    from paises_config import es_venezuela, obtener_config_pais
except ImportError:
    def es_venezuela(pais: str | None) -> bool:
        if not pais:
            return True
        return str(pais).strip().upper() in {"VE", "VENEZUELA", "REPUBLICA BOLIVARIANA DE VENEZUELA"}

    def obtener_config_pais(pais: str | None) -> dict:
        if es_venezuela(pais):
            return {"codigo": "VE", "moneda": "USD", "simbolo": "$", "timezone": "America/Caracas", "usa_bcv": True}
        return {"codigo": "US", "moneda": "USD", "simbolo": "$", "timezone": "America/New_York", "usa_bcv": False}


EstadoCitaLiteral = Literal["pendiente", "confirmada", "completada", "cancelada"]
OpcionCancelacionLiteral = Literal["saldo_favor", "devolucion", "abonar_saldo", "devolver", "ninguna"]

# ==========================================
# LÓGICA DE VALIDACIÓN Y NORMALIZACIÓN DE PAGOS
# ==========================================

METODOS_PAGO_MOVIL_VE = {"pago_movil", "pagomovil", "movil", "pm"}
METODOS_PAGO_INTERNACIONAL = {"internacional", "binance", "binance_pay", "airtm", "paypal", "pasarela", "zelle"}
VALORES_LIBRES_REFERENCIA = {"efectivoensalon", "efectivo", "manual", "manualsocio", "n/a"}


def limpiar_y_validar_referencia(
    ref: str,
    metodo: str = "auto",
    pais: Optional[str] = None,
) -> str:
    if ref is None:
        return "ManualSocio"

    ref_limpia = str(ref).strip()
    if not ref_limpia:
        return ""

    if ref_limpia.lower() in VALORES_LIBRES_REFERENCIA:
        return ref_limpia

    ref_upper = ref_limpia.upper()
    for prefix in ["SUB-", "SUB_", "CITA-", "CITA_"]:
        if ref_upper.startswith(prefix):
            ref_upper = ref_upper[len(prefix):]
            break

    metodo_norm = (metodo or "auto").strip().lower()
    pais_es_ve = es_venezuela(pais) if pais is not None else None

    if metodo_norm in METODOS_PAGO_MOVIL_VE and (pais_es_ve is True or pais_es_ve is None):
        solo_numeros = re.sub(r"\D", "", ref_upper)
        if not re.fullmatch(r"\d{6,8}", solo_numeros):
            raise ValueError(
                "La referencia de Pago Móvil para Venezuela debe contener entre 6 y 8 dígitos numéricos."
            )
        return solo_numeros

    if metodo_norm in METODOS_PAGO_INTERNACIONAL:
        ref_alfa = re.sub(r"[^A-Z0-9._@-]", "", ref_upper)
        if len(ref_alfa) < 6:
            raise ValueError("La referencia de pago internacional debe tener al menos 6 caracteres válidos.")
        return ref_alfa

    ref_local = re.sub(r"[^A-Z0-9._-]", "", ref_upper)
    if len(ref_local) < 4:
        raise ValueError("La referencia o comprobante de pago debe tener al menos 4 caracteres válidos.")
    return ref_local


# ==========================================
# ESQUEMAS DE AUTENTICACIÓN Y NEGOCIO
# ==========================================

class ProfesionalRegistro(BaseModel):
    nombre_negocio: str
    slug: str
    email: str
    password: str
    telefono_whatsapp: str
    direccion: Optional[str] = ""

    # Datos del responsable, contacto de tienda, especialidad, modalidad, anticipo y vitrina
    nombre_responsable: Optional[str] = ""
    apellido_responsable: Optional[str] = ""
    cedula_rif_responsable: Optional[str] = ""
    telefono_contacto_tienda: Optional[str] = ""
    especialidad_id: Optional[int] = None
    especialidad: Optional[str] = ""
    modalidad_atencion: Optional[str] = "local"
    politica_anticipo: Optional[str] = "50"
    red_social_principal: Optional[str] = ""
    eslogan_corto: Optional[str] = ""

    pais: Optional[str] = None
    moneda: Optional[str] = None
    simbolo_moneda: Optional[str] = None
    country: Optional[str] = "VE"
    currency: Optional[str] = "USD"
    currency_symbol: Optional[str] = "$"
    language: Optional[str] = "es"
    timezone: Optional[str] = "America/Caracas"
    banco: Optional[str] = "N/A"
    cedula_rif: Optional[str] = "N/A"
    telefono_pago_movil: Optional[str] = "N/A"
    metodo_pago_nacional_tipo: Optional[str] = ""
    banco_local: Optional[str] = ""
    numero_cuenta_local: Optional[str] = ""
    titular_cuenta_local: Optional[str] = ""
    documento_titular_local: Optional[str] = ""
    telefono_pago_local: Optional[str] = ""
    binance_pay_id: Optional[str] = ""
    airtm_correo: Optional[str] = ""
    paypal_correo: Optional[str] = ""
    mostrar_pagos_internacionales: Optional[bool] = True
    latitud: Optional[float] = 10.4534
    longitud: Optional[float] = -64.1705

    @field_validator("password")
    @classmethod
    def validar_longitud_password(cls, v: str) -> str:
        if v is None or len(v) < 9:
            raise ValueError("La contraseña debe tener al menos 9 caracteres.")
        return v

    @model_validator(mode="after")
    def normalizar_defaults_pais(self) -> "ProfesionalRegistro":
        pais_efectivo = self.pais or self.country or "VE"
        cfg = obtener_config_pais(pais_efectivo)
        if not self.pais:
            self.pais = cfg["codigo"]
        if not self.country:
            self.country = cfg["codigo"]
        if not self.moneda:
            self.moneda = self.currency or cfg["moneda"]
        if not self.currency:
            self.currency = self.moneda
        if not self.simbolo_moneda:
            self.simbolo_moneda = self.currency_symbol or cfg["simbolo"]
        if not self.currency_symbol:
            self.currency_symbol = self.simbolo_moneda
        if not self.timezone:
            self.timezone = cfg["timezone"]
        return self


class ProfesionalLogin(BaseModel):
    correo: str
    password: str


class ProfesionalUpdate(BaseModel):
    nombre_negocio: str
    telefono_whatsapp: str
    direccion: Optional[str] = ""
    banco: Optional[str] = ""
    cedula_rif: str = ""
    telefono_pago_movil: str = ""
    latitud: Optional[float] = 10.4534
    longitud: Optional[float] = -64.1705
    pais: Optional[str] = "VE"
    moneda: Optional[str] = "USD"
    simbolo_moneda: Optional[str] = None
    timezone: Optional[str] = "America/Caracas"
    metodo_pago_nacional_tipo: Optional[str] = ""
    banco_local: Optional[str] = ""
    numero_cuenta_local: Optional[str] = ""
    titular_cuenta_local: Optional[str] = ""
    documento_titular_local: Optional[str] = ""
    telefono_pago_local: Optional[str] = ""
    binance_pay_id: Optional[str] = ""
    airtm_correo: Optional[str] = ""
    paypal_correo: Optional[str] = ""
    mostrar_pagos_internacionales: Optional[bool] = True


class SolicitarRecuperacionSchema(BaseModel):
    correo: str


class VerificarRecuperacionSchema(BaseModel):
    correo: str
    codigo: str
    nueva_password: str


# ==========================================
# SERVICIOS, PERSONAL, HORARIOS Y BLOQUEOS
# ==========================================

class ServicioCreate(BaseModel):
    profesional_id: int
    categoria_id: int
    nombre: str
    duracion_minutos: int
    precio_usd: float

    @field_validator("precio_usd")
    @classmethod
    def validar_precio_no_negativo(cls, v: float) -> float:
        if v < 0:
            raise ValueError("El precio del servicio no puede ser negativo.")
        return float(v)


class ServicioUpdate(BaseModel):
    profesional_id: Optional[int] = None
    categoria_id: int
    nombre_categoria: Optional[str] = None
    nombre: str
    duracion_minutos: int
    precio_usd: float

    @field_validator("precio_usd")
    @classmethod
    def validar_precio_no_negativo(cls, v: float) -> float:
        if v < 0:
            raise ValueError("El precio del servicio no puede ser negativo.")
        return float(v)


class PersonalCreate(BaseModel):
    profesional_id: int
    nombre: str
    especialidad: Optional[str] = ""
    comision_porcentaje: float = 50.0
    especialidad_ids: Optional[List[int]] = []
    especialidades_ids: Optional[List[int]] = []
    categoria_ids: Optional[List[int]] = []


class HorarioItem(BaseModel):
    dia_semana: str
    hora_apertura: str
    hora_cierre_manana: str
    hora_apertura_tarde: str
    hora_cierre: str
    activo: bool


class HorariosUpdate(BaseModel):
    horarios: List[HorarioItem]


class DiaBloqueadoCreate(BaseModel):
    profesional_id: int
    personal_id: Optional[int] = None
    fecha: str
    motivo: Optional[str] = "Falta / Reposo / Vacaciones"
    aplicar_multa: Optional[bool] = False
    monto_multa: Optional[float] = 0.0


# ==========================================
# CITAS, PAGOS Y SUSCRIPCIONES
# ==========================================

class CitaCreate(BaseModel):
    profesional_id: int
    servicio_id: int
    personal_id: Optional[int] = None
    nombre_clienta: str
    whatsapp_clienta: str
    fecha_hora_inicio_str: str
    referencia_pago_movil: str
    monto_pagado: float
    tasa_bcv_actual: float = 0.0
    modalidad_pago: Optional[str] = "completo"
    tipo_pago: Optional[str] = "auto"
    pais: Optional[str] = None

    @field_validator("monto_pagado")
    @classmethod
    def validar_monto_pagado(cls, v: float) -> float:
        if v < 0:
            raise ValueError("El monto pagado no puede ser un valor negativo.")
        return float(v)

    @model_validator(mode="after")
    def validar_referencia_por_contexto(self) -> "CitaCreate":
        self.referencia_pago_movil = limpiar_y_validar_referencia(
            self.referencia_pago_movil,
            metodo=self.tipo_pago or "auto",
            pais=self.pais,
        )
        return self


class CitaSocioManualSchema(BaseModel):
    profesional_id: int
    servicio_id: int
    personal_id: int
    nombre_clienta: str
    whatsapp_clienta: str
    referencia_pago_movil: str = "ManualSocio"
    monto_pagado: float = 0.0
    tipo_pago: str = "pago_movil"
    fecha_hora_inicio_str: str
    usar_saldo_favor: bool = True


class CitaReprogramar(BaseModel):
    nueva_fecha_hora_str: str
    personal_id: Optional[int] = None


ReprogramarCitaSchema = CitaReprogramar


class EstadoCitaSchema(BaseModel):
    estado: EstadoCitaLiteral
    opcion_cancelacion: Optional[OpcionCancelacionLiteral] = None
    accion_cancelacion: Optional[OpcionCancelacionLiteral] = None
    motivo: Optional[str] = None


class LiquidarCitaSchema(BaseModel):
    referencia_segundo_pago: Optional[str] = "EfectivoEnSalon"
    metodo_pago: Optional[str] = "efectivo"


class PagoSuscripcionReport(BaseModel):
    profesional_id: int
    nuevo_plan: str
    monto_usd: float
    referencia_pago: str
    tipo_pago: Optional[str] = "auto"
    pais: Optional[str] = None

    @model_validator(mode="after")
    def validar_referencia_suscripcion_por_contexto(self) -> "PagoSuscripcionReport":
        self.referencia_pago = limpiar_y_validar_referencia(
            self.referencia_pago,
            metodo=self.tipo_pago or "auto",
            pais=self.pais,
        )
        return self


class WebhookPagoInput(BaseModel):
    referencia: str
    monto_usd: float
    banco_emisor: str = "N/A"
    tipo: str = "auto"
    profesional_id: Optional[int] = None


# ==========================================
# FICHAS CLÍNICAS, CONTABILIDAD, INVENTARIO Y SUPER ADMIN
# ==========================================

class NotaClinicaSchema(BaseModel):
    profesional_id: int
    whatsapp_clienta: str
    nombre_clienta: str
    diagnostico_notas: str


class GastoLogisticaCreate(BaseModel):
    profesional_id: int
    monto_usd: float
    detalle: str
    categoria: str = "Insumos"


class ProductoInsumoCreate(BaseModel):
    profesional_id: int
    nombre: str
    stock_actual: float = 0.0
    stock_minimo: float = 5.0
    precio_venta: float = 0.0
    costo: float = 0.0


class ServicioInsumoRelacionCreate(BaseModel):
    servicio_id: int
    producto_id: int
    cantidad_consumida: float


class VentaDirectaSchema(BaseModel):
    profesional_id: Optional[int] = None
    producto_id: int
    cantidad: float


class ConfiguracionPagoUpdate(BaseModel):
    banco: Optional[str] = None
    cedula_rif: Optional[str] = None
    telefono: Optional[str] = None
    binance_pay_id: Optional[str] = None
    airtm_correo: Optional[str] = None
    paypal_correo: Optional[str] = None


class VersionSchema(BaseModel):
    version: str


class MantenimientoSchema(BaseModel):
    activo: bool