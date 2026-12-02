"""Sesión de BD y registro de auditoría."""
import config
from src.models import (
    Auditoria, Aviso, Campana, Convocatoria, DescripcionManual, Destinatario,
    Envio, Recurso, Sugerencia, TarjetaEditorial, TrabajoScraping, get_session,
)


def session():
    return get_session(config.DATABASE_URL)


def auditar(db, usuario, accion, detalle=""):
    db.add(Auditoria(usuario=usuario or "sistema", accion=accion, detalle=detalle or ""))
    db.commit()


def eliminar_aprobadas(db, usuario):
    """Borra DEFINITIVAMENTE las convocatorias publicadas (estado
    'aprobada' o 'en_boletin', el mismo grupo que exporta el
    dashboard) y lo registra en auditoría. Devuelve cuántas se
    eliminaron. No toca pendientes, detectadas, enviadas ni
    descartadas. La página de Revisión solo la llama tras la
    confirmación en dos pasos."""
    n = (db.query(Convocatoria)
         .filter(Convocatoria.estado.in_(["aprobada", "en_boletin"]))
         .delete(synchronize_session=False))
    db.commit()
    auditar(db, usuario, "eliminar_aprobadas",
            f"{n} convocatorias aprobadas eliminadas")
    return n


def eliminar_todas_convocatorias(db, usuario):
    """Borra DEFINITIVAMENTE TODAS las filas de la tabla
    convocatorias, en cualquier estado (detectadas, pendientes,
    aprobadas, en_boletin, enviadas, descartadas), incluidas las 3
    semilla. Para empezar de cero tras corridas ruidosas. No toca
    Avisos, destinatarios, usuarios, fuentes ni el historial de
    auditoría (esta acción queda registrada ahí). Devuelve cuántas
    se eliminaron. La página de Revisión solo la llama tras la
    confirmación en dos pasos."""
    n = db.query(Convocatoria).delete(synchronize_session=False)
    db.commit()
    auditar(db, usuario, "eliminar_todas_convocatorias",
            f"{n} convocatorias eliminadas (toda la tabla)")
    return n


# Tablas que el reinicio del sistema vacía (contenido guardado).
# NO se tocan: usuarios (contraseñas), áreas y divisiones
# (catálogos) ni auditoría (aquí queda registrado el reinicio).
# Tampoco se toca .env: ni la clave de Brevo, ni el remitente, ni
# el correo de contacto, ni las contraseñas semilla.
_TABLAS_REINICIO = [
    (Envio, "envios"),
    (Campana, "campanas"),
    (Convocatoria, "convocatorias"),
    (Destinatario, "destinatarios"),
    (Aviso, "avisos"),
    (DescripcionManual, "descripciones_manuales"),
    (TarjetaEditorial, "tarjetas_editoriales"),
    (Recurso, "recursos"),
    (TrabajoScraping, "trabajos_scraping"),
    (Sugerencia, "sugerencias"),
]


def respaldar_tablas(db, carpeta):
    """Guarda un CSV por cada tabla del reinicio en `carpeta`
    (se crea si no existe). Devuelve {tabla: filas}."""
    import pandas as pd

    carpeta.mkdir(parents=True, exist_ok=True)
    conteos = {}
    for modelo, nombre in _TABLAS_REINICIO:
        df = pd.read_sql_table(modelo.__tablename__, db.get_bind())
        df.to_csv(carpeta / f"{nombre}.csv", index=False, encoding="utf-8-sig")
        conteos[nombre] = len(df)
    return conteos


def reiniciar_sistema(db, usuario, respaldo_dir=None):
    """Reinicio del sistema (SOLO ADMIN): vacía todo el contenido
    guardado — convocatorias, destinatarios, avisos, campañas,
    envíos, descripciones manuales, tarjetas, recursos, trabajos
    de scraping y sugerencias — y lo registra en auditoría.
    NO toca usuarios/contraseñas, catálogos (áreas/divisiones),
    auditoría ni .env (Brevo, remitente, contacto). Si se pasa
    `respaldo_dir`, primero guarda un CSV por tabla ahí.
    Devuelve {"eliminadas": {tabla: n}, "respaldo": str|None}.
    La página solo la llama tras la confirmación en dos pasos."""
    respaldo = None
    if respaldo_dir is not None:
        respaldar_tablas(db, respaldo_dir)
        respaldo = str(respaldo_dir)
    eliminadas = {}
    for modelo, nombre in _TABLAS_REINICIO:
        eliminadas[nombre] = db.query(modelo).delete(synchronize_session=False)
    db.commit()
    auditar(db, usuario, "reiniciar_sistema",
            f"eliminadas={eliminadas} respaldo={respaldo}")
    return {"eliminadas": eliminadas, "respaldo": respaldo}
