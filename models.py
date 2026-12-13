import datetime
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Table,
    Text,
)
from sqlalchemy.orm import relationship
from database import Base

personal_especialidades = Table(
    "personal_especialidades",
    Base.metadata,
    Column("personal_id", Integer, ForeignKey("personal.id", ondelete="CASCADE"), primary_key=True),
    Column("categoria_id", Integer, ForeignKey("categorias_servicio.id", ondelete="CASCADE"), primary_key=True),
)


class ConfiguracionPlataforma(Base):
    __tablename__ = "configuracion_plataforma"

    id = Column(Integer, primary_key=True, index=True)
    banco = Column(String(120), default="Banco de Venezuela")
    cedula_rif = Column(String(40), default="V-00000000")
    telefono = Column(String(40), default="04120000000")
    binance_pay_id = Column(String(120), default="")
    airtm_correo = Column(String(150), default="")
    paypal_correo = Column(String(150), default="")
    actualizado_en = Column(DateTime, default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow)


class CategoriaServicio(Base):
    __tablename__ = "categorias_servicio"

    id = Column(Integer, primary_key=True, index=True)
    nombre = Column(String(120), unique=True, nullable=False)
    icono = Column(String(20), default="✨")

    servicios = relationship("Servicio", back_populates="categoria")


class Profesional(Base):
    __tablename__ = "profesionales"

    id = Column(Integer, primary_key=True, index=True)
    nombre_negocio = Column(String(150), nullable=False)
    slug = Column(String(120), unique=True, index=True, nullable=False)
    plan = Column(String(40), default="gratuito", index=True)  # gratuito | profesional | elite | suspendido_multa
    correo = Column(String(180), unique=True, index=True, nullable=False)
    password_hash = Column(String(255), nullable=False)
    telefono_whatsapp = Column(String(40), nullable=False)
    direccion = Column(Text, default="")

    # Datos del responsable, contacto de tienda, especialidad, modalidad, anticipo y vitrina
    nombre_responsable = Column(String(120), nullable=True)
    apellido_responsable = Column(String(120), nullable=True)
    cedula_rif_responsable = Column(String(40), nullable=True)
    telefono_contacto_tienda = Column(String(40), nullable=True)
    especialidad_id = Column(Integer, ForeignKey("categorias_servicio.id"), nullable=True, index=True)
    especialidad = Column(String(120), nullable=True)
    modalidad_atencion = Column(String(30), default="local")  # local | domicilio | ambas
    politica_anticipo = Column(String(40), default="50")
    red_social_principal = Column(String(255), nullable=True)
    eslogan_corto = Column(String(200), nullable=True)

    pais = Column(String(60), default="VE")
    moneda = Column(String(20), default="USD")
    simbolo_moneda = Column(String(10), default="$")
    idioma = Column(String(10), default="es")
    timezone = Column(String(60), default="America/Caracas")
    logo_url = Column(String(255), nullable=True)

    banco = Column(String(120), default="N/A")
    cedula_rif = Column(String(40), default="N/A")
    telefono_pago_movil = Column(String(40), default="N/A")
    metodo_pago_nacional_tipo = Column(String(80), default="Transferencia / Pago Local")
    banco_local = Column(String(120), nullable=True)
    numero_cuenta_local = Column(String(80), nullable=True)
    titular_cuenta_local = Column(String(150), nullable=True)
    binance_pay_id = Column(String(120), default="")
    airtm_correo = Column(String(150), default="")
    paypal_correo = Column(String(150), default="")
    mostrar_pagos_internacionales = Column(Boolean, default=True)
    perfil_publico_json = Column(Text, nullable=True, default="{}")

    latitud = Column(Float, nullable=True)
    longitud = Column(Float, nullable=True)

    estado_cuenta = Column(String(40), default="activo", index=True)  # activo | suspendido | baneado
    fecha_vencimiento = Column(DateTime, nullable=True)
    monto_multa_pendiente = Column(Float, default=0.0)
    motivo_multa = Column(Text, nullable=True)
    creado_en = Column(DateTime, default=datetime.datetime.utcnow)

    servicios = relationship("Servicio", back_populates="profesional", cascade="all, delete-orphan")
    personal = relationship("Personal", back_populates="profesional", cascade="all, delete-orphan")
    citas = relationship("Cita", back_populates="profesional", cascade="all, delete-orphan")
    horarios = relationship("HorarioProfesional", back_populates="profesional", cascade="all, delete-orphan")

    saldo_favor_suscripcion = Column(Float, default=0.0)
    saldo_pendiente_suscripcion = Column(Float, default=0.0)


