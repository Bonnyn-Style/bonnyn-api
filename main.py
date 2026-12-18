# ==========================================
# ARCHIVO COMPLETO: main.py (Bonnyn) - Versión 14.30.14 (Blindaje Multi-Tenant + CORS + Cookies Adaptativas)
# ==========================================
from fastapi import FastAPI, Depends, HTTPException, Request, Response, status, UploadFile, File, Form, Cookie, BackgroundTasks, Query
from fastapi.responses import HTMLResponse, StreamingResponse, FileResponse, RedirectResponse, JSONResponse
from fastapi.templating import Jinja2Templates
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from sqlalchemy import text, func
import models
from database import engine, get_db, SessionLocal
import schemas
try:
    from paises_config import (
        CONFIG_PAISES,
        DEFAULT_PAIS_CONFIG,
        ALIAS_PAISES,
        normalizar_codigo_pais,
        es_venezuela as _es_venezuela_cfg,
        obtener_config_pais,
        obtener_divisor_iva,
    )
except ImportError:
    CONFIG_PAISES = {
        "VE": {"moneda": "VES", "simbolo": "Bs.", "timezone": "America/Caracas", "iva_tasa": 0.16, "divisor_iva": 1.16},
        "PE": {"moneda": "PEN", "simbolo": "S/", "timezone": "America/Lima", "iva_tasa": 0.18, "divisor_iva": 1.18},
        "CO": {"moneda": "COP", "simbolo": "$", "timezone": "America/Bogota", "iva_tasa": 0.19, "divisor_iva": 1.19},
        "AR": {"moneda": "ARS", "simbolo": "$", "timezone": "America/Argentina/Buenos_Aires", "iva_tasa": 0.21, "divisor_iva": 1.21},
        "CL": {"moneda": "CLP", "simbolo": "$", "timezone": "America/Santiago", "iva_tasa": 0.19, "divisor_iva": 1.19},
        "EC": {"moneda": "USD", "simbolo": "$", "timezone": "America/Guayaquil", "iva_tasa": 0.15, "divisor_iva": 1.15},
        "PA": {"moneda": "USD", "simbolo": "$", "timezone": "America/Panama", "iva_tasa": 0.07, "divisor_iva": 1.07},
        "MX": {"moneda": "MXN", "simbolo": "$", "timezone": "America/Mexico_City", "iva_tasa": 0.16, "divisor_iva": 1.16},
        "US": {"moneda": "USD", "simbolo": "$", "timezone": "America/New_York", "iva_tasa": 0.0, "divisor_iva": 1.0},
    }
    DEFAULT_PAIS_CONFIG = {"moneda": "USD", "simbolo": "$", "timezone": "UTC", "iva_tasa": 0.0, "divisor_iva": 1.0}
    ALIAS_PAISES = {"PERU": "PE", "PER": "PE", "VENEZUELA": "VE", "VEN": "VE", "USA": "US", "EEUU": "US"}

    def normalizar_codigo_pais(pais: str | None) -> str:
        code = str(pais or "VE").strip().upper()
        return ALIAS_PAISES.get(code, code)

    def _es_venezuela_cfg(pais: str | None) -> bool:
        return normalizar_codigo_pais(pais) == "VE"

    def obtener_config_pais(pais: str | None) -> dict:
        code = normalizar_codigo_pais(pais)
        base = dict(CONFIG_PAISES.get(code, DEFAULT_PAIS_CONFIG))
        base.setdefault("divisor_iva", 1.0)
        return base

    def obtener_divisor_iva(pais: str | None) -> float:
        cfg = obtener_config_pais(pais)
        return float(cfg.get("divisor_iva") or 1.0)
def resolver_moneda_profesional(prof) -> tuple[str, str]:
    pais_code = normalizar_codigo_pais(getattr(prof, "pais", None))
    cfg = obtener_config_pais(pais_code)
    moneda_db = str(getattr(prof, "moneda", "") or "").strip().upper()
    simbolo_db = str(getattr(prof, "simbolo_moneda", "") or "").strip()

    moneda_final = moneda_db or cfg.get("moneda", "USD")
    if pais_code == "PE" or moneda_final == "PEN":
        simbolo_final = "S/" if (not simbolo_db or simbolo_db == "$") else simbolo_db
        moneda_final = "PEN"
    elif simbolo_db:
        simbolo_final = simbolo_db
    else:
        simbolo_final = cfg.get("simbolo", "$")

    return moneda_final, simbolo_final
import datetime
import io
import httpx
import requests
import os
import html
import jwt
import threading
import time
import random
import smtplib
import logging
import pytz
import json
import csv
import pandas as pd
import re
import unicodedata
import math

# Openpyxl para generación de hojas de cálculo profesionales
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter

# ReportLab para generación de PDFs profesionales
from reportlab.lib.pagesizes import letter, landscape
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib import colors

from typing import Optional, Literal
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from email.mime.base import MIMEBase
from email import encoders
from pydantic import BaseModel
from passlib.context import CryptContext
from PIL import Image
from dotenv import load_dotenv
from contextlib import asynccontextmanager
from starlette.status import HTTP_413_CONTENT_TOO_LARGE

# Importaciones para Rate Limiting (SlowAPI)
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded

# Cargar variables de entorno desde el archivo .env
load_dotenv()

# ==========================================
# CONFIGURACIÓN DE LOGS Y BASE DE DATOS
# ==========================================
logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
logger = logging.getLogger("BonnynApp")

# Los PRAGMA de SQLite se gestionan centralizadamente en database.py para el engine activo
models.Base.metadata.create_all(bind=engine)

def asegurar_columna_perfil_publico(engine):
    with engine.begin() as conn:
        dialect = conn.dialect.name
        if dialect == "sqlite":
            cols = [row[1] for row in conn.execute(text("PRAGMA table_info(profesionales)"))]
            if "perfil_publico_json" not in cols:
                conn.execute(text("ALTER TABLE profesionales ADD COLUMN perfil_publico_json TEXT DEFAULT '{}'"))
        else:
            conn.execute(text(
                "ALTER TABLE profesionales ADD COLUMN IF NOT EXISTS perfil_publico_json TEXT DEFAULT '{}'"
            ))

asegurar_columna_perfil_publico(engine)

def asegurar_columnas_calificacion_citas(engine):
    with engine.begin() as conn:
        dialect = conn.dialect.name
        if dialect == "sqlite":
            cols = [row[1] for row in conn.execute(text("PRAGMA table_info(citas)"))]
            if "calificacion" not in cols:
                conn.execute(text("ALTER TABLE citas ADD COLUMN calificacion INTEGER"))
            if "comentario_calificacion" not in cols:
                conn.execute(text("ALTER TABLE citas ADD COLUMN comentario_calificacion TEXT"))
            if "calificada_at" not in cols:
                conn.execute(text("ALTER TABLE citas ADD COLUMN calificada_at DATETIME"))
        else:
            conn.execute(text("ALTER TABLE citas ADD COLUMN IF NOT EXISTS calificacion INTEGER"))
            conn.execute(text("ALTER TABLE citas ADD COLUMN IF NOT EXISTS comentario_calificacion TEXT"))
            conn.execute(text("ALTER TABLE citas ADD COLUMN IF NOT EXISTS calificada_at TIMESTAMP"))

asegurar_columnas_calificacion_citas(engine)

def asegurar_columnas_registro_y_perfil(engine):
    columnas_profesionales_sqlite = {
        "nombre_responsable": "VARCHAR(120)",
        "apellido_responsable": "VARCHAR(120)",
        "cedula_rif_responsable": "VARCHAR(40)",
        "telefono_contacto_tienda": "VARCHAR(40)",
        "especialidad_id": "INTEGER",
        "especialidad": "VARCHAR(120)",
        "modalidad_atencion": "VARCHAR(30) DEFAULT 'local'",
        "politica_anticipo": "VARCHAR(40) DEFAULT '50'",
        "red_social_principal": "VARCHAR(255)",
        "eslogan_corto": "VARCHAR(200)",
    }
    columnas_profesionales_pg = {
        "nombre_responsable": "VARCHAR(120)",
        "apellido_responsable": "VARCHAR(120)",
        "cedula_rif_responsable": "VARCHAR(40)",
        "telefono_contacto_tienda": "VARCHAR(40)",
        "especialidad_id": "INTEGER REFERENCES categorias_servicio(id)",
        "especialidad": "VARCHAR(120)",
        "modalidad_atencion": "VARCHAR(30) DEFAULT 'local'",
        "politica_anticipo": "VARCHAR(40) DEFAULT '50'",
        "red_social_principal": "VARCHAR(255)",
        "eslogan_corto": "VARCHAR(200)",
    }
    columnas_personal_sqlite = {
        "especialidad_id": "INTEGER",
    }
    columnas_personal_pg = {
        "especialidad_id": "INTEGER",
    }

    with engine.begin() as conn:
        dialect = conn.dialect.name
        if dialect == "sqlite":
            cols_prof = [row[1] for row in conn.execute(text("PRAGMA table_info(profesionales)"))]
            for col_name, col_def in columnas_profesionales_sqlite.items():
                if col_name not in cols_prof:
                    conn.execute(text(f"ALTER TABLE profesionales ADD COLUMN {col_name} {col_def}"))

            cols_pers = [row[1] for row in conn.execute(text("PRAGMA table_info(personal)"))]
            for col_name, col_def in columnas_personal_sqlite.items():
                if col_name not in cols_pers:
                    conn.execute(text(f"ALTER TABLE personal ADD COLUMN {col_name} {col_def}"))
        else:
            for col_name, col_def in columnas_profesionales_pg.items():
                conn.execute(text(f"ALTER TABLE profesionales ADD COLUMN IF NOT EXISTS {col_name} {col_def}"))
            for col_name, col_def in columnas_personal_pg.items():
                conn.execute(text(f"ALTER TABLE personal ADD COLUMN IF NOT EXISTS {col_name} {col_def}"))


asegurar_columnas_registro_y_perfil(engine)

# 🛡️ CONFIGURACIÓN DE RATE LIMITING POR IP
limiter = Limiter(key_func=get_remote_address)

PALETAS_VITRINA_BONNYN = {
    "esmeralda_noir": {
        "nombre": "Esmeralda Noir (Estilo Urbano)",
        "modo": "dark",
        "bg": "#0f1115",
        "surface": "#181b20",
        "text": "#f8fafc",
        "muted": "#94a3b8",
        "acento": "#4ade80",
        "acento_texto": "#062814",
    },
    "fucsia_bonnyn": {
        "nombre": "Rosa Bonnyn Glam",
        "modo": "light",
        "bg": "#fff7fa",
        "surface": "#ffffff",
        "text": "#0f172a",
        "muted": "#64748b",
        "acento": "#e11d48",
        "acento_texto": "#ffffff",
    },
    "oro_barberia": {
        "nombre": "Oro & Carbón VIP",
        "modo": "dark",
        "bg": "#111111",
        "surface": "#1c1c1f",
        "text": "#fafafa",
        "muted": "#a1a1aa",
        "acento": "#f59e0b",
        "acento_texto": "#18181b",
    },
    "cian_neon": {
        "nombre": "Cian Eléctrico Studio",
        "modo": "dark",
        "bg": "#0b1017",
        "surface": "#131c28",
        "text": "#f1f5f9",
        "muted": "#94a3b8",
        "acento": "#22d3ee",
        "acento_texto": "#04222b",
    },
    "lavanda_spa": {
        "nombre": "Lavanda & Mármol Spa",
        "modo": "light",
        "bg": "#faf8ff",
        "surface": "#ffffff",
        "text": "#1e1b4b",
        "muted": "#6b7280",
        "acento": "#7c3aed",
        "acento_texto": "#ffffff",
    },
    "coral_fresh": {
        "nombre": "Coral Fresco Clean",
        "modo": "light",
        "bg": "#fffaf8",
        "surface": "#ffffff",
        "text": "#1c1917",
        "muted": "#78716c",
        "acento": "#ea580c",
        "acento_texto": "#ffffff",
    },
}

PLANES_VITRINA_HABILITADOS = {"profesional", "elite"}


def tiene_vitrina_activa(prof: models.Profesional) -> bool:
    plan_actual = (getattr(prof, "plan", None) or "gratuito").strip().lower()
    estado_actual = (getattr(prof, "estado_cuenta", None) or "activo").strip().lower()
    return plan_actual in PLANES_VITRINA_HABILITADOS and estado_actual == "activo"


def construir_vitrina_config(prof: models.Profesional) -> dict:
    raw = getattr(prof, "perfil_publico_json", None) or "{}"
    try:
        data = json.loads(raw) if isinstance(raw, str) else (raw or {})
        if not isinstance(data, dict):
            data = {}
    except Exception:
        data = {}

    paleta_id = str(data.get("paleta_id") or "esmeralda_noir")
    paleta = dict(PALETAS_VITRINA_BONNYN.get(paleta_id, PALETAS_VITRINA_BONNYN["esmeralda_noir"]))

    galeria = data.get("galeria_urls") if isinstance(data.get("galeria_urls"), list) else []
    galeria_limpia = [str(u).strip() for u in galeria if isinstance(u, str) and u.strip()][:6]

    resenas = data.get("resenas") if isinstance(data.get("resenas"), list) else []
    resenas_limpias = []
    for r in resenas[:4]:
        if isinstance(r, dict) and str(r.get("texto") or "").strip():
            resenas_limpias.append({
                "autor": str(r.get("autor") or "Cliente Verificado").strip()[:80],
                "texto": str(r.get("texto") or "").strip()[:280],
                "estrellas": max(1, min(5, int(r.get("estrellas") or 5))),
            })

    return {
        "paleta_id": paleta_id if paleta_id in PALETAS_VITRINA_BONNYN else "esmeralda_noir",
        "paleta": paleta,
        "eslogan_titulo": str(data.get("eslogan_titulo") or "TU ESTILO. TU MOMENTO. TU SELLO.").strip()[:120],
        "eslogan_subtitulo": str(data.get("eslogan_subtitulo") or "Reserva tu turno en segundos y vive la experiencia.").strip()[:180],
        "sobre_nosotros": str(data.get("sobre_nosotros") or "").strip()[:700],
        "foto_portada_url": str(data.get("foto_portada_url") or "").strip()[:300],
        "galeria_urls": galeria_limpia,
        "instagram_url": str(data.get("instagram_url") or "").strip()[:250],
        "resenas": resenas_limpias,
        "mostrar_vitrina_inicio": bool(data.get("mostrar_vitrina_inicio", True)),
    }


class VitrinaUpdatePayload(BaseModel):
    paleta_id: str = "esmeralda_noir"
    eslogan_titulo: str = "TU ESTILO. TU MOMENTO. TU SELLO."
    eslogan_subtitulo: str = "Reserva tu turno en segundos y vive la experiencia."
    sobre_nosotros: str = ""
    foto_portada_url: str = ""
    galeria_urls: list[str] = []
    instagram_url: str = ""
    resenas: list[dict] = []
    mostrar_vitrina_inicio: bool = True

class CalificarCitaSchema(BaseModel):
    puntuacion: int  # 1 a 5 estrellas
    comentario: str | None = None

# 🚀 GESTIÓN DE HILOS Y CICLO DE VIDA (LIFESPAN) CON SESIONES AISLADAS
# ==========================================
# GESTIÓN DE HILOS Y CICLO DE VIDA (LIFESPAN)
# ==========================================
stop_event = threading.Event()
hilos_fondo: list[threading.Thread] = []


@asynccontextmanager
async def lifespan(app: FastAPI):
    crear_datos_iniciales()

    stop_event.clear()
    hilos_fondo.clear()

    t_bcv = threading.Thread(target=tarea_sondeo_bcv, name="bonnyn-bcv-worker", daemon=True)
    t_wsp = threading.Thread(target=background_whatsapp_reminder_loop, name="bonnyn-wsp-worker", daemon=True)

    t_bcv.start()
    t_wsp.start()
    hilos_fondo.extend([t_bcv, t_wsp])

    logger.info("🟢 [Bonnyn] Hilos en segundo plano (WhatsApp y BCV) iniciados correctamente.")
    try:
        yield
    finally:
        logger.info("🔴 [Bonnyn] Servidor apagándose, deteniendo hilos en segundo plano...")
        stop_event.set()
        for t in hilos_fondo:
            t.join(timeout=2.0)
        hilos_fondo.clear()
        logger.info("⚫ [Bonnyn] Hilos detenidos limpiamente.")

app = FastAPI(
    title="Bonnyn - SaaS de Citas, Finanzas & B2B",
    version="14.30.14",
    lifespan=lifespan,
)

# 🛡️ CORS EXPLÍCITO CON CREDENCIALES (NUNCA "*" CON allow_credentials=True)
ALLOWED_ORIGINS = [
    origin.strip()
    for origin in os.getenv(
        "ALLOWED_ORIGINS",
        "https://bonnyn.com,http://localhost:8000,http://127.0.0.1:8000"
    ).split(",")
    if origin.strip() and origin.strip() != "*"
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)


def _cookie_secure(request: Request) -> bool:
    """
    Determina si la cookie debe llevar Secure=True.
    - Si COOKIE_SECURE está definida en .env ('true'/'false'), respeta esa configuración.
    - En caso contrario, usa True cuando la petición llega por HTTPS (directo o vía proxy X-Forwarded-Proto)
      y False en HTTP local (http://127.0.0.1 / http://localhost) para no perder la cookie en pruebas locales.
    """
    env_flag = os.getenv("COOKIE_SECURE", "").strip().lower()
    if env_flag in ("true", "1", "yes"):
        return True
    if env_flag in ("false", "0", "no"):
        return False
    proto = (request.headers.get("x-forwarded-proto") or request.url.scheme or "").lower()
    return proto == "https"


# Registrar el limitador y su manejador de excepciones (HTTP 429 Too Many Requests)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

# 🛡️ PROTECCIÓN CONTRA ATAQUES DOS / LÍMITE DE SUBIDA (5 MB)
MAX_UPLOAD_SIZE = 5 * 1024 * 1024

@app.middleware("http")
async def limit_upload_size(request: Request, call_next):
    content_length = request.headers.get("content-length")
    if content_length:
        try:
            if int(content_length) > MAX_UPLOAD_SIZE:
                return JSONResponse(
                    status_code=HTTP_413_CONTENT_TOO_LARGE,
                    content={"detail": "Archivo demasiado grande (límite máximo permitido: 5 MB)."},
                )
        except ValueError:
            pass
    return await call_next(request)

# BLINDAJE DE SEGURIDAD: Eliminación de fallbacks inseguros en secretos críticos
SECRET_KEY = os.getenv("SECRET_KEY")
if not SECRET_KEY:
    raise RuntimeError("⚠️ ERROR CRÍTICO: La variable de entorno SECRET_KEY no está configurada. El servidor no puede iniciar por motivos de seguridad.")
ALGORITHM = "HS256"

# CREDENCIALES EXCLUSIVAS DE SUPER ADMIN (VARIABLES DE ENTORNO ESTRICTAS)
SUPER_ADMIN_EMAIL = os.getenv("SUPER_ADMIN_EMAIL", "admin@bonnyn.com").strip()

SUPER_ADMIN_PASSWORD = os.getenv("SUPER_ADMIN_PASSWORD")
if not SUPER_ADMIN_PASSWORD:
    raise RuntimeError("⚠️ ERROR CRÍTICO: La variable de entorno SUPER_ADMIN_PASSWORD no está configurada.")

MASTER_TOKEN_SECRET = os.getenv("MASTER_TOKEN_SECRET")
if not MASTER_TOKEN_SECRET:
    raise RuntimeError("⚠️ ERROR CRÍTICO: La variable de entorno MASTER_TOKEN_SECRET no está configurada.")

# BLINDAJE DE SEGURIDAD: Credenciales de WhatsApp obligatorias por entorno
WHATSAPP_TOKEN = os.getenv("WHATSAPP_TOKEN")
if not WHATSAPP_TOKEN:
    raise RuntimeError("⚠️ ERROR CRÍTICO: La variable de entorno WHATSAPP_TOKEN no está configurada.")

PHONE_NUMBER_ID = os.getenv("PHONE_NUMBER_ID")
if not PHONE_NUMBER_ID:
    raise RuntimeError("⚠️ ERROR CRÍTICO: La variable de entorno PHONE_NUMBER_ID no está configurada.")

# BLINDAJE DE SEGURIDAD #2 y #3: Credenciales SMTP estrictas desde variables de entorno (sin hardcodeo)
SMTP_HOST = os.getenv("SMTP_HOST", "smtp.gmail.com")
SMTP_PORT = int(os.getenv("SMTP_PORT", 587))
SMTP_USER = os.getenv("SMTP_USER")
if not SMTP_USER:
    raise RuntimeError("⚠️ ERROR CRÍTICO: La variable de entorno SMTP_USER no está configurada.")
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD")
if not SMTP_PASSWORD:
    raise RuntimeError("⚠️ ERROR CRÍTICO: La variable de entorno SMTP_PASSWORD no está configurada.")
SENDER_EMAIL = os.getenv("SENDER_EMAIL", SMTP_USER)
RECEPTOR_RESPALDO = os.getenv("RECEPTOR_RESPALDO", "bonnynsoporte@gmail.com")

# Carpeta estática para logos e imágenes públicas optimizadas
OS_UPLOAD_DIR = "static/logos"
os.makedirs(OS_UPLOAD_DIR, exist_ok=True)
app.mount("/static", StaticFiles(directory="static"), name="static")


# ==========================================
# HELPER: ZONAS HORARIAS, AUTENTICACIÓN Y RESPALDO DB
# ==========================================

def get_salon_now(timezone_str: str = "America/Caracas") -> datetime.datetime:
    """Retorna la fecha y hora actual según la zona horaria del salón."""
    try:
        tz = pytz.timezone(timezone_str)
        return datetime.datetime.now(tz)
    except Exception:
        tz = pytz.timezone("America/Caracas")
        return datetime.datetime.now(tz)

def _ahora_en_zona_naive(tz_str: str | None) -> datetime.datetime:
    """Devuelve la hora actual en la zona del salón como datetime naive para comparar con columnas DB."""
    ahora_tz = get_salon_now(tz_str or "America/Caracas")
    return ahora_tz.replace(tzinfo=None)

def remove_old_logo(logo_url: str):
    """Elimina el archivo físico de un logo anterior si existe en el disco."""
    if logo_url and logo_url.startswith("/static/logos/"):
        filename = logo_url.replace("/static/logos/", "")
        file_path = os.path.join(OS_UPLOAD_DIR, filename)
        if os.path.exists(file_path):
            try:
                os.remove(file_path)
                logger.info(f"Logo antiguo eliminado: {file_path}")
            except Exception as e:
                logger.error(f"Error al eliminar logo antiguo {file_path}: {e}")


# 🛡️ BLINDAJE CRÍTICO #1, #3 y #4: Dependencia estricta de Autenticación, Autorización y Aislamiento Multi-Tenant (IDOR)
def get_current_profesional(request: Request, db: Session = Depends(get_db)) -> models.Profesional:
    token = request.cookies.get("access_token")
    if not token:
        auth_header = request.headers.get("Authorization")
        if auth_header and auth_header.startswith("Bearer "):
            token = auth_header.split(" ")[1]
    
    if not token:
        raise HTTPException(status_code=401, detail="⚠️ Acceso no autorizado. Inicie sesión en su panel de socio.")
    
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        sub = payload.get("sub")
        if sub is None:
            raise HTTPException(status_code=401, detail="⚠️ Token sin identificador de socio.")
        prof_id = int(sub)
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="⚠️ Su sesión ha expirado. Por favor, vuelva a iniciar sesión.")
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=401, detail="⚠️ Sesión inválida o corrupta. Por favor, vuelva a iniciar sesión.")
    
    prof = db.query(models.Profesional).filter(models.Profesional.id == prof_id).first()
    if not prof or (prof.estado_cuenta or "").lower() == "baneado":
        raise HTTPException(status_code=403, detail="⚠️ Cuenta de socio no encontrada, suspendida o inactiva.")
    
    return prof


def verificar_propiedad_socio(profesional_id: int, prof: models.Profesional):
    """Garantiza aislamiento estricto por socio evitando fugas o cruces entre salones (IDOR)."""
    if prof.id != profesional_id:
        raise HTTPException(
            status_code=403,
            detail="⚠️ Acceso denegado: No tiene autorización para acceder o modificar información de otro socio."
        )


def _parsear_fecha_hora_reprogramacion(fecha_str: str) -> datetime.datetime:
    """Parsea formatos estándar de fecha y hora enviados desde el panel al reprogramar una cita."""
    if not fecha_str or not str(fecha_str).strip():
        raise HTTPException(status_code=400, detail="⚠️ Debe indicar la nueva fecha y hora para reprogramar.")
    f_limpia = str(fecha_str).strip()
    formatos = [
        "%Y-%m-%d %H:%M",
        "%Y-%m-%dT%H:%M",
        "%Y-%m-%d %H:%M:%S",
        "%d/%m/%Y %H:%M",
        "%d/%m/%Y %I:%M %p",
        "%m/%d/%Y %H:%M",
        "%m/%d/%Y %I:%M %p",
    ]
    for fmt in formatos:
        try:
            return datetime.datetime.strptime(f_limpia, fmt)
        except ValueError:
            continue
    raise HTTPException(
        status_code=400,
        detail=f"⚠️ Formato de fecha y hora inválido ('{fecha_str}'). Use YYYY-MM-DD HH:MM."
    )

# ==========================================
# GESTIÓN DE ESTADO GLOBAL DE PLATAFORMA
# ==========================================
CONFIG_ESTADO_PATH = "estado_plataforma.json"

def obtener_estado_plataforma():
    if not os.path.exists(CONFIG_ESTADO_PATH):
        return {"version": "v14.30.14", "modo_mantenimiento": False, "build_timestamp": int(time.time())}
    try:
        with open(CONFIG_ESTADO_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {"version": "v14.30.14", "modo_mantenimiento": False, "build_timestamp": int(time.time())}

def guardar_estado_plataforma(datos):
    try:
        with open(CONFIG_ESTADO_PATH, "w", encoding="utf-8") as f:
            json.dump(datos, f, indent=4)
    except Exception as e:
        logger.error(f"Error al guardar estado de plataforma: {e}")


@app.middleware("http")
async def agregar_encabezados_seguridad(request: Request, call_next):
    response: Response = await call_next(request)
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-XSS-Protection"] = "1; mode=block"
    if _cookie_secure(request):
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    return response


@app.middleware("http")
async def verificar_modo_mantenimiento(request: Request, call_next):
    rutas_exentas = ["/super-admin", "/super_admin", "/api/super-admin", "/static", "/favicon.ico", "/login"]
    if not any(request.url.path.startswith(ruta) for ruta in rutas_exentas):
        estado = obtener_estado_plataforma()
        if estado.get("modo_mantenimiento", False):
            if request.url.path.startswith("/api/"):
                return JSONResponse(
                    status_code=503,
                    content={"detail": "⚠️ Plataforma en mantenimiento temporal por actualización ejecutiva."},
                )
    return await call_next(request)


templates = Jinja2Templates(directory="templates")
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
TASA_FILE = "tasa_segura_bcv.txt"

CACHE_TASA_MEMORIA = {
    "valor": 889.26,
    "ultima_actualizacion": None
}

def sanitizar_texto(texto: str) -> str:
    if not texto:
        return ""
    return html.escape(str(texto).strip())

import unicodedata

ORDEN_DIAS_SEMANA = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"]

def normalizar_dia_semana(dia: str) -> str:
    if not dia:
        return ""
    limpio = unicodedata.normalize("NFKD", str(dia).strip().lower())
    sin_tildes = "".join(ch for ch in limpio if not unicodedata.combining(ch))
    mapa = {
        "lunes": "Lunes",
        "martes": "Martes",
        "miercoles": "Miércoles",
        "jueves": "Jueves",
        "viernes": "Viernes",
        "sabado": "Sábado",
        "domingo": "Domingo",
    }
    return mapa.get(sin_tildes, str(dia).strip().capitalize())

def es_conexion_segura(request: Request) -> bool:
    proto = (request.headers.get("x-forwarded-proto") or "").split(",")[0].strip().lower()
    return request.url.scheme == "https" or proto == "https"

def limpiar_y_validar_referencia(ref: str) -> str:
    if not ref:
        return ""
    ref_str = str(ref).strip()
    for prefix in ["SUB-", "SUB_", "CITA-", "CITA_"]:
        if ref_str.upper().startswith(prefix):
            ref_str = ref_str[len(prefix):]
            break
            
    limpio = "".join(filter(str.isalnum, ref_str)).strip()
    if len(limpio) > 8:
        return limpio[-8:]
    return limpio


@app.get("/api/clientes/{cliente_id}/citas")
def consultar_citas_cliente_por_id(
    cliente_id: int,
    db: Session = Depends(get_db),
    prof: models.Profesional = Depends(get_current_profesional),
):
    verificar_propiedad_socio(prof.id, prof)
    pais_s = str(prof.pais or "VE").strip().upper()

    citas_q = db.query(models.Cita).filter(
        models.Cita.profesional_id == prof.id
    )
    if hasattr(models.Cita, "cliente_id"):
        citas_q = citas_q.filter(models.Cita.cliente_id == cliente_id)
    else:
        citas_q = citas_q.filter(models.Cita.id == cliente_id)

    citas = citas_q.order_by(models.Cita.fecha_hora_inicio.desc()).all()
    res = []
    for c in citas:
        serv = db.query(models.Servicio).filter(
            models.Servicio.id == c.servicio_id,
            models.Servicio.profesional_id == prof.id
        ).first()
        pers = db.query(models.Personal).filter(
            models.Personal.id == c.personal_id,
            models.Personal.profesional_id == prof.id
        ).first() if c.personal_id else None

        f_inicio_str = ""
        if c.fecha_hora_inicio:
            f_inicio_str = c.fecha_hora_inicio.strftime("%m/%d/%Y %H:%M") if pais_s == "US" else c.fecha_hora_inicio.strftime("%d/%m/%Y %I:%M %p")

        res.append({
            "id": c.id,
            "nombre_clienta": c.nombre_clienta,
            "whatsapp_clienta": c.whatsapp_clienta,
            "servicio": serv.nombre if serv else "Desconocido",
            "personal": pers.nombre if pers else "General",
            "fecha_hora_inicio": f_inicio_str,
            "monto_pagado": c.monto_pagado,
            "estado": c.estado,
        })

    return {"cliente_id": cliente_id, "citas": res}


# 🛡️ BLINDAJE DE SEGURIDAD #3 y #4: VALIDACIÓN ESTRICTA Y ANTI-REPLAY ATTACKS PARA PAGOS Y REFERENCIAS
def validar_referencia_por_tipo(referencia: str, tipo_pago: str, pais: str = "VE") -> str:
    ref_limpia = sanitizar_texto(referencia)
    tipo_lower = str(tipo_pago or "").strip().lower()
    pais_upper = str(pais or "VE").strip().upper()

    if not ref_limpia or ref_limpia.upper() in ["MANUALSOCIO", "EFECTIVOENSALON", "N/A", ""]:
        return ref_limpia

    if any(k in tipo_lower for k in ["binance", "airtm", "paypal", "zelle", "tarjeta", "internacional", "crypto", "transferencia"]):
        if not re.match(r"^[A-Za-z0-9\-\._]{6,50}$", ref_limpia):
            raise HTTPException(
                status_code=400,
                detail=f"⚠️ Referencia o hash internacional inválido ('{ref_limpia}'). Debe ser alfanumérico seguro (entre 6 y 50 caracteres)."
            )
        return ref_limpia

    if pais_upper in ["VE", "VENEZUELA"] and any(k in tipo_lower for k in ["pago_movil", "pago movil"]):
        digitos = "".join(filter(str.isdigit, ref_limpia))
        if not (6 <= len(digitos) <= 8):
            raise HTTPException(
                status_code=400, 
                detail=f"⚠️ Referencia de Pago Móvil inválida ('{ref_limpia}'). En Venezuela se exigen exactamente de 6 a 8 dígitos numéricos estándar."
            )
        return digitos

    limpio_gen = "".join(filter(str.isalnum, ref_limpia))
    if len(limpio_gen) < 4:
        raise HTTPException(status_code=400, detail=f"⚠️ La referencia proporcionada es demasiado corta o inválida.")
    return limpio_gen

def _mismo_whatsapp(wsp_a: str | None, wsp_b: str | None) -> bool:
    a = "".join(filter(str.isdigit, wsp_a or ""))
    b = "".join(filter(str.isdigit, wsp_b or ""))
    if not a or not b:
        return False
    return a.endswith(b) or b.endswith(a)


def calcular_saldo_a_favor_cliente(db: Session, profesional_id: int, whatsapp_clienta: str) -> float:
    wsp_limpio = "".join(filter(str.isdigit, whatsapp_clienta or ""))
    if not wsp_limpio:
        return 0.0

    citas = (
        db.query(models.Cita)
        .filter(
            models.Cita.profesional_id == profesional_id,
            models.Cita.estado.in_(["pendiente", "confirmada", "completada", "cancelada"]),
        )
        .all()
    )

    saldo_remanente = 0.0
    for c in citas:
        if _mismo_whatsapp(c.whatsapp_clienta, wsp_limpio):
            rem = float(getattr(c, "saldo_a_favor_usd", 0.0) or 0.0)
            if rem > 0:
                saldo_remanente += rem

    return round(max(0.0, saldo_remanente), 2)

def consumir_saldo_a_favor_cliente(
    db: Session,
    profesional_id: int,
    whatsapp_clienta: str,
    monto_a_consumir: float,
) -> float:
    """
    Descuenta el saldo a favor consumido (FIFO) del saldo_a_favor_usd de las citas
    previas de la clienta para que deje de figurar como saldo disponible en el panel del socio.
    """
    monto_restante = round(max(0.0, float(monto_a_consumir or 0.0)), 2)
    wsp_limpio = "".join(filter(str.isdigit, whatsapp_clienta or ""))
    if monto_restante <= 0.01 or not wsp_limpio:
        return 0.0

    citas = (
        db.query(models.Cita)
        .filter(
            models.Cita.profesional_id == profesional_id,
            models.Cita.estado.in_(["pendiente", "confirmada", "completada", "cancelada"]),
        )
        .order_by(models.Cita.id.asc())
        .all()
    )

    consumido_total = 0.0
    for c in citas:
        if monto_restante <= 0.01:
            break
        if not _mismo_whatsapp(c.whatsapp_clienta, wsp_limpio):
            continue

        saldo_cita = round(max(0.0, float(getattr(c, "saldo_a_favor_usd", 0.0) or 0.0)), 2)
        if saldo_cita <= 0.01:
            continue

        descuento = round(min(saldo_cita, monto_restante), 2)
        nuevo_saldo_cita = round(max(0.0, saldo_cita - descuento), 2)
        c.saldo_a_favor_usd = nuevo_saldo_cita

        if nuevo_saldo_cita <= 0.01 and (c.estado_financiero_pago or "").lower() == "saldo_a_favor":
            c.estado_financiero_pago = "compensado"

        consumido_total = round(consumido_total + descuento, 2)
        monto_restante = round(monto_restante - descuento, 2)

    return consumido_total

def limpiar_pagos_huerfanos_antiguos(db: Session):
    if hasattr(models, "PagoHuerfano"):
        try:
            limite = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None) - datetime.timedelta(hours=24)
            db.query(models.PagoHuerfano).filter(
                models.PagoHuerfano.estado == "pendiente",
                models.PagoHuerfano.fecha_recibido < limite,
            ).delete()
            db.commit()
        except Exception as e:
            logger.error(f"Error al limpiar pagos huérfanos antiguos: {e}")
            db.rollback()

