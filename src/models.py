"""Modelo SQLAlchemy (SQLite local; lista para Postgres con DATABASE_URL)."""
from datetime import datetime
from urllib.parse import parse_qs, urlparse

from sqlalchemy import (
    Boolean, Column, Date, DateTime, Float, ForeignKey, Integer, String,
    Text, UniqueConstraint, create_engine,
)
from sqlalchemy.orm import declarative_base, relationship, sessionmaker

Base = declarative_base()

ESTADOS_CONVOCATORIA = [
    "detectada", "en_revision", "aprobada", "en_boletin", "enviada", "descartada",
]
SECCIONES = ["México", "Internacionales", "Investigadores senior", "Avisos"]


def normalizar_seccion(valor):
    """Devuelve la sección canónica de una convocatoria.

    El correo solo tiene 4 secciones y las compara por nombre
    exacto: una convocatoria con "Senior", "Investigadores Senior"
    (S mayúscula) o "ERC" no salía en el correo, en silencio. Esta
    función unifica las variantes conocidas; un valor que no
    corresponde a ninguna sección se devuelve tal cual (con
    espacios recortados) para que Vista previa pueda avisar de él.
    """
    texto = (valor or "").strip()
    clave = texto.lower()
    if clave in ("méxico", "mexico"):
        return "México"
    if clave in ("internacionales", "internacional"):
        return "Internacionales"
    if clave in ("investigadores senior", "senior", "erc", "investigador senior"):
        return "Investigadores senior"
    if clave in ("avisos", "aviso"):
        return "Avisos"
    return texto


def extraer_url_imagen(url):
    """Devuelve la URL directa de una imagen.

    Algunos servicios (imagetourls) dan un enlace a su página
    visor, no a la imagen: p. ej.
    https://imagetourls.com/es/v?u=https%3A%2F%2Fcdn.imagetourls.com%2Fuploads%2FtyImg%2Fk4Mqkas0.jpg
    Esa página es HTML y un <img src="..."> apuntando a ella sale
    roto en el correo y en el dashboard. La imagen directa va en
    el parámetro u: https://cdn.imagetourls.com/uploads/tyImg/k4Mqkas0.jpg
    Cualquier otra URL se devuelve tal cual.
    """
    texto = (url or "").strip()
    if not texto:
        return ""
    try:
        partes = urlparse(texto)
    except ValueError:
        return texto
    if "imagetourls.com" in partes.netloc and "/v" in partes.path:
        directa = parse_qs(partes.query).get("u", [""])[0]
        if directa.startswith(("http://", "https://")):
            return directa
    return texto


class AreaEstrategica(Base):
    __tablename__ = "areas_estrategicas"
    id = Column(Integer, primary_key=True)
    nombre = Column(String(200), unique=True, nullable=False)
    palabras_clave = Column(Text, default="")


class DivisionAcademica(Base):
    __tablename__ = "divisiones_academicas"
    id = Column(Integer, primary_key=True)
    nombre = Column(String(200), unique=True, nullable=False)
    area_id = Column(Integer, ForeignKey("areas_estrategicas.id"), nullable=True)
    area = relationship("AreaEstrategica")


class Convocatoria(Base):
    __tablename__ = "convocatorias"
    id = Column(Integer, primary_key=True)
    url = Column(String(1000), unique=True, nullable=False)
    titulo = Column(String(500), nullable=False)
    fuente = Column(String(200), default="")
    seccion = Column(String(100), default="México")  # México/Internacionales/Senior/Avisos
    descripcion = Column(Text, default="")
    fecha_cierre = Column(Date, nullable=True)
    fecha_publicacion = Column(Date, nullable=True)
    fuente_fecha = Column(String(20), default="")  # web / pdf / manual / ""
    confianza_fecha = Column(Float, nullable=True)  # 0-1; None = sin fecha extraída
    fragmento_fecha = Column(Text, default="")  # texto del PDF/web donde se vio la fecha
    pdf_url = Column(String(1000), default="")
    # Imagen de una sugerencia aprobada (URL pública). El correo no
    # la dibuja en las tarjetas; queda guardada y se exporta al CSV.
    imagen_url = Column(String(1000), default="")
    estado = Column(String(30), default="detectada")
    area_id = Column(Integer, ForeignKey("areas_estrategicas.id"), nullable=True)
    division_id = Column(Integer, ForeignKey("divisiones_academicas.id"), nullable=True)
    content_hash = Column(String(64), default="")
    creado_en = Column(DateTime, default=datetime.utcnow)
    area = relationship("AreaEstrategica")
    division = relationship("DivisionAcademica")


