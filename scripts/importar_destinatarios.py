"""Importar destinatarios directo del CSV de Alex (sin subirlo por la UI).

Uso:
    python scripts/importar_destinatarios.py externos.csv
    python scripts/importar_destinatarios.py internos.csv externos.csv
    python scripts/importar_destinatarios.py externos.csv --exportar salida.csv

Columnas: role, gender, firstName, lastName, email, emailStatus,
selected, notes. emailStatus se ignora (el estado de envío vive en
la tabla envios). selected vacío = sí. El email es único: si ya
existe se actualiza, no se duplica. Solo usa pandas (permitida).
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd

from src.db import session as new_session
from src.destinatarios_io import (
    COLUMNAS_CSV, destinatarios_para_envio, exportar_destinatarios,
    historial_destinatario, importar_destinatarios,
)


def main():
    parser = argparse.ArgumentParser(
        description="Importar destinatarios desde CSV(s) con las columnas "
                    "role, gender, firstName, lastName, email, emailStatus, "
                    "selected, notes.")
    parser.add_argument("csv", nargs="+",
                        help="Archivo(s) CSV a importar")
    parser.add_argument("--db", default=None,
                        help="URL de BD (por defecto, config.DATABASE_URL)")
    parser.add_argument("--exportar", default=None,
                        help="Exportar la lista completa a este CSV al terminar")
    args = parser.parse_args()
    db = new_session() if args.db is None else None
    if db is None:
        from src.models import get_session
        db = get_session(args.db)
    total = {"nuevos": 0, "actualizados": 0, "sin_email": 0,
             "seleccionados_no": 0, "seleccionados_vacios": 0}
    for ruta in args.csv:
        p = Path(ruta)
        if not p.exists():
            print(f"  - {ruta}: no existe, se omite")
            continue
        df = pd.read_csv(p, dtype=str, keep_default_na=False,
                         encoding="utf-8-sig")
        resumen = importar_destinatarios(db, df)
        print(f"  - {ruta}: {resumen}")
        for clave in total:
            total[clave] += resumen[clave]
    print(f"Total: {total}")
    if args.exportar:
        df_out = exportar_destinatarios(db)
        df_out.to_csv(args.exportar, index=False, encoding="utf-8-sig")
        print(f"Exportado: {args.exportar} ({len(df_out)} filas, "
              f"columnas {list(COLUMNAS_CSV)})")
    db.close()


if __name__ == "__main__":
    main()