def leer_tasa_local(db: Optional[Session] = None) -> float:
    global CACHE_TASA_MEMORIA
    try:
        if db is not None:
            config_db = db.query(models.ConfiguracionPlataforma).first()
            if config_db and float(getattr(config_db, "tasa_bcv_manual", 0) or 0) > 0:
                val_db = float(config_db.tasa_bcv_manual)
                CACHE_TASA_MEMORIA["valor"] = val_db
                CACHE_TASA_MEMORIA["ultima_actualizacion"] = datetime.datetime.now()
                return val_db
    except Exception:
        pass

    ahora = datetime.datetime.now()
    if (
        CACHE_TASA_MEMORIA["ultima_actualizacion"]
        and (ahora - CACHE_TASA_MEMORIA["ultima_actualizacion"]).total_seconds() < 1800
    ):
        return float(CACHE_TASA_MEMORIA["valor"])

    if os.path.exists(TASA_FILE):
        try:
            with open(TASA_FILE, "r", encoding="utf-8") as f:
                val = float(f.read().strip())
                CACHE_TASA_MEMORIA["valor"] = val
                CACHE_TASA_MEMORIA["ultima_actualizacion"] = ahora
                return val
        except Exception:
            pass

    return float(CACHE_TASA_MEMORIA["valor"])

def guardar_tasa_local(valor):
    global CACHE_TASA_MEMORIA
    CACHE_TASA_MEMORIA["valor"] = float(valor)
    CACHE_TASA_MEMORIA["ultima_actualizacion"] = datetime.datetime.now()
    try:
        with open(TASA_FILE, "w", encoding="utf-8") as f:
            f.write(str(valor))
    except Exception:
        pass

def tarea_sondeo_bcv():
    logger.info("📈 [SONDA BCV] Hilo iniciado con soporte de apagado limpio.")
    while not stop_event.is_set():
        espera_siguiente = 1200
        try:
            ahora = datetime.datetime.now()
            hora = ahora.hour
            es_ventana_tarde = (16 <= hora < 19)
            es_ventana_madrugada = (4 <= hora < 5)

            if es_ventana_tarde or es_ventana_madrugada:
                response = httpx.get("https://ve.dolarapi.com/v1/dolares/oficial", timeout=5.0)
                if response.status_code == 200:
                    data = response.json()
                    precio = data.get("promedio") or data.get("precio")
                    if precio and float(precio) > 0:
                        nuevo_valor = float(precio)
                        tasa_actual = leer_tasa_local()
                        if nuevo_valor != tasa_actual:
                            guardar_tasa_local(nuevo_valor)
                            logger.info(f"[SONDA BCV] Tasa actualizada: {nuevo_valor}")
                            espera_siguiente = 1800 if es_ventana_tarde else 1200
                        else:
                            espera_siguiente = 180
        except Exception as e:
            if not stop_event.is_set():
                logger.error(f"Error en sonda BCV: {e}")
            espera_siguiente = 300

        # Sale de inmediato si stop_event se activa durante el apagado/recarga
        if stop_event.wait(timeout=espera_siguiente):
            break

    logger.info("🛑 [SONDA BCV] Hilo detenido limpiamente.")
def procesar_cierre_caja_fecha(db: Session, profesional_id: int, fecha_str: str):
    try:
        f_inicio_obj = datetime.datetime.strptime(fecha_str, "%Y-%m-%d")
        f_fin_obj = f_inicio_obj + datetime.timedelta(days=1)
    except Exception:
        return

    existentes = db.query(models.CierreCajaDiario).filter(
        models.CierreCajaDiario.profesional_id == profesional_id,
        models.CierreCajaDiario.fecha == fecha_str
    ).count()
    if existentes > 0:
        return

    prof_obj = db.query(models.Profesional).filter(models.Profesional.id == profesional_id).first()
    pais_prof = getattr(prof_obj, "pais", "VE") if prof_obj else "VE"
    es_ve = _es_venezuela_cfg(pais_prof)
    divisor_imp = obtener_divisor_iva(pais_prof)

    personal_lista = db.query(models.Personal).filter(models.Personal.profesional_id == profesional_id).all()
    tasa_cierre = leer_tasa_local(db) if es_ve else None

    for p in personal_lista:
        citas_p = db.query(models.Cita).filter(
            models.Cita.profesional_id == profesional_id,
            models.Cita.personal_id == p.id,
            models.Cita.estado == "completada",
            models.Cita.fecha_hora_inicio >= f_inicio_obj,
            models.Cita.fecha_hora_inicio < f_fin_obj
        ).all()

        total_bruto = sum([float(c.monto_pagado or 0.0) for c in citas_p])
        citas_count = len(citas_p)

        if citas_count == 0 and total_bruto == 0.0:
            continue

        total_neto = total_bruto / divisor_imp if divisor_imp > 0 else total_bruto
        total_iva = total_bruto - total_neto
        comision_pct = float(p.comision_porcentaje or 50.0) / 100.0
        comision_especialista = total_neto * comision_pct
        ganancia_salon = total_neto - comision_especialista

        nuevo_cierre = models.CierreCajaDiario(
            fecha=fecha_str,
            profesional_id=profesional_id,
            personal_id=p.id,
            citas_completadas_count=citas_count,
            total_bruto=round(total_bruto, 2),
            total_iva=round(total_iva, 2),
            comision_especialista=round(comision_especialista, 2),
            ganancia_salon=round(ganancia_salon, 2),
            tasa_bcv_cierre=round(tasa_cierre, 2) if es_ve and tasa_cierre is not None else None,
            monto_bs_total=round(total_bruto * tasa_cierre, 2) if es_ve and tasa_cierre is not None else None,
        )
        db.add(nuevo_cierre)

    db.commit()

def verificar_y_sellar_cierres_pendientes(db: Session, profesional_id: int):
    prof_obj = db.query(models.Profesional).filter(models.Profesional.id == profesional_id).first()
    tz_salon = getattr(prof_obj, 'timezone', 'America/Caracas') if prof_obj else 'America/Caracas'
    hoy_str = get_salon_now(tz_salon).strftime("%Y-%m-%d")
    
    citas_antiguas = db.query(models.Cita).filter(
        models.Cita.profesional_id == profesional_id,
        models.Cita.estado == "completada",
        models.Cita.fecha_hora_inicio.isnot(None)
    ).order_by(models.Cita.fecha_hora_inicio.asc()).all()

    fechas_a_revisar = set()
    for c in citas_antiguas:
        f_str = c.fecha_hora_inicio.strftime("%Y-%m-%d")
        if f_str != hoy_str:
            fechas_a_revisar.add(f_str)

    for f_str in sorted(list(fechas_a_revisar)):
        procesar_cierre_caja_fecha(db, profesional_id, f_str)


# 🛡️ PUNTO 2 & 3: BUCLE EN SEGUNDO PLANO ADAPTADO CON ZONA HORARIA DINÁMICA POR CADA SALÓN
def background_whatsapp_reminder_loop():
    logger.info("💬 Iniciando servicio de notificaciones de WhatsApp y barrido automático de citas...")
    from database import SessionLocal

    while not stop_event.is_set():
        db = None
        try:
            db = SessionLocal()
            salones = db.query(models.Profesional).all()

            for prof in salones:
                if stop_event.is_set():
                    break

                expirar_citas_pendientes_antiguas(db, profesional_id=prof.id)
                completar_citas_pasadas_automaticamente(db, profesional_id=prof.id)

                if (prof.plan or "").strip().lower() != "elite":
                    continue

                tz_salon = getattr(prof, "timezone", "America/Caracas") or "America/Caracas"
                ahora_s = _ahora_en_zona_naive(tz_salon)

                t_2h_min = ahora_s + datetime.timedelta(hours=1, minutes=55)
                t_2h_max = ahora_s + datetime.timedelta(hours=2, minutes=5)

                citas_2h = db.query(models.Cita).filter(
                    models.Cita.profesional_id == prof.id,
                    models.Cita.estado.in_(["pendiente", "confirmada"]),
                    models.Cita.notif_2h_enviada == False,
                    models.Cita.fecha_hora_inicio >= t_2h_min,
                    models.Cita.fecha_hora_inicio <= t_2h_max
                ).all()

                for c in citas_2h:
                    if stop_event.is_set():
                        break
                    if enviar_mensaje_whatsapp(
                        c.whatsapp_clienta,
                        "recordatorio_cita_2h",
                        [c.nombre_clienta, c.fecha_hora_inicio.strftime("%I:%M %p")]
                    ):
                        c.notif_2h_enviada = True
                        db.commit()

                t_30m_min = ahora_s + datetime.timedelta(minutes=25)
                t_30m_max = ahora_s + datetime.timedelta(minutes=35)

                citas_30m = db.query(models.Cita).filter(
                    models.Cita.profesional_id == prof.id,
                    models.Cita.estado.in_(["pendiente", "confirmada"]),
                    models.Cita.notif_30m_enviada == False,
                    models.Cita.fecha_hora_inicio >= t_30m_min,
                    models.Cita.fecha_hora_inicio <= t_30m_max
                ).all()

                for c in citas_30m:
                    if stop_event.is_set():
                        break
                    if enviar_mensaje_whatsapp(
                        c.whatsapp_clienta,
                        "recordatorio_cita_30m",
                        [c.nombre_clienta, c.fecha_hora_inicio.strftime("%I:%M %p")]
                    ):
                        c.notif_30m_enviada = True
                        db.commit()

        except Exception as e:
            if not stop_event.is_set():
                logger.error(f"Error en bucle de WhatsApp: {e}")
        finally:
            if db:
                db.close()

        if stop_event.wait(timeout=60):
            break

    logger.info("🛑 [WhatsApp Worker] Hilo detenido limpiamente.")

def enviar_correo_codigo_bonnyn(destinatario: str, codigo: str):
    asunto = f"Código de recuperación: {codigo} - Bonnyn"
    html_content = f"""
    <!DOCTYPE html>
    <html lang="es">
    <head><meta charset="UTF-8"></head>
    <body style="font-family: sans-serif; background: #f8fafc; padding: 20px;">
        <div style="max-width: 480px; margin: 0 auto; background: #fff; border-radius: 24px; padding: 32px; text-align: center; border: 1px solid #fbcfe8;">
            <h1 style="color: #0f172a;">Recuperación de Contraseña</h1>
            <p style="color: #64748b;">Tu código de verificación es:</p>
            <div style="background: #fff1f2; border: 2px dashed #f43f5e; border-radius: 16px; font-size: 32px; font-weight: 900; color: #e11d48; padding: 16px; margin: 24px 0;">{codigo}</div>
            <p style="font-size: 12px; color: #475569;">Válido por 80 segundos.</p>
        </div>
    </body>
    </html>
    """
    try:
        msg = MIMEMultipart("alternative")
        msg["Subject"] = asunto
        msg["From"] = f"Bonnyn Soporte <{SENDER_EMAIL}>"
        msg["To"] = destinatario
        msg.attach(MIMEText(html_content, "html"))
        with smtplib.SMTP(SMTP_HOST, SMTP_PORT) as server:
            server.starttls()
            server.login(SMTP_USER, SMTP_PASSWORD)
            server.sendmail(SENDER_EMAIL, destinatario, msg.as_string())
        logger.info(f"Correo de recuperación enviado con éxito a {destinatario}")
        return True
    except Exception as e:
        logger.error(f"Error correo: {e}")
        return False

def verificar_vencimiento_socio(prof: models.Profesional, db: Session = None):
    if prof.plan not in ["gratuito", "suspendido_multa"] and prof.fecha_vencimiento:
        tz_s = getattr(prof, 'timezone', 'America/Caracas') or 'America/Caracas'
        ahora = get_salon_now(tz_s).replace(tzinfo=None)
        if ahora > prof.fecha_vencimiento:
            if db:
                citas_futuras_count = db.query(models.Cita).filter(
                    models.Cita.profesional_id == prof.id,
                    models.Cita.fecha_hora_inicio >= ahora,
                    models.Cita.estado.in_(["pendiente", "confirmada"])
                ).count()
                
                if citas_futuras_count == 0:
                    prof.plan = "gratuito"
                    prof.estado_cuenta = "activo"
                    prof.monto_multa_pendiente = 0.0
                    prof.motivo_multa = None
                else:
                    if citas_futuras_count <= 5:
                        prof.monto_multa_pendiente = 5.00
                    else:
                        prof.monto_multa_pendiente = 10.00
                        
                    prof.plan = "suspendido_multa"
                    prof.estado_cuenta = "suspendido"
                    prof.motivo_multa = f"Transición por vencimiento con {citas_futuras_count} citas pendientes en agenda."
            else:
                prof.plan = "suspendido_multa"
                prof.estado_cuenta = "suspendido"

def expirar_citas_pendientes_antiguas(db: Session, profesional_id: int = None):
    """Cancela citas pendientes vencidas usando la zona horaria local de cada salón."""
    prof_query = db.query(models.Profesional)
    if profesional_id:
        prof_query = prof_query.filter(models.Profesional.id == profesional_id)

    salones = prof_query.all()
    if not salones:
        return

    cambios = False
    for prof in salones:
        tz_s = getattr(prof, "timezone", "America/Caracas") or "America/Caracas"
        ahora_salon = get_salon_now(tz_s).replace(tzinfo=None)
        limite_tiempo = ahora_salon - datetime.timedelta(minutes=30)

        citas_vencidas = db.query(models.Cita).filter(
            models.Cita.profesional_id == prof.id,
            models.Cita.estado == "pendiente",
            models.Cita.fecha_hora_inicio < limite_tiempo
        ).all()

        for c in citas_vencidas:
            c.estado = "cancelada"
            cambios = True

    if cambios:
        db.commit()

def completar_citas_pasadas_automaticamente(db: Session, profesional_id: int = None):
    """Marca como completadas las citas confirmadas cuyo horario ya finalizó según el timezone de cada salón."""
    prof_query = db.query(models.Profesional)
    if profesional_id:
        prof_query = prof_query.filter(models.Profesional.id == profesional_id)

    salones = prof_query.all()
    if not salones:
        return

    cambios = False
    for prof in salones:
        tz_s = getattr(prof, "timezone", "America/Caracas") or "America/Caracas"
        ahora_salon = get_salon_now(tz_s).replace(tzinfo=None)

        citas_pasadas = db.query(models.Cita).filter(
            models.Cita.profesional_id == prof.id,
            models.Cita.estado == "confirmada",
            models.Cita.fecha_hora_fin < ahora_salon
        ).all()

        for c in citas_pasadas:
            c.estado = "completada"
            cambios = True

    if cambios:
        db.commit()

LIMITE_CITAS_PLAN_GRATUITO = 15

def verificar_limite_citas_plan(db: Session, prof: models.Profesional):
    if not prof:
        return
    plan = (prof.plan or "gratuito").strip().lower()
    if plan == "gratuito":
        citas_actuales = db.query(models.Cita).filter(
            models.Cita.profesional_id == prof.id,
            models.Cita.estado.in_(["pendiente", "confirmada"])
        ).count()
        if citas_actuales >= LIMITE_CITAS_PLAN_GRATUITO:
            raise HTTPException(
                status_code=403,
                detail=f"⚠️ Plan Gratuito: Has alcanzado el límite de {LIMITE_CITAS_PLAN_GRATUITO} citas solicitadas y confirmadas. Mejora tu plan para agendar más citas."
            )

def enviar_mensaje_whatsapp(to_phone: str, template_name: str, parameters: list):
    url = f"https://graph.facebook.com/v17.0/{PHONE_NUMBER_ID}/messages"
    headers = {"Authorization": f"Bearer {WHATSAPP_TOKEN}", "Content-Type": "application/json"}
    payload = {
        "messaging_product": "whatsapp",
        "to": to_phone,
        "type": "template",
        "template": {
            "name": template_name,
            "language": {"code": "es"},
            "components": [{"type": "body", "parameters": [{"type": "text", "text": p} for p in parameters]}]
        }
    }
    try:
        response = requests.post(url, json=payload, headers=headers, timeout=5.0)
        return response.status_code == 200
    except Exception as e:
        logger.error(f"Error WhatsApp: {e}")
        return False

def _enviar_whatsapp_en_hilo(to_phone: str, template_name: str, parameters: list):
    if not to_phone:
        return

    def _worker():
        try:
            enviar_mensaje_whatsapp(to_phone, template_name, parameters)
        except Exception as e:
            logger.warning(f"No se pudo enviar notificación WhatsApp ({template_name}): {e}")

    threading.Thread(target=_worker, daemon=True).start()

_datos_inicializados = False

@app.get("/api/negocio-slug/{slug}/vitrina")
def obtener_vitrina_publica(slug: str, db: Session = Depends(get_db)):
    prof = db.query(models.Profesional).filter(models.Profesional.slug == slug).first()
    if not prof or (prof.estado_cuenta or "").lower() == "baneado" or prof.plan == "suspendido_multa":
        raise HTTPException(status_code=404, detail="Negocio no encontrado.")

    verificar_vencimiento_socio(prof, db)
    db.commit()

    habilitada = tiene_vitrina_activa(prof)
    if not habilitada:
        return {
            "vitrina_habilitada": False,
            "plan_actual": prof.plan,
            "paletas_disponibles": PALETAS_VITRINA_BONNYN,
            "vitrina": None,
        }

    cfg = construir_vitrina_config(prof)
    return {
        "vitrina_habilitada": True,
        "plan_actual": prof.plan,
        "paletas_disponibles": PALETAS_VITRINA_BONNYN,
        "vitrina": cfg,
    }


@app.put("/api/profesional/vitrina")
def actualizar_vitrina_profesional(
    payload: VitrinaUpdatePayload,
    prof: models.Profesional = Depends(get_current_profesional),
    db: Session = Depends(get_db),
):
    verificar_vencimiento_socio(prof, db)

    if not tiene_vitrina_activa(prof):
        raise HTTPException(
            status_code=403,
            detail="La Vitrina Moderna y personalización de estilo están disponibles en los planes Profesional ($15) y Élite ($29). Renueva o sube de plan para desbloquearla.",
        )

    paleta_id = payload.paleta_id if payload.paleta_id in PALETAS_VITRINA_BONNYN else "esmeralda_noir"
    data_a_guardar = {
        "paleta_id": paleta_id,
        "eslogan_titulo": (payload.eslogan_titulo or "").strip()[:120],
        "eslogan_subtitulo": (payload.eslogan_subtitulo or "").strip()[:180],
        "sobre_nosotros": (payload.sobre_nosotros or "").strip()[:700],
        "foto_portada_url": (payload.foto_portada_url or "").strip()[:300],
        "galeria_urls": [str(u).strip() for u in (payload.galeria_urls or []) if isinstance(u, str) and u.strip()][:6],
        "instagram_url": (payload.instagram_url or "").strip()[:250],
        "resenas": (payload.resenas or [])[:4],
        "mostrar_vitrina_inicio": bool(payload.mostrar_vitrina_inicio),
    }

    prof.perfil_publico_json = json.dumps(data_a_guardar, ensure_ascii=False)
    db.commit()

    return {
        "mensaje": "Vitrina y estilo actualizados correctamente.",
        "vitrina_habilitada": True,
        "paletas_disponibles": PALETAS_VITRINA_BONNYN,
        "vitrina": construir_vitrina_config(prof),
    }

# ==========================================
# INICIALIZACIÓN DE LAS 28 CATEGORÍAS OFICIALES (SESIÓN AISLADA CON TRY...FINALLY)
# ==========================================
_datos_inicializados = False


def crear_datos_iniciales():
    global _datos_inicializados
    if _datos_inicializados:
        return
    db = SessionLocal()
    try:
        cats = [
            {"id": 1, "nombre": "Uñas", "icono": "💅"},
            {"id": 2, "nombre": "Cejas y Pestañas", "icono": "👁️"},
            {"id": 3, "nombre": "Maquilladora Profesional", "icono": "💄"},
            {"id": 4, "nombre": "Barbería", "icono": "✂️"},
            {"id": 5, "nombre": "Cabello", "icono": "💇‍♀️"},
            {"id": 6, "nombre": "Esteticista Cosmética", "icono": "🌿"},
            {"id": 7, "nombre": "Especialista en Micropigmentación", "icono": "✨"},
            {"id": 8, "nombre": "Spa y Estética Corporal", "icono": "🧴"},
            {"id": 9, "nombre": "Fisioterapeuta", "icono": "🦴"},
            {"id": 10, "nombre": "Masajista / Quiromasajista", "icono": "💆‍♂️"},
            {"id": 11, "nombre": "Psicólogo / Terapeuta", "icono": "🧠"},
            {"id": 12, "nombre": "Odontólogo / Ortodoncista", "icono": "🦷"},
            {"id": 13, "nombre": "Quiropráctico / Osteópata", "icono": "👐"},
            {"id": 14, "nombre": "Fonoaudiólogo / Terapia del Lenguaje", "icono": "🗣️"},
            {"id": 15, "nombre": "Depilación Láser / Depilación con Cera", "icono": "✨"},
            {"id": 16, "nombre": "Peluquería Canina / Estética de Mascotas", "icono": "🐶"},
            {"id": 17, "nombre": "Fotografía y Sesiones de Fotos", "icono": "📸"},
            {"id": 18, "nombre": "Nutrición / Dietética", "icono": "🥗"},
            {"id": 19, "nombre": "Podología Clínica / Cuidado del Pie", "icono": "🦶"},
            {"id": 20, "nombre": "Coaching / Consultoría Personalizada", "icono": "🎯"},
            {"id": 21, "nombre": "Entrenamiento Personal / Acondicionamiento", "icono": "🏋️‍♂️"},
            {"id": 22, "nombre": "Tatuajes / Arte Corporal", "icono": "🖋️"},
            {"id": 23, "nombre": "Asesoría Legal o Contable por Cita", "icono": "⚖️"},
            {"id": 24, "nombre": "Medicina General / Consulta Médica Privada", "icono": "🩺"},
            {"id": 25, "nombre": "Optometría / Salud Visual", "icono": "👓"},
            {"id": 26, "nombre": "Asesoría de Imagen / Estilismo Personal", "icono": "👔"},
            {"id": 27, "nombre": "Clases Particulares / Tutorías", "icono": "📚"},
            {"id": 28, "nombre": "Limpieza / Detallado Automotriz", "icono": "🚗"},
        ]
        for c in cats:
            existente = db.query(models.CategoriaServicio).filter(models.CategoriaServicio.id == c["id"]).first()
            if not existente:
                db.add(models.CategoriaServicio(**c))
        db.commit()

        if not db.query(models.ConfiguracionPlataforma).first():
            db.add(
                models.ConfiguracionPlataforma(
                    banco="Banco de Venezuela",
                    cedula_rif="V-15111111",
                    telefono="04121111111",
                    binance_pay_id="987654321",
                    airtm_correo="bonnynsoporte@gmail.com",
                    paypal_correo="bonnynsoporte@gmail.com",
                )
            )
            db.commit()

        if not db.query(models.Profesional).filter(models.Profesional.slug == "studio-maria").first():
            socio_prueba = models.Profesional(
                nombre_negocio="Studio Maria",
                slug="studio-maria",
                plan="gratuito",
                correo="maria@studio.com",
                password_hash=pwd_context.hash("123456"),
                telefono_whatsapp="04121234567",
                direccion="Av. Principal, C.C. Las Flores, Local 4",
                pais="VE",
                moneda="USD",
                simbolo_moneda="$",
                idioma="es",
                timezone="America/Caracas",
                banco="Banco de Venezuela",
                cedula_rif="V-15111111",
                telefono_pago_movil="04121111111",
                metodo_pago_nacional_tipo="Transferencia / Pago Local",
                banco_local="Banco de Venezuela",
                numero_cuenta_local="01020000000000000000",
                titular_cuenta_local="Studio Maria C.A.",
                binance_pay_id="maria_binance_pay",
                airtm_correo="maria@airtm.com",
                paypal_correo="maria@paypal.com",
                mostrar_pagos_internacionales=True,
                latitud=10.4534,
                longitud=-64.1705,
                estado_cuenta="activo",
            )
            db.add(socio_prueba)
            db.commit()

        _datos_inicializados = True
    except Exception as e:
        db.rollback()
        logger.error(f"Error en crear_datos_iniciales: {e}")
    finally:
        db.close()

# ==========================================
# GASTOS Y REPORTES CONTABLES
# ==========================================

def _es_venezuela_pais(pais_val: str | None) -> bool:
    return str(pais_val or "VE").strip().upper() in ["VE", "VENEZUELA", "BOLIVARIANA DE VENEZUELA"]

def _obtener_profesional_autenticado(request: Request, db: Session) -> models.Profesional:
    token = request.cookies.get("access_token")
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="No autenticado. Inicia sesión para acceder a la contabilidad."
        )
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        prof_id = int(payload.get("sub"))
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Sesión inválida o expirada."
        )

    prof = db.query(models.Profesional).filter(models.Profesional.id == prof_id).first()
    if not prof:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Cuenta de socio no encontrada."
        )
    return prof

@app.get("/api/profesional/{profesional_id}/gastos")
def obtener_gastos_logistica(
    profesional_id: int,
    prof: models.Profesional = Depends(get_current_profesional),
    db: Session = Depends(get_db)
):
    verificar_propiedad_socio(profesional_id, prof)

    verificar_vencimiento_socio(prof, db)
    db.commit()

    if (prof.estado_cuenta or "").lower() == "baneado" or prof.plan == "suspendido_multa":
        raise HTTPException(
            status_code=403,
            detail="⚠️ Cuenta suspendida o inactiva. Regulariza tu estado para consultar gastos."
        )

    if (prof.plan or "").lower() != "elite":
        raise HTTPException(
            status_code=403,
            detail="⚠️ La consulta de gastos de logística e insumos es exclusiva del Plan Elite ($29)."
        )

    if hasattr(models, "GastoLogistica"):
        gastos = (
            db.query(models.GastoLogistica)
            .filter(models.GastoLogistica.profesional_id == profesional_id)
            .order_by(models.GastoLogistica.id.desc())
            .all()
        )
        return [
            {
                "id": g.id,
                "monto_usd": g.monto_usd,
                "detalle": g.detalle,
                "categoria": g.categoria,
                "fecha": g.fecha_gasto.strftime("%Y-%m-%d %I:%M %p") if g.fecha_gasto else ""
            }
            for g in gastos
        ]

    return []

@app.post("/api/profesional/{profesional_id}/gastos")
@app.post("/api/profesional/gastos")
def registrar_gasto_logistica(
    data: schemas.GastoLogisticaCreate,
    profesional_id: Optional[int] = None,
    prof: models.Profesional = Depends(get_current_profesional),
    db: Session = Depends(get_db)
):
    target_id = profesional_id if profesional_id is not None else data.profesional_id
    verificar_propiedad_socio(target_id, prof)
    verificar_propiedad_socio(data.profesional_id, prof)

    verificar_vencimiento_socio(prof, db)
    db.commit()

    if (prof.estado_cuenta or "").lower() == "baneado" or prof.plan == "suspendido_multa":
        raise HTTPException(
            status_code=403,
            detail="⚠️ Cuenta suspendida o inactiva. Regulariza tu estado para registrar gastos."
        )

    if (prof.plan or "").lower() != "elite":
        raise HTTPException(
            status_code=403,
            detail="⚠️ El registro de gastos de logística e insumos es exclusivo del Plan Elite ($29).",
        )

    if hasattr(models, "GastoLogistica"):
        monto_base = round(float(data.monto_usd), 2)
        es_ve = _es_venezuela_pais(prof.pais)
        tasa = leer_tasa_local(db) if es_ve else None
        gasto = models.GastoLogistica(
            profesional_id=data.profesional_id,
            monto_usd=monto_base,
            detalle=sanitizar_texto(data.detalle),
            categoria=sanitizar_texto(data.categoria),
        )
        db.add(gasto)
        db.commit()
        db.refresh(gasto)
        return {
            "mensaje": "Gasto registrado con éxito en la contabilidad.",
            "id": gasto.id,
            "monto_base": monto_base,
            "moneda": prof.moneda or "USD",
            "simbolo_moneda": prof.simbolo_moneda or "$",
            "monto_bs": round(monto_base * tasa, 2) if es_ve and tasa else None,
        }
    raise HTTPException(status_code=500, detail="Módulo de gastos no disponible en modelos.")

# ==========================================
# INVENTARIO Y STOCK (PLAN ELITE)
# ==========================================

@app.get("/api/profesional/{profesional_id}/inventario")
def obtener_inventario(profesional_id: int, prof: models.Profesional = Depends(get_current_profesional), db: Session = Depends(get_db)):
    # 🛡️ PROTECCIÓN IDOR MULTI-TENANT #3
    verificar_propiedad_socio(profesional_id, prof)
    if hasattr(models, 'ProductoInsumo'):
        productos = db.query(models.ProductoInsumo).filter(models.ProductoInsumo.profesional_id == profesional_id).all()
        resultado = []
        for p in productos:
            relaciones = []
            if hasattr(models, 'ServicioInsumoRelacion'):
                rels = db.query(models.ServicioInsumoRelacion).filter(models.ServicioInsumoRelacion.producto_id == p.id).all()
                for r in rels:
                    serv = db.query(models.Servicio).filter(models.Servicio.id == r.servicio_id, models.Servicio.profesional_id == profesional_id).first()
                    if serv:
                        relaciones.append({
                            "id": r.id,
                            "servicio_id": r.servicio_id,
                            "nombre_servicio": serv.nombre,
                            "cantidad_consumida": r.cantidad_consumida
                        })
            resultado.append({
                "id": p.id,
                "nombre": p.nombre,
                "stock_actual": p.stock_actual,
                "stock_minimo": p.stock_minimo,
                "precio_venta": p.precio_venta,
                "costo": p.costo,
                "relaciones": relaciones
            })
        return resultado
    return []

@app.post("/api/inventario/productos")
def crear_producto_insumo(data: schemas.ProductoInsumoCreate, prof: models.Profesional = Depends(get_current_profesional), db: Session = Depends(get_db)):
    verificar_propiedad_socio(data.profesional_id, prof)
    # 🛡️ BYPASS PLANES CRÍTICO #2
    if (prof.plan or "").lower() != "elite":
        raise HTTPException(status_code=403, detail="⚠️ El control avanzado de inventario y stock es exclusivo del Plan Elite ($29).")
    
    if hasattr(models, 'ProductoInsumo'):
        nuevo = models.ProductoInsumo(
            profesional_id=data.profesional_id,
            nombre=sanitizar_texto(data.nombre),
            stock_actual=float(data.stock_actual),
            stock_minimo=float(data.stock_minimo),
            precio_venta=float(data.precio_venta),
            costo=float(data.costo)
        )
        db.add(nuevo)
        db.commit()
        db.refresh(nuevo)
        return {"mensaje": "Producto o insumo registrado con éxito.", "id": nuevo.id}
    raise HTTPException(status_code=500, detail="Modelo de inventario no disponible.")