class Sugerencia(Base):
    """Una convocatoria propuesta por alguien (formulario público o
    registro manual en el panel). La aprueba o descarta el equipo en
    la página Sugerencias: al aprobarla se crea el Aviso con sus
    datos (título, descripción, imagen, fecha de cierre), que se
    publica en la sección Avisos del correo y del dashboard y se
    puede activar/desactivar y editar en la página Avisos. Al
    descartarla queda registrada como descartada para no volver a
    importarla. aviso_id es el Aviso creado al aprobar (None si aún
    no se convirtió, p. ej. las aprobadas antes de este cambio).
    """
    __tablename__ = "sugerencias"
    id = Column(Integer, primary_key=True)
    nombre_persona = Column(String(200), default="")
    correo_persona = Column(String(300), default="")
    titulo = Column(String(500), nullable=False)
    descripcion = Column(Text, default="")
    fecha_cierre = Column(Date, nullable=True)
    imagen_url = Column(String(1000), default="")
    url = Column(String(1000), default="")
    estado = Column(String(30), default="pendiente")  # pendiente/aprobada/descartada
    aviso_id = Column(Integer, nullable=True)
    creado_en = Column(DateTime, default=datetime.utcnow)


class Aviso(Base):
    """Aviso editorial: aparte de las convocatorias.

    Lo escribe el admin (página Avisos): título, descripción,
    imagen opcional por URL pública y fecha de cierre opcional.
    Solo los activos se publican en el dashboard y en el correo.
    La imagen es URL, no archivo subido: en el correo una imagen
    local no se ve; tiene que ser pública (https://...).
    """
    __tablename__ = "avisos"
    id = Column(Integer, primary_key=True)
    titulo = Column(String(500), nullable=False)
    descripcion = Column(Text, default="")
    imagen_url = Column(String(1000), default="")
    fecha_cierre = Column(Date, nullable=True)
    activo = Column(Boolean, default=True)
    creado_en = Column(DateTime, default=datetime.utcnow)


class Destinatario(Base):
    __tablename__ = "destinatarios"
    id = Column(Integer, primary_key=True)
    email = Column(String(300), unique=True, nullable=False)
    nombre = Column(String(200), default="")
    area = Column(String(200), default="")
    # Perfil del destinatario, p. ej. "Derecho", "Abogado",
    # "Ciencia de Datos", "Medicina". Sirve para la sección
    # "Para ti" del boletín: solo se muestran las convocatorias
    # que coinciden con su perfil/área, no todo el boletín.
    licenciatura = Column(String(200), default="")
    # Columnas de los CSV de Alex (role/gender/firstName/lastName/
    # email/emailStatus/selected/notes). emailStatus NO se guarda:
    # el estado de envío vive en la tabla envios.
    rol = Column(String(100), default="")  # vacío en externos
    genero = Column(String(50), default="")
    notas = Column(Text, default="")
    # selected del CSV: True = recibe el boletín. El envío real
    # filtra por seleccionado=True (ver destinatarios_para_envio).
    seleccionado = Column(Boolean, default=True)
    activo = Column(Boolean, default=True)
    consentimiento = Column(Boolean, default=False)
    dado_de_baja = Column(Boolean, default=False)
    creado_en = Column(DateTime, default=datetime.utcnow)


class DescripcionManual(Base):
    __tablename__ = "descripciones_manuales"
    id = Column(Integer, primary_key=True)
    link = Column(String(1000), unique=True, nullable=False)
    descripcion = Column(Text, nullable=False)


class TarjetaEditorial(Base):
    __tablename__ = "tarjetas_editoriales"
    id = Column(Integer, primary_key=True)
    titulo = Column(String(300), nullable=False)
    contenido = Column(Text, default="")
    seccion = Column(String(100), default="Avisos")
    activa = Column(Boolean, default=True)


class Recurso(Base):
    __tablename__ = "recursos"
    id = Column(Integer, primary_key=True)
    titulo = Column(String(300), nullable=False)
    url = Column(String(1000), default="")
    descripcion = Column(Text, default="")
    activo = Column(Boolean, default=True)


class Usuario(Base):
    __tablename__ = "usuarios"
    id = Column(Integer, primary_key=True)
    username = Column(String(100), unique=True, nullable=False)
    password_hash = Column(String(200), nullable=False)  # bcrypt, nunca texto plano
    rol = Column(String(30), default="colaborador")  # admin / colaborador
    activo = Column(Boolean, default=True)
    creado_en = Column(DateTime, default=datetime.utcnow)


