"""Sugerencias de convocatorias: las que propone la gente desde el
formulario público (Google Form) o las que registra el equipo a mano.
Aquí se aprueban o se descartan: al aprobar se crea el Aviso con
sus datos (título, descripción, imagen, fecha de cierre), que se
publica en la sección Avisos del correo y del dashboard y se puede
activar/desactivar y editar en la página Avisos; al descartar queda
registrada para no volver a importarla. Las ya aprobadas antes de
este cambio se convierten a Avisos con "Pasar a Avisos".

El Form público (Google Forms) debe tener estas 7 preguntas, en
este orden y con estos nombres exactos:
    1. Nombre de la persona
    2. Correo
    3. Nombre de la convocatoria
    4. Descripción
    5. Fecha de cierre
    6. Imagen (URL)
    7. URL de la convocatoria original
Sus respuestas caen en una hoja de cálculo; esa hoja se publica
como CSV y su enlace va en .env como SUGERENCIAS_SHEET_CSV_URL.
El botón "Importar respuestas del Form" lee ese CSV.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import streamlit as st

import config
from src.db import auditar, session as new_session
from src.models import Aviso, Sugerencia, extraer_url_imagen
from src.sugerencias_io import (
    aprobar_sugerencia, crear_sugerencia, descartar_sugerencia,
    importar_sugerencias_sheet, pasar_sugerencia_a_aviso,
)
from src.ui_theme import aplicar_tema
from src.ui_auth import require_login

st.set_page_config(page_title="Sugerencias", layout="wide")
aplicar_tema()
usuario, rol = require_login()
st.title("Sugerencias de convocatorias")

db = new_session()

st.subheader("Registrar una sugerencia a mano")
with st.form("nueva_sugerencia"):
    nombre_persona = st.text_input("Nombre de la persona")
    correo_persona = st.text_input("Correo")
    titulo = st.text_input("Nombre de la convocatoria")
    descripcion = st.text_area("Descripción")
    fecha_cierre = st.date_input("Fecha de cierre", value=None)
    imagen_url = st.text_input("Imagen (URL, opcional)",
                               placeholder="https://...")
    url = st.text_input("URL de la convocatoria original",
                        placeholder="https://...")
    guardar = st.form_submit_button("Guardar sugerencia")
if guardar:
    if not titulo.strip() or not url.strip():
        st.error("Faltan el nombre de la convocatoria y su URL.")
    else:
        sug = crear_sugerencia(db, nombre_persona, correo_persona, titulo,
                               descripcion, fecha_cierre,
                               extraer_url_imagen(imagen_url), url)
        auditar(db, usuario, "crear_sugerencia", f"sugerencia #{sug.id}")
        st.success(f"Sugerencia #{sug.id} guardada como pendiente.")
        st.rerun()

st.subheader("Importar respuestas del Form público")
if not config.SUGERENCIAS_SHEET_CSV_URL:
    st.info("Falta SUGERENCIAS_SHEET_CSV_URL en .env: ahí va el ID de "
            "la hoja, su enlace, o el enlace CSV publicado de la hoja "
            "de respuestas del Google Form. Mientras tanto, registra "
            "las sugerencias a mano arriba.")
elif st.button("Importar respuestas del Form"):
    try:
        resumen = importar_sugerencias_sheet(
            db, config.SUGERENCIAS_SHEET_CSV_URL)
        auditar(db, usuario, "importar_sugerencias", str(resumen))
        st.success(f"Importadas: {resumen['nuevas']} nuevas, "
                   f"{resumen['ya_existian']} ya existían, "
                   f"{resumen['sin_url']} sin URL (no se importaron).")
        st.rerun()
    except Exception as exc:  # noqa: BLE001 - el error se muestra al usuario
        st.error(f"No se pudo importar: {exc}")

pendientes = (db.query(Sugerencia).filter_by(estado="pendiente")
              .order_by(Sugerencia.id).all())
# Mensaje tras aprobar (sobrevive al rerun).
if st.session_state.get("msg_aprobacion"):
    _tipo, _texto = st.session_state.pop("msg_aprobacion")
    (st.success if _tipo == "ok" else st.warning)(_texto)

st.subheader(f"Pendientes de aprobar: {len(pendientes)}")
for sug in pendientes:
    with st.expander(f"#{sug.id} — {sug.titulo} (de {sug.nombre_persona or 'sin nombre'})"):
        st.write(f"**Correo:** {sug.correo_persona or '—'}")
        st.write(f"**URL:** {sug.url}")
        if sug.fecha_cierre:
            st.write(f"**Fecha de cierre:** {sug.fecha_cierre}")
        if sug.descripcion:
            st.write(f"**Descripción:** {sug.descripcion}")
        if (sug.imagen_url or "").startswith(("http://", "https://")):
            st.image(sug.imagen_url, caption="Imagen de la sugerencia")
        col_a, col_b = st.columns(2)
        if col_a.button("Aprobar", key=f"ap{sug.id}"):
            aviso = aprobar_sugerencia(db, usuario, sug)
            st.session_state["msg_aprobacion"] = (
                "ok",
                f"Aprobada: aviso #{aviso.id}. Se activa/desactiva y edita en Avisos.")
            st.rerun()
        if col_b.button("Descartar", key=f"de{sug.id}"):
            descartar_sugerencia(db, usuario, sug)
            st.success("Descartada.")
            st.rerun()

n_aprobadas = db.query(Sugerencia).filter_by(estado="aprobada").count()
n_descartadas = db.query(Sugerencia).filter_by(estado="descartada").count()
st.write(f"Resueltas: **{n_aprobadas}** aprobadas · "
         f"**{n_descartadas}** descartadas.")

# Aprobadas: las que se aprobaron antes de que la aprobación creara
# el Aviso (antes creaba la Convocatoria) aún no tienen Aviso: se
# convierten aquí. Las nuevas aprobaciones ya crean el Aviso solas.
aprobadas = (db.query(Sugerencia).filter_by(estado="aprobada")
             .order_by(Sugerencia.id).all())
if aprobadas:
    st.subheader(f"Aprobadas: {len(aprobadas)}")
    for sug in aprobadas:
        aviso = (db.query(Aviso).filter_by(id=sug.aviso_id).first()
                 if sug.aviso_id else None)
        if aviso is not None:
            st.write(f"#{sug.id} — {sug.titulo} → "
                     f"aviso #{aviso.id} "
                     f"({'activo' if aviso.activo else 'desactivado'}).")
        else:
            col_t, col_b = st.columns([4, 1])
            col_t.write(f"#{sug.id} — {sug.titulo} (sin Aviso todavía).")
            if col_b.button("Pasar a Avisos", key=f"pa{sug.id}"):
                aviso = pasar_sugerencia_a_aviso(db, usuario, sug)
                st.success(f"Aviso #{aviso.id} creado. Se edita en Avisos.")
                st.rerun()
    _sin_aviso = [s for s in aprobadas
                  if not (s.aviso_id and db.query(Aviso)
                          .filter_by(id=s.aviso_id).first())]
    if _sin_aviso:
        if st.checkbox("Confirmo pasar todas las aprobadas sin Aviso a Avisos"):
            if st.button("Pasar todas a Avisos"):
                for sug in _sin_aviso:
                    pasar_sugerencia_a_aviso(db, usuario, sug)
                st.success(f"{len(_sin_aviso)} avisos creados.")
                st.rerun()
db.close()