@app.put("/api/inventario/productos/{producto_id}")
def actualizar_producto_insumo(
    producto_id: int,
    data: schemas.ProductoInsumoCreate,
    prof: models.Profesional = Depends(get_current_profesional),
    db: Session = Depends(get_db)
):
    target_id = data.profesional_id or prof.id
    verificar_propiedad_socio(target_id, prof)

    if (prof.plan or "").lower() != "elite":
        raise HTTPException(
            status_code=403,
            detail="⚠️ El control avanzado de inventario y stock es exclusivo del Plan Elite ($29)."
        )

    if hasattr(models, 'ProductoInsumo'):
        prod = db.query(models.ProductoInsumo).filter(
            models.ProductoInsumo.id == producto_id,
            models.ProductoInsumo.profesional_id == target_id
        ).first()
        if not prod:
            raise HTTPException(status_code=404, detail="Producto no encontrado o no pertenece a su salón.")
        prod.nombre = sanitizar_texto(data.nombre)
        prod.stock_actual = float(data.stock_actual)
        prod.stock_minimo = float(data.stock_minimo)
        prod.precio_venta = float(data.precio_venta)
        prod.costo = float(data.costo)
        db.commit()
        return {"mensaje": "Producto actualizado con éxito."}
    raise HTTPException(status_code=500, detail="Modelo no disponible.")

@app.delete("/api/inventario/productos/{producto_id}")
def eliminar_producto_insumo(producto_id: int, prof: models.Profesional = Depends(get_current_profesional), db: Session = Depends(get_db)):
    if hasattr(models, 'ProductoInsumo'):
        prod = db.query(models.ProductoInsumo).filter(models.ProductoInsumo.id == producto_id, models.ProductoInsumo.profesional_id == prof.id).first()
        if not prod:
            raise HTTPException(status_code=404, detail="Producto no encontrado o no pertenece a su salón.")
        if hasattr(models, 'ServicioInsumoRelacion'):
            db.query(models.ServicioInsumoRelacion).filter(models.ServicioInsumoRelacion.producto_id == producto_id).delete()
        db.delete(prod)
        db.commit()
        return {"mensaje": "Producto eliminado con éxito."}
    raise HTTPException(status_code=500, detail="Modelo no disponible.")

@app.post("/api/inventario/servicio-insumos")
def vincular_servicio_insumo(data: schemas.ServicioInsumoRelacionCreate, prof: models.Profesional = Depends(get_current_profesional), db: Session = Depends(get_db)):
    if hasattr(models, 'ServicioInsumoRelacion'):
        serv = db.query(models.Servicio).filter(models.Servicio.id == data.servicio_id, models.Servicio.profesional_id == prof.id).first()
        if not serv:
            raise HTTPException(status_code=403, detail="⚠️ No autorizado o servicio inválido.")
        if hasattr(models, 'ProductoInsumo'):
            prod = db.query(models.ProductoInsumo).filter(models.ProductoInsumo.id == data.producto_id, models.ProductoInsumo.profesional_id == prof.id).first()
            if not prod:
                raise HTTPException(status_code=403, detail="⚠️ No autorizado o insumo inválido.")
        existente = db.query(models.ServicioInsumoRelacion).filter(
            models.ServicioInsumoRelacion.servicio_id == data.servicio_id,
            models.ServicioInsumoRelacion.producto_id == data.producto_id
        ).first()
        if existente:
            existente.cantidad_consumida = float(data.cantidad_consumida)
        else:
            rel = models.ServicioInsumoRelacion(
                servicio_id=data.servicio_id,
                producto_id=data.producto_id,
                cantidad_consumida=float(data.cantidad_consumida)
            )
            db.add(rel)
        db.commit()
        return {"mensaje": "Insumo vinculado al servicio correctamente."}
    raise HTTPException(status_code=500, detail="Módulo no disponible.")

@app.delete("/api/inventario/servicio-insumos/{relacion_id}")
def desvincular_servicio_insumo(relacion_id: int, prof: models.Profesional = Depends(get_current_profesional), db: Session = Depends(get_db)):
    if hasattr(models, 'ServicioInsumoRelacion'):
        rel = db.query(models.ServicioInsumoRelacion).filter(models.ServicioInsumoRelacion.id == relacion_id).first()
        if rel:
            serv = db.query(models.Servicio).filter(models.Servicio.id == rel.servicio_id, models.Servicio.profesional_id == prof.id).first()
            if not serv:
                raise HTTPException(status_code=403, detail="⚠️ No autorizado.")
            db.delete(rel)
            db.commit()
        return {"mensaje": "Vinculación eliminada."}
    raise HTTPException(status_code=500, detail="Módulo no disponible.")

@app.post("/api/inventario/venta-directa")
def registrar_venta_directa(
    data: schemas.VentaDirectaSchema,
    prof: models.Profesional = Depends(get_current_profesional),
    db: Session = Depends(get_db),
):
    if data.cantidad <= 0:
        raise HTTPException(status_code=400, detail="⚠️ La cantidad debe ser mayor a cero.")

    if (prof.plan or "").lower() != "elite":
        raise HTTPException(status_code=403, detail="⚠️ Las ventas directas de inventario son exclusivas del Plan Elite ($29).")

    if hasattr(models, "ProductoInsumo"):
        producto = (
            db.query(models.ProductoInsumo)
            .filter(
                models.ProductoInsumo.id == data.producto_id,
                models.ProductoInsumo.profesional_id == prof.id,
            )
            .first()
        )
        if not producto:
            raise HTTPException(status_code=404, detail="Producto no encontrado o no autorizado.")
        if float(producto.stock_actual or 0.0) < float(data.cantidad):
            raise HTTPException(status_code=400, detail="⚠️ Stock insuficiente para registrar la venta directa.")

        precio_unit = float(producto.precio_venta or 0.0)
        producto.stock_actual = float(producto.stock_actual or 0.0) - float(data.cantidad)
        total_venta = round(float(data.cantidad) * precio_unit, 2)

        tz_salon = getattr(prof, "timezone", "America/Caracas") or "America/Caracas"
        fecha_venta_salon = get_salon_now(tz_salon).replace(tzinfo=None)

        if hasattr(models, "VentaDirectaRegistro"):
            nueva_venta = models.VentaDirectaRegistro(
                profesional_id=producto.profesional_id,
                producto_id=producto.id,
                nombre_producto=producto.nombre,
                cantidad=float(data.cantidad),
                precio_unitario=precio_unit,
                total_usd=total_venta,
                fecha_venta=fecha_venta_salon,
            )
            db.add(nueva_venta)
        elif hasattr(models, "VentaProducto"):
            nueva_venta = models.VentaProducto(
                profesional_id=producto.profesional_id,
                producto_id=producto.id,
                cantidad=float(data.cantidad),
                total_usd=total_venta,
            )
            db.add(nueva_venta)

        db.commit()
        return {
            "mensaje": "¡Venta directa registrada, stock descontado e ingresos sumados a la contabilidad con éxito!",
            "total_usd": total_venta,
        }

    raise HTTPException(status_code=500, detail="Módulo no disponible.")

# ==========================================
# VALIDACIÓN UNIFICADA DE PLAN Y ESTADO DE CUENTA
# ==========================================
def validar_acceso_analitica_y_plan(
    prof: models.Profesional,
    db: Session,
    especialista: str = "todos",
    requiere_analitica_avanzada: bool = False,
):
    """
    Unifica la validación de estado_cuenta / suspendido_multa y plan
    (gratuito, profesional, elite) para endpoints analíticos y de estadísticas.
    """
    verificar_vencimiento_socio(prof, db)

    estado_cta = (prof.estado_cuenta or "activo").strip().lower()
    plan = (prof.plan or "gratuito").strip().lower()
    esp_param = (especialista or "todos").strip()

    if estado_cta == "baneado":
        raise HTTPException(
            status_code=403,
            detail="⚠️ Su cuenta de socio se encuentra inhabilitada.",
        )

    if plan == "suspendido_multa" or estado_cta == "suspendido":
        raise HTTPException(
            status_code=403,
            detail="⚠️ Su cuenta está suspendida por multa/vencimiento. Regularice su suscripción para acceder a métricas y estadísticas.",
        )

    if requiere_analitica_avanzada and plan == "gratuito":
        raise HTTPException(
            status_code=403,
            detail="⚠️ El módulo de estadísticas avanzadas es exclusivo de los planes Profesional ($15) y Elite ($29).",
        )

    if plan != "elite" and esp_param.lower() != "todos":
        raise HTTPException(
            status_code=403,
            detail="⚠️ Filtrar estadísticas por especialista es exclusivo del Plan Elite ($29).",
        )

    return plan


def _coincide_periodo_analitico(dt_obj, periodo: str, hoy_date: datetime.date, ahora_dt: datetime.datetime) -> bool:
    if not dt_obj:
        return False
    p = (periodo or "mes").strip().lower()
    if p in ("historico", "todo", "all"):
        return True
    f_date = dt_obj.date()
    if p in ("hoy", "dia"):
        return f_date == hoy_date
    if p == "semana":
        return 0 <= (hoy_date - f_date).days <= 7
    if p == "mes":
        return dt_obj.month == hoy_date.month and dt_obj.year == hoy_date.year
    return True


def _resolver_especialista_id(
    db: Session,
    profesional_id: int,
    especialista: str,
) -> tuple[int | None, dict[int, str]]:
    personal_list = db.query(models.Personal).filter(
        models.Personal.profesional_id == profesional_id
    ).all()
    personal_map = {p.id: p.nombre for p in personal_list}

    esp_str = (especialista or "todos").strip()
    if not esp_str or esp_str.lower() == "todos":
        return None, personal_map

    if esp_str.isdigit():
        esp_id = int(esp_str)
        if esp_id not in personal_map:
            raise HTTPException(status_code=404, detail="⚠️ Especialista no encontrado en este salón.")
        return esp_id, personal_map

    esp_lower = esp_str.lower()
    for p in personal_list:
        if (p.nombre or "").strip().lower() == esp_lower:
            return p.id, personal_map

    raise HTTPException(status_code=404, detail="⚠️ Especialista no válido para este salón.")


# ==========================================
# ENDPOINT: DASHBOARD FINANCIERO Y ANALÍTICO
# ==========================================
@app.get("/api/profesional/{profesional_id}/dashboard-stats")
def obtener_dashboard_stats(
    profesional_id: int,
    periodo: str = "mes",
    especialista: str = "todos",
    prof: models.Profesional = Depends(get_current_profesional),
    db: Session = Depends(get_db),
):
    verificar_propiedad_socio(profesional_id, prof)
    plan = validar_acceso_analitica_y_plan(
        prof=prof,
        db=db,
        especialista=especialista,
        requiere_analitica_avanzada=False,
    )

    esp_id, _ = _resolver_especialista_id(db, profesional_id, especialista)

    citas_q = db.query(models.Cita).filter(models.Cita.profesional_id == profesional_id)
    if esp_id is not None:
        citas_q = citas_q.filter(models.Cita.personal_id == esp_id)
    citas = citas_q.all()

    tz_salon = getattr(prof, "timezone", "America/Caracas") or "America/Caracas"
    hoy = get_salon_now(tz_salon)
    hoy_date = hoy.date()
    ahora_dt = hoy.replace(tzinfo=None)

    ingresos_hoy = 0.0
    ingresos_semana = 0.0
    ingresos_mes = 0.0

    citas_filtradas = []
    for c in citas:
        if not c.fecha_hora_inicio:
            continue
        f_cita = c.fecha_hora_inicio
        monto = float(c.monto_pagado or 0.0)
        es_valida = c.estado != "cancelada"

        if f_cita.date() == hoy_date and es_valida:
            ingresos_hoy += monto

        if 0 <= (hoy_date - f_cita.date()).days <= 7 and es_valida:
            ingresos_semana += monto

        if f_cita.month == hoy.month and f_cita.year == hoy.year and es_valida:
            ingresos_mes += monto

        if _coincide_periodo_analitico(f_cita, periodo, hoy_date, ahora_dt):
            citas_filtradas.append(c)

    # Ventas directas y gastos aplican a vista global (cuando no se filtra por un especialista individual)
    total_bruto_ventas = 0.0
    if esp_id is None:
        if hasattr(models, "VentaDirectaRegistro"):
            ventas_reg = db.query(models.VentaDirectaRegistro).filter(
                models.VentaDirectaRegistro.profesional_id == profesional_id
            ).all()
            for vr in ventas_reg:
                if _coincide_periodo_analitico(vr.fecha_venta, periodo, hoy_date, ahora_dt):
                    total_bruto_ventas += float(vr.total_usd or 0.0)
        elif hasattr(models, "VentaProducto"):
            ventas_prod = db.query(models.VentaProducto).filter(
                models.VentaProducto.profesional_id == profesional_id
            ).all()
            for vp in ventas_prod:
                if _coincide_periodo_analitico(vp.fecha_venta, periodo, hoy_date, ahora_dt):
                    total_bruto_ventas += float(vp.total_usd or 0.0)

    ingresos_periodo_citas = sum(
        float(c.monto_pagado or 0.0) for c in citas_filtradas if c.estado != "cancelada"
    )
    total_bruto_periodo = ingresos_periodo_citas + total_bruto_ventas

    total_gastos = 0.0
    if esp_id is None and hasattr(models, "GastoLogistica"):
        gastos = db.query(models.GastoLogistica).filter(
            models.GastoLogistica.profesional_id == profesional_id
        ).all()
        for g in gastos:
            f_g = getattr(g, "fecha_gasto", None)
            if _coincide_periodo_analitico(f_g, periodo, hoy_date, ahora_dt):
                total_gastos += float(g.monto_usd or 0.0)

    neto_real = total_bruto_periodo - total_gastos

    ingresos_por_fecha = {}
    for c in citas_filtradas:
        if c.estado == "cancelada" or not c.fecha_hora_inicio:
            continue
        f_str = c.fecha_hora_inicio.strftime("%Y-%m-%d")
        ingresos_por_fecha[f_str] = ingresos_por_fecha.get(f_str, 0.0) + float(c.monto_pagado or 0.0)

    fechas_ordenadas = sorted(ingresos_por_fecha.keys())
    completadas_cnt = sum(1 for c in citas_filtradas if c.estado == "completada")
    pendientes_cnt = sum(1 for c in citas_filtradas if c.estado == "pendiente")
    confirmadas_cnt = sum(1 for c in citas_filtradas if c.estado == "confirmada")
    canceladas_cnt = sum(1 for c in citas_filtradas if c.estado == "cancelada")
    moneda_final, simbolo_moneda = resolver_moneda_profesional(prof)

    return {
        "plan": plan,
        "estado_cuenta": prof.estado_cuenta,
        "moneda": moneda_final,
        "ingresos_hoy": round(ingresos_hoy, 2),
        "ingresos_semana": round(ingresos_semana, 2),
        "ingresos_mes": round(ingresos_mes, 2),
        "total_bruto": round(total_bruto_periodo, 2),
        "citas_completadas": completadas_cnt,
        "total_gastos": round(total_gastos, 2),
        "neto_real": round(neto_real, 2),
        "simbolo": simbolo_moneda,
        "kpis": {
            "moneda": moneda_final,
            "simbolo": simbolo_moneda,
            "ingresos_hoy": round(ingresos_hoy, 2),
            "ingresos_semana": round(ingresos_semana, 2),
            "ingresos_mes": round(ingresos_mes, 2),
            "total_bruto": round(total_bruto_periodo, 2),
            "citas_completadas": completadas_cnt,
            "total_gastos": round(total_gastos, 2),
            "neto_real": round(neto_real, 2),
        },
        "grafico_tendencia": {
            "labels": fechas_ordenadas,
            "valores": [round(ingresos_por_fecha[f], 2) for f in fechas_ordenadas],
        },
        "grafico_estados": {
            "labels": ["Completadas", "Pendientes", "Confirmadas", "Canceladas"],
            "valores": [completadas_cnt, pendientes_cnt, confirmadas_cnt, canceladas_cnt],
        },
    }


# ==========================================
# ENDPOINT: ESTADÍSTICAS Y DATOS ANALÍTICOS
# ==========================================
@app.get("/api/profesional/{profesional_id}/estadisticas")
def obtener_estadisticas_profesional(
    profesional_id: int,
    periodo: str = "mes",
    especialista: str = "todos",
    prof: models.Profesional = Depends(get_current_profesional),
    db: Session = Depends(get_db),
):
    verificar_propiedad_socio(profesional_id, prof)
    plan = validar_acceso_analitica_y_plan(
        prof=prof,
        db=db,
        especialista=especialista,
        requiere_analitica_avanzada=True,
    )

    verificar_y_sellar_cierres_pendientes(db, profesional_id)

    tz_salon = getattr(prof, "timezone", "America/Caracas") or "America/Caracas"
    ahora_salon = get_salon_now(tz_salon)
    hoy_date = ahora_salon.date()
    ahora_dt = ahora_salon.replace(tzinfo=None)

    esp_id, personal_map = _resolver_especialista_id(db, profesional_id, especialista)
    servicios_map = {
        s.id: s.nombre
        for s in db.query(models.Servicio).filter(models.Servicio.profesional_id == profesional_id).all()
    }

    citas_q = db.query(models.Cita).filter(models.Cita.profesional_id == profesional_id)
    if esp_id is not None:
        citas_q = citas_q.filter(models.Cita.personal_id == esp_id)
    citas = citas_q.all()

    citas_filtradas = [
        c for c in citas
        if _coincide_periodo_analitico(c.fecha_hora_inicio, periodo, hoy_date, ahora_dt)
    ]

    total_citas = len(citas_filtradas)
    citas_completadas = sum(1 for c in citas_filtradas if c.estado == "completada")
    citas_pendientes = sum(1 for c in citas_filtradas if c.estado in ["pendiente", "confirmada"])
    citas_canceladas = sum(1 for c in citas_filtradas if c.estado == "cancelada")

    ingresos_totales_citas = sum(
        float(c.monto_pagado or 0.0)
        for c in citas_filtradas
        if c.estado != "cancelada"
    )

    ingresos_totales_ventas = 0.0
    if esp_id is None:
        if hasattr(models, "VentaDirectaRegistro"):
            v_reg = db.query(models.VentaDirectaRegistro).filter(
                models.VentaDirectaRegistro.profesional_id == profesional_id
            ).all()
            ingresos_totales_ventas = sum(
                float(vr.total_usd or 0.0)
                for vr in v_reg
                if _coincide_periodo_analitico(vr.fecha_venta, periodo, hoy_date, ahora_dt)
            )
        elif hasattr(models, "VentaProducto"):
            v_prod = db.query(models.VentaProducto).filter(
                models.VentaProducto.profesional_id == profesional_id
            ).all()
            ingresos_totales_ventas = sum(
                float(vp.total_usd or 0.0)
                for vp in v_prod
                if _coincide_periodo_analitico(vp.fecha_venta, periodo, hoy_date, ahora_dt)
            )

    ingresos_totales_usd = ingresos_totales_citas + ingresos_totales_ventas

    gastos_totales_usd = 0.0
    if esp_id is None and hasattr(models, "GastoLogistica"):
        gastos = db.query(models.GastoLogistica).filter(
            models.GastoLogistica.profesional_id == profesional_id
        ).all()
        gastos_totales_usd = sum(
            float(g.monto_usd or 0.0)
            for g in gastos
            if _coincide_periodo_analitico(getattr(g, "fecha_gasto", None), periodo, hoy_date, ahora_dt)
        )

    ingresos_por_fecha = {}
    ingresos_por_servicio = {}
    ingresos_por_especialista = {}

    for c in citas_filtradas:
        if c.estado == "cancelada" or not c.fecha_hora_inicio:
            continue

        f_str = c.fecha_hora_inicio.strftime("%Y-%m-%d")
        monto = float(c.monto_pagado or 0.0)

        ingresos_por_fecha[f_str] = ingresos_por_fecha.get(f_str, 0.0) + monto

        n_serv = servicios_map.get(c.servicio_id, "Desconocido")
        ingresos_por_servicio[n_serv] = ingresos_por_servicio.get(n_serv, 0.0) + monto

        n_pers = personal_map.get(c.personal_id, "General / Sin Asignar") if c.personal_id else "General / Sin Asignar"
        ingresos_por_especialista[n_pers] = ingresos_por_especialista.get(n_pers, 0.0) + monto

    fechas_ordenadas = sorted(ingresos_por_fecha.keys())

    return {
        "plan": plan,
        "especialista_filtro": especialista,
        "totales": {
            "total_citas": total_citas,
            "citas_completadas": citas_completadas,
            "citas_pendientes": citas_pendientes,
            "citas_canceladas": citas_canceladas,
            "ingresos_totales_usd": round(ingresos_totales_usd, 2),
            "gastos_totales_usd": round(gastos_totales_usd, 2),
            "balance_neto_usd": round(ingresos_totales_usd - gastos_totales_usd, 2),
        },
        "ingresos_por_fecha": {
            "fechas": fechas_ordenadas,
            "totales": [round(ingresos_por_fecha[f], 2) for f in fechas_ordenadas],
        },
        "distribucion_servicios": [
            {"nombre": k, "total": round(v, 2)}
            for k, v in sorted(ingresos_por_servicio.items(), key=lambda item: item[1], reverse=True)
        ],
        "distribucion_especialistas": [
            {"nombre": k, "total": round(v, 2)}
            for k, v in sorted(ingresos_por_especialista.items(), key=lambda item: item[1], reverse=True)
        ],
    }

# ==========================================
# ENDPOINT: HISTORIAL DE CIERRES DIARIOS
# ==========================================
@app.get("/api/profesional/{profesional_id}/historial-cierres-diarios")
def obtener_historial_cierres_diarios(
    profesional_id: int, 
    personal_id: int = None, 
    page: int = 1, 
    limit: int = 5, 
    prof: models.Profesional = Depends(get_current_profesional),
    db: Session = Depends(get_db)
):
    # 🛡️ PROTECCIÓN IDOR MULTI-TENANT #3
    verificar_propiedad_socio(profesional_id, prof)
    
    verificar_y_sellar_cierres_pendientes(db, profesional_id)
    
    q = db.query(models.CierreCajaDiario).filter(models.CierreCajaDiario.profesional_id == profesional_id)
    if personal_id:
        q = q.filter(models.CierreCajaDiario.personal_id == personal_id)

    total_registros = q.count()
    offset = (page - 1) * limit
    cierres = q.order_by(models.CierreCajaDiario.fecha.asc()).offset(offset).limit(limit).all()

    resultado = []
    for c in cierres:
        esp = db.query(models.Personal).filter(models.Personal.id == c.personal_id, models.Personal.profesional_id == profesional_id).first()
        resultado.append({
            "id": c.id,
            "fecha": c.fecha,
            "personal_id": c.personal_id,
            "nombre_especialista": esp.nombre if esp else "Especialista",
            "citas_completadas_count": c.citas_completadas_count,
            "citas_completadas": c.citas_completadas_count,
            "total_bruto": c.total_bruto,
            "total_iva": c.total_iva,
            "comision_especialista": c.comision_especialista,
            "ganancia_salon": c.ganancia_salon,
            "tasa_bcv_cierre": c.tasa_bcv_cierre,
            "monto_bs_total": c.monto_bs_total
        })

    return {
        "total": total_registros,
        "page": page,
        "limit": limit,
        "total_paginas": (total_registros + limit - 1) // limit if limit > 0 else 1,
        "cierres": resultado
    }


# ==========================================
# ENDPOINT COMPATIBLE: CIERRES POR ESPECIALISTA
# ==========================================
@app.get("/api/profesional/{profesional_id}/cierres-especialista/{personal_id}")
def obtener_cierre_por_especialista(
    profesional_id: int,
    personal_id: int,
    prof: models.Profesional = Depends(get_current_profesional),
    db: Session = Depends(get_db)
):
    verificar_propiedad_socio(profesional_id, prof)
    verificar_y_sellar_cierres_pendientes(db, profesional_id)

    cierres = db.query(models.CierreCajaDiario).filter(
        models.CierreCajaDiario.profesional_id == profesional_id,
        models.CierreCajaDiario.personal_id == personal_id
    ).order_by(models.CierreCajaDiario.fecha.desc(), models.CierreCajaDiario.id.desc()).all()

    esp = db.query(models.Personal).filter(
        models.Personal.id == personal_id,
        models.Personal.profesional_id == profesional_id
    ).first()
    nombre_esp = esp.nombre if esp else "Especialista"

    return [
        {
            "id": c.id,
            "fecha": c.fecha,
            "personal_id": c.personal_id,
            "nombre_especialista": nombre_esp,
            "citas_completadas_count": c.citas_completadas_count,
            "total_bruto": c.total_bruto,
            "total_iva": c.total_iva,
            "comision_especialista": c.comision_especialista,
            "ganancia_salon": c.ganancia_salon,
            "tasa_bcv_cierre": c.tasa_bcv_cierre,
            "monto_bs_total": c.monto_bs_total
        }
        for c in cierres
    ]

# ==========================================
# FUNCIÓN AUXILIAR PARA GENERAR PDF CONTABLE
# ==========================================
def generar_pdf_contable(
    prof,
    citas_filtradas,
    gastos,
    periodo,
    especialista,
    simbolo,
    es_venezuela,
    tasa_actual,
    db,
    desde=None,
    hasta=None,
    divisor_imp=1.16,
):
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=landscape(letter),
        rightMargin=25,
        leftMargin=25,
        topMargin=25,
        bottomMargin=25,
    )
    elements = []

    styles = getSampleStyleSheet()
    estilo_titulo = ParagraphStyle(
        "TituloPDF",
        parent=styles["Heading1"],
        fontSize=15,
        textColor=colors.HexColor("#111827"),
        spaceAfter=4,
    )
    estilo_sub = ParagraphStyle(
        "SubPDF",
        parent=styles["Normal"],
        fontSize=8.5,
        textColor=colors.HexColor("#6B7280"),
        spaceAfter=12,
    )

    tz_salon = getattr(prof, "timezone", "America/Caracas") or "America/Caracas"
    ahora_salon = get_salon_now(tz_salon)
    divisor_val = float(divisor_imp or 1.0)
    if divisor_val <= 0:
        divisor_val = 1.0

    elements.append(Paragraph(f"Reporte Financiero y Contable - {prof.nombre_negocio}", estilo_titulo))
    rango_txt = f"Rango: {desde} al {hasta}" if (desde and hasta) else f"Período: {periodo.capitalize()}"
    sub_txt = f"Generado: {ahora_salon.strftime('%Y-%m-%d %H:%M')} | {rango_txt} | Moneda: {simbolo}"
    elements.append(Paragraph(sub_txt, estilo_sub))

    headers = [
        "ID",
        "Clienta",
        "WhatsApp",
        "Servicio",
        "Especialista",
        "Fecha",
        "Estado",
        "Ref",
        f"Bruto ({simbolo})",
        f"Neto s/Imp",
        "IVA",
    ]
    if es_venezuela:
        headers.extend(["Tasa", "Bruto Bs", "Neto Bs", "Total Bs"])

    data = [headers]

    for idx, c in enumerate(citas_filtradas):
        serv = (
            db.query(models.Servicio)
            .filter(models.Servicio.id == c.servicio_id, models.Servicio.profesional_id == prof.id)
            .first()
        )
        pers = (
            db.query(models.Personal)
            .filter(models.Personal.id == c.personal_id, models.Personal.profesional_id == prof.id)
            .first()
            if c.personal_id
            else None
        )

        nombre_servicio = serv.nombre if serv else "Servicio"
        nombre_personal = pers.nombre if pers else "General"

        if c.estado == "cancelada":
            bruto = 0.0
            neto_s_imp = 0.0
            iva = 0.0
        else:
            bruto = float(c.monto_pagado or 0.0)
            neto_s_imp = bruto / divisor_val
            iva = bruto - neto_s_imp

        fecha_c = c.fecha_hora_inicio.strftime("%m-%d %H:%M") if c.fecha_hora_inicio else ""

        row = [
            str(idx + 1),
            str(c.nombre_clienta)[:14],
            str(c.whatsapp_clienta or "")[:12],
            str(nombre_servicio)[:14],
            str(nombre_personal)[:12],
            fecha_c,
            str(c.estado),
            str(c.referencia_pago_movil or "")[:10],
            f"{bruto:.2f}",
            f"{neto_s_imp:.2f}",
            f"{iva:.2f}",
        ]
        if es_venezuela and tasa_actual is not None:
            tasa_cita = float(getattr(c, "tasa_bcv_historica", None) or tasa_actual)
            row.extend([
                f"{tasa_cita:.2f}",
                f"{bruto * tasa_cita:.2f}",
                f"{neto_s_imp * tasa_cita:.2f}",
                f"{bruto * tasa_cita:.2f}",
            ])
        data.append(row)

    t = Table(data, repeatRows=1)
    t.setStyle(
        TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#374151")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, 0), 7.5),
            ("BOTTOMPADDING", (0, 0), (-1, 0), 5),
            ("ALIGN", (0, 0), (-1, -1), "CENTER"),
            ("FONTNAME", (0, 1), (-1, -1), "Helvetica"),
            ("FONTSIZE", (0, 1), (-1, -1), 7),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#D1D5DB")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F9FAFB")]),
        ])
    )

    elements.append(t)
    doc.build(elements)
    buffer.seek(0)
    return buffer

