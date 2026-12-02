"""Reinicio del sistema — SOLO ADMIN. Vacía todo el contenido
guardado (convocatorias, destinatarios, avisos, campañas, envíos,
descripciones manuales, tarjetas, recursos, trabajos de scraping
y sugerencias) para empezar de cero.

NO toca: usuarios ni contraseñas, catálogos (áreas y divisiones),
auditoría (el reinicio queda registrado ahí) ni .env (clave de
Brevo, remitente, correo de contacto). Con el respaldo activado,
antes de borrar guarda un CSV por tabla en data/respaldo-AAAAMMDD-HHMMSS.

Ojo: el dashboard público lee los CSV exportados, así que tras el
reinicio hay que pulsar «Publicar en el dashboard público» en
Vista previa y hacer git push para que el dashboard quede vacío.
"""
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import streamlit as st

from src.db import auditar, reiniciar_sistema, session as new_session
from src.ui_theme import aplicar_tema
from src.ui_auth import require_admin, require_login

st.set_page_config(page_title="Reinicio del sistema", layout="wide")
aplicar_tema()
usuario, rol = require_login()
require_admin(rol)
st.title("Reinicio del sistema (solo admin)")

db = new_session()
st.warning("Esto borra DEFINITIVAMENTE todo el contenido guardado. "
           "No se puede deshacer (salvo con el respaldo).")
st.write("**Se elimina:** convocatorias (todas), destinatarios, avisos, "
         "campañas, envíos, descripciones manuales, tarjetas, recursos, "
         "trabajos de scraping y sugerencias. También se borran los "
         "archivos derivados: data/aprobadas.csv, data/historial.csv, "
         "data/avisos.csv y data/email_preview.html.")
st.write("**No se toca:** usuarios ni contraseñas, catálogos (áreas y "
         "divisiones), auditoría, ni el archivo .env (Brevo, remitente, "
         "correo de contacto).")

respaldo = st.checkbox("Guardar respaldo antes de limpiar "
                       "(un CSV por tabla en data/respaldo-...)", value=True)

if st.session_state.get("confirmar_reinicio"):
    st.error("¿Seguro? Vas a vaciar todo el contenido del sistema.")
    col_si, col_no = st.columns(2)
    if col_si.button("Sí, reiniciar el sistema"):
        carpeta = None
        if respaldo:
            marca = datetime.now().strftime("%Y%m%d-%H%M%S")
            carpeta = Path("data") / f"respaldo-{marca}"
        resultado = reiniciar_sistema(db, usuario, respaldo_dir=carpeta)
        for nombre in ("aprobadas.csv", "historial.csv", "avisos.csv",
                       "email_preview.html"):
            ruta = Path("data") / nombre
            if ruta.exists():
                ruta.unlink()
        st.session_state.pop("confirmar_reinicio", None)
        eliminadas = ", ".join(
            f"{k}: {v}" for k, v in resultado["eliminadas"].items() if v)
        st.success(f"Sistema reiniciado. Eliminadas — {eliminadas or 'nada'}.")
        if resultado["respaldo"]:
            st.info(f"Respaldo guardado en {resultado['respaldo']}.")
        st.info("Para que el dashboard público quede vacío, pulsa "
                "«Publicar en el dashboard público» en Vista previa y "
                "haz git push de los CSV.")
        st.rerun()
    if col_no.button("Cancelar"):
        st.session_state.pop("confirmar_reinicio", None)
        st.rerun()
elif st.button("Reiniciar el sistema (borrar todo lo guardado)"):
    st.session_state["confirmar_reinicio"] = True
    st.rerun()
db.close()