class Personal(Base):
    __tablename__ = "personal"

    id = Column(Integer, primary_key=True, index=True)
    profesional_id = Column(Integer, ForeignKey("profesionales.id", ondelete="CASCADE"), nullable=False, index=True)
    nombre = Column(String(120), nullable=False)
    especialidad_id = Column(Integer, nullable=True, index=True)
    especialidad = Column(String(120), default="Especialista")
    comision_porcentaje = Column(Float, default=0.0)
    activo = Column(Boolean, default=True)

    profesional = relationship("Profesional", back_populates="personal")
    citas = relationship("Cita", back_populates="personal")

    especialidades = relationship(
        "CategoriaServicio",
        secondary=personal_especialidades,
        lazy="selectin",
    )


class Servicio(Base):
    __tablename__ = "servicios"

    id = Column(Integer, primary_key=True, index=True)
    profesional_id = Column(Integer, ForeignKey("profesionales.id", ondelete="CASCADE"), nullable=False, index=True)
    categoria_id = Column(Integer, ForeignKey("categorias_servicio.id"), nullable=True, index=True)
    nombre = Column(String(150), nullable=False)
    duracion_minutos = Column(Integer, default=30, nullable=False)
    precio_usd = Column(Float, default=0.0, nullable=False)

    profesional = relationship("Profesional", back_populates="servicios")
    categoria = relationship("CategoriaServicio", back_populates="servicios")
    citas = relationship("Cita", back_populates="servicio")


class HorarioProfesional(Base):
    __tablename__ = "horarios_profesional"

    id = Column(Integer, primary_key=True, index=True)
    profesional_id = Column(Integer, ForeignKey("profesionales.id", ondelete="CASCADE"), nullable=False, index=True)
    dia_semana = Column(String(20), nullable=False)
    hora_apertura = Column(String(10), default="08:00")
    hora_cierre_manana = Column(String(10), default="12:00")
    hora_apertura_tarde = Column(String(10), default="13:00")
    hora_cierre = Column(String(10), default="18:00")
    activo = Column(Boolean, default=True)

    profesional = relationship("Profesional", back_populates="horarios")


class DiaBloqueado(Base):
    __tablename__ = "dias_bloqueados"

    id = Column(Integer, primary_key=True, index=True)
    profesional_id = Column(Integer, ForeignKey("profesionales.id", ondelete="CASCADE"), nullable=False, index=True)
    personal_id = Column(Integer, ForeignKey("personal.id", ondelete="CASCADE"), nullable=True, index=True)
    fecha = Column(String(20), nullable=False, index=True)  # YYYY-MM-DD
    motivo = Column(String(255), default="Falta / Vacaciones")


class MultaEspecialista(Base):
    __tablename__ = "multas_especialistas"

    id = Column(Integer, primary_key=True, index=True)
    profesional_id = Column(Integer, ForeignKey("profesionales.id", ondelete="CASCADE"), nullable=False, index=True)
    personal_id = Column(Integer, ForeignKey("personal.id", ondelete="CASCADE"), nullable=False, index=True)
    monto_original = Column(Float, default=0.0, nullable=False)
    moneda = Column(String(20), default="USD")
    motivo = Column(String(255), default="")
    estado_pago = Column(String(30), default="pendiente", index=True)  # pendiente | pagada
    fecha_registro = Column(DateTime, default=datetime.datetime.utcnow)
    fecha_pago = Column(DateTime, nullable=True)