@app.get("/api/profesional/{profesional_id}/exportar-reporte-contable")
def exportar_reporte_contable(
    profesional_id: int,
    formato: str = "xlsx",
    format: str = None,
    especialista: str = "todos",
    periodo: str = "mes",
    desde: str = None,
    hasta: str = None,
    prof: models.Profesional = Depends(get_current_profesional),
    db: Session = Depends(get_db),
):
    verificar_propiedad_socio(profesional_id, prof)

    plan = (prof.plan or "gratuito").lower()
    if plan == "gratuito":
        raise HTTPException(
            status_code=403,
            detail="⚠️ El Plan Gratuito no incluye la exportación de reportes contables.",
        )

    personal_id_filtrar = None
    nombre_esp_txt = "Todos los Especialistas"

    if especialista and especialista.lower() != "todos":
        try:
            if especialista.isdigit():
                personal_id_filtrar = int(especialista)
                esp_obj = (
                    db.query(models.Personal)
                    .filter(
                        models.Personal.id == personal_id_filtrar,
                        models.Personal.profesional_id == profesional_id,
                    )
                    .first()
                )
                if esp_obj:
                    nombre_esp_txt = f"Especialista: {esp_obj.nombre}"
            else:
                esp_obj = (
                    db.query(models.Personal)
                    .filter(
                        models.Personal.profesional_id == profesional_id,
                        models.Personal.nombre.ilike(f"%{especialista.replace('%20', ' ')}%"),
                    )
                    .first()
                )
                if esp_obj:
                    personal_id_filtrar = esp_obj.id
                    nombre_esp_txt = f"Especialista: {esp_obj.nombre}"
        except Exception:
            personal_id_filtrar = None

    if plan == "profesional" and especialista != "todos":
        raise HTTPException(
            status_code=403,
            detail="⚠️ En el Plan Profesional solo puedes descargar el reporte global. Actualiza a Elite ($29) para reportes por especialista.",
        )

    citas_query = db.query(models.Cita).filter(models.Cita.profesional_id == profesional_id)
    if personal_id_filtrar is not None:
        citas_query = citas_query.filter(models.Cita.personal_id == personal_id_filtrar)

    citas = citas_query.all()

    tz_salon = getattr(prof, "timezone", "America/Caracas") or "America/Caracas"
    hoy = get_salon_now(tz_salon)
    ahora_dt = hoy.replace(tzinfo=None)

    def parsear_fecha_flexible(fecha_str: str, es_fin: bool = False) -> datetime.datetime | None:
        if not fecha_str or not str(fecha_str).strip():
            return None
        f_val = str(fecha_str).strip()
        formatos = [
            "%Y-%m-%d",
            "%d/%m/%Y",
            "%m/%d/%Y",
            "%Y-%m-%d %H:%M:%S",
            "%d/%m/%Y %H:%M",
            "%m/%d/%Y %H:%M",
            "%Y-%m-%d %H:%M",
            "%d/%m/%Y %I:%M %p",
            "%m/%d/%Y %I:%M %p",
        ]
        dt_parsed = None
        for fmt in formatos:
            try:
                dt_parsed = datetime.datetime.strptime(f_val, fmt)
                break
            except ValueError:
                continue
        if dt_parsed and len(f_val) <= 10:
            if es_fin:
                dt_parsed = datetime.datetime(dt_parsed.year, dt_parsed.month, dt_parsed.day, 23, 59, 59)
            else:
                dt_parsed = datetime.datetime(dt_parsed.year, dt_parsed.month, dt_parsed.day, 0, 0, 0)
        return dt_parsed

    dt_desde_obj = parsear_fecha_flexible(desde, es_fin=False) if desde else None
    dt_hasta_obj = parsear_fecha_flexible(hasta, es_fin=True) if hasta else None

    citas_filtradas = []
    for c in citas:
        if not c.fecha_hora_inicio:
            continue
        f_cita = c.fecha_hora_inicio

        if dt_desde_obj or dt_hasta_obj:
            if dt_desde_obj and f_cita < dt_desde_obj:
                continue
            if dt_hasta_obj and f_cita > dt_hasta_obj:
                continue
        else:
            if periodo == "dia" and f_cita.date() != hoy.date():
                continue
            if periodo == "semana" and (ahora_dt - f_cita).days > 7:
                continue
            if periodo == "mes" and (f_cita.month != hoy.month or f_cita.year != hoy.year):
                continue

        citas_filtradas.append(c)

    ventas_directas_filtradas = []
    if especialista == "todos" or personal_id_filtrar is None:
        if hasattr(models, "VentaDirectaRegistro"):
            v_reg = (
                db.query(models.VentaDirectaRegistro)
                .filter(models.VentaDirectaRegistro.profesional_id == profesional_id)
                .all()
            )
            for vr in v_reg:
                if not vr.fecha_venta:
                    continue
                f_v = vr.fecha_venta
                if dt_desde_obj or dt_hasta_obj:
                    if dt_desde_obj and f_v < dt_desde_obj:
                        continue
                    if dt_hasta_obj and f_v > dt_hasta_obj:
                        continue
                else:
                    if periodo == "dia" and f_v.date() != hoy.date():
                        continue
                    if periodo == "semana" and (ahora_dt - f_v).days > 7:
                        continue
                    if periodo == "mes" and (vr.fecha_venta.month != hoy.month or vr.fecha_venta.year != hoy.year):
                        continue
                ventas_directas_filtradas.append(vr)
        elif hasattr(models, "VentaProducto"):
            v_prod = (
                db.query(models.VentaProducto)
                .filter(models.VentaProducto.profesional_id == profesional_id)
                .all()
            )
            for vp in v_prod:
                if not vp.fecha_venta:
                    continue
                f_v = vp.fecha_venta
                if dt_desde_obj or dt_hasta_obj:
                    if dt_desde_obj and f_v < dt_desde_obj:
                        continue
                    if dt_hasta_obj and f_v > dt_hasta_obj:
                        continue
                else:
                    if periodo == "dia" and f_v.date() != hoy.date():
                        continue
                    if periodo == "semana" and (ahora_dt - f_v).days > 7:
                        continue
                    if periodo == "mes" and (vp.fecha_venta.month != hoy.month or vp.fecha_venta.year != hoy.year):
                        continue
                ventas_directas_filtradas.append(vp)

    gastos = []
    if (especialista == "todos" or personal_id_filtrar is None) and hasattr(models, "GastoLogistica"):
        gastos = (
            db.query(models.GastoLogistica)
            .filter(models.GastoLogistica.profesional_id == profesional_id)
            .all()
        )

    multas = []
    if hasattr(models, "MultaEspecialista"):
        m_query = db.query(models.MultaEspecialista).filter(
            models.MultaEspecialista.profesional_id == profesional_id
        )
        if personal_id_filtrar is not None:
            m_query = m_query.filter(models.MultaEspecialista.personal_id == personal_id_filtrar)
        multas = m_query.all()

    pais_socio = str(prof.pais or "VE").strip().upper()
    es_ve = _es_venezuela_cfg(prof.pais)
    divisor_imp = obtener_divisor_iva(prof.pais)
    if divisor_imp <= 0:
        divisor_imp = 1.0
    tasa_actual = leer_tasa_local(db) if es_ve else None
    simbolo = prof.simbolo_moneda or "$"

    fmt_activo = (format or formato or "xlsx").strip().lower()

    if fmt_activo == "pdf":
        pdf_buffer = generar_pdf_contable(
            prof=prof,
            citas_filtradas=citas_filtradas,
            gastos=gastos,
            periodo=periodo,
            especialista=especialista,
            simbolo=simbolo,
            es_venezuela=es_ve,
            tasa_actual=tasa_actual,
            db=db,
            desde=desde,
            hasta=hasta,
            divisor_imp=divisor_imp,
        )
        filename_pdf = f"Reporte_Contable_{int(time.time())}.pdf"
        return StreamingResponse(
            pdf_buffer,
            media_type="application/pdf",
            headers={"Content-Disposition": f"attachment; filename={filename_pdf}"},
        )

    total_bruto_citas = sum(
        [float(c.monto_pagado or 0.0) for c in citas_filtradas if c.estado != "cancelada"]
    )

    total_bruto_ventas = 0.0
    for vd in ventas_directas_filtradas:
        val_t = getattr(vd, "total_usd", None) or (
            getattr(vd, "cantidad", 1.0) * getattr(vd, "precio_unitario", 0.0)
        )
        total_bruto_ventas += float(val_t or 0.0)

    total_bruto_usd = total_bruto_citas + total_bruto_ventas
    total_neto_usd = total_bruto_usd / divisor_imp
    total_iva_usd = total_bruto_usd - total_neto_usd
    total_gastos_usd = sum([float(g.monto_usd or 0.0) for g in gastos])
    total_multas_cobradas_usd = sum(
        [float(m.monto_original or 0.0) for m in multas if m.estado_pago == "pagada"]
    )

    neto_final_usd = total_bruto_usd - total_gastos_usd + total_multas_cobradas_usd

    datos_tabla = []
    for c in citas_filtradas:
        serv = (
            db.query(models.Servicio)
            .filter(models.Servicio.id == c.servicio_id, models.Servicio.profesional_id == profesional_id)
            .first()
        )
        pers = (
            db.query(models.Personal)
            .filter(models.Personal.id == c.personal_id, models.Personal.profesional_id == profesional_id)
            .first()
            if c.personal_id
            else None
        )

        nombre_servicio = serv.nombre if serv else "Desconocido"
        nombre_personal = pers.nombre if pers else "General"

        if c.estado == "cancelada":
            bruto = 0.0
            neto_s_imp = 0.0
            iva = 0.0
        else:
            bruto = float(c.monto_pagado or 0.0)
            neto_s_imp = bruto / divisor_imp
            iva = bruto - neto_s_imp

        fecha_str_xlsx = ""
        if c.fecha_hora_inicio:
            fecha_str_xlsx = (
                c.fecha_hora_inicio.strftime("%m/%d/%Y %H:%M")
                if pais_socio == "US"
                else c.fecha_hora_inicio.strftime("%d/%m/%Y %I:%M %p")
            )

        item_dict = {
            "ID Cita": c.id,
            "Clienta": c.nombre_clienta,
            "Servicio": nombre_servicio,
            "Especialista": nombre_personal,
            "Fecha": fecha_str_xlsx,
            "Estado": c.estado,
            "Ref Pago": str(c.referencia_pago_movil or ""),
            "Bruto": round(bruto, 2),
            "Neto sin Imp": round(neto_s_imp, 2),
            "IVA": round(iva, 2),
        }

        if es_ve and tasa_actual is not None:
            tasa_cita = float(getattr(c, "tasa_bcv_historica", None) or tasa_actual)
            item_dict["Tasa BCV"] = round(tasa_cita, 2)
            item_dict["Bruto Bs"] = round(bruto * tasa_cita, 2)
            item_dict["Neto Bs"] = round(neto_s_imp * tasa_cita, 2)
            item_dict["Total Bs c/IVA"] = round(bruto * tasa_cita, 2)

        datos_tabla.append(item_dict)

    if fmt_activo == "csv":
        csv_buffer = io.StringIO()
        writer = csv.writer(csv_buffer)

        csv_headers = [
            "ID Cita",
            "Clienta",
            "Servicio",
            "Especialista",
            "Fecha",
            "Estado",
            "Ref Pago",
            f"Bruto ({simbolo})",
            f"Neto sin Imp ({simbolo})",
            f"IVA ({simbolo})",
        ]
        if es_ve and tasa_actual is not None:
            csv_headers.extend(["Tasa BCV", "Bruto Bs", "Neto Bs", "Total Bs c/IVA"])

        writer.writerow(csv_headers)
        for item in datos_tabla:
            row_csv = [
                item["ID Cita"],
                item["Clienta"],
                item["Servicio"],
                item["Especialista"],
                item["Fecha"],
                item["Estado"],
                item["Ref Pago"],
                f"{float(item['Bruto']):.2f}",
                f"{float(item['Neto sin Imp']):.2f}",
                f"{float(item['IVA']):.2f}",
            ]
            if es_ve and tasa_actual is not None:
                row_csv.extend([
                    f"{float(item['Tasa BCV']):.2f}",
                    f"{float(item['Bruto Bs']):.2f}",
                    f"{float(item['Neto Bs']):.2f}",
                    f"{float(item['Total Bs c/IVA']):.2f}",
                ])
            writer.writerow(row_csv)

        writer.writerow([])
        writer.writerow(["RESUMEN FINANCIERO", f"Moneda ({simbolo})"])
        writer.writerow([f"Total Bruto Citas ({simbolo})", f"{total_bruto_citas:.2f}"])
        writer.writerow([f"Total Ventas Directas Productos ({simbolo})", f"{total_bruto_ventas:.2f}"])
        writer.writerow([f"Total Bruto Recaudado ({simbolo})", f"{total_bruto_usd:.2f}"])
        writer.writerow([f"Total Neto sin Impuesto ({simbolo})", f"{total_neto_usd:.2f}"])
        writer.writerow([f"Total IVA ({simbolo})", f"{total_iva_usd:.2f}"])
        if personal_id_filtrar is None:
            writer.writerow([f"Total Gastos / Insumos ({simbolo})", f"{total_gastos_usd:.2f}"])
        writer.writerow([f"Ingresos por Multas Cobradas ({simbolo})", f"{total_multas_cobradas_usd:.2f}"])
        writer.writerow([f"Balance Neto Real ({simbolo})", f"{neto_final_usd:.2f}"])

        if es_ve and tasa_actual is not None:
            writer.writerow([])
            writer.writerow(["RESUMEN FINANCIERO EN BS.", "Monto (Bs.)"])
            writer.writerow(["Tasa BCV Referencia", f"{tasa_actual:.2f}"])
            writer.writerow(["Total Bruto Citas (Bs.)", f"{total_bruto_citas * tasa_actual:.2f}"])
            writer.writerow(["Total Ventas Directas Productos (Bs.)", f"{total_bruto_ventas * tasa_actual:.2f}"])
            writer.writerow(["Total Bruto Recaudado (Bs.)", f"{total_bruto_usd * tasa_actual:.2f}"])
            writer.writerow(["Total Neto sin Impuesto (Bs.)", f"{total_neto_usd * tasa_actual:.2f}"])
            writer.writerow(["Total IVA (Bs.)", f"{total_iva_usd * tasa_actual:.2f}"])
            if personal_id_filtrar is None:
                writer.writerow(["Total Gastos / Insumos (Bs.)", f"{total_gastos_usd * tasa_actual:.2f}"])
            writer.writerow(["Ingresos por Multas Cobradas (Bs.)", f"{total_multas_cobradas_usd * tasa_actual:.2f}"])
            writer.writerow(["Balance Neto Real (Bs.)", f"{neto_final_usd * tasa_actual:.2f}"])

        csv_bytes = io.BytesIO(csv_buffer.getvalue().encode("utf-8-sig"))
        filename_csv = f"Reporte_Contable_{int(time.time())}.csv"
        return StreamingResponse(
            csv_bytes,
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f"attachment; filename={filename_csv}"},
        )

    wb = Workbook()
    ws = wb.active
    ws.title = "Reporte Contable"
    ws.views.sheetView[0].showGridLines = True

    COLOR_HEADER_BG = "374151"
    COLOR_HEADER_FG = "FFFFFF"
    COLOR_ZEBRA = "F9FAFB"
    COLOR_BORDE = "D1D5DB"

    fuente_titulo = Font(name="Calibri", size=14, bold=True, color="111827")
    fuente_sub = Font(name="Calibri", size=10, italic=True, color="6B7280")
    fuente_header = Font(name="Calibri", size=11, bold=True, color=COLOR_HEADER_FG)
    fuente_datos = Font(name="Calibri", size=11, color="374151")
    fuente_resumen = Font(name="Calibri", size=11, bold=True, color="111827")

    fill_header = PatternFill(start_color=COLOR_HEADER_BG, end_color=COLOR_HEADER_BG, fill_type="solid")
    fill_zebra = PatternFill(start_color=COLOR_ZEBRA, end_color=COLOR_ZEBRA, fill_type="solid")

    borde_celda = Border(
        left=Side(style="thin", color=COLOR_BORDE),
        right=Side(style="thin", color=COLOR_BORDE),
        top=Side(style="thin", color=COLOR_BORDE),
        bottom=Side(style="thin", color=COLOR_BORDE),
    )

    ws.append([f"Reporte Financiero y Contable - {prof.nombre_negocio}"])
    ws.cell(row=1, column=1).font = fuente_titulo

    rango_str_desc = f"Rango: {desde} al {hasta}" if (desde and hasta) else f"Período: {periodo.capitalize()}"
    sub_txt = (
        f"Filtro: {nombre_esp_txt} | {rango_str_desc} | "
        f"Generado: {hoy.strftime('%Y-%m-%d %H:%M')} | Moneda: {simbolo}"
    )
    ws.append([sub_txt])
    ws.cell(row=2, column=1).font = fuente_sub
    ws.append([])

    headers = [
        "ID Cita",
        "Clienta",
        "Servicio",
        "Especialista",
        "Fecha",
        "Estado",
        "Ref Pago",
        f"Bruto ({simbolo})",
        f"Neto sin Imp ({simbolo})",
        f"IVA ({simbolo})",
    ]
    if es_ve and tasa_actual is not None:
        headers.extend(["Tasa BCV", "Bruto Bs", "Neto Bs", "Total Bs c/IVA"])
    ws.append(headers)

    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=4, column=col_idx)
        cell.font = fuente_header
        cell.fill = fill_header
        cell.alignment = Alignment(horizontal="center", vertical="center")
        cell.border = borde_celda

    start_row = 5
    for idx, item in enumerate(datos_tabla):
        r = start_row + idx
        row_vals = [
            item["ID Cita"],
            item["Clienta"],
            item["Servicio"],
            item["Especialista"],
            item["Fecha"],
            item["Estado"],
            item["Ref Pago"],
            float(item["Bruto"]),
            float(item["Neto sin Imp"]),
            float(item["IVA"]),
        ]
        if es_ve and tasa_actual is not None:
            row_vals.extend([
                float(item["Tasa BCV"]),
                float(item["Bruto Bs"]),
                float(item["Neto Bs"]),
                float(item["Total Bs c/IVA"]),
            ])
        ws.append(row_vals)

        is_zebra = r % 2 == 0
        for c_idx in range(1, len(headers) + 1):
            cell = ws.cell(row=r, column=c_idx)
            cell.font = fuente_datos
            cell.border = borde_celda
            if is_zebra:
                cell.fill = fill_zebra

            if c_idx in [8, 9, 10]:
                cell.number_format = f'"{simbolo}"#,##0.00'
                cell.alignment = Alignment(horizontal="right")
            elif es_ve and tasa_actual is not None and c_idx == 11:
                cell.number_format = "#,##0.00"
                cell.alignment = Alignment(horizontal="right")
            elif es_ve and tasa_actual is not None and c_idx in [12, 13, 14]:
                cell.number_format = '"Bs."#,##0.00'
                cell.alignment = Alignment(horizontal="right")
            elif c_idx in [1, 6, 7]:
                cell.alignment = Alignment(horizontal="center")

    end_data_row = start_row + len(datos_tabla)
    resumen_start = end_data_row + 2

    ws.cell(row=resumen_start, column=1, value="RESUMEN FINANCIERO").font = fuente_resumen
    ws.cell(row=resumen_start + 1, column=1, value=f"Total Bruto Citas ({simbolo})").font = fuente_datos
    ws.cell(row=resumen_start + 1, column=2, value=total_bruto_citas).number_format = f'"{simbolo}"#,##0.00'

    ws.cell(row=resumen_start + 2, column=1, value=f"Total Ventas Directas Productos ({simbolo})").font = fuente_datos
    ws.cell(row=resumen_start + 2, column=2, value=total_bruto_ventas).number_format = f'"{simbolo}"#,##0.00'

    ws.cell(row=resumen_start + 3, column=1, value=f"Total Bruto Recaudado ({simbolo})").font = fuente_resumen
    ws.cell(row=resumen_start + 3, column=2, value=total_bruto_usd).number_format = f'"{simbolo}"#,##0.00'

    ws.cell(row=resumen_start + 4, column=1, value=f"Total Neto sin Impuesto ({simbolo})").font = fuente_datos
    ws.cell(row=resumen_start + 4, column=2, value=total_neto_usd).number_format = f'"{simbolo}"#,##0.00'

    ws.cell(row=resumen_start + 5, column=1, value=f"Total IVA ({simbolo})").font = fuente_datos
    ws.cell(row=resumen_start + 5, column=2, value=total_iva_usd).number_format = f'"{simbolo}"#,##0.00'

    fila_actual = resumen_start + 6
    if personal_id_filtrar is None:
        ws.cell(row=fila_actual, column=1, value=f"Total Gastos / Insumos ({simbolo})").font = fuente_datos
        ws.cell(row=fila_actual, column=2, value=total_gastos_usd).number_format = f'"{simbolo}"#,##0.00'
        fila_actual += 1

    ws.cell(row=fila_actual, column=1, value=f"Ingresos por Multas Cobradas ({simbolo})").font = fuente_datos
    ws.cell(row=fila_actual, column=2, value=total_multas_cobradas_usd).number_format = f'"{simbolo}"#,##0.00'
    fila_actual += 1

    ws.cell(row=fila_actual, column=1, value=f"Balance Neto Real ({simbolo})").font = fuente_resumen
    ws.cell(row=fila_actual, column=2, value=neto_final_usd).number_format = f'"{simbolo}"#,##0.00'

    if es_ve and tasa_actual is not None:
        bs_start = fila_actual + 2
        ws.cell(row=bs_start, column=1, value="RESUMEN FINANCIERO EN BS.").font = fuente_resumen
        ws.cell(row=bs_start + 1, column=1, value="Tasa BCV Referencia").font = fuente_datos
        ws.cell(row=bs_start + 1, column=2, value=round(tasa_actual, 2)).number_format = "#,##0.00"

        ws.cell(row=bs_start + 2, column=1, value="Total Bruto Citas (Bs.)").font = fuente_datos
        ws.cell(row=bs_start + 2, column=2, value=round(total_bruto_citas * tasa_actual, 2)).number_format = '"Bs."#,##0.00'

        ws.cell(row=bs_start + 3, column=1, value="Total Ventas Directas Productos (Bs.)").font = fuente_datos
        ws.cell(row=bs_start + 3, column=2, value=round(total_bruto_ventas * tasa_actual, 2)).number_format = '"Bs."#,##0.00'

        ws.cell(row=bs_start + 4, column=1, value="Total Bruto Recaudado (Bs.)").font = fuente_resumen
        ws.cell(row=bs_start + 4, column=2, value=round(total_bruto_usd * tasa_actual, 2)).number_format = '"Bs."#,##0.00'

        ws.cell(row=bs_start + 5, column=1, value="Total Neto sin Impuesto (Bs.)").font = fuente_datos
        ws.cell(row=bs_start + 5, column=2, value=round(total_neto_usd * tasa_actual, 2)).number_format = '"Bs."#,##0.00'

        ws.cell(row=bs_start + 6, column=1, value="Total IVA (Bs.)").font = fuente_datos
        ws.cell(row=bs_start + 6, column=2, value=round(total_iva_usd * tasa_actual, 2)).number_format = '"Bs."#,##0.00'

        fila_bs = bs_start + 7
        if personal_id_filtrar is None:
            ws.cell(row=fila_bs, column=1, value="Total Gastos / Insumos (Bs.)").font = fuente_datos
            ws.cell(row=fila_bs, column=2, value=round(total_gastos_usd * tasa_actual, 2)).number_format = '"Bs."#,##0.00'
            fila_bs += 1

        ws.cell(row=fila_bs, column=1, value="Ingresos por Multas Cobradas (Bs.)").font = fuente_datos
        ws.cell(row=fila_bs, column=2, value=round(total_multas_cobradas_usd * tasa_actual, 2)).number_format = '"Bs."#,##0.00'
        fila_bs += 1

        ws.cell(row=fila_bs, column=1, value="Balance Neto Real (Bs.)").font = fuente_resumen
        ws.cell(row=fila_bs, column=2, value=round(neto_final_usd * tasa_actual, 2)).number_format = '"Bs."#,##0.00'

    for col in ws.columns:
        max_len = max([len(str(cell.value or "")) for cell in col])
        col_letter = get_column_letter(col[0].column)
        ws.column_dimensions[col_letter].width = max(max_len + 5, 20)

    output = io.BytesIO()
    wb.save(output)
    output.seek(0)

    filename_xlsx = f"Reporte_Contable_{int(time.time())}.xlsx"

    return StreamingResponse(
        output,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename={filename_xlsx}"},
    )


# ==========================================
# RUTAS PWA Y CONFIGURACIÓN GENERAL
# ==========================================
@app.get("/manifest.json")
@app.get("/static/manifest.json")
def get_pwa_manifest():
    manifest_path = os.path.join("static", "manifest.json")
    if os.path.exists(manifest_path):
        return FileResponse(manifest_path, media_type="application/json")
    raise HTTPException(status_code=404, detail="Manifest no encontrado")

@app.get("/sw.js")
@app.get("/static/sw.js")
def get_service_worker():
    sw_path = os.path.join("static", "sw.js")
    if os.path.exists(sw_path):
        return FileResponse(sw_path, media_type="application/javascript")
    raise HTTPException(status_code=404, detail="Service Worker no encontrado")

@app.get("/", response_class=HTMLResponse)
@app.get("/landing", response_class=HTMLResponse)
def pagina_principal(request: Request):
    return templates.TemplateResponse(request, "landing.html", {})

@app.get("/api/tasa-bcv")
def obtener_tasa_bcv(db: Session = Depends(get_db)):
    return {"tasa": leer_tasa_local(db), "fecha": str(datetime.date.today())}

# ==========================================
# DETECCIÓN DE PAÍS POR IP (CON CACHÉ TTL 24H)
# ==========================================
_CACHE_PAIS_IP: dict[str, tuple[str, float]] = {}
_TTL_PAIS_IP_SEG = 86400  # 24 horas

_IP_PRIVADA_PREFIXES = (
    "127.", "10.", "192.168.", "::1", "fc00:", "fd00:", "fe80:",
)


def _es_ip_privada(ip: str) -> bool:
    ip_limpia = (ip or "").strip().lower()
    if not ip_limpia:
        return True
    if ip_limpia.startswith("::ffff:"):
        ip_limpia = ip_limpia[7:]
    return ip_limpia.startswith(_IP_PRIVADA_PREFIXES) or ip_limpia.startswith("172.") and _es_172_privada(ip_limpia)


def _es_172_privada(ip: str) -> bool:
    try:
        partes = ip.split(".")
        return len(partes) == 4 and partes[0] == "172" and 16 <= int(partes[1]) <= 31
    except Exception:
        return False


def _extraer_ip_cliente(request: Request) -> str:
    xff = (request.headers.get("x-forwarded-for") or "").strip()
    if xff:
        for candidato in xff.split(","):
            ip_c = candidato.strip()
            if ip_c and not _es_ip_privada(ip_c):
                return ip_c
    x_real = (request.headers.get("x-real-ip") or "").strip()
    if x_real and not _es_ip_privada(x_real):
        return x_real
    return (request.client.host if request.client else "") or ""


@app.get("/api/detectar-pais")
def detectar_pais_por_ip(request: Request):
    # 1. Cloudflare header directo
    cf_country = (request.headers.get("cf-ipcountry") or "").strip().upper()
    if len(cf_country) == 2 and cf_country not in ("XX", "T1"):
        pais_norm = normalizar_codigo_pais(cf_country)
        return {"pais": pais_norm, "country_code": pais_norm, "origen": "cloudflare"}

    # 2. Headers de otros proxies/CDNs comunes
    for hdr in ("x-vercel-ip-country", "x-appengine-country", "fly-client-country"):
        val = (request.headers.get(hdr) or "").strip().upper()
        if len(val) == 2 and val != "ZZ":
            pais_norm = normalizar_codigo_pais(val)
            return {"pais": pais_norm, "country_code": pais_norm, "origen": hdr}

    # 3. IP pública + caché en memoria (TTL 24h)
    ip_cliente = _extraer_ip_cliente(request)
    if _es_ip_privada(ip_cliente):
        return {"pais": "VE", "country_code": "VE", "origen": "default_local"}

    ahora = time.time()
    cached = _CACHE_PAIS_IP.get(ip_cliente)
    if cached and (ahora - cached[1]) < _TTL_PAIS_IP_SEG:
        return {"pais": cached[0], "country_code": cached[0], "origen": "cache"}

    pais_detectado = None
    try:
        resp = httpx.get(f"https://ipapi.co/{ip_cliente}/country/", timeout=3.0)
        if resp.status_code == 200:
            cod = resp.text.strip().upper()
            if len(cod) == 2 and cod.isalpha():
                pais_detectado = normalizar_codigo_pais(cod)
    except Exception:
        pais_detectado = None

    if not pais_detectado:
        try:
            resp = httpx.get(f"https://ipwho.is/{ip_cliente}", timeout=3.0)
            if resp.status_code == 200:
                data = resp.json()
                cod = str(data.get("country_code") or "").strip().upper()
                if data.get("success") and len(cod) == 2:
                    pais_detectado = normalizar_codigo_pais(cod)
        except Exception:
            pais_detectado = None

    if pais_detectado:
        _CACHE_PAIS_IP[ip_cliente] = (pais_detectado, ahora)
        return {"pais": pais_detectado, "country_code": pais_detectado, "origen": "geoip"}

    return {"pais": "VE", "country_code": "VE", "origen": "default_local"}

@app.get("/api/vitrina-elite")
def obtener_vitrina_elite(db: Session = Depends(get_db)):
    tiendas_elite = db.query(models.Profesional).filter(models.Profesional.plan == "elite", models.Profesional.estado_cuenta == "activo").all()
    return [{"nombre": t.nombre_negocio, "slug": t.slug, "direccion": t.direccion, "whatsapp": t.telefono_whatsapp} for t in tiendas_elite]

def _normalizar_busqueda(texto: str) -> str:
    if not texto:
        return ""
    s = unicodedata.normalize("NFD", str(texto).strip().lower())
    return "".join(c for c in s if unicodedata.category(c) != "Mn")

def _distancia_haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1 = math.radians(lat1)
    p2 = math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return r * (2 * math.atan2(math.sqrt(a), math.sqrt(1 - a)))

@app.get("/api/explorar-salones")
def explorar_salones_publico(
    q: str = "",
    pais: str = "",
    categoria_id: int = None,
    lat: float = None,
    lon: float = None,
    orden: str = "vip",
    pagina: int = 1,
    limite: int = 12,
    db: Session = Depends(get_db)
):
    from sqlalchemy import func

    pagina = max(1, int(pagina or 1))
    limite = min(36, max(4, int(limite or 12)))
    q_norm = _normalizar_busqueda(q)
    pais_norm = str(pais or "").strip().upper()

    # Solo salones activos y sin suspensión por multa
    socios = db.query(models.Profesional).filter(
        models.Profesional.estado_cuenta == "activo",
        models.Profesional.plan != "suspendido_multa"
    ).all()

    socio_ids = [s.id for s in socios]
    stats_resenas_map: dict[int, tuple[float, int]] = {}
    if socio_ids:
        filas_stats = (
            db.query(
                models.Cita.profesional_id,
                func.avg(models.Cita.calificacion),
                func.count(models.Cita.id),
            )
            .filter(
                models.Cita.profesional_id.in_(socio_ids),
                models.Cita.calificacion.isnot(None),
            )
            .group_by(models.Cita.profesional_id)
            .all()
        )
        for prof_id, prom, cnt in filas_stats:
            if cnt and prom is not None:
                stats_resenas_map[int(prof_id)] = (round(float(prom), 1), int(cnt))

    categorias_map = {
        c.id: {"id": c.id, "nombre": c.nombre, "icono": c.icono}
        for c in db.query(models.CategoriaServicio).all()
    }

    resultados = []
    for s in socios:
        plan_actual = (s.plan or "gratuito").strip().lower()
        pais_socio = str(s.pais or "VE").strip().upper()

        if pais_norm and pais_norm != "TODOS" and pais_socio != pais_norm:
            continue

        # Si el plan gratuito ya llegó a sus 15 citas solicitadas/confirmadas, no saturar vitrina o marcar cupo
        if plan_actual == "gratuito":
            citas_activas = db.query(models.Cita).filter(
                models.Cita.profesional_id == s.id,
                models.Cita.estado.in_(["pendiente", "confirmada"])
            ).count()
            if citas_activas >= LIMITE_CITAS_PLAN_GRATUITO:
                continue

        servicios_s = db.query(models.Servicio).filter(models.Servicio.profesional_id == s.id).all()
        if not servicios_s:
            # Mostrar solo negocios que tengan al menos 1 servicio configurado
            continue

        cat_ids_socio = list({srv.categoria_id for srv in servicios_s if srv.categoria_id in categorias_map})
        if categoria_id and int(categoria_id) not in cat_ids_socio:
            continue

        nombres_servicios = [srv.nombre for srv in servicios_s if srv.nombre]
        nombres_cats = [categorias_map[cid]["nombre"] for cid in cat_ids_socio]

        if q_norm:
            ciudad_socio = getattr(s, "ciudad", "") or ""
            estado_socio = getattr(s, "estado", "") or ""
            haystack = _normalizar_busqueda(
                f"{s.nombre_negocio or ''} {s.direccion or ''} {ciudad_socio} {estado_socio} "
                f"{s.slug or ''} {' '.join(nombres_servicios)} {' '.join(nombres_cats)}"
            )
            if q_norm not in haystack:
                continue

        distancia_km = None
        if (
            lat is not None and lon is not None
            and getattr(s, "latitud", None) is not None
            and getattr(s, "longitud", None) is not None
        ):
            try:
                lat_s = float(s.latitud)
                lon_s = float(s.longitud)
                if -90 <= lat_s <= 90 and -180 <= lon_s <= 180 and (lat_s != 0 or lon_s != 0):
                    distancia_km = round(_distancia_haversine_km(float(lat), float(lon), lat_s, lon_s), 1)
            except Exception:
                distancia_km = None

        prioridad_plan = 0 if plan_actual == "elite" else (1 if plan_actual == "profesional" else 2)
        prom_resena, total_resenas = stats_resenas_map.get(s.id, (None, 0))

        # SOLO CAMPOS PÚBLICOS DE VITRINA (Cero datos privados del socio)
        resultados.append({
            "slug": s.slug,
            "nombre_negocio": s.nombre_negocio,
            "direccion": s.direccion or "Atención previa cita",
            "pais": pais_socio,
            "logo_url": s.logo_url or "",
            "es_vip": plan_actual == "elite",
            "es_pro": plan_actual == "profesional",
            "categorias": [categorias_map[cid] for cid in cat_ids_socio[:3]],
            "servicios_destacados": nombres_servicios[:3],
            "total_servicios": len(servicios_s),
            "precio_desde": min([float(srv.precio_usd or 0) for srv in servicios_s]),
            "simbolo_moneda": s.simbolo_moneda or ("S/" if pais_socio == "PE" else "$"),
            "distancia_km": distancia_km,
            "calificacion_promedio": prom_resena,
            "total_resenas": total_resenas,
            "_prioridad": prioridad_plan,
            "_id": s.id
        })

    orden_limpio = (orden or "vip").strip().lower()
    if orden_limpio == "cercanos" and lat is not None and lon is not None:
        resultados.sort(key=lambda x: (x["distancia_km"] is None, x["distancia_km"] if x["distancia_km"] is not None else 999999, x["_prioridad"]))
    elif orden_limpio == "nombre":
        resultados.sort(key=lambda x: (_normalizar_busqueda(x["nombre_negocio"]), x["_prioridad"]))
    else:
        # Ranking VIP por defecto: Elite -> Profesional -> Gratuito
        resultados.sort(key=lambda x: (x["_prioridad"], x["distancia_km"] if x["distancia_km"] is not None else 999999, -x["_id"]))

    total = len(resultados)
    inicio = (pagina - 1) * limite
    fin = inicio + limite
    items_pagina = resultados[inicio:fin]

    for item in items_pagina:
        item.pop("_prioridad", None)
        item.pop("_id", None)

    return {
        "total": total,
        "pagina": pagina,
        "total_paginas": max(1, math.ceil(total / limite)),
        "categorias": list(categorias_map.values()),
        "items": items_pagina
    }

@app.get("/api/configuracion-pago")
def obtener_configuracion_pago(db: Session = Depends(get_db)):
    config = db.query(models.ConfiguracionPlataforma).first()
    if not config:
        return {
            "banco": "Banco de Venezuela", 
            "cedula_rif": "V-00000000", 
            "telefono": "04120000000",
            "binance_pay_id": "",
            "airtm_correo": "",
            "paypal_correo": ""
        }
    return {
        "banco": config.banco, 
        "cedula_rif": config.cedula_rif, 
        "telefono": config.telefono,
        "binance_pay_id": getattr(config, "binance_pay_id", ""),
        "airtm_correo": getattr(config, "airtm_correo", ""),
        "paypal_correo": getattr(config, "paypal_correo", "")
    }

