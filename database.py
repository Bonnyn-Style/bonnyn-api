import os
from dotenv import load_dotenv
from sqlalchemy import create_engine, event
from sqlalchemy.orm import declarative_base, sessionmaker

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./bonnyn.db")

connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}

engine = create_engine(
    DATABASE_URL,
    connect_args=connect_args,
    pool_pre_ping=True,
)


def _es_conexion_sqlite(dbapi_connection, connection_record=None) -> bool:
    if not DATABASE_URL.startswith("sqlite"):
        return False
    dialect_name = ""
    if connection_record is not None and getattr(connection_record, "dialect", None) is not None:
        dialect_name = (connection_record.dialect.name or "").lower()
    if dialect_name == "sqlite":
        return True
    module_name = (getattr(type(dbapi_connection), "__module__", "") or "").lower()
    return "sqlite" in module_name


if DATABASE_URL.startswith("sqlite"):
    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, connection_record):
        if not _es_conexion_sqlite(dbapi_connection, connection_record):
            return
        cursor = dbapi_connection.cursor()
        try:
            cursor.execute("PRAGMA busy_timeout=30000;")
            cursor.execute("PRAGMA journal_mode=WAL;")
            cursor.execute("PRAGMA synchronous=NORMAL;")
            cursor.execute("PRAGMA foreign_keys=ON;")
        finally:
            cursor.close()


SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()