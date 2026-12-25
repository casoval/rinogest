import os
from sqlalchemy import create_engine, ForeignKey, Numeric, String
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column as col, sessionmaker

URL = os.getenv("DATABASE_URL", "sqlite:///./rinogest.db")
engine = create_engine(URL, connect_args={"check_same_thread": False} if URL.startswith("sqlite") else {})
Session = sessionmaker(engine, expire_on_commit=False)

class Base(DeclarativeBase): pass

class Organizacion(Base):
    __tablename__ = "organizacion"
    id: Mapped[int] = col(primary_key=True)
    nombre: Mapped[str] = col(String(150))
    plan: Mapped[str] = col(String(20), default="gratuito")

class Usuario(Base):
    __tablename__ = "usuario"
    id: Mapped[int] = col(primary_key=True)
    org_id: Mapped[int] = col(ForeignKey("organizacion.id"), index=True)
    nombre: Mapped[str] = col(String(120))
    correo: Mapped[str] = col(String(254), unique=True)
    clave: Mapped[str] = col(String(200))
    rol: Mapped[str] = col(String(30))

class Sesion(Base):
    __tablename__ = "sesion"
    token: Mapped[str] = col(String(64), primary_key=True)
    usuario_id: Mapped[int] = col(ForeignKey("usuario.id"))

class Proyecto(Base):
    __tablename__ = "proyecto"
    id: Mapped[int] = col(primary_key=True)
    org_id: Mapped[int] = col(ForeignKey("organizacion.id"), index=True)
    nombre: Mapped[str] = col(String(200))

class Item(Base):
    __tablename__ = "item"
    id: Mapped[int] = col(primary_key=True)
    proyecto_id: Mapped[int] = col(ForeignKey("proyecto.id"), index=True)
    descripcion: Mapped[str] = col(String(300))
    unidad: Mapped[str] = col(String(20))
    cantidad: Mapped[float] = col(Numeric(18, 4))
    precio: Mapped[float] = col(Numeric(18, 4))
