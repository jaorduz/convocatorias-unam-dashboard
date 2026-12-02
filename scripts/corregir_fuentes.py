"""Corrige el campo `fuente` de convocatorias ya guardadas.

Causa: hasta el commit del filtro anti-ruido, `_scrapear_fuente`
solo leía `fuente["nombre"]` y las fuentes en formato de Alex
usan `name`: todas quedaban guardadas con fuente="Fuente". Las
corridas nuevas ya guardan el nombre correcto; este script arregla
las viejas por dominio de la URL, solo cuando el dominio apunta a
una única fuente (sin ambigüedad no se toca nada).

Uso (dry-run por defecto, no escribe):
    python scripts/corregir_fuentes.py
    python scripts/corregir_fuentes.py --aplicar
"""
import argparse
import sys
from pathlib import Path
from urllib.parse import urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import config
from src.db import session as new_session
from src.models import Convocatoria
from src.scraper import cargar_fuentes


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--aplicar", action="store_true",
                    help="Escribe los cambios; sin este flag solo informa.")
    args = ap.parse_args()
    por_dominio = {}
    for f in cargar_fuentes():
        nombre = f.get("nombre") or f.get("name") or "Fuente"
        por_dominio.setdefault(urlparse(f["url"]).netloc, set()).add(nombre)
    db = new_session()
    filas = db.query(Convocatoria).filter_by(fuente="Fuente").all()
    fija = ambiguo = sin_fuente = 0
    ejemplos = []
    for c in filas:
        candidatos = por_dominio.get(urlparse(c.url).netloc, set())
        if len(candidatos) == 1:
            nuevo = next(iter(candidatos))
            fija += 1
            if len(ejemplos) < 10:
                ejemplos.append((c.url[:80], nuevo))
            if args.aplicar:
                c.fuente = nuevo
        elif len(candidatos) > 1:
            ambiguo += 1
        else:
            sin_fuente += 1
    if args.aplicar:
        db.commit()
    print(f"filas con fuente='Fuente': {len(filas)}")
    print(f"  corregibles (dominio con una sola fuente): {fija}")
    print(f"  ambiguas (dominio con varias fuentes, no se tocan): {ambiguo}")
    print(f"  sin fuente conocida (no se tocan): {sin_fuente}")
    for url, nuevo in ejemplos:
        print(f"  {url} -> {nuevo}")
    print("APLICADO" if args.aplicar else "dry-run: sin cambios. Usa --aplicar para escribir.")


if __name__ == "__main__":
    main()