@app.put("/api/super-admin/configuracion-pago")
def actualizar_configuracion_pago(data: schemas.ConfiguracionPagoUpdate, request: Request, db: Session = Depends(get_db)):
    verificar_sesion_master(request)
    config = db.query(models.ConfiguracionPlataforma).first()
    if not config:
        config = models.ConfiguracionPlataforma()
        db.add(config)
    
    if data.banco is not None: config.banco = sanitizar_texto(data.banco)
    if data.cedula_rif is not None: config.cedula_rif = sanitizar_texto(data.cedula_rif)
    if data.telefono is not None: config.telefono = sanitizar_texto(data.telefono)
    if hasattr(config, "binance_pay_id") and data.binance_pay_id is not None: config.binance_pay_id = sanitizar_texto(data.binance_pay_id)
    if hasattr(config, "airtm_correo") and data.airtm_correo is not None: config.airtm_correo = sanitizar_texto(data.airtm_correo)
    if hasattr(config, "paypal_correo") and data.paypal_correo is not None: config.paypal_correo = sanitizar_texto(data.paypal_correo)
    
    db.commit()
    return {"mensaje": "Configuración de pagos actualizada con éxito"}


# ==========================================
# CONTROL DE VERSIONES Y MANTENIMIENTO GLOBAL
# ==========================================
@app.get("/api/super-admin/version")
def api_obtener_version(request: Request):
    verificar_sesion_master(request)
    return obtener_estado_plataforma()

@app.post("/api/super-admin/version")
def api_actualizar_version(data: schemas.VersionSchema, request: Request):
    verificar_sesion_master(request)
    estado = obtener_estado_plataforma()
    estado["version"] = data.version
    estado["build_timestamp"] = int(time.time())
    guardar_estado_plataforma(estado)
    return {"status": "ok", "mensaje": f"Versión actualizada a {data.version}"}

@app.post("/api/super-admin/mantenimiento")
def api_toggle_mantenimiento(data: schemas.MantenimientoSchema, request: Request):
    verificar_sesion_master(request)
    estado = obtener_estado_plataforma()
    estado["modo_mantenimiento"] = data.activo
    guardar_estado_plataforma(estado)
    return {"status": "ok", "modo_mantenimiento": data.activo}

@app.post("/api/super-admin/broadcast-update")
def api_broadcast_update(request: Request):
    verificar_sesion_master(request)
    estado = obtener_estado_plataforma()
    estado["build_timestamp"] = int(time.time())
    guardar_estado_plataforma(estado)
    return {"status": "ok", "mensaje": "Señal de actualización emitida con éxito"}

# ==========================================
# AUTENTICACIÓN Y REGISTRO
# ==========================================
@app.post("/api/registro")
@limiter.limit("5/minute")
def registrar_profesional(request: Request, data: schemas.ProfesionalRegistro, response: Response, db: Session = Depends(get_db)):
    data_slug = sanitizar_texto(data.slug).lower()
    data_correo = sanitizar_texto(data.email).lower()
    data_whatsapp = sanitizar_texto(data.telefono_whatsapp)

    if db.query(models.Profesional).filter(models.Profesional.slug == data_slug).first():
        raise HTTPException(status_code=400, detail="El link personal (slug) ya está en uso.")
    if db.query(models.Profesional).filter(models.Profesional.correo == data_correo).first():
        raise HTTPException(status_code=400, detail="El correo ya está registrado.")

    pais_iso = (getattr(data, "pais", None) or getattr(data, "country", None) or "VE").strip().upper()
    cfg_pais = CONFIG_PAISES.get(pais_iso, {"moneda": "USD", "simbolo": "$", "timezone": "America/Caracas"})

    moneda_final = (getattr(data, "moneda", None) or getattr(data, "currency", None) or cfg_pais["moneda"]).strip().upper()
    simbolo_final = (
        getattr(data, "simbolo_moneda", None)
        or getattr(data, "currency_symbol", None)
        or ("S/" if pais_iso == "PE" or moneda_final == "PEN" else cfg_pais["simbolo"])
    )

    # 1. Validación de zona horaria
    tz_enviado = str(getattr(data, "timezone", "") or "").strip()
    if tz_enviado:
        try:
            pytz.timezone(tz_enviado)
            timezone_final = tz_enviado
        except Exception:
            timezone_final = cfg_pais["timezone"]
    else:
        timezone_final = cfg_pais["timezone"]

    es_ve = _es_venezuela_cfg(pais_iso)

    # 2. Resolución de especialidad (categorías 1–28)
    cat_obj = None
    esp_id_raw = getattr(data, "especialidad_id", None)
    esp_nombre_raw = str(getattr(data, "especialidad", "") or "").strip()

    if esp_id_raw is not None:
        cat_obj = db.query(models.CategoriaServicio).filter(models.CategoriaServicio.id == int(esp_id_raw)).first()
    elif esp_nombre_raw:
        cat_obj = (
            db.query(models.CategoriaServicio)
            .filter(models.CategoriaServicio.nombre.ilike(esp_nombre_raw))
            .first()
        )

    especialidad_id_final = cat_obj.id if cat_obj else (int(esp_id_raw) if esp_id_raw is not None else None)
    especialidad_nombre_final = (
        cat_obj.nombre
        if cat_obj
        else (sanitizar_texto(esp_nombre_raw) if esp_nombre_raw else "Especialista Principal")
    )

    # 3. Campos nuevos del responsable, tienda, ciudad y perfil
    nombre_resp = sanitizar_texto(getattr(data, "nombre_responsable", "") or "")
    apellido_resp = sanitizar_texto(getattr(data, "apellido_responsable", "") or "")
    cedula_resp = sanitizar_texto(getattr(data, "cedula_rif_responsable", "") or "")
    tel_tienda = sanitizar_texto(getattr(data, "telefono_contacto_tienda", "") or "")
    modalidad_final = sanitizar_texto(getattr(data, "modalidad_atencion", None) or "local").lower() or "local"
    anticipo_final = sanitizar_texto(getattr(data, "politica_anticipo", None) or "50") or "50"
    red_social_final = sanitizar_texto(getattr(data, "red_social_principal", "") or "")
    eslogan_final = sanitizar_texto(getattr(data, "eslogan_corto", "") or "")

    ciudad_txt = sanitizar_texto(getattr(data, "ciudad", "") or "")
    dir_txt = sanitizar_texto(data.direccion or "")
    direccion_final = f"{dir_txt}, {ciudad_txt}".strip(", ") if ciudad_txt else dir_txt

    nuevo_prof = models.Profesional(
        nombre_negocio=sanitizar_texto(data.nombre_negocio),
        slug=data_slug,
        plan="gratuito",
        correo=data_correo,
        password_hash=pwd_context.hash(data.password),
        telefono_whatsapp=data_whatsapp,
        direccion=direccion_final,
        nombre_responsable=nombre_resp or None,
        apellido_responsable=apellido_resp or None,
        cedula_rif_responsable=cedula_resp or None,
        telefono_contacto_tienda=tel_tienda or None,
        especialidad_id=especialidad_id_final,
        especialidad=especialidad_nombre_final,
        modalidad_atencion=modalidad_final,
        politica_anticipo=anticipo_final,
        red_social_principal=red_social_final or None,
        eslogan_corto=eslogan_final or None,
        pais=pais_iso,
        moneda=moneda_final,
        simbolo_moneda=simbolo_final,
        idioma=getattr(data, "language", None) or "es",
        timezone=timezone_final,
        banco=sanitizar_texto(getattr(data, "banco", None) or "N/A") if es_ve else "N/A",
        cedula_rif=sanitizar_texto(getattr(data, "cedula_rif", None) or "N/A") if es_ve else "N/A",
        telefono_pago_movil=sanitizar_texto(getattr(data, "telefono_pago_movil", None) or "N/A") if es_ve else "N/A",
        metodo_pago_nacional_tipo=sanitizar_texto(getattr(data, "metodo_pago_nacional_tipo", None) or ("Pago Móvil" if es_ve else "")),
        banco_local=sanitizar_texto(getattr(data, "banco_local", None) or ""),
        numero_cuenta_local=sanitizar_texto(getattr(data, "numero_cuenta_local", None) or ""),
        titular_cuenta_local=sanitizar_texto(getattr(data, "titular_cuenta_local", None) or ""),
        binance_pay_id=sanitizar_texto(getattr(data, "binance_pay_id", None) or ""),
        airtm_correo=sanitizar_texto(getattr(data, "airtm_correo", None) or ""),
        paypal_correo=sanitizar_texto(getattr(data, "paypal_correo", None) or ""),
        latitud=data.latitud,
        longitud=data.longitud,
        estado_cuenta="activo",
    )
    db.add(nuevo_prof)
    db.commit()
    db.refresh(nuevo_prof)

    # 4. Especialista inicial en models.Personal
    nombre_especialista_inicial = (
        f"{nombre_resp} {apellido_resp}".strip()
        if (nombre_resp or apellido_resp)
        else nuevo_prof.nombre_negocio
    )

    especialista_inicial = models.Personal(
        profesional_id=nuevo_prof.id,
        nombre=nombre_especialista_inicial,
        especialidad_id=especialidad_id_final,
        especialidad=especialidad_nombre_final,
        comision_porcentaje=100.0,
    )
    if cat_obj:
        especialista_inicial.especialidades = [cat_obj]

    db.add(especialista_inicial)
    db.commit()

    token = jwt.encode(
        {
            "sub": str(nuevo_prof.id),
            "slug": nuevo_prof.slug,
            "exp": datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=7),
        },
        SECRET_KEY,
        algorithm=ALGORITHM,
    )

    response.set_cookie(
        key="access_token",
        value=token,
        httponly=True,
        secure=es_conexion_segura(request),
        samesite="strict",
        max_age=604800,
        path="/",
    )
    return {"mensaje": "Registro exitoso", "slug": nuevo_prof.slug, "profesional_id": nuevo_prof.id}

@app.post("/api/login")
@limiter.limit("5/minute")
def login_profesional(request: Request, data: schemas.ProfesionalLogin, response: Response, db: Session = Depends(get_db)):
    prof = db.query(models.Profesional).filter(
        models.Profesional.correo == sanitizar_texto(data.correo).lower()
    ).first()
    if not prof or not pwd_context.verify(data.password, prof.password_hash):
        raise HTTPException(status_code=401, detail="Credenciales incorrectas.")

    verificar_vencimiento_socio(prof, db)
    db.commit()

    token = jwt.encode(
        {"sub": str(prof.id), "slug": prof.slug, "exp": datetime.datetime.utcnow() + datetime.timedelta(days=7)},
        SECRET_KEY,
        algorithm=ALGORITHM,
    )

    response.set_cookie(
        key="access_token",
        value=token,
        httponly=True,
        secure=es_conexion_segura(request),
        samesite="strict",
        max_age=604800,
        path="/",
    )

    return {
        "mensaje": "Login exitoso",
        "profesional_id": prof.id,
        "nombre_negocio": prof.nombre_negocio,
        "slug": prof.slug,
    }

@app.post("/api/logout")
def logout_profesional(request: Request, response: Response):
    response.delete_cookie(
        key="access_token",
        path="/",
        secure=es_conexion_segura(request),
        samesite="strict",
        httponly=True,
    )
    return {"mensaje": "Sesión cerrada correctamente"}

@app.post("/api/recuperar-password/solicitar")
@limiter.limit("3/minute")
def solicitar_recuperacion(request: Request, data: schemas.SolicitarRecuperacionSchema, background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    correo = sanitizar_texto(data.correo).lower()
    prof = db.query(models.Profesional).filter(models.Profesional.correo == correo).first()
    if not prof:
        raise HTTPException(status_code=404, detail="El correo no se encuentra registrado.")
    
    codigo = str(random.randint(100000, 999999))
    expira_dt = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None) + datetime.timedelta(seconds=80)
    
    if hasattr(models, 'CodigoRecuperacion'):
        db.query(models.CodigoRecuperacion).filter(models.CodigoRecuperacion.correo == correo).delete()
        db.add(models.CodigoRecuperacion(correo=correo, codigo=codigo, expira_at=expira_dt))
        db.commit()

    background_tasks.add_task(enviar_correo_codigo_bonnyn, correo, codigo)
    
    return {"mensaje": "Código enviado con éxito."}

@app.post("/api/recuperar-password/verificar-y-cambiar")
@limiter.limit("5/minute")
def verificar_y_cambiar_password(request: Request, data: schemas.VerificarRecuperacionSchema, db: Session = Depends(get_db)):
    correo = sanitizar_texto(data.correo).lower()
    valido = False
    
    if hasattr(models, 'CodigoRecuperacion'):
        ahora_utc = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)
        reg = db.query(models.CodigoRecuperacion).filter(
            models.CodigoRecuperacion.correo == correo,
            models.CodigoRecuperacion.codigo == data.codigo,
            models.CodigoRecuperacion.expira_at >= ahora_utc
        ).first()
        if reg:
            valido = True
            db.delete(reg)
            db.commit()

    if not valido:
        raise HTTPException(status_code=400, detail="Código inválido o expirado.")
    
    prof = db.query(models.Profesional).filter(models.Profesional.correo == correo).first()
    if prof:
        prof.password_hash = pwd_context.hash(data.nueva_password)
        db.commit()
    return {"mensaje": "Contraseña actualizada exitosamente."}


# ==========================================
# NOTAS CLÍNICAS Y LOGOS (BLINDADOS MULTI-TENANT IDOR #3)
# ==========================================
def _escapar_like(texto: str) -> str:
    """Escapa caracteres especiales de SQL LIKE (% y _) para búsquedas literales."""
    return texto.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


@app.get("/api/notas-clinicas/{profesional_id}")
def obtener_notas_clinicas(
    profesional_id: int,
    q: str = "",
    page: int = 1,
    limit: int = 5,
    prof: models.Profesional = Depends(get_current_profesional),
    db: Session = Depends(get_db)
):
    # 🛡️ PROTECCIÓN IDOR MULTI-TENANT #3: Validar estrictamente que el token pertenece al profesional solicitado
    verificar_propiedad_socio(profesional_id, prof)

    page_segura = max(1, int(page or 1))
    limit_seguro = max(1, min(50, int(limit or 5)))

    if not hasattr(models, "NotaClinicaPaciente"):
        return {
            "total": 0,
            "page": page_segura,
            "limit": limit_seguro,
            "total_paginas": 1,
            "notas": [],
        }

    pais_s = str(prof.pais or "VE").strip().upper()

    query = db.query(models.NotaClinicaPaciente).filter(
        models.NotaClinicaPaciente.profesional_id == profesional_id
    )

    busqueda = sanitizar_texto(q)
    if busqueda:
        patron = f"%{_escapar_like(busqueda)}%"
        query = query.filter(
            (models.NotaClinicaPaciente.whatsapp_clienta.ilike(patron, escape="\\")) |
            (models.NotaClinicaPaciente.nombre_clienta.ilike(patron, escape="\\"))
        )

    if hasattr(models.NotaClinicaPaciente, "fecha_actualizacion"):
        query = query.order_by(
            models.NotaClinicaPaciente.fecha_actualizacion.desc(),
            models.NotaClinicaPaciente.id.desc()
        )
    else:
        query = query.order_by(models.NotaClinicaPaciente.id.desc())

    total_registros = query.count()
    total_paginas = max(1, (total_registros + limit_seguro - 1) // limit_seguro)
    offset = (page_segura - 1) * limit_seguro
    notas = query.offset(offset).limit(limit_seguro).all()

    resultado_notas = []
    for n in notas:
        f_act_str = ""
        if hasattr(n, "fecha_actualizacion") and n.fecha_actualizacion:
            if pais_s == "US":
                f_act_str = n.fecha_actualizacion.strftime("%m/%d/%Y %H:%M")
            else:
                f_act_str = n.fecha_actualizacion.strftime("%d/%m/%Y %I:%M %p")

        resultado_notas.append({
            "id": n.id,
            "whatsapp_clienta": n.whatsapp_clienta,
            "nombre_clienta": n.nombre_clienta,
            "diagnostico_notas": n.diagnostico_notas,
            "fecha_actualizacion": f_act_str,
        })

    return {
        "total": total_registros,
        "page": page_segura,
        "limit": limit_seguro,
        "total_paginas": total_paginas,
        "notas": resultado_notas,
    }

@app.post("/api/notas-clinicas/")
def guardar_nota_clinica(data: schemas.NotaClinicaSchema, prof: models.Profesional = Depends(get_current_profesional), db: Session = Depends(get_db)):
    # 🛡️ PROTECCIÓN IDOR #3 Y BYPASS PLANES #2
    verificar_propiedad_socio(data.profesional_id, prof)
    
    plan_actual = (prof.plan or "gratuito").lower()
    estado_cta = (prof.estado_cuenta or "activo").lower()
    
    if plan_actual in ["gratuito", "free", "suspendido_multa"] or estado_cta != "activo":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="⚠️ El registro y actualización de fichas o notas clínicas requiere un Plan Profesional ($15) o Elite ($29) activo."
        )

    if hasattr(models, 'NotaClinicaPaciente'):
        wsp = sanitizar_texto(data.whatsapp_clienta)
        nombre = sanitizar_texto(data.nombre_clienta)
        nueva_entrada = sanitizar_texto(data.diagnostico_notas)

        tz_salon = getattr(prof, 'timezone', 'America/Caracas') or 'America/Caracas'
        ahora = get_salon_now(tz_salon).replace(tzinfo=None)
        pais_s = str(prof.pais or "VE").strip().upper()
        sello_fecha = ahora.strftime("%m/%d/%Y %H:%M") if pais_s == "US" else ahora.strftime("%d/%m/%Y %I:%M %p")

        existente = db.query(models.NotaClinicaPaciente).filter(
            models.NotaClinicaPaciente.profesional_id == data.profesional_id,
            models.NotaClinicaPaciente.whatsapp_clienta == wsp
        ).first()

        entrada_formateada = f"[{sello_fecha}]\n{nueva_entrada}"

        if existente:
            existente.nombre_clienta = nombre
            historial_previo = (existente.diagnostico_notas or "").strip()
            existente.diagnostico_notas = (
                f"{entrada_formateada}\n{'─'*28}\n{historial_previo}"
                if historial_previo else entrada_formateada
            )
            if hasattr(existente, 'fecha_actualizacion'):
                existente.fecha_actualizacion = ahora
        else:
            nuevo_reg = models.NotaClinicaPaciente(
                profesional_id=data.profesional_id,
                whatsapp_clienta=wsp,
                nombre_clienta=nombre,
                diagnostico_notas=entrada_formateada
            )
            if hasattr(nuevo_reg, 'fecha_actualizacion'):
                nuevo_reg.fecha_actualizacion = ahora
            db.add(nuevo_reg)

        db.commit()
        return {"mensaje": "Ficha clínica guardada y ordenada con éxito"}
    return {"mensaje": "No disponible"}

@app.put("/api/notas-clinicas/{nota_id}")
def editar_ficha_completa(nota_id: int, data: schemas.NotaClinicaSchema, prof: models.Profesional = Depends(get_current_profesional), db: Session = Depends(get_db)):
    verificar_propiedad_socio(data.profesional_id, prof)
    
    plan_actual = (prof.plan or "gratuito").lower()
    estado_cta = (prof.estado_cuenta or "activo").lower()
    
    if plan_actual in ["gratuito", "free", "suspendido_multa"] or estado_cta != "activo":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="⚠️ La edición de fichas o notas clínicas requiere un Plan Profesional ($15) o Elite ($29) activo."
        )

    if not hasattr(models, 'NotaClinicaPaciente'):
        raise HTTPException(status_code=500, detail="Módulo no disponible")

    nota = db.query(models.NotaClinicaPaciente).filter(
        models.NotaClinicaPaciente.id == nota_id,
        models.NotaClinicaPaciente.profesional_id == data.profesional_id
    ).first()
    if not nota:
        raise HTTPException(status_code=404, detail="Ficha no encontrada o no pertenece a su salón.")

    tz_salon = getattr(prof, 'timezone', 'America/Caracas') or 'America/Caracas'
    ahora = get_salon_now(tz_salon).replace(tzinfo=None)

    nota.nombre_clienta = sanitizar_texto(data.nombre_clienta)
    nota.whatsapp_clienta = sanitizar_texto(data.whatsapp_clienta)
    nota.diagnostico_notas = sanitizar_texto(data.diagnostico_notas)
    if hasattr(nota, 'fecha_actualizacion'):
        nota.fecha_actualizacion = ahora

    db.commit()
    return {"mensaje": "Ficha actualizada y movida al inicio"}

@app.delete("/api/notas-clinicas/{nota_id}")
def eliminar_nota_clinica(nota_id: int, profesional_id: int = None, prof: models.Profesional = Depends(get_current_profesional), db: Session = Depends(get_db)):
    if profesional_id is not None:
        verificar_propiedad_socio(profesional_id, prof)
        
    if not hasattr(models, 'NotaClinicaPaciente'):
        raise HTTPException(status_code=500, detail="Módulo no disponible")
        
    query = db.query(models.NotaClinicaPaciente).filter(
        models.NotaClinicaPaciente.id == nota_id,
        models.NotaClinicaPaciente.profesional_id == prof.id
    )
    
    nota = query.first()
    if not nota:
        raise HTTPException(status_code=404, detail="Ficha clínica no encontrada o no pertenece a su salón.")
        
    db.delete(nota)
    db.commit()
    return {"mensaje": "Ficha clínica eliminada con éxito."}

@app.get("/api/clientas/{profesional_id}/{whatsapp}/saldo")
def obtener_saldo_clienta_crm(profesional_id: int, whatsapp: str, prof: models.Profesional = Depends(get_current_profesional), db: Session = Depends(get_db)):
    verificar_propiedad_socio(profesional_id, prof)
    saldo = calcular_saldo_a_favor_cliente(db, profesional_id, whatsapp)
    return {"whatsapp": whatsapp, "profesional_id": profesional_id, "saldo_favor": saldo}

@app.post("/api/profesional/{profesional_id}/logo", response_model=dict)
async def upload_salon_logo(
    profesional_id: int,
    file: UploadFile = File(...),
    prof: models.Profesional = Depends(get_current_profesional),
    db: Session = Depends(get_db)
):
    verificar_propiedad_socio(profesional_id, prof)
    
    allowed_extensions = {".jpg", ".jpeg", ".png", ".webp"}
    ext = os.path.splitext(file.filename)[1].lower()
    if ext not in allowed_extensions:
        raise HTTPException(status_code=400, detail="Formato de imagen no soportado. Usa JPG, PNG o WebP.")

    remove_old_logo(prof.logo_url)
    
    try:
        image_data = file.file.read()
        img = Image.open(io.BytesIO(image_data))
        
        if img.mode in ("RGBA", "P"):
            img = img.convert("RGB")
            
        img.thumbnail((300, 300), Image.Resampling.LANCZOS)
        
        filename = f"logo_{profesional_id}_{int(time.time())}.webp"
        filepath = os.path.join(OS_UPLOAD_DIR, filename)
        
        img.save(filepath, "WEBP", quality=80, optimize=True)
        
        logo_url = f"/static/logos/{filename}"
        prof.logo_url = logo_url
        db.commit()
        db.refresh(prof)
        
        return {"message": "Logo actualizado con éxito", "logo_url": logo_url}
    except Exception as e:
        logger.error(f"Error al procesar la imagen: {e}")
        raise HTTPException(status_code=500, detail="Error interno al procesar e optimizar el logo")


# ==========================================
# GESTIÓN DE NEGOCIOS Y CLIENTES
# ==========================================
@app.get("/api/profesional/{profesional_id}")
def obtener_profesional_by_id(profesional_id: int, prof: models.Profesional = Depends(get_current_profesional), db: Session = Depends(get_db)):
    verificar_propiedad_socio(profesional_id, prof)
    verificar_vencimiento_socio(prof, db)
    db.commit()

    pais_s = normalizar_codigo_pais(prof.pais)
    moneda_final, simbolo_final = resolver_moneda_profesional(prof)
    venc_str = "Sin límite"
    if prof.fecha_vencimiento:
        venc_str = prof.fecha_vencimiento.strftime("%m/%d/%Y") if pais_s == "US" else prof.fecha_vencimiento.strftime("%d/%m/%Y")

    return {
        "id": prof.id, "nombre_negocio": prof.nombre_negocio, "slug": prof.slug,
        "telefono_whatsapp": prof.telefono_whatsapp, "direccion": prof.direccion,
        "pais": pais_s, "moneda": moneda_final, "simbolo_moneda": simbolo_final,
        "timezone": getattr(prof, 'timezone', 'America/Caracas') or 'America/Caracas',
        "logo_url": prof.logo_url,
        "banco": prof.banco, "cedula_rif": prof.cedula_rif, "telefono_pago_movil": prof.telefono_pago_movil,
        "metodo_pago_nacional_tipo": getattr(prof, 'metodo_pago_nacional_tipo', 'Transferencia / Pago Local'),
        "banco_local": getattr(prof, 'banco_local', prof.banco),
        "numero_cuenta_local": getattr(prof, 'numero_cuenta_local', prof.telefono_pago_movil),
        "titular_cuenta_local": getattr(prof, 'titular_cuenta_local', prof.nombre_negocio),
        "binance_pay_id": getattr(prof, 'binance_pay_id', ''),
        "airtm_correo": getattr(prof, 'airtm_correo', ''),
        "paypal_correo": getattr(prof, 'paypal_correo', ''),
        "mostrar_pagos_internacionales": getattr(prof, 'mostrar_pagos_internacionales', True),
        "latitud": prof.latitud, "longitud": prof.longitud, "plan": prof.plan,
        "estado_cuenta": prof.estado_cuenta, "fecha_vencimiento": venc_str,
        "monto_multa_pendiente": getattr(prof, "monto_multa_pendiente", 0.0),
        "motivo_multa": getattr(prof, "motivo_multa", None),
        "saldo_favor_suscripcion": getattr(prof, "saldo_favor_suscripcion", 0.0),
        "saldo_pendiente_suscripcion": getattr(prof, "saldo_pendiente_suscripcion", 0.0)
    }

@app.get("/api/negocio-slug/{slug}")
def obtener_profesional_por_slug(slug: str, db: Session = Depends(get_db)):
    prof = db.query(models.Profesional).filter(models.Profesional.slug == slug).first()
    if not prof or prof.estado_cuenta == "baneado" or prof.plan == "suspendido_multa":
        raise HTTPException(status_code=403, detail="Salón suspendido o en proceso de transición.")
    verificar_vencimiento_socio(prof, db)
    db.commit()

    servicios = db.query(models.Servicio).filter(models.Servicio.profesional_id == prof.id).all()
    cat_ids = list(set([s.categoria_id for s in servicios]))
    categorias = db.query(models.CategoriaServicio).filter(models.CategoriaServicio.id.in_(cat_ids)).all()
    personal = db.query(models.Personal).filter(models.Personal.profesional_id == prof.id).all()
    plan = (prof.plan or "gratuito").lower()

    if plan == "gratuito" and len(personal) > 1:
        personal = sorted(personal, key=lambda p: p.id)[:1]
    elif plan == "profesional" and len(personal) > 3:
        personal = sorted(personal, key=lambda p: p.id)[:3]

    pais_s = normalizar_codigo_pais(prof.pais)
    moneda_final, simbolo_final = resolver_moneda_profesional(prof)
    venc_str = "Sin límite"
    if prof.fecha_vencimiento:
        venc_str = prof.fecha_vencimiento.strftime("%m/%d/%Y") if pais_s == "US" else prof.fecha_vencimiento.strftime("%d/%m/%Y")
    es_ve = _es_venezuela_cfg(prof.pais)
    tasa_bcv = leer_tasa_local(db) if es_ve else None

    # ⭐ Calificación promedio y total de reseñas en tiempo real (1 por cita completada)
    citas_calificadas = (
        db.query(models.Cita)
        .filter(
            models.Cita.profesional_id == prof.id,
            models.Cita.calificacion.isnot(None),
        )
        .all()
    )
    total_resenas = len(citas_calificadas)
    calificacion_promedio = (
        round(sum(int(c.calificacion) for c in citas_calificadas) / total_resenas, 1)
        if total_resenas > 0
        else None
    )

    return {
        "es_venezuela": es_ve,
        "tasa_bcv": tasa_bcv,
        "id": prof.id,
        "nombre_negocio": prof.nombre_negocio,
        "slug": prof.slug,
        "telefono_whatsapp": prof.telefono_whatsapp,
        "direccion": prof.direccion,
        "pais": pais_s,
        "moneda": moneda_final,
        "simbolo_moneda": simbolo_final,
        "timezone": getattr(prof, 'timezone', 'America/Caracas') or 'America/Caracas',
        "logo_url": prof.logo_url,
        "calificacion_promedio": calificacion_promedio,
        "total_resenas": total_resenas,
        "banco": prof.banco,
        "cedula_rif": prof.cedula_rif,
        "telefono_pago_movil": prof.telefono_pago_movil,
        "metodo_pago_nacional_tipo": getattr(prof, 'metodo_pago_nacional_tipo', 'Transferencia / Pago Local'),
        "banco_local": getattr(prof, 'banco_local', prof.banco),
        "numero_cuenta_local": getattr(prof, 'numero_cuenta_local', prof.telefono_pago_movil),
        "titular_cuenta_local": getattr(prof, 'titular_cuenta_local', prof.nombre_negocio),
        "binance_pay_id": getattr(prof, 'binance_pay_id', ''),
        "airtm_correo": getattr(prof, 'airtm_correo', ''),
        "paypal_correo": getattr(prof, 'paypal_correo', ''),
        "mostrar_pagos_internacionales": getattr(prof, 'mostrar_pagos_internacionales', True),
        "latitud": prof.latitud,
        "longitud": prof.longitud,
        "plan": prof.plan,
        "estado_cuenta": prof.estado_cuenta,
        "fecha_vencimiento": venc_str,
        "categorias": [{"id": c.id, "nombre": c.nombre, "icono": c.icono} for c in categorias],
        "personal": [
            {
                "id": p.id,
                "nombre": p.nombre,
                "especialidad": p.especialidad,
                "especialidades": [{"id": esp.id, "nombre": esp.nombre, "icono": esp.icono} for esp in p.especialidades]
            } for p in personal
        ]
    }

@app.get("/api/negocio-slug/{slug}/servicios")
def obtener_servicios_slug(slug: str, categoria_id: int = None, db: Session = Depends(get_db)):
    prof = db.query(models.Profesional).filter(models.Profesional.slug == slug).first()
    if not prof or prof.estado_cuenta == "baneado" or prof.plan == "suspendido_multa":
        raise HTTPException(status_code=403, detail="Salón suspendido.")

    verificar_vencimiento_socio(prof, db)
    db.commit()

    q = db.query(models.Servicio).filter(models.Servicio.profesional_id == prof.id)
    if categoria_id:
        q = q.filter(models.Servicio.categoria_id == categoria_id)
    servicios = q.all()
    plan = (prof.plan or "gratuito").lower()
    if plan == "gratuito" and len(servicios) > 3:
        servicios = sorted(servicios, key=lambda s: s.id)[:3]
    elif plan == "profesional" and len(servicios) > 8:
        servicios = sorted(servicios, key=lambda s: s.id)[:8]
    return servicios

@app.get("/api/servicios/")
def obtener_servicios_por_profesional(
    profesional_id: int,
    categoria_id: int | None = None,
    db: Session = Depends(get_db)
):
    prof = db.query(models.Profesional).filter(models.Profesional.id == profesional_id).first()
    if not prof:
        raise HTTPException(status_code=404, detail="Salón no encontrado.")

    verificar_vencimiento_socio(prof, db)
    db.commit()

    if prof.estado_cuenta == "baneado" or prof.plan == "suspendido_multa":
        raise HTTPException(status_code=403, detail="Salón suspendido o inactivo.")

    q = db.query(models.Servicio).filter(models.Servicio.profesional_id == profesional_id)
    if categoria_id:
        q = q.filter(models.Servicio.categoria_id == categoria_id)

    servicios = q.all()
    plan = (prof.plan or "gratuito").lower()
    if plan == "gratuito" and len(servicios) > 3:
        servicios = sorted(servicios, key=lambda s: s.id)[:3]
    elif plan == "profesional" and len(servicios) > 8:
        servicios = sorted(servicios, key=lambda s: s.id)[:8]

    return servicios

@app.post("/api/servicios/")
def crear_servicio(serv: schemas.ServicioCreate, prof: models.Profesional = Depends(get_current_profesional), db: Session = Depends(get_db)):
    verificar_propiedad_socio(serv.profesional_id, prof)
    # 🛡️ BYPASS PLANES CRÍTICO #2
    plan = (prof.plan or "gratuito").lower()
    actuales = db.query(models.Servicio).filter(models.Servicio.profesional_id == serv.profesional_id).count()
    if plan == "gratuito" and actuales >= 3:
        raise HTTPException(status_code=400, detail="⚠️ Plan Gratuito: Máximo 3 servicios permitidos.")
    if plan == "profesional" and actuales >= 8:
        raise HTTPException(status_code=400, detail="⚠️ Plan Profesional: Máximo 8 servicios permitidos.")

    nuevo = models.Servicio(profesional_id=serv.profesional_id, categoria_id=serv.categoria_id, nombre=sanitizar_texto(serv.nombre), duracion_minutos=serv.duracion_minutos, precio_usd=serv.precio_usd)
    db.add(nuevo)
    db.commit()
    return {"mensaje": "Servicio creado"}