class Cita(Base):
    __tablename__ = "citas"
    __table_args__ = (
        Index("ix_citas_prof_inicio", "profesional_id", "fecha_hora_inicio"),
        Index("ix_citas_personal_rango", "personal_id", "fecha_hora_inicio", "fecha_hora_fin"),
    )

    id = Column(Integer, primary_key=True, index=True)
    profesional_id = Column(Integer, ForeignKey("profesionales.id", ondelete="CASCADE"), nullable=False, index=True)
    servicio_id = Column(Integer, ForeignKey("servicios.id"), nullable=False, index=True)
    personal_id = Column(Integer, ForeignKey("personal.id"), nullable=True, index=True)

    nombre_clienta = Column(String(150), nullable=False)
    whatsapp_clienta = Column(String(40), nullable=False, index=True)
    fecha_hora_inicio = Column(DateTime, nullable=False, index=True)
    fecha_hora_fin = Column(DateTime, nullable=False)

    referencia_pago_movil = Column(String(100), nullable=False, index=True)
    referencia_segundo_pago = Column(String(100), nullable=True)

    monto_total_usd = Column(Float, default=0.0)
    monto_abonado_usd = Column(Float, default=0.0)
    saldo_pendiente_usd = Column(Float, default=0.0)
    modalidad_pago = Column(String(30), default="completo")  # completo | mitad
    estado_financiero_pago = Column(String(30), default="pagado")  # pagado | parcial

    monto_pagado = Column(Float, default=0.0)
    tasa_bcv_historica = Column(Float, default=0.0)
    monto_bs = Column(Float, default=0.0)

    estado = Column(String(30), default="pendiente", index=True)  # pendiente | confirmada | completada | cancelada
    notif_2h_enviada = Column(Boolean, default=False)
    notif_30m_enviada = Column(Boolean, default=False)
    creada_en = Column(DateTime, default=datetime.datetime.utcnow)

    profesional = relationship("Profesional", back_populates="citas")
    servicio = relationship("Servicio", back_populates="citas")
    personal = relationship("Personal", back_populates="citas")

    saldo_a_favor_usd = Column(Float, default=0.0)
    saldo_favor_usado_usd = Column(Float, default=0.0)

    calificacion = Column(Integer, nullable=True, index=True)  # 1 a 5 estrellas (1 sola vez)
    comentario_calificacion = Column(Text, nullable=True)
    calificada_at = Column(DateTime, nullable=True)


class PagoSuscripcion(Base):
    __tablename__ = "pagos_suscripcion"

    id = Column(Integer, primary_key=True, index=True)
    profesional_id = Column(Integer, ForeignKey("profesionales.id", ondelete="CASCADE"), nullable=False, index=True)
    nuevo_plan = Column(String(40), nullable=False)
    monto_usd = Column(Float, default=0.0)
    monto_bs = Column(Float, default=0.0)
    referencia_pago = Column(String(100), nullable=False, index=True)
    estado_pago = Column(String(30), default="verificando", index=True)  # verificando | aprobado | rechazado
    fecha_pago = Column(DateTime, default=datetime.datetime.utcnow)


class CodigoRecuperacion(Base):
    __tablename__ = "codigos_recuperacion"

    id = Column(Integer, primary_key=True, index=True)
    correo = Column(String(180), nullable=False, index=True)
    codigo = Column(String(10), nullable=False)
    expira_at = Column(DateTime, nullable=False)


class NotaClinicaPaciente(Base):
    __tablename__ = "notas_clinicas_pacientes"

    id = Column(Integer, primary_key=True, index=True)
    profesional_id = Column(Integer, ForeignKey("profesionales.id", ondelete="CASCADE"), nullable=False, index=True)
    whatsapp_clienta = Column(String(40), nullable=False, index=True)
    nombre_clienta = Column(String(150), nullable=False)
    diagnostico_notas = Column(Text, default="")
    fecha_actualizacion = Column(DateTime, default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow)


