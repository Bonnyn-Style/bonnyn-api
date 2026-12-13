import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from database import Base, get_db
import models
from main import app

# Configuración de base de datos en memoria para pruebas rápidas y limpias
SQLALCHEMY_DATABASE_URL = "sqlite:///./test_bonnyn.db"
engine = create_engine(SQLALCHEMY_DATABASE_URL, connect_args={"check_same_thread": False})
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

def override_get_db():
    try:
        db = TestingSessionLocal()
        yield db
    finally:
        db.close()

app.dependency_overrides[get_db] = override_get_db

client = TestClient(app)

@pytest.fixture(autouse=True)
def setup_and_teardown():
    # Crear tablas limpias antes de cada test
    Base.metadata.create_all(bind=engine)
    yield
    # Limpiar tablas después de cada test
    Base.metadata.drop_all(bind=engine)

def test_health_and_landing():
    response = client.get("/")
    assert response.status_code == 200

def test_registro_y_login_profesional():
    # 1. Registrar un nuevo salón / socio
    payload_registro = {
        "nombre_negocio": "Barber Shop Test",
        "slug": "barber-shop-test",
        "email": "barber@test.com",
        "password": "password123",
        "telefono_whatsapp": "04121234567",
        "direccion": "Av Principal",
        "pais": "VE",
        "moneda": "USD",
        "currency_symbol": "$",
        "timezone": "America/Caracas",
        "banco": "Banco de Venezuela",
        "cedula_rif": "V-12345678",
        "telefono_pago_movil": "04121234567"
    }
    resp_reg = client.post("/api/registro", json=payload_registro)
    assert resp_reg.status_code == 200
    data_reg = resp_reg.json()
    assert data_reg["slug"] == "barber-shop-test"

    # 2. Probar Login con las credenciales creadas
    payload_login = {
        "correo": "barber@test.com",
        "password": "password123"
    }
    resp_login = client.post("/api/login", json=payload_login)
    assert resp_login.status_code == 200
    assert resp_login.json()["nombre_negocio"] == "Barber Shop Test"

def test_agendamiento_y_disponibilidad_cita():
    # Registrar salón para la prueba de citas
    client.post("/api/registro", json={
        "nombre_negocio": "Salon Estética QA",
        "slug": "salon-qa",
        "email": "qa@salon.com",
        "password": "password123",
        "telefono_whatsapp": "04149999999",
        "direccion": "Centro",
        "pais": "VE",
        "moneda": "USD",
        "timezone": "America/Caracas"
    })

    db = TestingSessionLocal()
    try:
        prof = db.query(models.Profesional).filter(models.Profesional.slug == "salon-qa").first()
        
        # Crear un servicio asociado al profesional
        nuevo_servicio = models.Servicio(
            profesional_id=prof.id,
            categoria_id=1,
            nombre="Corte y Secado",
            duracion_minutos=30,
            precio_usd=20.0
        )
        db.add(nuevo_servicio)
        db.commit()
        db.refresh(nuevo_servicio)
        servicio_id = nuevo_servicio.id
        prof_id = prof.id
    finally:
        db.close()

    # Intentar verificar disponibilidad para una fecha futura válida (ej: mañana a las 10:00 AM)
    import datetime
    mañana = datetime.date.today() + datetime.timedelta(days=1)
    fecha_str = f"{mañana.strftime('%Y-%m-%d')} 10:00"

    payload_verif = {
        "profesional_id": prof_id,
        "servicio_id": servicio_id,
        "fecha_hora_inicio_str": fecha_str,
        "nombre_clienta": "Maria Perez",
        "whatsapp_clienta": "04129876543",
        "referencia_pago_movil": "1234"
    }

    resp_verif = client.post("/api/citas/verificar-disponibilidad", json=payload_verif)
    assert resp_verif.status_code == 200
    
    # Agendar la cita formalmente
    resp_cita = client.post("/api/citas/", json=payload_verif)
    assert resp_cita.status_code == 200
    assert "cita_id" in resp_cita.json()