@app.put("/api/servicios/{servicio_id}")
def actualizar_servicio(
    servicio_id: int,
    serv: schemas.ServicioUpdate,
    prof: models.Profesional = Depends(get_current_profesional),
    db: Session = Depends(get_db),
):
    s = db.query(models.Servicio).filter(models.Servicio.id == servicio_id).first()
    if not s:
        raise HTTPException(status_code=404, detail="Servicio no encontrado.")

    verificar_propiedad_socio(s.profesional_id, prof)
    if serv.profesional_id is not None:
        verificar_propiedad_socio(serv.profesional_id, prof)

    s.categoria_id = serv.categoria_id
    s.nombre = sanitizar_texto(serv.nombre)
    s.duracion_minutos = int(serv.duracion_minutos)
    s.precio_usd = float(serv.precio_usd)
    db.commit()
    db.refresh(s)

    return {"mensaje": "Servicio actualizado con éxito.", "id": s.id}

@app.delete("/api/servicios/{servicio_id}")
def eliminar_servicio(servicio_id: int, prof: models.Profesional = Depends(get_current_profesional), db: Session = Depends(get_db)):
    s = db.query(models.Servicio).filter(models.Servicio.id == servicio_id, models.Servicio.profesional_id == prof.id).first()
    if not s:
        raise HTTPException(status_code=404, detail="Servicio no encontrado o no autorizado.")
    db.delete(s)
    db.commit()
    return {"mensaje": "Eliminado"}


# ==========================================
# PAGOS Y WEBHOOKS CON IDEMPOTENCIA Y CONTROL ANTI-REPLAY ATTACKS #4
# ==========================================
@app.get("/api/profesional/{profesional_id}/historial-pagos")
def obtener_historial_pagos(profesional_id: int, prof: models.Profesional = Depends(get_current_profesional), db: Session = Depends(get_db)):
    verificar_propiedad_socio(profesional_id, prof)
    pagos = db.query(models.PagoSuscripcion).filter(models.PagoSuscripcion.profesional_id == profesional_id).order_by(models.PagoSuscripcion.fecha_pago.desc()).all()

    pais_s = normalizar_codigo_pais(prof.pais)
    moneda_final, simbolo_final = resolver_moneda_profesional(prof)

    resultado_pagos = []
    for p in pagos:
        f_pago_str = ""
        if p.fecha_pago:
            f_pago_str = p.fecha_pago.strftime("%m/%d/%Y %H:%M") if pais_s == "US" else p.fecha_pago.strftime("%d/%m/%Y %I:%M %p")

        resultado_pagos.append({
            "id": p.id,
            "monto_usd": p.monto_usd,
            "monto_bs": p.monto_bs if _es_venezuela_cfg(pais_s) else None,
            "moneda": moneda_final,
            "simbolo_moneda": simbolo_final,
            "referencia": p.referencia_pago,
            "nuevo_plan": p.nuevo_plan,
            "fecha": f_pago_str,
            "estado": p.estado_pago
        })
    return resultado_pagos

@app.post("/api/suscripciones/reportar")
def reportar_pago_suscripcion(
    data: schemas.PagoSuscripcionReport,
    prof: models.Profesional = Depends(get_current_profesional),
    db: Session = Depends(get_db),
):
    verificar_propiedad_socio(data.profesional_id, prof)
    pais_socio = data.pais or prof.pais or "VE"
    es_ve = _es_venezuela_cfg(pais_socio)

    ref_limpia = validar_referencia_por_tipo(
        data.referencia_pago,
        getattr(data, "tipo_pago", "pago_movil"),
        pais_socio,
    )

    duplicado_pago = (
        db.query(models.PagoSuscripcion)
        .filter(
            models.PagoSuscripcion.referencia_pago == ref_limpia,
            models.PagoSuscripcion.estado_pago.in_(["verificando", "aprobado", "parcial"]),
        )
        .first()
    )
    if duplicado_pago:
        raise HTTPException(
            status_code=400,
            detail="⚠️ Esta referencia de pago ya fue reportada o utilizada anteriormente.",
        )

    monto_usd = float(data.monto_usd)
    tasa = leer_tasa_local(db) if es_ve else None
    monto_bs_val = round(monto_usd * tasa, 2) if (es_ve and tasa is not None) else None

    db.add(
        models.PagoSuscripcion(
            profesional_id=data.profesional_id,
            nuevo_plan=sanitizar_texto(data.nuevo_plan),
            monto_usd=monto_usd,
            monto_bs=monto_bs_val,
            referencia_pago=ref_limpia,
            estado_pago="verificando",
        )
    )
    db.commit()
    return {"mensaje": "Reportado"}
    
@app.post("/api/webhook/auto-pago")
def webhook_auto_aprobar_pago(datos: schemas.WebhookPagoInput, db: Session = Depends(get_db)):
    ref_raw = datos.referencia.strip()
    es_suscripcion_explicit = ref_raw.upper().startswith("SUB-") or getattr(datos, "tipo", None) == "suscripcion"
    es_cita_explicit = ref_raw.upper().startswith("CITA-") or getattr(datos, "tipo", None) == "cita"

    pais_webhook = "VE"
    if getattr(datos, "profesional_id", None) is not None:
        prof_webhook = db.query(models.Profesional).filter(models.Profesional.id == datos.profesional_id).first()
        if prof_webhook and prof_webhook.pais:
            pais_webhook = prof_webhook.pais

    ref_limpia = validar_referencia_por_tipo(datos.referencia, datos.banco_emisor, pais_webhook)

    limpiar_pagos_huerfanos_antiguos(db)
    monto_recibido = float(datos.monto_usd)
    if monto_recibido <= 0:
        raise HTTPException(
            status_code=400,
            detail="⚠️ El monto recibido en el webhook debe ser mayor a cero."
        )

    # 1. Control anti-replay / idempotencia en suscripciones
    if not es_cita_explicit:
        q_sub_aprob = db.query(models.PagoSuscripcion).filter(
            models.PagoSuscripcion.referencia_pago == ref_limpia,
            models.PagoSuscripcion.estado_pago == "aprobado"
        )
        if getattr(datos, "profesional_id", None) is not None:
            q_sub_aprob = q_sub_aprob.filter(models.PagoSuscripcion.profesional_id == datos.profesional_id)

        if q_sub_aprob.first():
            return {
                "status": "success",
                "tipo": "idempotente_suscripcion",
                "message": f"⚠️ La referencia {ref_limpia} ya había sido aprobada anteriormente (Protección anti-replay)."
            }

        q_sub_pend = db.query(models.PagoSuscripcion).filter(
            models.PagoSuscripcion.referencia_pago == ref_limpia,
            models.PagoSuscripcion.estado_pago.in_(["verificando", "parcial"])
        )
        if getattr(datos, "profesional_id", None) is not None:
            q_sub_pend = q_sub_pend.filter(models.PagoSuscripcion.profesional_id == datos.profesional_id)

        pago_suscripcion = q_sub_pend.first()
        if pago_suscripcion:
            profesional = db.query(models.Profesional).filter(models.Profesional.id == pago_suscripcion.profesional_id).first()

            if profesional:
                costo_requerido = (
                    29.0 if pago_suscripcion.nuevo_plan == "elite"
                    else (15.0 if pago_suscripcion.nuevo_plan == "profesional" else float(pago_suscripcion.monto_usd or 0.0))
                )
                acumulado_previo = (
                    float(getattr(pago_suscripcion, "monto_abonado_usd", 0.0) or 0.0)
                    if pago_suscripcion.estado_pago == "parcial"
                    else 0.0
                )
                monto_efectivo = round(acumulado_previo + monto_recibido, 2)
                diferencia = monto_efectivo - costo_requerido

                if abs(diferencia) <= 0.50 or monto_efectivo >= costo_requerido:
                    pago_suscripcion.estado_pago = "aprobado"
                    if hasattr(pago_suscripcion, "monto_abonado_usd"):
                        pago_suscripcion.monto_abonado_usd = monto_efectivo
                    if diferencia > 0.50:
                        profesional.saldo_favor_suscripcion = round(
                            float(getattr(profesional, "saldo_favor_suscripcion", 0.0) or 0.0) + diferencia, 2
                        )

                    if pago_suscripcion.nuevo_plan == "multa_reactivacion" or profesional.plan == "suspendido_multa":
                        profesional.plan = "gratuito"
                        profesional.estado_cuenta = "activo"
                        profesional.monto_multa_pendiente = 0.0
                        profesional.motivo_multa = None
                    else:
                        tz_s = getattr(profesional, "timezone", "America/Caracas") or "America/Caracas"
                        hoy = get_salon_now(tz_s).replace(tzinfo=None)
                        nueva_fecha = hoy + datetime.timedelta(days=30)
                        profesional.plan = pago_suscripcion.nuevo_plan
                        profesional.estado_cuenta = "activo"
                        profesional.fecha_vencimiento = nueva_fecha
                        profesional.monto_multa_pendiente = 0.0
                        profesional.motivo_multa = None
                        if hasattr(profesional, "saldo_pendiente_suscripcion"):
                            profesional.saldo_pendiente_suscripcion = 0.0
                else:
                    faltante = round(costo_requerido - monto_efectivo, 2)
                    if hasattr(profesional, "saldo_pendiente_suscripcion"):
                        profesional.saldo_pendiente_suscripcion = faltante
                    if hasattr(pago_suscripcion, "monto_abonado_usd"):
                        pago_suscripcion.monto_abonado_usd = monto_efectivo
                    pago_suscripcion.estado_pago = "parcial"
                    db.commit()
                    return {
                        "status": "partial_subscription",
                        "message": f"⚠️ Pago incompleto (${monto_efectivo:.2f}). Falta ${faltante:.2f} para activar el plan {pago_suscripcion.nuevo_plan}."
                    }

            db.commit()
            return {
                "status": "success",
                "tipo": "suscripcion_socio",
                "message": f"¡Pago de suscripción con referencia {ref_limpia} procesado con éxito!",
                "nuevo_plan": profesional.plan if profesional else "N/A"
            }

    # 2. Citas: evitar doble confirmación o reproceso sobre citas ya confirmadas/pagadas
    if not es_suscripcion_explicit:
        q_cita_ya_proc = db.query(models.Cita).filter(
            models.Cita.referencia_pago_movil == ref_limpia,
            models.Cita.estado.in_(["confirmada", "completada"]),
            models.Cita.estado_financiero_pago == "pagado"
        )
        if getattr(datos, "profesional_id", None) is not None:
            q_cita_ya_proc = q_cita_ya_proc.filter(models.Cita.profesional_id == datos.profesional_id)

        cita_ya_proc = q_cita_ya_proc.first()
        if cita_ya_proc:
            return {
                "status": "success",
                "tipo": "idempotente_cita",
                "message": f"⚠️ La cita asociada a la referencia {ref_limpia} ya fue confirmada y pagada anteriormente.",
                "cita_id": cita_ya_proc.id
            }

        q_cita_pend = db.query(models.Cita).filter(
            models.Cita.referencia_pago_movil == ref_limpia,
            models.Cita.estado.in_(["pendiente", "confirmada"])
        )
        if getattr(datos, "profesional_id", None) is not None:
            q_cita_pend = q_cita_pend.filter(models.Cita.profesional_id == datos.profesional_id)

        cita_pendiente = q_cita_pend.first()
        if cita_pendiente and (cita_pendiente.estado_financiero_pago or "").lower() != "pagado":
            monto_total_cita = float(cita_pendiente.monto_total_usd or cita_pendiente.monto_pagado or 0.0)
            abonado_previo = float(
                getattr(cita_pendiente, "monto_abonado_usd", None)
                if getattr(cita_pendiente, "monto_abonado_usd", None) is not None
                else (cita_pendiente.monto_pagado or 0.0)
            )
            monto_efectivo = round(abonado_previo + monto_recibido, 2)

            if abs(monto_efectivo - monto_total_cita) <= 0.50 or monto_efectivo >= monto_total_cita:
                cita_pendiente.monto_abonado_usd = monto_efectivo
                cita_pendiente.monto_pagado = monto_efectivo
                cita_pendiente.saldo_pendiente_usd = 0.0
                cita_pendiente.estado_financiero_pago = "pagado"
                if monto_efectivo > monto_total_cita + 0.50:
                    excedente_nuevo = round(monto_efectivo - monto_total_cita, 2)
                    saldo_previo = float(getattr(cita_pendiente, "saldo_a_favor_usd", 0.0) or 0.0)
                    cita_pendiente.saldo_a_favor_usd = round(saldo_previo + excedente_nuevo, 2)
                cita_pendiente.estado = "confirmada"
            else:
                cita_pendiente.monto_abonado_usd = monto_efectivo
                cita_pendiente.monto_pagado = monto_efectivo
                cita_pendiente.saldo_pendiente_usd = round(max(0.0, monto_total_cita - monto_efectivo), 2)
                cita_pendiente.estado_financiero_pago = "parcial"
                cita_pendiente.estado = "confirmada"

            db.commit()

            try:
                prof_cita = db.query(models.Profesional).filter(models.Profesional.id == cita_pendiente.profesional_id).first()
                p_s = str(prof_cita.pais or "VE").strip().upper() if prof_cita else "VE"
                f_cita_fmt = (
                    cita_pendiente.fecha_hora_inicio.strftime("%m/%d/%Y %H:%M")
                    if p_s == "US"
                    else cita_pendiente.fecha_hora_inicio.strftime("%Y-%m-%d %I:%M %p")
                )
                _enviar_whatsapp_en_hilo(
                    cita_pendiente.whatsapp_clienta,
                    "cita_confirmada_admin",
                    [cita_pendiente.nombre_clienta, f_cita_fmt]
                )
            except Exception:
                pass

            return {
                "status": "success",
                "tipo": "cita_clienta",
                "message": f"¡Cita de la clienta {cita_pendiente.nombre_clienta} procesada (Estatus: {cita_pendiente.estado_financiero_pago})!",
                "cita_id": cita_pendiente.id
            }

    # 3. Pagos huérfanos sin duplicar registros existentes
    if not es_suscripcion_explicit and hasattr(models, "PagoHuerfano"):
        q_huerfano = db.query(models.PagoHuerfano).filter(
            models.PagoHuerfano.referencia == ref_limpia
        )
        if getattr(datos, "profesional_id", None) is not None:
            q_huerfano = q_huerfano.filter(models.PagoHuerfano.profesional_id == datos.profesional_id)

        huerfano_existente = q_huerfano.first()
        if not huerfano_existente:
            nuevo_huerfano = models.PagoHuerfano(
                profesional_id=getattr(datos, "profesional_id", None),
                referencia=ref_limpia,
                monto=monto_recibido,
                banco_emisor=sanitizar_texto(datos.banco_emisor),
                estado="pendiente"
            )
            db.add(nuevo_huerfano)
            db.commit()
            return {
                "status": "stored_orphan",
                "message": f"⚠️ Pago con referencia {ref_limpia} (${monto_recibido:.2f}) almacenado como huérfano en espera de la cita."
            }

    return {
        "status": "ignored",
        "message": f"El pago con referencia {ref_limpia} ya se encuentra registrado o no corresponde a una entidad pendiente."
    }

# ==========================================
# HORARIOS, CITAS Y PERSONAL
# ==========================================
@app.get("/api/profesional/{profesional_id}/horarios")
def obtener_horarios(profesional_id: int, db: Session = Depends(get_db)):
    h = db.query(models.HorarioProfesional).filter(models.HorarioProfesional.profesional_id == profesional_id).all()
    if not h:
        for d in ORDEN_DIAS_SEMANA:
            db.add(
                models.HorarioProfesional(
                    profesional_id=profesional_id,
                    dia_semana=d,
                    hora_apertura="08:00",
                    hora_cierre_manana="12:00",
                    hora_apertura_tarde="13:00",
                    hora_cierre="18:00",
                    activo=(d != "Domingo"),
                )
            )
        db.commit()
        h = db.query(models.HorarioProfesional).filter(models.HorarioProfesional.profesional_id == profesional_id).all()

    orden_idx = {dia: idx for idx, dia in enumerate(ORDEN_DIAS_SEMANA)}
    h_ordenada = sorted(
        h,
        key=lambda item: orden_idx.get(normalizar_dia_semana(item.dia_semana), 99),
    )
    return [
        {
            "id": item.id,
            "profesional_id": item.profesional_id,
            "dia_semana": normalizar_dia_semana(item.dia_semana),
            "hora_apertura": item.hora_apertura or "08:00",
            "hora_cierre_manana": item.hora_cierre_manana or "12:00",
            "hora_apertura_tarde": item.hora_apertura_tarde or "13:00",
            "hora_cierre": item.hora_cierre or "18:00",
            "activo": bool(item.activo),
        }
        for item in h_ordenada
    ]


@app.put("/api/profesional/{profesional_id}/horarios")
def actualizar_horarios(profesional_id: int, data: schemas.HorariosUpdate, db: Session = Depends(get_db)):
    db.query(models.HorarioProfesional).filter(models.HorarioProfesional.profesional_id == profesional_id).delete()
    for item in data.horarios:
        payload = item.dict()
        payload["dia_semana"] = normalizar_dia_semana(payload.get("dia_semana", ""))
        db.add(models.HorarioProfesional(profesional_id=profesional_id, **payload))
    db.commit()
    return {"mensaje": "Actualizado"}


@app.get("/api/profesional/{profesional_id}/dias-bloqueados")
def obtener_dias_bloqueados(profesional_id: int, db: Session = Depends(get_db)):
    bloqueos = db.query(models.DiaBloqueado).filter(models.DiaBloqueado.profesional_id == profesional_id).all()
    return [
        {
            "id": b.id,
            "fecha": str(b.fecha).strip()[:10] if b.fecha else "",
            "personal_id": b.personal_id,
            "motivo": b.motivo,
        }
        for b in bloqueos
    ]

@app.post("/api/profesional/dias-bloqueados")
def bloquear_dia_db(data: schemas.DiaBloqueadoCreate, prof: models.Profesional = Depends(get_current_profesional), db: Session = Depends(get_db)):
    verificar_propiedad_socio(data.profesional_id, prof)

    plan_actual = (prof.plan or "gratuito").lower()

    if data.personal_id is not None or data.aplicar_multa:
        if plan_actual != "elite":
            raise HTTPException(status_code=403, detail="⚠️ El bloqueo por especialista y sanciones son exclusivos del Plan Elite ($29).")

    nuevo_bloqueo = models.DiaBloqueado(
        profesional_id=data.profesional_id,
        personal_id=data.personal_id,
        fecha=data.fecha,
        motivo=sanitizar_texto(data.motivo or "Falta / Vacaciones")
    )
    db.add(nuevo_bloqueo)

    if data.aplicar_multa and data.personal_id and data.monto_multa > 0:
        nueva_multa = models.MultaEspecialista(
            profesional_id=data.profesional_id,
            personal_id=data.personal_id,
            monto_original=float(data.monto_multa),
            moneda=prof.moneda or "USD",
            motivo=sanitizar_texto(f"Multa por ausencia: {data.motivo}"),
            estado_pago="pendiente"
        )
        db.add(nueva_multa)

    db.commit()
    return {"mensaje": "Día bloqueado e incidencia registrada con éxito."}

@app.delete("/api/profesional/{profesional_id}/dias-bloqueados/{bloqueo_id}")
def eliminar_dia_bloqueado_db(profesional_id: int, bloqueo_id: int, prof: models.Profesional = Depends(get_current_profesional), db: Session = Depends(get_db)):
    verificar_propiedad_socio(profesional_id, prof)
    b = db.query(models.DiaBloqueado).filter(models.DiaBloqueado.id == bloqueo_id, models.DiaBloqueado.profesional_id == profesional_id).first()
    if b:
        db.delete(b)
        db.commit()
    return {"mensaje": "Desbloqueado"}

@app.get("/api/profesional/{profesional_id}/multas")
def obtener_multas_especialistas(profesional_id: int, prof: models.Profesional = Depends(get_current_profesional), db: Session = Depends(get_db)):
    verificar_propiedad_socio(profesional_id, prof)
    multas = db.query(models.MultaEspecialista).filter(models.MultaEspecialista.profesional_id == profesional_id).all()
    pais_s = str(prof.pais or "VE").strip().upper()

    resultado = []
    for m in multas:
        personal = db.query(models.Personal).filter(models.Personal.id == m.personal_id, models.Personal.profesional_id == profesional_id).first()
        f_reg_str = ""
        if m.fecha_registro:
            f_reg_str = m.fecha_registro.strftime("%m/%d/%Y %H:%M") if pais_s == "US" else m.fecha_registro.strftime("%d/%m/%Y %I:%M %p")

        resultado.append({
            "id": m.id,
            "personal_id": m.personal_id,
            "nombre_personal": personal.nombre if personal else "Espec. Eliminado",
            "monto": m.monto_original,
            "moneda": m.moneda,
            "motivo": m.motivo,
            "estado": m.estado_pago,
            "fecha": f_reg_str
        })
    return resultado

@app.patch("/api/multas/{multa_id}/estado")
def actualizar_estado_multa(multa_id: int, estado: str, prof: models.Profesional = Depends(get_current_profesional), db: Session = Depends(get_db)):
    multa = db.query(models.MultaEspecialista).filter(models.MultaEspecialista.id == multa_id, models.MultaEspecialista.profesional_id == prof.id).first()
    if not multa:
        raise HTTPException(status_code=404, detail="Multa no encontrada o no autorizada.")
    
    multa.estado_pago = sanitizar_texto(estado).lower()
    if multa.estado_pago == "pagada":
        tz_s = getattr(prof, "timezone", "America/Caracas") or "America/Caracas"
        multa.fecha_pago = get_salon_now(tz_s).replace(tzinfo=None)
    db.commit()
    return {"mensaje": f"Multa marcada como {multa.estado_pago}"}

@app.put("/api/profesional/{profesional_id}")
def actualizar_profesional(
    profesional_id: int,
    data: schemas.ProfesionalUpdate,
    prof: models.Profesional = Depends(get_current_profesional),
    db: Session = Depends(get_db),
):
    verificar_propiedad_socio(profesional_id, prof)
    prof.nombre_negocio = sanitizar_texto(data.nombre_negocio)
    prof.telefono_whatsapp = sanitizar_texto(data.telefono_whatsapp)
    prof.direccion = sanitizar_texto(data.direccion)
    prof.banco = sanitizar_texto(data.banco)
    prof.cedula_rif = sanitizar_texto(data.cedula_rif)
    prof.telefono_pago_movil = sanitizar_texto(data.telefono_pago_movil)
    prof.latitud = data.latitud
    prof.longitud = data.longitud

    pais_actual = str(prof.pais or "VE").strip().upper()
    if hasattr(data, "pais") and data.pais:
        pais_actual = sanitizar_texto(data.pais).upper()
        prof.pais = pais_actual

    cfg_pais = obtener_config_pais(pais_actual)

    if hasattr(data, "moneda") and data.moneda:
        prof.moneda = sanitizar_texto(data.moneda).upper()
    elif hasattr(data, "pais") and data.pais:
        prof.moneda = cfg_pais.get("moneda", "USD")

    if hasattr(data, "simbolo_moneda") and data.simbolo_moneda:
        prof.simbolo_moneda = sanitizar_texto(data.simbolo_moneda)
    elif hasattr(data, "pais") and data.pais:
        prof.simbolo_moneda = cfg_pais.get("simbolo", "$")

    if hasattr(data, "timezone") and data.timezone:
        prof.timezone = sanitizar_texto(data.timezone)
    elif hasattr(data, "pais") and data.pais:
        prof.timezone = cfg_pais.get("timezone", "America/Caracas")

    # Blindaje para Perú (PE / PEN): garantiza "S/" si no se forzó otro símbolo distinto a "$"
    pais_norm = str(prof.pais or "").strip().upper()
    moneda_norm = str(prof.moneda or "").strip().upper()
    if pais_norm in ["PE", "PERU", "PERÚ"] or moneda_norm == "PEN":
        if not prof.simbolo_moneda or prof.simbolo_moneda.strip() in ["", "$"]:
            prof.simbolo_moneda = "S/"

    if hasattr(data, "metodo_pago_nacional_tipo") and data.metodo_pago_nacional_tipo:
        prof.metodo_pago_nacional_tipo = sanitizar_texto(data.metodo_pago_nacional_tipo)
    if hasattr(data, "banco_local") and data.banco_local is not None:
        prof.banco_local = sanitizar_texto(data.banco_local)
    if hasattr(data, "numero_cuenta_local") and data.numero_cuenta_local is not None:
        prof.numero_cuenta_local = sanitizar_texto(data.numero_cuenta_local)
    if hasattr(data, "titular_cuenta_local") and data.titular_cuenta_local is not None:
        prof.titular_cuenta_local = sanitizar_texto(data.titular_cuenta_local)
    if hasattr(data, "binance_pay_id") and data.binance_pay_id is not None:
        prof.binance_pay_id = sanitizar_texto(data.binance_pay_id)
    if hasattr(data, "airtm_correo") and data.airtm_correo is not None:
        prof.airtm_correo = sanitizar_texto(data.airtm_correo)
    if hasattr(data, "paypal_correo") and data.paypal_correo is not None:
        prof.paypal_correo = sanitizar_texto(data.paypal_correo)
    if hasattr(data, "mostrar_pagos_internacionales") and data.mostrar_pagos_internacionales is not None:
        prof.mostrar_pagos_internacionales = data.mostrar_pagos_internacionales

    db.commit()
    return {
        "mensaje": "Actualizado",
        "pais": prof.pais,
        "moneda": prof.moneda,
        "simbolo_moneda": prof.simbolo_moneda,
        "timezone": prof.timezone,
    }

@app.get("/api/personal/{profesional_id}")
def obtener_personal(profesional_id: int, prof: models.Profesional = Depends(get_current_profesional), db: Session = Depends(get_db)):
    verificar_propiedad_socio(profesional_id, prof)
    personal_list = db.query(models.Personal).filter(models.Personal.profesional_id == profesional_id).all()
    resultado = []
    for p in personal_list:
        resultado.append({
            "id": p.id,
            "profesional_id": p.profesional_id,
            "nombre": p.nombre,
            "especialidad": p.especialidad,
            "comision_porcentaje": p.comision_porcentaje,
            "especialidades": [{"id": esp.id, "nombre": esp.nombre, "icono": esp.icono} for esp in p.especialidades]
        })
    return resultado

@app.post("/api/personal/")
def crear_personal(data: schemas.PersonalCreate, prof: models.Profesional = Depends(get_current_profesional), db: Session = Depends(get_db)):
    verificar_propiedad_socio(data.profesional_id, prof)
    plan = (prof.plan or "gratuito").lower()
    actuales = db.query(models.Personal).filter(models.Personal.profesional_id == data.profesional_id).count()
    if plan == "gratuito" and actuales >= 1:
        raise HTTPException(status_code=400, detail="⚠️ Plan Gratuito: 1 especialista máximo.")
    if plan == "profesional" and actuales >= 3:
        raise HTTPException(status_code=400, detail="⚠️ Plan Profesional: 3 especialistas máximo.")

    p = models.Personal(
        profesional_id=data.profesional_id, 
        nombre=sanitizar_texto(data.nombre), 
        especialidad=sanitizar_texto(data.especialidad), 
        comision_porcentaje=data.comision_porcentaje
    )
    
    cat_ids = getattr(data, 'categoria_ids', None) or getattr(data, 'especialidades_ids', [])
    if cat_ids:
        categorias = db.query(models.CategoriaServicio).filter(models.CategoriaServicio.id.in_(cat_ids)).all()
        p.especialidades = categorias

    db.add(p)
    db.commit()
    db.refresh(p)
    
    return {
        "id": p.id,
        "profesional_id": p.profesional_id,
        "nombre": p.nombre,
        "especialidad": p.especialidad,
        "comision_porcentaje": p.comision_porcentaje,
        "especialidades": [{"id": esp.id, "nombre": esp.nombre, "icono": esp.icono} for esp in p.especialidades]
    }