class Campana(Base):
    __tablename__ = "campanas"
    id = Column(Integer, primary_key=True)
    nombre = Column(String(300), nullable=False)
    fecha_boletin = Column(String(100), default="")  # texto es-MX, ej. "28 de noviembre de 2026"
    estado = Column(String(30), default="borrador")  # borrador/aprobada/enviada
    html_path = Column(String(500), default="")
    creado_en = Column(DateTime, default=datetime.utcnow)
    enviado_en = Column(DateTime, nullable=True)


class Envio(Base):
    __tablename__ = "envios"
    id = Column(Integer, primary_key=True)
    campana_id = Column(Integer, ForeignKey("campanas.id"), nullable=False)
    destinatario_id = Column(Integer, ForeignKey("destinatarios.id"), nullable=True)
    email = Column(String(300), nullable=False)
    estado = Column(String(30), default="pendiente")  # pendiente/enviado/rebotado/error/dry_run
    error = Column(Text, default="")
    enviado_en = Column(DateTime, nullable=True)
    __table_args__ = (UniqueConstraint("campana_id", "email", name="uq_envio_campana_email"),)


class Auditoria(Base):
    __tablename__ = "auditoria"
    id = Column(Integer, primary_key=True)
    usuario = Column(String(100), default="sistema")
    accion = Column(String(200), nullable=False)
    detalle = Column(Text, default="")
    fecha = Column(DateTime, default=datetime.utcnow)


class TrabajoScraping(Base):
    """Un trabajo de scraping: la UI solo consulta su estado, nunca bloquea."""
    __tablename__ = "trabajos_scraping"
    id = Column(Integer, primary_key=True)
    fuente = Column(String(200), default="todas")
    estado = Column(String(30), default="pendiente")  # pendiente/ejecutando/terminado/error
    encontradas = Column(Integer, default=0)
    nuevas = Column(Integer, default=0)
    error = Column(Text, default="")
    iniciado_en = Column(DateTime, default=datetime.utcnow)
    terminado_en = Column(DateTime, nullable=True)
    # Progreso de la corrida: cuántas fuentes lleva de cuántas, y cuál
    # está revisando ahora. La página Fuentes lo muestra como barra.
    total_fuentes = Column(Integer, default=0)
    fuentes_completadas = Column(Integer, default=0)
    fuente_actual = Column(String(300), default="")
    # Parar: Fuentes pone cancelado=True y el hilo de la corrida
    # deja de procesar fuentes al terminar la siguiente.
    cancelado = Column(Boolean, default=False)


def get_engine(database_url):
    connect_args = {"check_same_thread": False} if database_url.startswith("sqlite") else {}
    return create_engine(database_url, connect_args=connect_args, future=True)


def get_session(database_url):
    engine = get_engine(database_url)
    Base.metadata.create_all(engine)
    # Migración ligera: las BD ya creadas antes de añadir
    # Destinatario.licenciatura / TrabajoScraping.total_fuentes etc.
    # no tienen esas columnas; create_all no las agrega.
    # Se añaden sin borrar datos.
    from sqlalchemy import inspect, text
    for tabla, columnas in {
            "convocatorias": [
                ("imagen_url", "VARCHAR(1000) DEFAULT ''")],
            "sugerencias": [
                ("aviso_id", "INTEGER")],
            "destinatarios": [
                ("licenciatura", "VARCHAR(200) DEFAULT ''"),
                ("rol", "VARCHAR(100) DEFAULT ''"),
                ("genero", "VARCHAR(50) DEFAULT ''"),
                ("notas", "TEXT DEFAULT ''"),
                ("seleccionado", "BOOLEAN DEFAULT 1")],
            "trabajos_scraping": [
                ("total_fuentes", "INTEGER DEFAULT 0"),
                ("fuentes_completadas", "INTEGER DEFAULT 0"),
                ("fuente_actual", "VARCHAR(300) DEFAULT ''"),
                ("cancelado", "BOOLEAN DEFAULT 0")],
            }.items():
        cols = [c["name"] for c in inspect(engine).get_columns(tabla)]
        for nombre_col, tipo_col in columnas:
            if cols and nombre_col not in cols:
                with engine.begin() as conn:
                    conn.execute(text(
                        f"ALTER TABLE {tabla} ADD COLUMN {nombre_col} {tipo_col}"))
    return sessionmaker(bind=engine, future=True)()
