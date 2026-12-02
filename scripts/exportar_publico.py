"""Exporta las convocatorias APROBADAS a data/aprobadas.csv, el
HISTORIAL (publicadas + descartadas) a data/historial.csv y los
avisos ACTIVOS a data/avisos.csv.

Esos CSV son lo que lee el dashboard público (dashboard_publico.py) en
Streamlit Cloud. La nube no puede leer la BD local (.db), así que el
flujo es: aprobar en Revisión -> correr este script -> git add/commit/
push -> Streamlit Cloud redespliega solo con los datos nuevos.

El historial lleva publicadas (aprobada/en_boletin/enviada) y
descartadas, con una columna "estado", para que la vista Historial
del dashboard las muestre marcadas. NO lleva detectada/en_revision:
son ítems sin revisar y el dashboard público nunca debe mostrarlos.

Uso: python scripts/exportar_publico.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd

import config
from src.db import session as new_session
from src.models import Aviso, Convocatoria

SALIDA = Path(__file__).resolve().parent.parent / "data" / "aprobadas.csv"
SALIDA_HISTORIAL = Path(__file__).resolve().parent.parent / "data" / "historial.csv"
SALIDA_AVISOS = Path(__file__).resolve().parent.parent / "data" / "avisos.csv"
ESTADOS_HISTORIAL = ["aprobada", "en_boletin", "enviada", "descartada"]


def main():
    db = new_session()
    convs = (db.query(Convocatoria)
             .filter(Convocatoria.estado.in_(["aprobada", "en_boletin"]))
             .order_by(Convocatoria.fecha_cierre, Convocatoria.id).all())
    hist = (db.query(Convocatoria)
            .filter(Convocatoria.estado.in_(ESTADOS_HISTORIAL))
            .order_by(Convocatoria.fecha_cierre, Convocatoria.id).all())
    avisos = (db.query(Aviso).filter_by(activo=True)
              .order_by(Aviso.fecha_cierre, Aviso.id).all())
    db.close()
    filas = [{
        "url": c.url,
        "titulo": c.titulo,
        "fuente": c.fuente or "",
        "seccion": c.seccion or "México",
        "descripcion": c.descripcion or "",
        "fecha_cierre": c.fecha_cierre.isoformat() if c.fecha_cierre else "",
        "imagen_url": c.imagen_url or "",
    } for c in convs]
    SALIDA.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(filas, columns=["url", "titulo", "fuente", "seccion",
                                 "descripcion", "fecha_cierre",
                                 "imagen_url"]).to_csv(
        SALIDA, index=False, encoding="utf-8-sig")
    print(f"Exportadas {len(filas)} convocatorias aprobadas a {SALIDA}")
    filas_hist = [{
        "url": c.url,
        "titulo": c.titulo,
        "fuente": c.fuente or "",
        "seccion": c.seccion or "México",
        "descripcion": c.descripcion or "",
        "fecha_cierre": c.fecha_cierre.isoformat() if c.fecha_cierre else "",
        "imagen_url": c.imagen_url or "",
        "estado": c.estado,
    } for c in hist]
    pd.DataFrame(filas_hist, columns=["url", "titulo", "fuente", "seccion",
                                      "descripcion", "fecha_cierre",
                                      "imagen_url", "estado"]).to_csv(
        SALIDA_HISTORIAL, index=False, encoding="utf-8-sig")
    print(f"Exportadas {len(filas_hist)} convocatorias (historial) a {SALIDA_HISTORIAL}")
    filas_avisos = [{
        "titulo": a.titulo,
        "descripcion": a.descripcion or "",
        "imagen_url": a.imagen_url or "",
        "fecha_cierre": a.fecha_cierre.isoformat() if a.fecha_cierre else "",
    } for a in avisos]
    pd.DataFrame(filas_avisos, columns=["titulo", "descripcion",
                                        "imagen_url", "fecha_cierre"]).to_csv(
        SALIDA_AVISOS, index=False, encoding="utf-8-sig")
    print(f"Exportados {len(filas_avisos)} avisos activos a {SALIDA_AVISOS}")
    return len(filas), len(filas_avisos), len(filas_hist)


if __name__ == "__main__":
    main()