@app.put("/api/personal/{personal_id}")
def actualizar_personal(personal_id: int, data: schemas.PersonalCreate, prof: models.Profesional = Depends(get_current_profesional), db: Session = Depends(get_db)):
    verificar_propiedad_socio(data.profesional_id, prof)
    p = db.query(models.Personal).filter(models.Personal.id == personal_id, models.Personal.profesional_id == prof.id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Especialista no encontrado o no autorizado.")

    p.nombre = sanitizar_texto(data.nombre)
    p.especialidad = sanitizar_texto(data.especialidad)
    p.comision_porcentaje = data.comision_porcentaje

    cat_ids = getattr(data, 'categoria_ids', None) or getattr(data, 'especialidades_ids', None)
    if cat_ids is not None:
        categorias = db.query(models.CategoriaServicio).filter(models.CategoriaServicio.id.in_(cat_ids)).all()
        p.especialidades = categorias

    db.commit()
    db.refresh(p)
    
    return {
        "mensaje": "Actualizado con éxito",
        "id": p.id,
        "nombre": p.nombre,
        "especialidad": p.especialidad,
        "comision_porcentaje": p.comision_porcentaje,
        "especialidades": [{"id": esp.id, "nombre": esp.nombre, "icono": esp.icono} for esp in p.especialidades]
    }

@app.delete("/api/personal/{personal_id}")
def eliminar_personal(personal_id: int, prof: models.Profesional = Depends(get_current_profesional), db: Session = Depends(get_db)):
    p = db.query(models.Personal).filter(models.Personal.id == personal_id, models.Personal.profesional_id == prof.id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Especialista no encontrado o no autorizado.")
    db.delete(p)
    db.commit()
    return {"mensaje": "Eliminado"}


# ==========================================
# VERIFICACIÓN DE DISPONIBILIDAD
# ==========================================
@app.post("/api/citas/verificar-disponibilidad")
def verificar_disponibilidad(data: schemas.CitaCreate, db: Session = Depends(get_db)):
    prof = db.query(models.Profesional).filter(models.Profesional.id == data.profesional_id).first()
    if not prof or prof.estado_cuenta == "baneado" or prof.plan == "suspendido_multa":
        raise HTTPException(status_code=403, detail="⚠️ Salón suspendido.")

    verificar_vencimiento_socio(prof, db)

    try:
        dt_inicio = datetime.datetime.strptime(data.fecha_hora_inicio_str, "%Y-%m-%d %H:%M")
    except Exception:
        raise HTTPException(status_code=400, detail="Formato de fecha inválido")

    tz_salon = getattr(prof, 'timezone', 'America/Caracas') or 'America/Caracas'
    ahora_salon = get_salon_now(tz_salon).replace(tzinfo=None)

    fecha_str = dt_inicio.strftime("%Y-%m-%d")

    if db.query(models.DiaBloqueado).filter(
        models.DiaBloqueado.profesional_id == prof.id, 
        models.DiaBloqueado.personal_id.is_(None),
        models.DiaBloqueado.fecha == fecha_str
    ).first():
        return {"disponible": False, "personal_asignado_id": None, "mensaje": "⚠️ Salón cerrado por vacaciones o día bloqueado."}

    if dt_inicio < ahora_salon:
        return {"disponible": False, "personal_asignado_id": None, "mensaje": "⚠️ No puedes agendar citas en el pasado."}

    serv = db.query(models.Servicio).filter(models.Servicio.id == data.servicio_id, models.Servicio.profesional_id == prof.id).first()
    if not serv:
        raise HTTPException(status_code=404, detail="Servicio no válido para este salón")

    cat_serv = db.query(models.CategoriaServicio).filter(models.CategoriaServicio.id == serv.categoria_id).first()
    cat_serv_id = serv.categoria_id
    cat_serv_nombre = (cat_serv.nombre if cat_serv else "").strip()

    dt_fin = dt_inicio + datetime.timedelta(minutes=serv.duracion_minutos)
    
    def normalizar_texto(texto: str) -> str:
        if not texto:
            return ""
        nfkd_form = unicodedata.normalize('NFKD', texto)
        solo_ascii = "".join([c for c in nfkd_form if not unicodedata.combining(c)])
        return solo_ascii.lower().strip()

    cat_target_norm = normalizar_texto(cat_serv_nombre)

    def especialista_atiende_categoria(emp, categoria_id_objetivo, categoria_nombre_norm):
        esp_raw = str(getattr(emp, 'especialidad', '') or "").strip()
        esp_norm = normalizar_texto(esp_raw)
        
        if "especialista principal" in esp_norm or not esp_norm:
            return True  

        if hasattr(emp, 'especialidades') and emp.especialidades and len(emp.especialidades) > 0:
            for esp_obj in emp.especialidades:
                if esp_obj.id == categoria_id_objetivo:
                    return True
                nombre_rel = normalizar_texto(esp_obj.nombre)
                if _coincide_categoria(nombre_rel, categoria_nombre_norm):
                    return True

        especialidades_lista = [normalizar_texto(e) for e in esp_raw.split(",") if e.strip()]
        for esp in especialidades_lista:
            if not esp:
                continue
            if _coincide_categoria(esp, categoria_nombre_norm):
                return True

        return False

    def _coincide_categoria(esp_str: str, cat_target: str) -> bool:
        if not esp_str or not cat_target:
            return False
        
        if esp_str == cat_target or cat_target in esp_str or esp_str in cat_target:
            if "cabello" in esp_str and ("barber" in cat_target or "barberia" in cat_target):
                return False
            if ("barber" in esp_str or "barberia" in esp_str) and cat_target == "cabello":
                return False
            return True

        map_categorias = {
            "unas": ["una", "manicure", "pedicure", "nail", "acrilicas"],
            "cejas y pestanas": ["ceja", "pestana", "pestan", "brow", "lash", "microblading"],
            "maquilladora profesional": ["maquillaje", "makeup", "maquillador", "novia"],
            "barberia": ["barber", "barbero", "corte caballero", "barba"],
            "cabello": ["peluqueria", "cabello", "pelo", "tintte", "blower", "alisado", "estilista"],
            "esteticista cosmetica": ["estetica", "cosmetica", "limpieza facial", "facial", "skincare"],
            "especialista en micropigmentacion": ["micropigmentacion", "pmu", "labios", "delineado"],
            "spa y estetica corporal": ["spa", "corporal", "reductor", "masaje corporal", "exfoliacion"],
            "fisioterapeuta": ["fisioterapia", "fisioterapeuta", "rehabilitacion", "lesion", "terapia fisica"],
            "masajista / quiromasajista": ["masaje", "masajista", "quiromasaje", "relax", "descontracturante"],
            "psicologo / terapeuta": ["psicologia", "psicologo", "terapeuta", "salud mental", "orientacion"],
            "odontologo / ortodoncista": ["odontologia", "odontologo", "ortodoncia", "ortodoncista", "dental", "dientes"],
            "quiropractico / osteopata": ["quiropractica", "quiropractico", "osteopatia", "osteopata", "columna"],
            "fonoaudiologo / terapia del lenguaje": ["fonoaudiologia", "fonoaudiologo", "lenguaje", "habla", "fono"],
            "depilacion laser / depilacion con cera": ["depilacion", "laser", "cera", "depilada"],
            "peluqueria canina / estetica de mascotas": ["canina", "mascota", "perro", "peluqueria canina", "grooming"]
        }

        for cat_oficial, sinonimos in map_categorias.items():
            if cat_target == cat_oficial or cat_target in cat_oficial or cat_oficial in cat_target:
                for sin in sinonimos:
                    if sin in esp_str or esp_str == sin:
                        return True
        return False

    personal_bloqueado_ids = [
        b.personal_id for b in db.query(models.DiaBloqueado).filter(
            models.DiaBloqueado.profesional_id == prof.id,
            models.DiaBloqueado.personal_id.isnot(None),
            models.DiaBloqueado.fecha == fecha_str
        ).all()
    ]

    empleados_raw = db.query(models.Personal).filter(
        models.Personal.profesional_id == prof.id,
        ~models.Personal.id.in_(personal_bloqueado_ids) if personal_bloqueado_ids else True
    ).all()

    if not empleados_raw:
        return {"disponible": False, "personal_asignado_id": None, "mensaje": "⚠️ No hay especialistas registrados."}

    if data.personal_id:
        if data.personal_id in personal_bloqueado_ids:
            return {"disponible": False, "personal_asignado_id": None, "mensaje": "⚠️ El especialista seleccionado se encuentra ausente en esta fecha."}

        emp_sel = db.query(models.Personal).filter(models.Personal.id == data.personal_id, models.Personal.profesional_id == prof.id).first()
        if not emp_sel:
            return {"disponible": False, "personal_asignado_id": None, "mensaje": "⚠️ Especialista no válido para este salón."}

        if not especialista_atiende_categoria(emp_sel, cat_serv_id, cat_target_norm):
            nombre_cat_bonito = cat_serv.nombre if cat_serv else "esta categoría"
            return {
                "disponible": False, 
                "personal_asignado_id": None, 
                "mensaje": f"⚠️ El especialista '{emp_sel.nombre}' no ofrece servicios de la categoría '{nombre_cat_bonito}'."
            }

        conflicto = db.query(models.Cita).filter(
            models.Cita.profesional_id == prof.id,
            models.Cita.personal_id == data.personal_id,
            models.Cita.estado.in_(["pendiente", "confirmada"]),
            models.Cita.fecha_hora_inicio < dt_fin,
            models.Cita.fecha_hora_fin > dt_inicio
        ).first()

        if conflicto:
            return {"disponible": False, "personal_asignado_id": None, "mensaje": "⚠️ Especialista ocupado en este horario."}
            
        return {"disponible": True, "personal_asignado_id": data.personal_id}

    empleados_cualificados = [emp for emp in empleados_raw if especialista_atiende_categoria(emp, cat_serv_id, cat_target_norm)]

    if not empleados_cualificados:
        nombre_cat_bonito = cat_serv.nombre if cat_serv else "esta categoría"
        return {
            "disponible": False, 
            "personal_asignado_id": None, 
            "mensaje": f"⚠️ No hay ningún especialista disponible que ofrezca servicios de la categoría '{nombre_cat_bonito}'."
        }

    dias_semana = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"]
    nombre_dia_str = dias_semana[dt_inicio.weekday()]

    horario = db.query(models.HorarioProfesional).filter(
        models.HorarioProfesional.profesional_id == prof.id, 
        models.HorarioProfesional.dia_semana == nombre_dia_str
    ).first()
    
    if not horario or not horario.activo:
        return {"disponible": False, "personal_asignado_id": None, "mensaje": f"⚠️ El salón no labora el día {nombre_dia_str}."}

    def a_minutos(h_s):
        if not h_s or not str(h_s).strip(): return 0
        try:
            p = str(h_s).strip().split(":")
            return int(p[0]) * 60 + int(p[1])
        except Exception:
            return 0

    t_inicio_min = a_minutos(dt_inicio.strftime("%H:%M"))
    t_fin_min = t_inicio_min + serv.duracion_minutos

    aper_min = a_minutos(horario.hora_apertura or "08:00")
    cierre_max = a_minutos(horario.hora_cierre or "18:00")
    pausa_ini = a_minutos(horario.hora_cierre_manana or "")
    pausa_fin = a_minutos(horario.hora_apertura_tarde or "")

    if t_inicio_min < aper_min or t_fin_min > cierre_max:
        return {"disponible": False, "personal_asignado_id": None, "mensaje": "⚠️ Fuera de la jornada laboral general del salón."}

    if pausa_ini and pausa_fin and pausa_ini < pausa_fin:
        if t_inicio_min < pausa_fin and t_fin_min > pausa_ini:
            return {"disponible": False, "personal_asignado_id": None, "mensaje": "⚠️ La hora seleccionada cruza el horario de almuerzo / pausa."}

    ids_ocupados = db.query(models.Cita.personal_id).filter(
        models.Cita.profesional_id == prof.id,
        models.Cita.personal_id.isnot(None),
        models.Cita.estado.in_(["pendiente", "confirmada"]),
        models.Cita.fecha_hora_inicio < dt_fin,
        models.Cita.fecha_hora_fin > dt_inicio
    ).distinct().all()
    
    ids_ocupados_set = {row[0] for row in ids_ocupados}
    emp_disponible = next((emp for emp in empleados_cualificados if emp.id not in ids_ocupados_set), None)

    if emp_disponible:
        return {"disponible": True, "personal_asignado_id": emp_disponible.id, "mensaje": f"✅ Disponible con {emp_disponible.nombre}"}

    return {"disponible": False, "personal_asignado_id": None, "mensaje": "⚠️ Todos los especialistas aptos para este servicio están ocupados en este horario."}


# ==========================================
# 🛡️ PUNTO 1 & 4: AGENDAR CITAS CON BLINDAJE MULTI-TENANT, MONTOS Y CONCURRENCIA
# ==========================================
@app.post("/api/citas/")
@limiter.limit("15/minute")
def agendar_cita(request: Request, cita: schemas.CitaCreate, db: Session = Depends(get_db)):
    try:
        prof = db.query(models.Profesional).filter(models.Profesional.id == cita.profesional_id).first()
        if not prof or prof.estado_cuenta == "baneado" or prof.plan == "suspendido_multa":
            raise HTTPException(status_code=403, detail="⚠️ Salón suspendido o no encontrado.")

        verificar_limite_citas_plan(db, prof)

        pais_socio = prof.pais if prof else "VE"
        tipo_pago_detectado = getattr(cita, 'tipo_pago', 'pago_movil')
        ref_movil = validar_referencia_por_tipo(cita.referencia_pago_movil, tipo_pago_detectado, pais_socio)

        # 🛡️ Aislamiento de referencias de cita acotado por profesional_id + referencia_pago_movil
        if ref_movil and ref_movil.upper() not in ["MANUALSOCIO", "EFECTIVOENSALON", "N/A", ""]:
            duplicado_cita = db.query(models.Cita).filter(
                models.Cita.profesional_id == cita.profesional_id,
                models.Cita.referencia_pago_movil == ref_movil,
                models.Cita.estado.in_(["pendiente", "confirmada"])
            ).first()
            if duplicado_cita:
                raise HTTPException(status_code=400, detail="⚠️ Esta referencia bancaria ya fue utilizada en otra cita activa de este salón.")

        verif = verificar_disponibilidad(cita, db)
        if not verif.get("disponible"):
            raise HTTPException(status_code=400, detail=verif.get("mensaje", "Horario no disponible."))

        serv = db.query(models.Servicio).filter(
            models.Servicio.id == cita.servicio_id,
            models.Servicio.profesional_id == cita.profesional_id
        ).first()
        if not serv:
            raise HTTPException(status_code=404, detail="⚠️ Servicio no encontrado para este salón.")

        dt_inicio = datetime.datetime.strptime(cita.fecha_hora_inicio_str, "%Y-%m-%d %H:%M")
        dt_fin = dt_inicio + datetime.timedelta(minutes=serv.duracion_minutos)
        personal_id_final = verif.get("personal_asignado_id") or cita.personal_id

        es_ve = _es_venezuela_cfg(prof.pais)
        tasa_enviada = float(getattr(cita, "tasa_bcv_actual", None) or 0.0)
        tasa = (
            tasa_enviada
            if es_ve and tasa_enviada > 0
            else (leer_tasa_local(db) if es_ve else None)
        )

        monto_total_real = float(serv.precio_usd) if serv else float(cita.monto_pagado or 0.0)
        whatsapp_clienta_limpio = sanitizar_texto(cita.whatsapp_clienta)

        saldo_favor_disponible = calcular_saldo_a_favor_cliente(db, cita.profesional_id, whatsapp_clienta_limpio)

        monto_abonado_ingresado = max(0.0, float(cita.monto_pagado if cita.monto_pagado is not None else monto_total_real))

        if monto_abonado_ingresado > monto_total_real + 0.50:
            monto_abonado_ingresado = monto_total_real

        saldo_favor_a_usar = 0.0
        monto_efectivo_cubierto = monto_abonado_ingresado

        if saldo_favor_disponible > 0:
            faltante_servicio = max(0.0, monto_total_real - monto_abonado_ingresado)
            if faltante_servicio > 0:
                saldo_favor_a_usar = min(saldo_favor_disponible, faltante_servicio)
                monto_efectivo_cubierto += saldo_favor_a_usar

        saldo_pendiente = 0.0
        saldo_a_favor = 0.0

        excedente_usd = round(max(0.0, monto_efectivo_cubierto - monto_total_real), 2)
        faltante_usd = round(max(0.0, monto_total_real - monto_efectivo_cubierto), 2)

        if faltante_usd > 0.01:
            saldo_pendiente = faltante_usd
            saldo_a_favor = 0.0
            estado_financiero = "parcial"
            _, simbolo_s = resolver_moneda_profesional(prof)
            modalidad_limpia = f"Abono {simbolo_s}{monto_efectivo_cubierto:.2f}"
        elif excedente_usd > 0.01:
            saldo_pendiente = 0.0
            saldo_a_favor = excedente_usd
            estado_financiero = "pagado"
            modalidad_limpia = "Pago con Excedente"
        else:
            saldo_pendiente = 0.0
            saldo_a_favor = 0.0
            estado_financiero = "pagado"
            modalidad_limpia = "Pago Completo 100%"

        estado_inicial_cita = "pendiente"

        if hasattr(models, 'PagoHuerfano'):
            pago_huerfano = db.query(models.PagoHuerfano).filter(
                models.PagoHuerfano.referencia == ref_movil,
                models.PagoHuerfano.estado == "pendiente",
                (models.PagoHuerfano.profesional_id == cita.profesional_id) | (models.PagoHuerfano.profesional_id.is_(None))
            ).first()

            if pago_huerfano:
                estado_inicial_cita = "confirmada"
                pago_huerfano.profesional_id = cita.profesional_id
                pago_huerfano.estado = "conciliado"

        if saldo_favor_a_usar > 0.01:
            consumir_saldo_a_favor_cliente(
                db=db,
                profesional_id=cita.profesional_id,
                whatsapp_clienta=whatsapp_clienta_limpio,
                monto_a_consumir=saldo_favor_a_usar,
            )
    
        if personal_id_final is not None:
            colision_final = db.query(models.Cita).filter(
                models.Cita.profesional_id == cita.profesional_id,
                models.Cita.personal_id == personal_id_final,
                models.Cita.estado.in_(["pendiente", "confirmada"]),
                models.Cita.fecha_hora_inicio < dt_fin,
                models.Cita.fecha_hora_fin > dt_inicio,
            ).first()
            if colision_final:
                raise HTTPException(
                    status_code=409,
                    detail="⚠️ Ese horario acaba de ser ocupado por otro cliente. Por favor, elija otra hora.",
                )

        nueva = models.Cita(
            profesional_id=cita.profesional_id,
            servicio_id=cita.servicio_id,
            personal_id=personal_id_final,
            nombre_clienta=sanitizar_texto(cita.nombre_clienta),
            whatsapp_clienta=whatsapp_clienta_limpio,
            fecha_hora_inicio=dt_inicio,
            fecha_hora_fin=dt_fin,
            referencia_pago_movil=ref_movil,
            monto_total_usd=monto_total_real,
            monto_abonado_usd=monto_efectivo_cubierto,
            saldo_pendiente_usd=saldo_pendiente,
            saldo_a_favor_usd=saldo_a_favor,
            saldo_favor_usado_usd=saldo_favor_a_usar,
            modalidad_pago=modalidad_limpia,
            estado_financiero_pago=estado_financiero,
            monto_pagado=monto_efectivo_cubierto,
            tasa_bcv_historica=tasa if es_ve else None,
            monto_bs=round(monto_efectivo_cubierto * tasa, 2) if (es_ve and tasa is not None) else None,
            estado=estado_inicial_cita

        )
        db.add(nueva)
        db.commit()
        db.refresh(nueva)

        pais_s = str(prof.pais or "VE").strip().upper()
        f_inicio_fmt = dt_inicio.strftime("%m/%d/%Y %H:%M") if pais_s == "US" else dt_inicio.strftime("%Y-%m-%d %I:%M %p")

        try:
            enviar_mensaje_whatsapp(nueva.whatsapp_clienta, "cita_programada_detalles", [nueva.nombre_clienta, f_inicio_fmt, serv.nombre])
        except Exception:
            pass

        return {
            "mensaje": "¡Cita reservada con éxito! Está pendiente de verificación y aprobación por el socio.",
            "cita_id": nueva.id,
            "monto_total": monto_total_real,
            "monto_abonado": monto_abonado_ingresado,
            "saldo_favor_usado": saldo_favor_a_usar,
            "saldo_pendiente": saldo_pendiente,
            "saldo_a_favor": saldo_a_favor,
            "estado_financiero": estado_financiero,
            "estado_cita": estado_inicial_cita,
            "tasa_bcv_historica": nueva.tasa_bcv_historica,
            "monto_bs": nueva.monto_bs,
        }
    except HTTPException:
        db.rollback()
        raise
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=400,
            detail="⚠️ Conflicto de concurrencia: El horario o especialista acaba de ser reservado por otra clienta. Por favor, selecciona otro horario."
        )
    except Exception as e:
        db.rollback()
        logger.error(f"Error inesperado al agendar cita (profesional_id={cita.profesional_id}): {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail="⚠️ Ocurrió un error interno al procesar la reserva. Por favor, intente nuevamente."
        )

# ==========================================
# ENDPOINT: AGENDAR CITA MANUAL SOCIO
# ==========================================
@app.post("/api/profesional/agendar-cita-socio")
def agendar_cita_socio_manual(data: schemas.CitaSocioManualSchema, prof: models.Profesional = Depends(get_current_profesional), db: Session = Depends(get_db)):
    verificar_propiedad_socio(data.profesional_id, prof)
    if prof.estado_cuenta == "baneado" or prof.plan == "suspendido_multa":
        raise HTTPException(status_code=403, detail="⚠️ Salón suspendido.")

    verificar_limite_citas_plan(db, prof)

    serv = db.query(models.Servicio).filter(models.Servicio.id == data.servicio_id, models.Servicio.profesional_id == prof.id).first()
    if not serv:
        raise HTTPException(status_code=404, detail="⚠️ Servicio no encontrado o no autorizado.")

    dt_inicio = None
    fecha_str_limpia = str(data.fecha_hora_inicio_str).strip()
    
    formatos_a_probar = [
        "%Y-%m-%d %H:%M", "%d/%m/%Y %H:%M", "%m/%d/%Y %H:%M",
        "%Y-%m-%d %I:%M %p", "%d/%m/%Y %I:%M %p", "%m/%d/%Y %I:%M %p",
        "%Y-%m-%d %H:%M:%S", "%d/%m/%Y %H:%M:%S", "%Y-%m-%d", "%d/%m/%Y", "%m/%d/%Y"
    ]
    
    for fmt in formatos_a_probar:
        try:
            dt_inicio = datetime.datetime.strptime(fecha_str_limpia, fmt)
            break
        except ValueError:
            continue

    if not dt_inicio:
        raise HTTPException(status_code=400, detail=f"⚠️ Formato de fecha y hora inválido ('{data.fecha_hora_inicio_str}').")

    ref_limpia = validar_referencia_por_tipo(data.referencia_pago_movil or "ManualSocio", getattr(data, 'tipo_pago', 'pago_movil'), prof.pais)
    
    # 🛡️ Aislamiento de referencias de cita acotado por profesional_id + referencia_pago_movil
    if ref_limpia and ref_limpia.upper() not in ["MANUALSOCIO", "EFECTIVOENSALON", "N/A", ""]:
        duplicado_cita = db.query(models.Cita).filter(
            models.Cita.profesional_id == data.profesional_id,
            models.Cita.referencia_pago_movil == ref_limpia,
            models.Cita.estado.in_(["pendiente", "confirmada"])
        ).first()
        if duplicado_cita:
            raise HTTPException(status_code=400, detail="⚠️ Esta referencia bancaria ya fue utilizada en otra cita activa de este salón.")

    fecha_norm_str = dt_inicio.strftime("%Y-%m-%d %H:%M")

    verif_payload = schemas.CitaCreate(
        profesional_id=data.profesional_id,
        servicio_id=data.servicio_id,
        personal_id=data.personal_id if data.personal_id and data.personal_id > 0 else None,
        nombre_clienta=data.nombre_clienta,
        whatsapp_clienta=data.whatsapp_clienta,
        fecha_hora_inicio_str=fecha_norm_str,
        referencia_pago_movil=ref_limpia,
        monto_pagado=data.monto_pagado
    )

    verif = verificar_disponibilidad(verif_payload, db)
    if not verif.get("disponible"):
        raise HTTPException(status_code=400, detail=verif.get("mensaje", "⚠️ El horario seleccionado no está disponible."))

    personal_id_final = verif.get("personal_asignado_id") or (data.personal_id if data.personal_id and data.personal_id > 0 else None)
    dt_fin = dt_inicio + datetime.timedelta(minutes=serv.duracion_minutos)
    es_ve = _es_venezuela_cfg(prof.pais)
    tasa = leer_tasa_local(db) if es_ve else None
    
    # 🛡️ BLINDAJE DE MONTO OFICIAL
    monto_total_real = float(serv.precio_usd)
    whatsapp_clienta_limpio = sanitizar_texto(data.whatsapp_clienta)

    saldo_favor_disponible = calcular_saldo_a_favor_cliente(
        db, data.profesional_id, whatsapp_clienta_limpio
    )

    raw_monto_manual = data.monto_pagado
    monto_abonado_ingresado = max(
        0.0, float(raw_monto_manual if raw_monto_manual is not None else 0.0)
    )

    usar_saldo_favor = bool(getattr(data, "usar_saldo_favor", True))

    saldo_favor_a_usar = 0.0
    monto_efectivo_cubierto = monto_abonado_ingresado

    if usar_saldo_favor and saldo_favor_disponible > 0:
        faltante_servicio = max(0.0, monto_total_real - monto_abonado_ingresado)
        if faltante_servicio > 0:
            saldo_favor_a_usar = min(saldo_favor_disponible, faltante_servicio)
            monto_efectivo_cubierto += saldo_favor_a_usar

    excedente_usd = round(max(0.0, monto_efectivo_cubierto - monto_total_real), 2)
    faltante_usd = round(max(0.0, monto_total_real - monto_efectivo_cubierto), 2)

    _, simbolo_s = resolver_moneda_profesional(prof)
    if faltante_usd > 0.01:
        saldo_pendiente = faltante_usd
        saldo_a_favor = 0.0
        estado_financiero = "parcial"
        modalidad_limpia = f"Abono {simbolo_s}{monto_efectivo_cubierto:.2f}"
    elif excedente_usd > 0.01:
        saldo_pendiente = 0.0
        saldo_a_favor = excedente_usd
        estado_financiero = "excedente"
        modalidad_limpia = "Pago con Excedente"
    else:
        saldo_pendiente = 0.0
        saldo_a_favor = 0.0
        estado_financiero = "pagado"
        modalidad_limpia = "Pago Completo 100%"

    if saldo_favor_a_usar > 0.01:
        consumir_saldo_a_favor_cliente(
            db=db,
            profesional_id=data.profesional_id,
            whatsapp_clienta=whatsapp_clienta_limpio,
            monto_a_consumir=saldo_favor_a_usar,
        )

    try:
        nueva = models.Cita(
            profesional_id=data.profesional_id,
            servicio_id=data.servicio_id,
            personal_id=personal_id_final,
            nombre_clienta=sanitizar_texto(data.nombre_clienta),
            whatsapp_clienta=whatsapp_clienta_limpio,
            fecha_hora_inicio=dt_inicio,
            fecha_hora_fin=dt_fin,
            referencia_pago_movil=ref_limpia,
            monto_total_usd=monto_total_real,
            monto_abonado_usd=monto_efectivo_cubierto,
            saldo_pendiente_usd=saldo_pendiente,
            saldo_a_favor_usd=saldo_a_favor,
            saldo_favor_usado_usd=saldo_favor_a_usar,
            modalidad_pago=modalidad_limpia,
            estado_financiero_pago=estado_financiero,
            monto_pagado=monto_efectivo_cubierto,
            tasa_bcv_historica=tasa if es_ve else None,
            monto_bs=round(monto_efectivo_cubierto * tasa, 2) if (es_ve and tasa is not None) else None,
            estado="confirmada"
        )
        db.add(nueva)
        db.commit()
        db.refresh(nueva)
        return {
            "mensaje": "¡Cita manual validada y programada con éxito en la agenda!",
            "cita_id": nueva.id,
            "personal_asignado_id": personal_id_final,
            "saldo_favor_usado": saldo_favor_a_usar,
            "saldo_pendiente": saldo_pendiente,
            "saldo_a_favor": saldo_a_favor,
            "tasa_bcv_historica": nueva.tasa_bcv_historica,
            "monto_bs": nueva.monto_bs,
        }
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=400,
            detail="⚠️ Esta referencia o datos duplicados colisionan con otra transacción simultánea."
        )

# ==========================================
# ENDPOINT: LIQUIDAR SALDO RESTANTE
# ==========================================
@app.put("/api/citas/{cita_id}/liquidar")
def liquidar_saldo_cita(
    cita_id: int,
    data: schemas.LiquidarCitaSchema,
    prof: models.Profesional = Depends(get_current_profesional),
    db: Session = Depends(get_db),
):
    c = (
        db.query(models.Cita)
        .filter(models.Cita.id == cita_id, models.Cita.profesional_id == prof.id)
        .first()
    )
    if not c:
        raise HTTPException(status_code=404, detail="⚠️ Cita no encontrada o no autorizada.")

    if c.estado == "cancelada":
        raise HTTPException(
            status_code=400,
            detail="⚠️ No se puede liquidar el saldo de una cita cancelada.",
        )

    saldo_pend = float(getattr(c, "saldo_pendiente_usd", 0.0) or 0.0)
    if saldo_pend <= 0:
        return {"mensaje": "La cita ya no tiene saldo pendiente por liquidar."}

    monto_actual = float(
        getattr(c, "monto_abonado_usd", 0.0)
        or getattr(c, "monto_pagado", 0.0)
        or 0.0
    )
    nuevo_monto = round(monto_actual + saldo_pend, 2)
    monto_tope = float(getattr(c, "monto_total_usd", 0.0) or 0.0)
    if monto_tope > 0 and nuevo_monto > monto_tope:
        nuevo_monto = round(monto_tope, 2)

    # Montos base del negocio/sistema (sin conversión BCV)
    c.monto_pagado = nuevo_monto
    c.monto_abonado_usd = nuevo_monto
    c.saldo_pendiente_usd = 0.0
    c.estado_financiero_pago = "pagado"
    c.modalidad_pago = "Pago Completo 100% (Liquidado)"
    c.referencia_segundo_pago = sanitizar_texto(data.referencia_segundo_pago or "EfectivoEnSalon")

    es_ve = _es_venezuela_cfg(prof.pais)
    if es_ve:
        tasa_existente = getattr(c, "tasa_bcv_historica", None)
        tasa = float(tasa_existente) if (tasa_existente is not None and float(tasa_existente) > 0) else leer_tasa_local(db)
        c.tasa_bcv_historica = round(tasa, 2)
        c.monto_bs = round(nuevo_monto * tasa, 2)
    else:
        c.tasa_bcv_historica = None
        c.monto_bs = None

    db.commit()
    db.refresh(c)

    return {
        "mensaje": "¡Saldo pendiente liquidado con éxito!",
        "cita_id": c.id,
        "monto_pagado": c.monto_pagado,
        "monto_abonado_usd": c.monto_abonado_usd,
        "saldo_pendiente_usd": c.saldo_pendiente_usd,
        "saldo_a_favor_usd": float(getattr(c, "saldo_a_favor_usd", 0.0) or 0.0),
        "tasa_bcv_historica": c.tasa_bcv_historica,
        "monto_bs": c.monto_bs,
        "estado_financiero_pago": c.estado_financiero_pago,
    }

@app.get("/api/citas/ocupadas")
@limiter.limit("60/minute")
def obtener_citas_ocupadas_publicas(
    request: Request,
    profesional_id: int,
    fecha: str = Query(..., description="Formato YYYY-MM-DD"),
    personal_id: Optional[int] = None,
    db: Session = Depends(get_db),
):
    prof = db.query(models.Profesional).filter(models.Profesional.id == profesional_id).first()
    if not prof or (prof.estado_cuenta or "").lower() == "baneado" or prof.plan == "suspendido_multa":
        raise HTTPException(status_code=403, detail="Salón suspendido o no disponible.")

    verificar_vencimiento_socio(prof, db)
    db.commit()

    try:
        fecha_obj = datetime.datetime.strptime(fecha.strip(), "%Y-%m-%d").date()
    except ValueError:
        raise HTTPException(status_code=400, detail="Formato de fecha inválido. Use YYYY-MM-DD.")

    inicio_dia = datetime.datetime.combine(fecha_obj, datetime.time.min)
    fin_dia = datetime.datetime.combine(fecha_obj, datetime.time.max)

    q = db.query(models.Cita).filter(
        models.Cita.profesional_id == profesional_id,
        models.Cita.estado.in_(["pendiente", "confirmada"]),
        models.Cita.fecha_hora_inicio.isnot(None),
        models.Cita.fecha_hora_inicio <= fin_dia,
        models.Cita.fecha_hora_fin >= inicio_dia,
    )
    if personal_id is not None:
        q = q.filter(
            (models.Cita.personal_id == personal_id) | (models.Cita.personal_id.is_(None))
        )

    citas = q.all()
    ocupados = []
    for c in citas:
        f_ini = c.fecha_hora_inicio
        f_fin = c.fecha_hora_fin or (f_ini + datetime.timedelta(minutes=30))
        ocupados.append({
            "inicio": f_ini.strftime("%Y-%m-%d %H:%M"),
            "fin": f_fin.strftime("%Y-%m-%d %H:%M"),
            "hora_inicio": f_ini.strftime("%H:%M"),
            "hora_fin": f_fin.strftime("%H:%M"),
            "personal_id": c.personal_id,
        })

    return {
        "profesional_id": profesional_id,
        "fecha": fecha_obj.strftime("%Y-%m-%d"),
        "personal_id": personal_id,
        "ocupados": ocupados,
    }

@app.get("/api/citas/")
def obtener_citas(
    profesional_id: int = None,
    mes: int = None,
    anio: int = None,
    prof: models.Profesional = Depends(get_current_profesional),
    db: Session = Depends(get_db)
):
    # 🛡️ PROTECCIÓN IDOR MULTI-TENANT #3
    target_id = profesional_id if profesional_id is not None else prof.id
    verificar_propiedad_socio(target_id, prof)

    q = db.query(models.Cita).filter(models.Cita.profesional_id == target_id)

    if mes and anio:
        inicio_mes = datetime.datetime(anio, mes, 1)
        if mes == 12:
            fin_mes = datetime.datetime(anio + 1, 1, 1)
        else:
            fin_mes = datetime.datetime(anio, mes + 1, 1)
        q = q.filter(models.Cita.fecha_hora_inicio >= inicio_mes, models.Cita.fecha_hora_inicio < fin_mes)

    citas = q.order_by(
        models.Cita.estado.in_(["pendiente", "confirmada"]).desc(),
        models.Cita.fecha_hora_inicio.desc()
    ).all()

    pais_s = str(prof.pais or "VE").strip().upper()

    res = []
    for c in citas:
        serv = db.query(models.Servicio).filter(
            models.Servicio.id == c.servicio_id,
            models.Servicio.profesional_id == target_id
        ).first()
        pers = db.query(models.Personal).filter(
            models.Personal.id == c.personal_id,
            models.Personal.profesional_id == target_id
        ).first() if c.personal_id else None

        f_inicio_str = ""
        if c.fecha_hora_inicio:
            f_inicio_str = (
                c.fecha_hora_inicio.strftime("%m/%d/%Y %H:%M")
                if pais_s == "US"
                else c.fecha_hora_inicio.strftime("%d/%m/%Y %I:%M %p")
            )

        monto_total_calculado = round(float(
            c.monto_total_usd if getattr(c, "monto_total_usd", None) is not None else (serv.precio_usd if serv else 0.0)
        ), 2)
        monto_abonado_calculado = round(float(
            c.monto_abonado_usd if getattr(c, "monto_abonado_usd", None) is not None else (c.monto_pagado or 0.0)
        ), 2)
        saldo_pendiente_calculado = round(float(
            c.saldo_pendiente_usd
            if getattr(c, "saldo_pendiente_usd", None) is not None
            else max(0.0, monto_total_calculado - monto_abonado_calculado)
        ), 2)
        saldo_a_favor_calculado = round(max(0.0, float(getattr(c, "saldo_a_favor_usd", 0.0) or 0.0)), 2)
        saldo_favor_usado_calculado = round(max(0.0, float(getattr(c, "saldo_favor_usado_usd", 0.0) or 0.0)), 2)
        saldo_favor_disponible_cliente = calcular_saldo_a_favor_cliente(db, target_id, c.whatsapp_clienta)

        res.append({
            "id": c.id,
            "nombre_clienta": c.nombre_clienta,
            "whatsapp_clienta": c.whatsapp_clienta,
            "servicio": serv.nombre if serv else "Desconocido",
            "personal": pers.nombre if pers else "General",
            "precio_total_usd": monto_total_calculado,
            "monto_abonado_usd": monto_abonado_calculado,
            "saldo_pendiente_usd": saldo_pendiente_calculado,
            "saldo_a_favor_usd": saldo_a_favor_calculado,
            "saldo_favor_usado_usd": saldo_favor_usado_calculado,
            "saldo_favor_disponible_cliente": saldo_favor_disponible_cliente,
            "modalidad_pago": getattr(c, "modalidad_pago", "completo"),
            "estado_financiero_pago": getattr(c, "estado_financiero_pago", "pagado"),
            "fecha_hora_inicio": f_inicio_str,
            "referencia_pago_movil": c.referencia_pago_movil,
            "referencia_segundo_pago": getattr(c, "referencia_segundo_pago", None),
            "monto_pagado": round(float(c.monto_pagado or 0.0), 2),
            "monto_bs": c.monto_bs if _es_venezuela_cfg(prof.pais) else None,
            "tasa_bcv_historica": getattr(c, "tasa_bcv_historica", None) if _es_venezuela_cfg(prof.pais) else None,
            "estado": c.estado,
        })
    return res

@app.get("/api/profesional/{profesional_id}/meses-citas")
def obtener_meses_citas(profesional_id: int, prof: models.Profesional = Depends(get_current_profesional), db: Session = Depends(get_db)):
    verificar_propiedad_socio(profesional_id, prof)
    citas = db.query(models.Cita.fecha_hora_inicio).filter(
        models.Cita.profesional_id == profesional_id,
        models.Cita.fecha_hora_inicio.isnot(None)
    ).all()
    
    meses_set = set()
    for (f_inicio,) in citas:
        if f_inicio:
            meses_set.add((f_inicio.year, f_inicio.month))
            
    meses_ordenados = sorted(list(meses_set), reverse=True)
    nombres_meses = ["", "Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio", "Julio", "Agosto", "Septiembre", "Octubre", "Noviembre", "Diciembre"]
    
    resultado = [
        {"anio": y, "mes": m, "etiqueta": f"{nombres_meses[m]} {y}"}
        for y, m in meses_ordenados
    ]
    return resultado