class GastoLogistica(Base):
    __tablename__ = "gastos_logistica"

    id = Column(Integer, primary_key=True, index=True)
    profesional_id = Column(Integer, ForeignKey("profesionales.id", ondelete="CASCADE"), nullable=False, index=True)
    monto_usd = Column(Float, nullable=False)
    detalle = Column(String(255), nullable=False)
    categoria = Column(String(80), default="Insumos")
    fecha_gasto = Column(DateTime, default=datetime.datetime.utcnow)


class ProductoInsumo(Base):
    __tablename__ = "productos_insumos"

    id = Column(Integer, primary_key=True, index=True)
    profesional_id = Column(Integer, ForeignKey("profesionales.id", ondelete="CASCADE"), nullable=False, index=True)
    nombre = Column(String(150), nullable=False)
    stock_actual = Column(Float, default=0.0)
    stock_minimo = Column(Float, default=5.0)
    precio_venta = Column(Float, default=0.0)
    costo = Column(Float, default=0.0)


class ServicioInsumoRelacion(Base):
    __tablename__ = "servicio_insumo_relacion"

    id = Column(Integer, primary_key=True, index=True)
    servicio_id = Column(Integer, ForeignKey("servicios.id", ondelete="CASCADE"), nullable=False, index=True)
    producto_id = Column(Integer, ForeignKey("productos_insumos.id", ondelete="CASCADE"), nullable=False, index=True)
    cantidad_consumida = Column(Float, default=1.0)


class VentaProducto(Base):
    __tablename__ = "ventas_productos"

    id = Column(Integer, primary_key=True, index=True)
    profesional_id = Column(Integer, ForeignKey("profesionales.id", ondelete="CASCADE"), nullable=False, index=True)
    producto_id = Column(Integer, ForeignKey("productos_insumos.id", ondelete="SET NULL"), nullable=True, index=True)
    cantidad = Column(Float, default=1.0)
    total_usd = Column(Float, default=0.0)
    fecha_venta = Column(DateTime, default=datetime.datetime.utcnow)


class VentaDirectaRegistro(Base):
    __tablename__ = "ventas_directas_registro"

    id = Column(Integer, primary_key=True, index=True)
    profesional_id = Column(Integer, ForeignKey("profesionales.id", ondelete="CASCADE"), nullable=False, index=True)
    producto_id = Column(Integer, ForeignKey("productos_insumos.id", ondelete="SET NULL"), nullable=True, index=True)
    nombre_producto = Column(String(150), default="")
    cantidad = Column(Float, default=1.0)
    precio_unitario = Column(Float, default=0.0)
    total_usd = Column(Float, default=0.0)
    fecha_venta = Column(DateTime, default=datetime.datetime.utcnow, index=True)


class CierreCajaDiario(Base):
    __tablename__ = "cierres_caja_diarios"

    id = Column(Integer, primary_key=True, index=True)
    fecha = Column(String(20), nullable=False, index=True)
    profesional_id = Column(Integer, ForeignKey("profesionales.id", ondelete="CASCADE"), nullable=False, index=True)
    personal_id = Column(Integer, ForeignKey("personal.id", ondelete="CASCADE"), nullable=True, index=True)
    citas_completadas_count = Column(Integer, default=0)
    total_bruto = Column(Float, default=0.0)
    total_iva = Column(Float, default=0.0)
    comision_especialista = Column(Float, default=0.0)
    ganancia_salon = Column(Float, default=0.0)
    tasa_bcv_cierre = Column(Float, nullable=True, default=0.0)
    monto_bs_total = Column(Float, nullable=True, default=0.0)
    creado_en = Column(DateTime, default=datetime.datetime.utcnow)