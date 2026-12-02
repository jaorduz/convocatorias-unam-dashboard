"""Destinatarios: importar CSV, ver lista, historial por persona,
cambiar selected, dar de baja, dar de alta y exportar.

Formato del CSV (internos y externos, mismas columnas):
    role, gender, firstName, lastName, email, emailStatus, selected, notes
- emailStatus NO se usa: el estado de envío vive en envios.
- selected: True = recibe el boletín; vacío = True.
- role en externos viene vacío y se deja vacío.
- El email es único: importar de nuevo actualiza, no duplica.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd
import streamlit as st

from src.db import auditar, session as new_session
from src.destinatarios_io import (
    exportar_destinatarios, historial_destinatario,
    importar_destinatarios,
)
from src.models import Destinatario
from src.ui_theme import aplicar_tema
from src.ui_auth import require_login

st.set_page_config(page_title="Destinatarios", layout="wide")
aplicar_tema()
usuario, rol = require_login()
st.title("Destinatarios")

db = new_session()

st.subheader("Importar CSV")
st.caption("Mismas columnas en los dos archivos: role, gender, firstName, "
           "lastName, email, emailStatus, selected, notes. emailStatus se "
           "ignora: el estado de envío se consulta en el historial de abajo.")


def _importar(archivo, etiqueta):
    """Importa un CSV y muestra su resumen. Devuelve el resumen o None."""
    try:
        df = pd.read_csv(archivo, dtype=str, keep_default_na=False,
                         encoding="utf-8-sig")
    except Exception as exc:  # noqa: BLE001 - el error se muestra al usuario
        st.error(f"{etiqueta}: no se pudo leer el CSV ({exc}).")
        return None
    # Aviso por si se subió el archivo en el campo equivocado: los
    # externos llevan role vacío y los internos lo traen lleno.
    roles = [str(r).strip() for r in df.get("role", [])]
    if etiqueta == "Externos" and any(roles):
        st.warning(f"Externos: este archivo trae role lleno en "
                   f"{sum(1 for r in roles if r)} fila(s). "
                   "¿No es el de internos?")
    if etiqueta == "Internos" and roles and not any(roles):
        st.warning("Internos: este archivo trae role vacío en todas las "
                   "filas. ¿No es el de externos?")
    try:
        resumen = importar_destinatarios(db, df)
    except ValueError as exc:
        st.error(f"{etiqueta}: {exc}")
        return None
    auditar(db, usuario, "importar_destinatarios",
            f"{etiqueta}: {resumen}")
    st.success(f"{etiqueta}: {resumen['nuevos']} nuevos, "
               f"{resumen['actualizados']} actualizados, "
               f"{resumen['sin_email']} sin email válido, "
               f"{resumen['seleccionados_no']} con selected=no, "
               f"{resumen['seleccionados_vacios']} con selected vacío "
               f"(quedaron en sí).")
    return resumen


col_int, col_ext = st.columns(2)
with col_int:
    st.write("**Internos (FES Acatlán)**")
    archivo_int = st.file_uploader("CSV de internos", type=["csv"],
                                   key="csv_internos")
    if archivo_int is not None:
        _importar(archivo_int, "Internos")
with col_ext:
    st.write("**Externos (fuera de FES)**")
    archivo_ext = st.file_uploader("CSV de externos", type=["csv"],
                                   key="csv_externos")
    if archivo_ext is not None:
        _importar(archivo_ext, "Externos")

dest = db.query(Destinatario).order_by(Destinatario.email).all()
n_reciben = sum(1 for d in dest
                if d.activo and not d.dado_de_baja and d.seleccionado)
st.write(f"Total: **{len(dest)}** · Reciben el boletín: **{n_reciben}** "
         f"(activos, sin baja y con selected=sí)")
st.dataframe([{"email": d.email, "nombre": d.nombre, "rol": d.rol or "",
               "genero": d.genero or "", "area": d.area,
               "licenciatura": d.licenciatura,
               "selected": bool(d.seleccionado),
               "activo": d.activo, "baja": d.dado_de_baja,
               "notas": d.notas or ""} for d in dest])

st.subheader("Historial de envíos por destinatario")
email_hist = st.text_input("Email para ver su historial")
if st.button("Ver historial") and email_hist:
    hist = historial_destinatario(db, email_hist)
    if not hist:
        st.info("Sin envíos registrados para ese email. El historial "
                "empieza con el primer envío desde v2.")
    else:
        st.dataframe(hist)

st.subheader("Cambiar selected (¿recibe el boletín?)")
email_sel = st.text_input("Email para cambiar selected")
sel_nuevo = st.checkbox("Recibe el boletín (selected=sí)", value=True,
                        key="sel_nuevo")
if st.button("Guardar selected") and email_sel:
    d = db.query(Destinatario).filter_by(email=email_sel.strip().lower()).first()
    if d:
        d.seleccionado = bool(sel_nuevo)
        db.commit()
        auditar(db, usuario, "cambiar_selected",
                f"{email_sel}: seleccionado={sel_nuevo}")
        st.success("Selected guardado.")
    else:
        st.error("Email no encontrado.")

st.subheader("Editar perfil (licenciatura)")
email_editar = st.text_input("Email del destinatario")
lic_nueva = st.text_input("Licenciatura / perfil (p. ej. Derecho, Ciencia de Datos)")
if st.button("Guardar perfil") and email_editar and lic_nueva:
    d = db.query(Destinatario).filter_by(email=email_editar.strip().lower()).first()
    if d:
        d.licenciatura = lic_nueva.strip()
        db.commit()
        auditar(db, usuario, "editar_perfil", f"{email_editar}: {lic_nueva}")
        st.success("Perfil guardado.")
    else:
        st.error("Email no encontrado.")

email_baja = st.text_input("Dar de baja (email)")
if st.button("Dar de baja") and email_baja:
    d = db.query(Destinatario).filter_by(email=email_baja.strip().lower()).first()
    if d:
        d.dado_de_baja = True
        d.activo = False
        db.commit()
        auditar(db, usuario, "baja", email_baja)
        st.success("Dado de baja.")
    else:
        st.error("Email no encontrado.")

# Dar de alta: revierte una baja (activo=True, dado_de_baja=False).
# El alta solo lo devuelve a la lista de envío si también tiene
# selected=sí; si tiene selected=no, hay que cambiarlo en la
# sección "Cambiar selected" de arriba.
email_alta = st.text_input("Dar de alta (email)")
st.caption("Para un destinatario que ya estaba dado de baja. "
           "Si además tiene selected=no, no recibe el boletín "
           "hasta cambiarlo en \"Cambiar selected\".")
if st.button("Dar de alta") and email_alta:
    d = db.query(Destinatario).filter_by(email=email_alta.strip().lower()).first()
    if d:
        d.dado_de_baja = False
        d.activo = True
        db.commit()
        auditar(db, usuario, "alta", email_alta)
        st.success("Dado de alta: vuelve a la lista de envío "
                   "(si tiene selected=sí).")
    else:
        st.error("Email no encontrado.")

st.subheader("Exportar lista")
st.caption("Mismas columnas del CSV. emailStatus se deriva del último "
           "envío de cada persona (o 'pendiente' si nunca se le envió).")
df_export = exportar_destinatarios(db)
st.download_button("Descargar destinatarios.csv",
                   df_export.to_csv(index=False, encoding="utf-8-sig"),
                   file_name="destinatarios.csv", mime="text/csv")
db.close()
