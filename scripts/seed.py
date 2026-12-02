"""Seed: datos de ejemplo con las 3 descripciones REALES del proyecto
viejo (~/workspace/boletin-corregido/data/descripciones_manuales.csv).
No se inventan convocatorias ni fechas: las 3 quedan sin fecha_cierre
(Sin fecha en la vista previa) hasta que un colaborador la confirme.
Usuarios semilla desde .env (cambiar en el primer arranque)."""
import csv
from pathlib import Path

import config
from src.auth import hash_password
from src.db import session as new_session
from src.models import (AreaEstrategica, Convocatoria, DescripcionManual,
                        DivisionAcademica, Usuario)

LEGACY_CSV = Path("/home/hatch/workspace/boletin-corregido/data/descripciones_manuales.csv")

# Las 3 descripciones REALES del proyecto viejo, embebidas aquí.
# Antes seed.py solo las leía de LEGACY_CSV, una ruta absoluta que
# solo existe en esta VM: en la computadora del admin el CSV no está
# y seed creaba 0 convocatorias (y verify.py fallaba con
# "seed convocatorias==3"). Ahora el CSV, si existe, manda; si no,
# se usan estas, que son las mismas.
DESCRIPCIONES_SEMILLA = [
    ("https://secihti.mx/convocatoria/centros-publicos-de-investigacion/convocatoria-2026-propuestas-para-ocupar-el-cargo-de-titular-de-la-direccion-general-de-el-colegio-de-la-frontera-sur-ecosur/",
     "Proceso de selección para encabezar uno de los centros públicos de investigación del sureste. Para perfiles con trayectoria en investigación, gestión institucional y una propuesta de visión para el centro."),
    ("https://secihti.mx/convocatoria/ciencias-y-humanidades/convocatoria-para-el-fortalecimiento-de-revistas-e-infraestructuras-de-acceso-abierto-2026/",
     "Financiamiento para revistas científicas y humanísticas que publican en acceso abierto y para la infraestructura que las sostiene. Pensada para equipos editoriales e instituciones que editan publicaciones académicas."),
    ("https://erc.europa.eu/apply-grant/starting-grant",
     "Modalidad del ERC para investigadoras e investigadores en etapa inicial que quieren establecer su propio equipo y programa de investigación."),
]

# Títulos derivados del slug de la propia URL (ejemplo, no inventados).
TITULOS_EJEMPLO = {
    "https://secihti.mx/convocatoria/centros-publicos-de-investigacion/convocatoria-2026-propuestas-para-ocupar-el-cargo-de-titular-de-la-direccion-general-de-el-colegio-de-la-frontera-sur-ecosur/":
        ("Convocatoria 2026: titular de la Dirección General de El Colegio "
         "de la Frontera Sur (ECOSUR)", "SECIHTI", "México"),
    "https://secihti.mx/convocatoria/ciencias-y-humanidades/convocatoria-para-el-fortalecimiento-de-revistas-e-infraestructuras-de-acceso-abierto-2026/":
        ("Convocatoria para el fortalecimiento de revistas e infraestructuras "
         "de acceso abierto 2026", "SECIHTI", "México"),
    "https://erc.europa.eu/apply-grant/starting-grant":
        ("ERC Starting Grant", "ERC", "Internacionales"),
}


def seed(db=None):
    db = db or new_session()
    # Catálogos mínimos de ejemplo.
    for nombre in ["Ciencias", "Humanidades", "Investigación"]:
        if not db.query(AreaEstrategica).filter_by(nombre=nombre).first():
            db.add(AreaEstrategica(nombre=nombre, palabras_clave=nombre.lower()))
    db.commit()
    # Usuarios semilla.
    for username, password, rol in [
            (config.ADMIN_USERNAME, config.ADMIN_PASSWORD, "admin"),
            (config.COLAB_USERNAME, config.COLAB_PASSWORD, "colaborador")]:
        if not db.query(Usuario).filter_by(username=username).first():
            db.add(Usuario(username=username,
                           password_hash=hash_password(password), rol=rol))
    # 3 descripciones reales + sus convocatorias. Del CSV del proyecto
    # viejo si existe; si no, de las embebidas en este archivo.
    filas = []
    if LEGACY_CSV.exists():
        with open(LEGACY_CSV, encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f):
                link = (row.get("link") or "").strip()
                desc = (row.get("descripcion") or "").strip()
                if link and desc:
                    filas.append((link, desc))
    if not filas:
        filas = DESCRIPCIONES_SEMILLA
    for link, desc in filas:
        if not db.query(DescripcionManual).filter_by(link=link).first():
            db.add(DescripcionManual(link=link, descripcion=desc))
        titulo, fuente, seccion = TITULOS_EJEMPLO.get(
            link, (link, "Fuente", "México"))
        if not db.query(Convocatoria).filter_by(url=link).first():
            db.add(Convocatoria(url=link, titulo=titulo, fuente=fuente,
                                seccion=seccion, descripcion=desc,
                                estado="aprobada", fuente_fecha=""))
    db.commit()
    return {
        "convocatorias": db.query(Convocatoria).count(),
        "descripciones": db.query(DescripcionManual).count(),
        "usuarios": db.query(Usuario).count(),
    }
