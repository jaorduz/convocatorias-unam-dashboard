"""Avisos editoriales: crear, editar, activar/desactivar y eliminar.

Los avisos son contenido aparte de las convocatorias (no vienen del
scraper): los escribe el admin y se publican en el dashboard público
y en el correo. La imagen es solo por URL pública (https://...):
en el correo una imagen subida al servidor local no se ve, porque
el correo se lee fuera de la computadora del admin.
"""
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import streamlit as st

from src.db import auditar, session as new_session
from src.models import Auditoria, Aviso, extraer_url_imagen
from src.ui_theme import aplicar_tema
from src.ui_auth import require_login

st.set_page_config(page_title="Avisos", layout="wide")
aplicar_tema()
usuario, rol = require_login()
st.title("Avisos")
st.caption("Avisos editoriales para el dashboard y el correo. La imagen debe ser "
           "una URL pública (https://...): una imagen local no se ve en el correo. "
           "Pega la URL directa de la imagen (que termine en .jpg/.png); si pegas "
           "el enlace de la página visor de imagetourls, se convierte solo a la "
           "imagen directa.")

db = new_session()

st.subheader("Nuevo aviso")
with st.form("nuevo_aviso"):
    titulo = st.text_input("Título *")
    descripcion = st.text_area("Descripción")
    imagen_url = st.text_input("Imagen (URL pública, opcional)", placeholder="https://...")
    fecha_cierre = st.date_input("Fecha de cierre (opcional, vacía = sin fecha)", value=None)
    activo = st.checkbox("Activo (se publica)", value=True)
    crear = st.form_submit_button("Crear aviso")
if crear:
    if not titulo.strip():
        st.error("El título es obligatorio.")
    elif imagen_url.strip() and not imagen_url.strip().startswith(("http://", "https://")):
        st.error("La imagen debe ser una URL que empiece con http:// o https://.")
    else:
        # Si pegó la página visor de imagetourls, se guarda la
        # imagen directa (la página es HTML y en el correo saldría rota).
        imagen_directa = extraer_url_imagen(imagen_url)
        db.add(Aviso(titulo=titulo.strip(), descripcion=descripcion.strip(),
                     imagen_url=imagen_directa,
                     fecha_cierre=fecha_cierre if fecha_cierre else None,
                     activo=activo))
        db.commit()
        auditar(db, usuario, "crear_aviso", titulo.strip())
        if imagen_directa != imagen_url.strip():
            st.info(f"La URL era la página del visor; se guardó la imagen directa: {imagen_directa}")
        st.success("Aviso creado.")
        st.rerun()

avisos = db.query(Aviso).order_by(Aviso.id.desc()).all()
st.write(f"Total: **{len(avisos)}** · Activos: **{sum(1 for a in avisos if a.activo)}**")
st.dataframe([{"id": a.id, "título": a.titulo,
               "fecha_cierre": str(a.fecha_cierre) if a.fecha_cierre else "",
               "imagen": "sí" if a.imagen_url else "no",
               "activo": a.activo} for a in avisos])

st.subheader("Editar aviso")
if avisos:
    elegido = st.selectbox("Aviso", [f"#{a.id} — {a.titulo}" for a in avisos])
    aviso = avisos[[f"#{a.id} — {a.titulo}" for a in avisos].index(elegido)]
    # Vista previa de la imagen guardada: si sale rota, la URL es
    # la página del visor y no la imagen directa.
    if aviso.imagen_url:
        st.caption("Imagen actual:")
        try:
            st.image(aviso.imagen_url, caption=aviso.imagen_url)
        except Exception:
            st.warning("La imagen actual no se pudo cargar: revisa que la URL "
                       "sea la imagen directa (que termine en .jpg/.png), no la "
                       "página del visor.")
    with st.form("editar_aviso"):
        titulo_e = st.text_input("Título *", value=aviso.titulo)
        descripcion_e = st.text_area("Descripción", value=aviso.descripcion or "")
        imagen_e = st.text_input("Imagen (URL pública, opcional)", value=aviso.imagen_url or "")
        fecha_e = st.date_input("Fecha de cierre (opcional)", value=aviso.fecha_cierre)
        activo_e = st.checkbox("Activo (se publica)", value=aviso.activo)
        guardar = st.form_submit_button("Guardar cambios")
    if guardar:
        if not titulo_e.strip():
            st.error("El título es obligatorio.")
        elif imagen_e.strip() and not imagen_e.strip().startswith(("http://", "https://")):
            st.error("La imagen debe ser una URL que empiece con http:// o https://.")
        else:
            aviso.titulo = titulo_e.strip()
            aviso.descripcion = descripcion_e.strip()
            aviso.imagen_url = extraer_url_imagen(imagen_e)
            aviso.fecha_cierre = fecha_e if fecha_e else None
            aviso.activo = activo_e
            db.commit()
            auditar(db, usuario, "editar_aviso", f"aviso #{aviso.id} {aviso.titulo}")
            if aviso.imagen_url != imagen_e.strip():
                st.info(f"La URL era la página del visor; se guardó la imagen directa: {aviso.imagen_url}")
            st.success("Aviso guardado.")
            st.rerun()
    col1, col2 = st.columns(2)
    if col1.button("Activar / desactivar"):
        aviso.activo = not aviso.activo
        db.commit()
        auditar(db, usuario, "activar_aviso" if aviso.activo else "desactivar_aviso",
                f"aviso #{aviso.id}")
        st.success(f"Aviso {'activado' if aviso.activo else 'desactivado'}.")
        st.rerun()
    confirmar_eliminar = col2.checkbox("Confirmo eliminar este aviso")
    if confirmar_eliminar and col2.button("Eliminar aviso"):
        db.delete(aviso)
        db.commit()
        auditar(db, usuario, "eliminar_aviso", f"aviso #{aviso.id}")
        st.success("Aviso eliminado.")
        st.rerun()
    # Desactivar todos: quita todos los avisos del correo y del
    # dashboard de un golpe (el botón de arriba es solo para uno).
    st.subheader("Desactivar todos los avisos")
    st.caption("Los avisos desactivados no salen en el correo ni en el "
               "dashboard. En el dashboard se refleja al volver a publicar "
               "(\"Publicar en el dashboard público\" en Vista previa).")
    if st.checkbox("Confirmo desactivar todos los avisos"):
        if st.button("Desactivar todos"):
            n = db.query(Aviso).filter_by(activo=True).update({Aviso.activo: False})
            db.commit()
            auditar(db, usuario, "desactivar_todos_avisos", f"{n} avisos")
            st.success(f"{n} avisos desactivados.")
            st.rerun()

st.subheader("Historial de avisos")
st.caption("Quién creó, editó, activó, desactivó o eliminó cada aviso "
           "(también quedan los eliminados). Lo más reciente primero.")
historial = (db.query(Auditoria)
             .filter(Auditoria.accion.like("%aviso%"))
             .order_by(Auditoria.fecha.desc(), Auditoria.id.desc())
             .limit(50).all())
st.dataframe([{"fecha": str(a.fecha)[:19] if a.fecha else "",
               "usuario": a.usuario, "acción": a.accion,
               "detalle": a.detalle} for a in historial])
db.close()