@app.get("/api/citas/cliente/{whatsapp}")
@limiter.limit("30/minute")
def consultar_citas_cliente(request: Request, whatsapp: str, profesional_id: int, db: Session = Depends(get_db)):
    whatsapp_limpio = "".join(filter(str.isdigit, whatsapp))
    if not whatsapp_limpio or len(whatsapp_limpio) < 7:
        raise HTTPException(status_code=400, detail="⚠️ Número de WhatsApp inválido.")

    prof_obj = db.query(models.Profesional).filter(models.Profesional.id == profesional_id).first()
    if not prof_obj or prof_obj.estado_cuenta == "baneado" or prof_obj.plan == "suspendido_multa":
        raise HTTPException(status_code=404, detail="⚠️ Salón no encontrado o inactivo.")

    citas_activas = (
        db.query(models.Cita)
        .filter(
            models.Cita.profesional_id == profesional_id,
            models.Cita.estado.in_(["pendiente", "confirmada", "completada"]),
        )
        .order_by(models.Cita.fecha_hora_inicio.desc())
        .all()
    )

    pais_s = str(prof_obj.pais or "VE").strip().upper()

    res = []
    for c in citas_activas:
        wsp_guardado = "".join(filter(str.isdigit, c.whatsapp_clienta or ""))

        if wsp_guardado.endswith(whatsapp_limpio) or whatsapp_limpio.endswith(wsp_guardado):
            serv = db.query(models.Servicio).filter(models.Servicio.id == c.servicio_id, models.Servicio.profesional_id == profesional_id).first()
            pers = db.query(models.Personal).filter(models.Personal.id == c.personal_id, models.Personal.profesional_id == profesional_id).first() if c.personal_id else None

            f_inicio_str = ""
            if c.fecha_hora_inicio:
                f_inicio_str = c.fecha_hora_inicio.strftime("%m/%d/%Y %H:%M") if pais_s == "US" else c.fecha_hora_inicio.strftime("%d/%m/%Y %I:%M %p")

            monto_total_calculado = c.monto_total_usd if getattr(c, 'monto_total_usd', None) is not None else (serv.precio_usd if serv else 0.0)
            monto_abonado_calculado = c.monto_abonado_usd if getattr(c, 'monto_abonado_usd', None) is not None else c.monto_pagado
            saldo_pendiente_calculado = c.saldo_pendiente_usd if getattr(c, 'saldo_pendiente_usd', None) is not None else max(0.0, monto_total_calculado - (monto_abonado_calculado or 0.0))
            saldo_a_favor_calculado = getattr(c, 'saldo_a_favor_usd', 0.0) or 0.0

            res.append({
                "id": c.id,
                "nombre_clienta": c.nombre_clienta,
                "whatsapp_clienta": c.whatsapp_clienta,
                "servicio_id": c.servicio_id,
                "personal_id": c.personal_id,
                "servicio": serv.nombre if serv else "Desconocido",
                "personal": pers.nombre if pers else "General",
                "precio_total_usd": monto_total_calculado,
                "monto_abonado_usd": monto_abonado_calculado,
                "saldo_pendiente_usd": saldo_pendiente_calculado,
                "saldo_a_favor_usd": saldo_a_favor_calculado,
                "modalidad_pago": getattr(c, 'modalidad_pago', 'completo'),
                "estado_financiero_pago": getattr(c, 'estado_financiero_pago', 'pagado'),
                "fecha_hora_inicio": f_inicio_str,
                "monto_pagado": c.monto_pagado,
                "monto_bs": c.monto_bs if _es_venezuela_cfg(prof_obj.pais) else None,
                "simbolo_moneda": prof_obj.simbolo_moneda or "$",
                "estado": c.estado,
                "calificacion": getattr(c, "calificacion", None),
                "comentario_calificacion": getattr(c, "comentario_calificacion", None),
                "puede_calificar": (
                    (c.estado or "").strip().lower() == "completada"
                    and getattr(c, "calificacion", None) is None
                ),
            })
    return res

@app.get("/api/citas/saldo-favor/{whatsapp}")
def obtener_saldo_favor_clienta_api(
    whatsapp: str,
    profesional_id: int,
    db: Session = Depends(get_db)
):
    prof = db.query(models.Profesional).filter(models.Profesional.id == profesional_id).first()
    if not prof:
        raise HTTPException(status_code=404, detail="Salón no encontrado.")

    verificar_vencimiento_socio(prof, db)
    db.commit()

    if prof.estado_cuenta == "baneado" or prof.plan == "suspendido_multa":
        raise HTTPException(status_code=403, detail="Salón suspendido o inactivo.")

    wsp_digitos = "".join(filter(str.isdigit, whatsapp or ""))
    if len(wsp_digitos) < 7:
        raise HTTPException(status_code=400, detail="Número de WhatsApp inválido.")

    saldo = calcular_saldo_a_favor_cliente(db, profesional_id, wsp_digitos)
    return {
        "whatsapp": wsp_digitos,
        "profesional_id": profesional_id,
        "saldo_favor_usd": round(float(saldo or 0.0), 2),
    }

def _ejecutar_cambio_estado_cita(
    cita_id: int,
    data: schemas.EstadoCitaSchema,
    prof: models.Profesional,
    db: Session,
):
    cita = (
        db.query(models.Cita)
        .filter(models.Cita.id == cita_id)
        .first()
    )
    if not cita:
        raise HTTPException(status_code=404, detail="⚠️ Cita no encontrada.")

    # 🛡️ BLINDAJE IDOR MULTI-TENANT: Verificar que la cita pertenece al salón del socio autenticado
    verificar_propiedad_socio(cita.profesional_id, prof)

    estado_anterior = (cita.estado or "").strip().lower()
    nuevo_estado = sanitizar_texto(data.estado).lower()
    opcion_raw = data.opcion_cancelacion or data.accion_cancelacion
    opcion = str(opcion_raw).strip().lower() if opcion_raw else None

    if nuevo_estado == "cancelada" and estado_anterior != "cancelada":
        monto_abonado = float(
            getattr(cita, "monto_abonado_usd", None)
            if getattr(cita, "monto_abonado_usd", None) is not None
            else (getattr(cita, "monto_pagado", 0.0) or 0.0)
        )
        accion_efectiva = opcion or ("abonar_saldo" if monto_abonado > 0 else "ninguna")

        if accion_efectiva in ("saldo_favor", "abonar_saldo", "saldo_a_favor") and monto_abonado > 0:
            saldo_actual = float(getattr(cita, "saldo_a_favor_usd", 0.0) or 0.0)
            cita.saldo_a_favor_usd = round(saldo_actual + monto_abonado, 2)
            cita.monto_abonado_usd = 0.0
            cita.monto_pagado = 0.0
            cita.saldo_pendiente_usd = 0.0
            cita.estado_financiero_pago = "saldo_a_favor"
            cita.modalidad_pago = "Cancelado con Saldo a Favor"
            logger.info(
                f"Cita {cita.id} cancelada. Abono de ${monto_abonado:.2f} trasladado a saldo a favor."
            )
        elif accion_efectiva in ("devolucion", "devolver"):
            cita.monto_pagado = 0.0
            cita.monto_abonado_usd = 0.0
            cita.saldo_pendiente_usd = 0.0
            cita.saldo_a_favor_usd = 0.0
            cita.estado_financiero_pago = "devuelto"
            cita.modalidad_pago = "Cancelado con Devolución al Cliente"
            logger.info(
                f"Cita {cita.id} cancelada con DEVOLUCIÓN. Monto ${monto_abonado:.2f} devuelto."
            )

    if nuevo_estado == "completada" and estado_anterior != "completada":
        if hasattr(models, "ServicioInsumoRelacion") and hasattr(models, "ProductoInsumo"):
            relaciones = db.query(models.ServicioInsumoRelacion).filter(
                models.ServicioInsumoRelacion.servicio_id == cita.servicio_id
            ).all()
            for rel in relaciones:
                prod = db.query(models.ProductoInsumo).filter(
                    models.ProductoInsumo.id == rel.producto_id,
                    models.ProductoInsumo.profesional_id == prof.id
                ).first()
                if prod:
                    prod.stock_actual = max(
                        0.0,
                        round(float(prod.stock_actual or 0.0) - float(rel.cantidad_consumida or 0.0), 4)
                    )

    cita.estado = nuevo_estado
    db.commit()
    db.refresh(cita)

    try:
        if cita.fecha_hora_inicio and cita.whatsapp_clienta:
            pais_s = str(prof.pais or "VE").strip().upper()
            fecha_fmt = (
                cita.fecha_hora_inicio.strftime("%m/%d/%Y %H:%M")
                if pais_s == "US"
                else cita.fecha_hora_inicio.strftime("%Y-%m-%d %I:%M %p")
            )
            if estado_anterior != "confirmada" and cita.estado == "confirmada":
                _enviar_whatsapp_en_hilo(
                    cita.whatsapp_clienta,
                    "cita_confirmada_admin",
                    [cita.nombre_clienta, fecha_fmt]
                )
            elif estado_anterior != "cancelada" and cita.estado == "cancelada":
                _enviar_whatsapp_en_hilo(
                    cita.whatsapp_clienta,
                    "cita_cancelada_admin",
                    [cita.nombre_clienta, fecha_fmt]
                )
    except Exception as e:
        logger.warning(f"No se pudo enviar notificación WhatsApp en cita {cita.id}: {e}")

    saldo_favor_act = float(getattr(cita, "saldo_a_favor_usd", 0.0) or 0.0)
    return {
        "mensaje": f"Estado de la cita actualizado a '{cita.estado}'.",
        "id": cita.id,
        "cita_id": cita.id,
        "estado": cita.estado,
        "saldo_a_favor_usd": saldo_favor_act,
        "saldo_a_favor_actualizado": saldo_favor_act,
    }


@app.patch("/api/citas/{cita_id}/estado")
def cambiar_estado_cita(
    cita_id: int,
    data: schemas.EstadoCitaSchema,
    prof: models.Profesional = Depends(get_current_profesional),
    db: Session = Depends(get_db)
):
    return _ejecutar_cambio_estado_cita(cita_id, data, prof, db)


@app.put("/api/citas/{cita_id}/estado")
def actualizar_estado_cita(
    cita_id: int,
    data: schemas.EstadoCitaSchema,
    prof: models.Profesional = Depends(get_current_profesional),
    db: Session = Depends(get_db)
):
    return _ejecutar_cambio_estado_cita(cita_id, data, prof, db)

# ==========================================
# REPROGRAMAR CITA
# ==========================================
@app.put("/api/citas/{cita_id}/reprogramar")
def reprogramar_cita(
    cita_id: int,
    data: schemas.ReprogramarCitaSchema,
    prof: models.Profesional = Depends(get_current_profesional),
    db: Session = Depends(get_db)
):
    if (prof.estado_cuenta or "").lower() == "baneado" or prof.plan == "suspendido_multa":
        raise HTTPException(status_code=403, detail="⚠️ Salón suspendido.")

    cita = db.query(models.Cita).filter(
        models.Cita.id == cita_id,
        models.Cita.profesional_id == prof.id
    ).first()
    if not cita:
        raise HTTPException(status_code=404, detail="⚠️ Cita no encontrada o no pertenece a su salón.")

    if cita.estado in ["cancelada", "completada"]:
        raise HTTPException(
            status_code=400,
            detail=f"⚠️ No se puede reprogramar una cita en estado '{cita.estado}'."
        )

    dt_inicio = _parsear_fecha_hora_reprogramacion(data.nueva_fecha_hora_str)

    tz_salon = getattr(prof, "timezone", "America/Caracas") or "America/Caracas"
    ahora_salon = get_salon_now(tz_salon).replace(tzinfo=None)
    if dt_inicio < ahora_salon:
        raise HTTPException(status_code=400, detail="⚠️ No puedes reprogramar una cita a una fecha u hora pasada.")

    fecha_str = dt_inicio.strftime("%Y-%m-%d")

    personal_objetivo_id = cita.personal_id
    if data.personal_id is not None:
        esp_nuevo = db.query(models.Personal).filter(
            models.Personal.id == data.personal_id,
            models.Personal.profesional_id == prof.id
        ).first()
        if not esp_nuevo:
            raise HTTPException(status_code=404, detail="⚠️ Especialista no encontrado en su salón.")
        personal_objetivo_id = esp_nuevo.id

    # 1. Bloqueo general del salón
    bloqueo_general = db.query(models.DiaBloqueado).filter(
        models.DiaBloqueado.profesional_id == prof.id,
        models.DiaBloqueado.personal_id.is_(None),
        models.DiaBloqueado.fecha == fecha_str
    ).first()
    if bloqueo_general:
        raise HTTPException(status_code=400, detail="⚠️ El salón está bloqueado en la fecha seleccionada.")

    # 2. Bloqueo del especialista asignado
    if personal_objetivo_id:
        bloqueo_esp = db.query(models.DiaBloqueado).filter(
            models.DiaBloqueado.profesional_id == prof.id,
            models.DiaBloqueado.personal_id == personal_objetivo_id,
            models.DiaBloqueado.fecha == fecha_str
        ).first()
        if bloqueo_esp:
            raise HTTPException(status_code=400, detail="⚠️ El especialista asignado no está disponible en esa fecha.")

    # 3. Horario laboral del día
    dias_semana = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"]
    nombre_dia = dias_semana[dt_inicio.weekday()]
    horario = db.query(models.HorarioProfesional).filter(
        models.HorarioProfesional.profesional_id == prof.id,
        models.HorarioProfesional.dia_semana == nombre_dia
    ).first()
    if not horario or not horario.activo:
        raise HTTPException(status_code=400, detail=f"⚠️ El salón no atiende los {nombre_dia}.")

    serv = db.query(models.Servicio).filter(
        models.Servicio.id == cita.servicio_id,
        models.Servicio.profesional_id == prof.id
    ).first()
    duracion_min = int(serv.duracion_minutos) if (serv and serv.duracion_minutos) else 45
    dt_fin = dt_inicio + datetime.timedelta(minutes=duracion_min)

    def _a_min(h_str):
        if not h_str or not str(h_str).strip():
            return None
        try:
            hh, mm = map(int, str(h_str).strip().split(":")[:2])
            return hh * 60 + mm
        except Exception:
            return None

    ini_min = dt_inicio.hour * 60 + dt_inicio.minute
    fin_min = ini_min + duracion_min
    ap_min = _a_min(horario.hora_apertura or "08:00")
    ci_min = _a_min(horario.hora_cierre or "18:00")
    pausa_ini = _a_min(horario.hora_cierre_manana)
    pausa_fin = _a_min(horario.hora_apertura_tarde)

    if ap_min is not None and ci_min is not None and (ini_min < ap_min or fin_min > ci_min):
        raise HTTPException(status_code=400, detail="⚠️ La hora elegida está fuera del horario de atención.")

    if pausa_ini is not None and pausa_fin is not None and pausa_ini < pausa_fin:
        if ini_min < pausa_fin and fin_min > pausa_ini:
            raise HTTPException(status_code=400, detail="⚠️ La hora elegida cruza el horario de descanso/almuerzo.")

    # 4. Solapamiento con otras citas del mismo especialista
    if personal_objetivo_id:
        citas_mismo_dia = db.query(models.Cita).filter(
            models.Cita.profesional_id == prof.id,
            models.Cita.personal_id == personal_objetivo_id,
            models.Cita.id != cita.id,
            models.Cita.estado.in_(["pendiente", "confirmada"]),
            models.Cita.fecha_hora_inicio.isnot(None)
        ).all()

        for otra in citas_mismo_dia:
            otra_ini = otra.fecha_hora_inicio
            otra_fin = otra.fecha_hora_fin or (otra_ini + datetime.timedelta(minutes=45))
            if dt_inicio < otra_fin and dt_fin > otra_ini:
                raise HTTPException(
                    status_code=400,
                    detail="⚠️ El especialista ya tiene otra cita asignada en esa franja horaria."
                )

    cita.personal_id = personal_objetivo_id
    cita.fecha_hora_inicio = dt_inicio
    cita.fecha_hora_fin = dt_fin
    if hasattr(cita, "notif_2h_enviada"):
        cita.notif_2h_enviada = False
    if hasattr(cita, "notif_30m_enviada"):
        cita.notif_30m_enviada = False

    db.commit()
    db.refresh(cita)

    return {
        "mensaje": "✅ Cita reprogramada con éxito.",
        "cita_id": cita.id,
        "nueva_fecha_hora": dt_inicio.strftime("%Y-%m-%d %H:%M")
    }

@app.post("/api/citas/{cita_id}/calificar")
@limiter.limit("20/minute")
def calificar_cita(
    request: Request,
    cita_id: int,
    data: CalificarCitaSchema,
    db: Session = Depends(get_db),
):
    if data.puntuacion < 1 or data.puntuacion > 5:
        raise HTTPException(
            status_code=400,
            detail="⚠️ La calificación debe ser de 1 a 5 estrellas.",
        )

    cita = db.query(models.Cita).filter(models.Cita.id == cita_id).first()
    if not cita:
        raise HTTPException(status_code=404, detail="⚠️ Cita no encontrada.")

    if (cita.estado or "").strip().lower() != "completada":
        raise HTTPException(
            status_code=400,
            detail="⚠️ Solo puedes calificar citas que ya hayan sido completadas.",
        )

    if getattr(cita, "calificacion", None) is not None:
        raise HTTPException(
            status_code=400,
            detail="⚠️ Esta cita ya fue calificada anteriormente (solo se permite 1 calificación por cita).",
        )

    prof = db.query(models.Profesional).filter(models.Profesional.id == cita.profesional_id).first()
    tz_salon = getattr(prof, "timezone", "America/Caracas") or "America/Caracas" if prof else "America/Caracas"
    ahora_salon = get_salon_now(tz_salon).replace(tzinfo=None)

    cita.calificacion = int(data.puntuacion)
    if data.comentario and str(data.comentario).strip():
        cita.comentario_calificacion = sanitizar_texto(str(data.comentario).strip()[:240])
    cita.calificada_at = ahora_salon

    db.commit()
    db.refresh(cita)

    citas_calificadas = (
        db.query(models.Cita)
        .filter(
            models.Cita.profesional_id == cita.profesional_id,
            models.Cita.calificacion.isnot(None),
        )
        .all()
    )
    total_resenas = len(citas_calificadas)
    promedio = (
        round(sum(int(c.calificacion) for c in citas_calificadas) / total_resenas, 1)
        if total_resenas > 0
        else None
    )

    return {
        "mensaje": "¡Gracias por tu calificación!",
        "cita_id": cita.id,
        "puntuacion": cita.calificacion,
        "calificacion_promedio": promedio,
        "total_resenas": total_resenas,
    }

# ==========================================
# SUPER ADMIN Y SEGURIDAD ESTRICTA MASTER
# ==========================================
def verificar_sesion_master(request: Request):
    token_sesion = request.cookies.get("master_session_token")
    if not token_sesion or token_sesion != MASTER_TOKEN_SECRET:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Acceso Denegado: Credenciales de Administrador Global requeridas."
        )
    return True

@app.get("/super-admin/login", response_class=HTMLResponse)
def vista_login_master(request: Request):
    return templates.TemplateResponse(request, "login_admin.html", {})

@app.post("/api/super-admin/login")
@limiter.limit("5/minute")
def procesar_login_master(request: Request, email: str = Form(...), password: str = Form(...)):
    if email.strip().lower() == SUPER_ADMIN_EMAIL.lower() and password == SUPER_ADMIN_PASSWORD:
        resp = RedirectResponse(url="/super-admin", status_code=status.HTTP_302_FOUND)
        resp.set_cookie(
            key="master_session_token",
            value=MASTER_TOKEN_SECRET,
            httponly=True,
            secure=_cookie_secure(request),
            samesite="lax",
            max_age=86400,
            path="/"
        )
        return resp
    else:
        raise HTTPException(status_code=401, detail="Credenciales Master incorrectas.")

@app.get("/super-admin/logout")
def logout_master(request: Request):
    resp = RedirectResponse(url="/super-admin/login", status_code=status.HTTP_302_FOUND)
    resp.delete_cookie("master_session_token", path="/", secure=_cookie_secure(request))
    return resp

@app.get("/api/super-admin/descargar-respaldo-db")
def admin_descargar_respaldo_db(request: Request):
    verificar_sesion_master(request)
    
    posibles_rutas = ["bonnyn.db", "./bonnyn.db", "sql_app.db", "./sql_app.db"]
    ruta_encontrada = None
    for r in posibles_rutas:
        if os.path.exists(r):
            ruta_encontrada = r
            break

    if not ruta_encontrada:
        for f in os.listdir("."):
            if f.endswith(".db"):
                ruta_encontrada = f
                break

    if not ruta_encontrada:
        raise HTTPException(status_code=404, detail="⚠️ No se encontró ningún archivo de base de datos en el servidor.")

    return FileResponse(
        path=ruta_encontrada,
        filename=f"respaldo_bonnyn_{datetime.datetime.now().strftime('%Y-%m-%d_%H-%M')}.db",
        media_type="application/octet-stream"
    )

@app.get("/api/super-admin/metricas")
def admin_metricas_globales(request: Request, db: Session = Depends(get_db)):
    verificar_sesion_master(request)
    todos_prof = db.query(models.Profesional).all()
    total_salones = len(todos_prof)

    activos_lista = [
        p for p in todos_prof
        if (p.estado_cuenta or "").strip().lower() == "activo"
        and (p.plan or "").strip().lower() != "suspendido_multa"
    ]
    salones_activos = len(activos_lista)
    total_citas = db.query(models.Cita).count()

    pagos_aprobados = (
        db.query(models.PagoSuscripcion)
        .filter(models.PagoSuscripcion.estado_pago == "aprobado")
        .all()
    )
    total_ingresos_usd = sum([float(p.monto_usd or 0.0) for p in pagos_aprobados])

    profesionales_map = {s.id: s for s in todos_prof}
    total_ingresos_bs = 0.0
    for p in pagos_aprobados:
        prof_p = profesionales_map.get(p.profesional_id)
        if prof_p and _es_venezuela_cfg(prof_p.pais):
            total_ingresos_bs += float(p.monto_bs or 0.0)

    mrr = sum(
        [
            15.0 if (p.plan or "").strip().lower() == "profesional"
            else (29.0 if (p.plan or "").strip().lower() == "elite" else 0.0)
            for p in activos_lista
        ]
    )

    return {
        "total_salones": total_salones,
        "salones_activos": salones_activos,
        "total_citas": total_citas,
        "mrr": round(mrr, 2),
        "total_ingresos_usd": round(total_ingresos_usd, 2),
        "total_ingresos_bs": round(total_ingresos_bs, 2),
    }

@app.get("/api/super-admin/socios")
def admin_obtener_socios(request: Request, db: Session = Depends(get_db)):
    verificar_sesion_master(request)
    socios = db.query(models.Profesional).all()
    resultado = []
    for s in socios:
        citas_total = db.query(models.Cita).filter(models.Cita.profesional_id == s.id).count()
        citas_activas = db.query(models.Cita).filter(models.Cita.profesional_id == s.id, models.Cita.estado.in_(["pendiente", "confirmada"])).count()
        citas_completadas = db.query(models.Cita).filter(models.Cita.profesional_id == s.id, models.Cita.estado == "completada").count()
        citas_canceladas = db.query(models.Cita).filter(models.Cita.profesional_id == s.id, models.Cita.estado == "cancelada").count()

        pais_s = str(s.pais or "VE").strip().upper()
        venc_str = "Sin fecha"
        if s.fecha_vencimiento:
            venc_str = s.fecha_vencimiento.strftime("%m/%d/%Y") if pais_s == "US" else s.fecha_vencimiento.strftime("%d/%m/%Y")

        resultado.append({
            "id": s.id,
            "nombre_negocio": s.nombre_negocio,
            "slug": s.slug,
            "correo": s.correo,
            "whatsapp": s.telefono_whatsapp,
            "pais": s.pais or "VE",
            "moneda": s.moneda or "USD",
            "plan": s.plan,
            "estado": s.estado_cuenta,
            "citas_total": citas_total,
            "citas_activas": citas_activas,
            "citas_completadas": citas_completadas,
            "citas_canceladas": citas_canceladas,
            "fecha_vencimiento": venc_str,
            "monto_multa_pendiente": getattr(s, "monto_multa_pendiente", 0.0),
            "saldo_favor_suscripcion": getattr(s, "saldo_favor_suscripcion", 0.0),
            "saldo_pendiente_suscripcion": getattr(s, "saldo_pendiente_suscripcion", 0.0)
        })
    return resultado

@app.get("/api/super-admin/pagos-pendientes")
def admin_pagos_pendientes(request: Request, db: Session = Depends(get_db)):
    verificar_sesion_master(request)
    pagos = db.query(models.PagoSuscripcion).filter(models.PagoSuscripcion.estado_pago.in_(["verificando", "parcial"])).all()
    resultado = []
    for p in pagos:
        prof = db.query(models.Profesional).filter(models.Profesional.id == p.profesional_id).first()
        pais_s = str(prof.pais or "VE").strip().upper() if prof else "VE"
        f_pago_str = ""
        if p.fecha_pago:
            f_pago_str = p.fecha_pago.strftime("%m/%d/%Y %H:%M") if pais_s == "US" else p.fecha_pago.strftime("%d/%m/%Y %I:%M %p")

        resultado.append({
            "pago_id": p.id,
            "profesional_id": p.profesional_id,
            "nombre_negocio": prof.nombre_negocio if prof else "Desconocido",
            "slug": prof.slug if prof else "",
            "nuevo_plan": p.nuevo_plan,
            "monto_usd": p.monto_usd,
            "monto_bs": p.monto_bs,
            "referencia": p.referencia_pago,
            "estado_pago": p.estado_pago,
            "fecha": f_pago_str
        })
    return resultado

@app.get("/api/super-admin/todos-los-pagos")
def admin_todos_los_pagos(request: Request, skip: int = 0, limit: int = 50, db: Session = Depends(get_db)):
    verificar_sesion_master(request)
    pagos = db.query(models.PagoSuscripcion).order_by(models.PagoSuscripcion.fecha_pago.desc()).offset(skip).limit(limit).all()
    resultado = []
    for p in pagos:
        prof = db.query(models.Profesional).filter(models.Profesional.id == p.profesional_id).first()
        pais_s = str(prof.pais or "VE").strip().upper() if prof else "VE"
        f_pago_str = ""
        if p.fecha_pago:
            f_pago_str = p.fecha_pago.strftime("%m/%d/%Y %H:%M") if pais_s == "US" else p.fecha_pago.strftime("%d/%m/%Y %I:%M %p")

        resultado.append({
            "pago_id": p.id,
            "nombre_negocio": prof.nombre_negocio if prof else "Desconocido",
            "nuevo_plan": p.nuevo_plan,
            "monto_usd": p.monto_usd,
            "monto_bs": p.monto_bs,
            "referencia": p.referencia_pago,
            "estado_pago": p.estado_pago,
            "fecha": f_pago_str
        })
    return resultado

@app.post("/api/super-admin/pagos/{pago_id}/aprobar")
def admin_aprobar_pago(pago_id: int, request: Request, db: Session = Depends(get_db)):
    verificar_sesion_master(request)
    p = db.query(models.PagoSuscripcion).filter(models.PagoSuscripcion.id == pago_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Pago de suscripción no encontrado.")

    if (p.estado_pago or "").lower() == "aprobado":
        return {"mensaje": "Este pago ya había sido aprobado previamente.", "idempotente": True}

    if (p.estado_pago or "").lower() == "rechazado":
        raise HTTPException(status_code=400, detail="⚠️ Este pago está rechazado y no puede aprobarse directamente.")

    prof = db.query(models.Profesional).filter(models.Profesional.id == p.profesional_id).first()
    if not prof:
        raise HTTPException(status_code=404, detail="Socio asociado al pago no encontrado.")

    if p.nuevo_plan == "multa_reactivacion" or prof.plan == "suspendido_multa":
        prof.plan = "gratuito"
        prof.estado_cuenta = "activo"
        prof.monto_multa_pendiente = 0.0
        prof.motivo_multa = None
    else:
        prof.plan = p.nuevo_plan
        prof.estado_cuenta = "activo"
        tz_s = getattr(prof, "timezone", "America/Caracas") or "America/Caracas"
        prof.fecha_vencimiento = get_salon_now(tz_s).replace(tzinfo=None) + datetime.timedelta(days=30)
        prof.monto_multa_pendiente = 0.0
        prof.motivo_multa = None
        if hasattr(prof, "saldo_pendiente_suscripcion"):
            prof.saldo_pendiente_suscripcion = 0.0

    p.estado_pago = "aprobado"
    db.commit()
    return {
        "mensaje": "Aprobado",
        "pago_id": p.id,
        "profesional_id": prof.id,
        "nuevo_plan": prof.plan,
    }

@app.post("/api/super-admin/pagos/{pago_id}/rechazar")
def admin_rechazar_pago(pago_id: int, request: Request, db: Session = Depends(get_db)):
    verificar_sesion_master(request)
    p = db.query(models.PagoSuscripcion).filter(models.PagoSuscripcion.id == pago_id).first()
    if p:
        p.estado_pago = "rechazado"
        db.commit()
    return {"mensaje": "Rechazado"}


@app.patch("/api/super-admin/socios/{socio_id}/estado")
def admin_cambiar_estado_socio(socio_id: int, estado: str, request: Request, db: Session = Depends(get_db)):
    verificar_sesion_master(request)
    s = db.query(models.Profesional).filter(models.Profesional.id == socio_id).first()
    if not s:
        raise HTTPException(status_code=404, detail="Socio no encontrado")
    s.estado_cuenta = sanitizar_texto(estado).lower()
    db.commit()
    return {"mensaje": "Actualizado"}

@app.put("/api/super-admin/socios/{socio_id}/plan")
def admin_cambiar_plan_socio(socio_id: int, data: dict, request: Request, db: Session = Depends(get_db)):
    verificar_sesion_master(request)
    s = db.query(models.Profesional).filter(models.Profesional.id == socio_id).first()
    if not s:
        raise HTTPException(status_code=404, detail="Socio no encontrado")

    nuevo_plan_raw = data.get("plan") or data.get("nuevo_plan")
    if nuevo_plan_raw:
        s.plan = str(nuevo_plan_raw).strip().lower()
        if s.plan in ["profesional", "elite"]:
            s.estado_cuenta = "activo"
            s.monto_multa_pendiente = 0.0
            s.motivo_multa = None
            tz_s = getattr(s, "timezone", "America/Caracas") or "America/Caracas"
            ahora_s = get_salon_now(tz_s).replace(tzinfo=None)
            if not s.fecha_vencimiento or s.fecha_vencimiento < ahora_s:
                s.fecha_vencimiento = ahora_s + datetime.timedelta(days=30)

    nueva_fecha = data.get("fecha_vencimiento")
    if nueva_fecha:
        try:
            s.fecha_vencimiento = datetime.datetime.strptime(str(nueva_fecha).split("T")[0], "%Y-%m-%d")
        except Exception:
            pass

    if "saldo_favor_suscripcion" in data and hasattr(s, "saldo_favor_suscripcion"):
        s.saldo_favor_suscripcion = float(data.get("saldo_favor_suscripcion") or 0.0)

    if "saldo_pendiente_suscripcion" in data and hasattr(s, "saldo_pendiente_suscripcion"):
        s.saldo_pendiente_suscripcion = float(data.get("saldo_pendiente_suscripcion") or 0.0)

    db.commit()
    db.refresh(s)

    pais_s = str(s.pais or "VE").strip().upper()
    venc_str = str(s.fecha_vencimiento)
    if s.fecha_vencimiento:
        venc_str = s.fecha_vencimiento.strftime("%m/%d/%Y") if pais_s == "US" else s.fecha_vencimiento.strftime("%d/%m/%Y")

    return {
        "mensaje": "Plan, vencimiento y balances actualizados con éxito",
        "plan": s.plan,
        "fecha_vencimiento": venc_str,
        "saldo_favor_suscripcion": getattr(s, "saldo_favor_suscripcion", 0.0),
        "saldo_pendiente_suscripcion": getattr(s, "saldo_pendiente_suscripcion", 0.0),
    }


# ==========================================
# RUTAS DE VISTAS HTML
# ==========================================
@app.get("/reserva/{slug}", response_class=HTMLResponse)
def vista_reserva(request: Request, slug: str): return templates.TemplateResponse(request, "index.html", {"slug": slug})
@app.get("/registro", response_class=HTMLResponse)
def vista_registro(request: Request): return templates.TemplateResponse(request, "registro.html", {})
@app.get("/login", response_class=HTMLResponse)
def vista_login(request: Request): return templates.TemplateResponse(request, "login.html", {})
@app.get("/admin", response_class=HTMLResponse)
def vista_admin(request: Request): return templates.TemplateResponse(request, "admin.html", {})

@app.get("/super-admin", response_class=HTMLResponse)
@app.get("/super_admin", response_class=HTMLResponse)
def vista_super_admin(request: Request):
    try:
        verificar_sesion_master(request)
        return templates.TemplateResponse(request, "super_admin.html", {})
    except HTTPException:
        return RedirectResponse(url="/super-admin/login", status_code=status.HTTP_302_FOUND)