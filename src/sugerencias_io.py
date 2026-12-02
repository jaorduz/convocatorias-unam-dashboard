"""Sugerencias de convocatorias: importar las respuestas del Google
Form (vía el CSV publicado de su hoja) y aprobar/descartarlas en
el panel. Al aprobar se crea el Aviso con sus datos (se publica en
la sección Avisos del correo y del dashboard; se activa/desactiva
y edita en la página Avisos).
"""
import re
from pathlib import Path

import pandas as pd

from src.db import auditar
from src.models import Aviso, Convocatoria, Sugerencia, extraer_url_imagen

# Las preguntas del Form deben llamarse EXACTAMENTE así (mismo
# orden que pidió Alex); si el CSV trae otros encabezados, el
# import avisa cuáles faltan en lugar de adivinar.
COLUMNAS_FORM = {
    "Nombre de la persona": "nombre_persona",
    "Correo": "correo_persona",
    "Nombre de la convocatoria": "titulo",
    "Descripción": "descripcion",
    "Fecha de cierre": "fecha_cierre",
    "Imagen (URL)": "imagen_url",
    "URL de la convocatoria original": "url",
}


def _resolver_csv_url(valor):
    """Acepta lo que Alex pegue y devuelve el enlace CSV que lee pandas:
    - el ID suelto de la hoja (p. ej. 1Tt2rXVDYLWI1OVQoq749IddWOD-yIE),
    - el enlace normal de la hoja (.../spreadsheets/d/<ID>/edit...),
    - el enlace CSV publicado (se deja tal cual).
    Un archivo local se deja tal cual (para pruebas)."""
    valor = (valor or "").strip()
    if not valor:
        return valor
    if valor.startswith(("http://", "https://")):
        m = re.search(r"/spreadsheets/d/([A-Za-z0-9_-]+)", valor)
        if m:
            return (f"https://docs.google.com/spreadsheets/d/"
                    f"{m.group(1)}/export?format=csv")
        return valor
    if "/" in valor or valor.endswith(".csv") or Path(valor).exists():
        return valor
    return (f"https://docs.google.com/spreadsheets/d/{valor}"
            "/export?format=csv")


def crear_sugerencia(db, nombre_persona, correo_persona, titulo,
                     descripcion, fecha_cierre, imagen_url, url):
    sug = Sugerencia(
        nombre_persona=(nombre_persona or "").strip(),
        correo_persona=(correo_persona or "").strip().lower(),
        titulo=(titulo or "").strip(),
        descripcion=(descripcion or "").strip(),
        fecha_cierre=fecha_cierre,
        imagen_url=(imagen_url or "").strip(),
        url=(url or "").strip())
    db.add(sug)
    db.commit()
    return sug


def importar_sugerencias_sheet(db, csv_url):
    """Lee el CSV publicado de la hoja del Form y crea las
    sugerencias pendientes. Una respuesta se identifica por
    (correo_persona, url): si ya existe no se duplica. La fecha
    se lee día/mes/año; si no se entiende queda vacía y se pone
    a mano al aprobar. Devuelve {nuevas, ya_existian, sin_url}."""
    csv_url = _resolver_csv_url(csv_url)
    try:
        df = pd.read_csv(csv_url, dtype=str, keep_default_na=False,
                         encoding="utf-8-sig")
    except Exception as exc:  # noqa: BLE001 - el error se muestra al usuario
        if str(csv_url).startswith("http"):
            raise ValueError(
                "No se pudo leer la hoja del Form. Revisa que esté "
                "compartida como 'Cualquier persona con el enlace puede "
                f"ver' y que el enlace o el ID sea el correcto ({exc}).")
        raise
    faltan = [c for c in COLUMNAS_FORM if c not in df.columns]
    if faltan:
        raise ValueError(
            f"Al CSV le faltan columnas: {faltan}. Las preguntas del "
            f"Form deben llamarse exactamente: {list(COLUMNAS_FORM)}")
    nuevas = ya = sin_url = 0
    for _, fila in df.iterrows():
        url = str(fila["URL de la convocatoria original"] or "").strip()
        correo = str(fila["Correo"] or "").strip().lower()
        if not url:
            sin_url += 1
            continue
        existe = (db.query(Sugerencia)
                  .filter_by(url=url, correo_persona=correo).first())
        if existe:
            ya += 1
            continue
        fecha = None
        texto_fecha = str(fila["Fecha de cierre"] or "").strip()
        if texto_fecha:
            try:
                fecha = pd.to_datetime(texto_fecha, dayfirst=True).date()
            except (ValueError, TypeError):
                fecha = None
        db.add(Sugerencia(
            nombre_persona=str(fila["Nombre de la persona"] or "").strip(),
            correo_persona=correo,
            titulo=str(fila["Nombre de la convocatoria"] or "").strip(),
            descripcion=str(fila["Descripción"] or "").strip(),
            fecha_cierre=fecha,
            imagen_url=str(fila["Imagen (URL)"] or "").strip(),
            url=url))
        nuevas += 1
    db.commit()
    return {"nuevas": nuevas, "ya_existian": ya, "sin_url": sin_url}


