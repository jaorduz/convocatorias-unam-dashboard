"""Vista previa del boletín con la plantilla real."""
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import streamlit as st

import config
from src.db import auditar, session as new_session
from src.models import Aviso, Convocatoria, Destinatario, normalizar_seccion
from src.render import check_no_placeholders, formatear_fecha_es, render_boletin
from src.ui_theme import aplicar_tema
from src.ui_auth import require_login

st.set_page_config(page_title="Vista previa", layout="wide")
aplicar_tema()
usuario, rol = require_login()
st.title("Vista previa del boletín")
st.caption("El correo tal como se envía: 4 por sección + hasta 4 de "
           "Para ti. Abajo editas la descripción de esas tarjetas.")

db = new_session()
convs = (db.query(Convocatoria)
         .filter(Convocatoria.estado.in_(["aprobada", "en_boletin"]))
         .order_by(Convocatoria.id).all())
avisos = (db.query(Aviso).filter_by(activo=True)
          .order_by(Aviso.fecha_cierre, Aviso.id).all())
dests = db.query(Destinatario).order_by(Destinatario.email).all()
# Aprobadas con sección desconocida: el correo solo tiene 4
# secciones y las demás no salen (antes, en silencio). Se avisa
# aquí para que se corrija en Revisión al aprobar.
_SECCIONES = ("México", "Internacionales", "Investigadores senior", "Avisos")
_desconocidas = [c for c in convs if normalizar_seccion(c.seccion) not in _SECCIONES]
if _desconocidas:
    _lista = ", ".join(f"#{c.id} {c.titulo[:40]} [{c.seccion}]" for c in _desconocidas[:5])
    if len(_desconocidas) > 5:
        _lista += "…"
    st.warning(f"Hay {len(_desconocidas)} aprobada(s) con sección desconocida "
               f"(no salen en el correo): {_lista} Corrige la sección en Revisión.")
fecha = st.text_input("Fecha del boletín (es-MX)",
                      value=formatear_fecha_es(datetime.now()))
st.caption(f"Contacto del boletín: {config.CONTACTO_REUNION_EMAIL or 'sin configurar en .env'} "
           "(se muestra como «Boletín UIM» en el correo; si cambias el "
           ".env, reinicia Streamlit para que se aplique.)")
if not config.SUGERENCIAS_FORM_URL:
    st.caption("Falta SUGERENCIAS_FORM_URL en .env: la sección "
               "«¿Tienes una convocatoria nueva?» no sale en el correo.")
opciones = ["(boletín general, sin Para ti)"] + [
    f"{d.email} — {d.licenciatura or d.area or 'sin perfil'}" for d in dests]
elegido = st.selectbox("Vista previa personalizada para", opciones)
destinatario = dests[opciones.index(elegido) - 1] if elegido != opciones[0] else None
navidad = st.checkbox("Incluir mensaje navideño (solo este boletín)",
                      value=True)
# La vista previa muestra el correo tal como se envía (4 por
# sección); la casilla solo sirve para ver todas las aprobadas.
ver_todas = st.checkbox("Ver todas las aprobadas en la vista previa (sin límite de 4)",
                        value=False)
limite = None if ver_todas else 4
html_text = render_boletin(convs, fecha_boletin=fecha, destinatario=destinatario, avisos=avisos, navidad=navidad, limite_por_seccion=limite)
faltantes = check_no_placeholders(html_text)
if faltantes:
    st.error(f"Placeholders sin sustituir: {faltantes}")
else:
    st.success(f"Vista previa OK: {len(convs)} convocatorias, sin placeholders.")
st.components.v1.html(html_text, height=900, scrolling=True)
st.download_button("Descargar HTML", html_text, "email_preview.html", "text/html")

# Descripción de las tarjetas que salen en el correo: las 4
# primeras aprobadas por sección (por id, el mismo orden del
# correo). Es el mismo editor que en Revisión, aquí mismo para
# no salir de la vista previa.
_por_seccion = {}
for _c in convs:
    _por_seccion.setdefault(_c.seccion, []).append(_c)
en_correo = [_c for _items in _por_seccion.values() for _c in _items[:4]]
if en_correo:
    st.subheader("Descripciones de las tarjetas del correo")
    st.caption("Solo las 4 por sección que salen en el correo "
               "(las mismas de la vista previa de arriba).")
    for c in en_correo:
        with st.expander(f"#{c.id} — {c.titulo} [{c.seccion}]"):
            st.write(f"**Fuente:** {c.fuente} · **URL:** {c.url}")
            nueva_desc = st.text_area("Descripción",
                                      value=c.descripcion or "",
                                      key=f"desc_vp{c.id}")
            if st.button("Guardar descripción", key=f"gv{c.id}"):
                c.descripcion = nueva_desc.strip()
                db.commit()
                auditar(db, usuario, "editar_descripcion",
                        f"convocatoria #{c.id} (Vista previa)")
                st.success("Descripción guardada.")
                st.rerun()

# Publicar en el dashboard público: aprobar en Revisión no basta, el
# dashboard lee data/aprobadas.csv y ese archivo hay que regenerarlo.
if st.button("Publicar en el dashboard público"):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
    import exportar_publico
    n_convs, n_avisos, n_hist = exportar_publico.main()
    st.success(f"Publicadas {n_convs} convocatorias aprobadas y {n_avisos} avisos "
               f"en el dashboard; el historial lleva {n_hist} (publicadas y "
               "descartadas). Si el dashboard vive en Streamlit Cloud, "
               "haz git push de data/aprobadas.csv, data/historial.csv y "
               "data/avisos.csv para que se actualice.")
db.close()
