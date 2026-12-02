"""Migración del proyecto viejo. Lee archivos de data/legacy/ SI EXISTEN,
con los nombres exactos del inventario; si no existen, no falla.
Uso: python scripts/migrate_legacy.py [--db sqlite:///./data/boletin.db]
"""
import argparse
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd
import yaml

import config
from src.db import session as new_session
from src.models import (AreaEstrategica, Convocatoria, DescripcionManual,
                        Destinatario, DivisionAcademica, Recurso,
                        TarjetaEditorial, get_session, normalizar_seccion)

LEGACY = Path(__file__).resolve().parent.parent / "data" / "legacy"


def _leer_csv(nombre):
    p = LEGACY / nombre
    if not p.exists():
        print(f"  - {nombre}: no existe, se omite")
        return None
    return pd.read_csv(p, dtype=str, keep_default_na=False, encoding="utf-8-sig")


def _leer_yaml(nombre):
    p = LEGACY / nombre
    if not p.exists():
        print(f"  - {nombre}: no existe, se omite")
        return None
    return yaml.safe_load(p.read_text(encoding="utf-8")) or {}


def migrate(database_url=None):
    db = get_session(database_url or config.DATABASE_URL)
    resumen = {}
    # calls.db (SQLite viejo) -> convocatorias
    calls_db = LEGACY / "calls.db"
    if calls_db.exists():
        con = sqlite3.connect(calls_db)
        con.row_factory = sqlite3.Row
        try:
            tablas = [r[0] for r in con.execute(
                "SELECT name FROM sqlite_master WHERE type='table'")]
        except Exception:
            tablas = []
        print(f"  - calls.db: tablas {tablas}")
        # Se intenta la tabla más probable; si el esquema difiere, se informa
        # y no se inventan columnas.
        for tabla in ("calls", "convocatorias"):
            if tabla in tablas:
                cols = [r[1] for r in con.execute(f"PRAGMA table_info({tabla})")]
                print(f"    tabla {tabla}, columnas {cols}")
                for row in con.execute(f"SELECT * FROM {tabla}"):
                    d = dict(row)
                    url = d.get("url") or d.get("link") or ""
                    if not url or db.query(Convocatoria).filter_by(url=url).first():
                        continue
                    db.add(Convocatoria(
                        url=url, titulo=str(d.get("titulo") or d.get("title") or url)[:500],
                        fuente=str(d.get("fuente") or d.get("source") or ""),
                        seccion=normalizar_seccion(str(d.get("seccion") or "México")),
                        descripcion=str(d.get("descripcion") or d.get("description") or ""),
                        estado="en_revision"))
                    resumen["calls.db"] = resumen.get("calls.db", 0) + 1
        con.close()
    else:
        print("  - calls.db: no existe, se omite")
    # calls.csv -> convocatorias (si no vinieron de calls.db)
    df = _leer_csv("calls.csv")
    if df is not None and not df.empty:
        n = 0
        for _, row in df.iterrows():
            url = str(row.get("url") or row.get("link") or "").strip()
            if not url or db.query(Convocatoria).filter_by(url=url).first():
                continue
            db.add(Convocatoria(url=url,
                                titulo=str(row.get("titulo") or row.get("title") or url)[:500],
                                fuente=str(row.get("fuente") or row.get("source") or ""),
                                seccion=normalizar_seccion(str(row.get("seccion") or "México")),
                                descripcion=str(row.get("descripcion") or ""),
                                estado="en_revision"))
            n += 1
        resumen["calls.csv"] = n
    # Catálogos (hoy ningún script viejo los lee; aquí sí se usan)
    df = _leer_csv("areas_estrategicas.csv")
    if df is not None and not df.empty:
        for _, row in df.iterrows():
            nombre = str(row.get("area") or row.get("nombre") or "").strip()
            if nombre and not db.query(AreaEstrategica).filter_by(nombre=nombre).first():
                db.add(AreaEstrategica(nombre=nombre,
                                       palabras_clave=str(row.get("palabras_clave") or "")))
    df = _leer_csv("divisiones_academicas.csv")
    if df is not None and not df.empty:
        for _, row in df.iterrows():
            nombre = str(row.get("division") or row.get("nombre") or "").strip()
            if nombre and not db.query(DivisionAcademica).filter_by(nombre=nombre).first():
                db.add(DivisionAcademica(nombre=nombre))
    # Destinatarios
    df = _leer_csv("special_recipients.csv")
    if df is not None and not df.empty:
        n = 0
        for _, row in df.iterrows():
            email = str(row.get("email") or row.get("correo") or "").strip().lower()
            if not email or db.query(Destinatario).filter_by(email=email).first():
                continue
            db.add(Destinatario(email=email, nombre=str(row.get("nombre") or ""),
                                area=str(row.get("area") or ""),
                                licenciatura=str(row.get("licenciatura") or row.get("perfil") or row.get("carrera") or ""),
                                activo=True,
                                consentimiento=True))
            n += 1
        resumen["special_recipients.csv"] = n
    # Descripciones manuales (CSV y TXT)
    df = _leer_csv("descripciones_manuales.csv")
    if df is not None and not df.empty:
        for _, row in df.iterrows():
            link = str(row.get("link") or "").strip()
            desc = str(row.get("descripcion") or "").strip()
            if link and desc and not db.query(DescripcionManual).filter_by(link=link).first():
                db.add(DescripcionManual(link=link, descripcion=desc))
    txt = LEGACY / "descripciones_manuales.txt"
    if txt.exists():
        for linea in txt.read_text(encoding="utf-8").splitlines():
            link, sep, desc = linea.partition("\t")
            if sep and link.strip() and desc.strip():
                if not db.query(DescripcionManual).filter_by(link=link.strip()).first():
                    db.add(DescripcionManual(link=link.strip(), descripcion=desc.strip()))
    else:
        print("  - descripciones_manuales.txt: no existe, se omite")
    # YAML: tarjetas y recursos
    for nombre, modelo, campo_titulo in [
            ("editorial_cards.yaml", TarjetaEditorial, "titulo"),
            ("recursos.yaml", Recurso, "titulo")]:
        data = _leer_yaml(nombre) or {}
        items = data if isinstance(data, list) else data.get("items", []) or data.get("tarjetas", []) or []
        for it in items if isinstance(items, list) else []:
            titulo = str(it.get("titulo") or it.get("title") or "").strip()
            if not titulo:
                continue
            if modelo is TarjetaEditorial:
                if not db.query(TarjetaEditorial).filter_by(titulo=titulo).first():
                    db.add(TarjetaEditorial(titulo=titulo, contenido=str(it.get("contenido") or it.get("texto") or "")))
            else:
                if not db.query(Recurso).filter_by(titulo=titulo).first():
                    db.add(Recurso(titulo=titulo, url=str(it.get("url") or it.get("link") or ""),
                                   descripcion=str(it.get("descripcion") or "")))
    # admin_users.yaml: solo se migran USUARIOS, nunca contraseñas en texto
    # plano. Si el YAML trae contraseñas, se IGNORAN y se pide restablecer.
    data = _leer_yaml("admin_users.yaml") or {}
    if data:
        usuarios = data if isinstance(data, list) else data.get("usuarios", []) or data.get("users", []) or []
        for it in usuarios if isinstance(usuarios, list) else []:
            print(f"  ! admin_users.yaml: usuario {it.get('username') or it.get('usuario')} "
                  "migrado SIN contraseña (restablecer en el panel).")
    db.commit()
    print("Migración terminada:", resumen or "sin archivos legacy (nada que migrar)")
    return resumen


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default=None)
    args = ap.parse_args()
    migrate(args.db)