def _descartar_duplicada(db, url):
    """Si una convocatoria con la misma URL está en detectada, en
    revisión, aprobada o en boletín, pasa a descartada para que el
    mismo contenido no salga dos veces (como tarjeta y como aviso).
    Una ya enviada no se toca: ya salió en un boletín anterior.
    """
    dup = (db.query(Convocatoria).filter_by(url=url)
           .filter(Convocatoria.estado.in_(
               ["detectada", "en_revision", "aprobada", "en_boletin"]))
           .first())
    if dup is not None:
        dup.estado = "descartada"
    return dup


def pasar_sugerencia_a_aviso(db, usuario, sugerencia):
    """Convierte una sugerencia ya aprobada en Aviso (idempotente:
    si ya tiene aviso_id y ese Aviso existe, lo devuelve sin
    duplicar). La convocatoria duplicada con la misma URL, si la
    hay, se descarta para no publicarla dos veces.
    """
    if sugerencia.aviso_id:
        aviso = db.query(Aviso).filter_by(id=sugerencia.aviso_id).first()
        if aviso is not None:
            return aviso
    aviso = Aviso(
        titulo=sugerencia.titulo or sugerencia.url,
        descripcion=sugerencia.descripcion or "",
        imagen_url=extraer_url_imagen(sugerencia.imagen_url or ""),
        fecha_cierre=sugerencia.fecha_cierre,
        activo=True)
    db.add(aviso)
    db.flush()  # para tener aviso.id antes del commit
    sugerencia.aviso_id = aviso.id
    _descartar_duplicada(db, sugerencia.url)
    db.commit()
    auditar(db, usuario, "pasar_sugerencia_a_aviso",
            f"sugerencia #{sugerencia.id} -> aviso #{aviso.id}")
    return aviso


def aprobar_sugerencia(db, usuario, sugerencia):
    """Aprueba la sugerencia y la convierte en Aviso: aparece en la
    sección Avisos del correo y del dashboard, y se puede
    activar/desactivar y editar en la página Avisos. No crea
    Convocatoria: la sugerencia ya no sale como tarjeta en
    México/Internacionales/Senior ni lleva el enlace original.
    (Decisión de Alex, 2026-12-01.)
    """
    sugerencia.estado = "aprobada"
    aviso = pasar_sugerencia_a_aviso(db, usuario, sugerencia)
    db.commit()
    auditar(db, usuario, "aprobar_sugerencia",
            f"sugerencia #{sugerencia.id} -> aviso #{aviso.id}")
    return aviso


def descartar_sugerencia(db, usuario, sugerencia):
    sugerencia.estado = "descartada"
    db.commit()
    auditar(db, usuario, "descartar_sugerencia",
            f"sugerencia #{sugerencia.id}")
