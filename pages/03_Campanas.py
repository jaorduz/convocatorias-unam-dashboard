"""Campañas — SOLO ADMIN. Aprobar, envío de prueba, envío real con Brevo.
Dry-run por defecto y sin BREVO_API_KEY no se envía nada.
En prueba, solo a TEST_RECIPIENTS (lista pequeña), NUNCA a los 1,100."""
import sys
import threading
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import streamlit as st

import config
from src.db import auditar, session as new_session
from src.emailer import enviar_campana
from src.models import Aviso, Campana, Convocatoria, Destinatario, Envio
from src.render import formatear_fecha_es, render_boletin
from src.ui_theme import aplicar_tema
from src.ui_auth import require_admin, require_login

st.set_page_config(page_title="Campañas", layout="wide")
aplicar_tema()
usuario, rol = require_login()
require_admin(rol)
st.title("Campañas (solo admin)")

db = new_session()
convs = (db.query(Convocatoria)
         .filter(Convocatoria.estado.in_(["aprobada", "en_boletin"])).all())
avisos = (db.query(Aviso).filter_by(activo=True)
          .order_by(Aviso.fecha_cierre, Aviso.id).all())
st.write(f"Convocatorias listas para el boletín: **{len(convs)}**")
fecha = st.text_input("Fecha del boletín (es-MX)",
                      value=formatear_fecha_es(datetime.now()))
nombre = st.text_input("Nombre de la campaña", value=f"Boletín {fecha}")
navidad = st.checkbox("Incluir mensaje navideño (solo este boletín)",
                      value=True)

if st.button("Crear campaña en borrador y generar vista previa"):
    camp = Campana(nombre=nombre, fecha_boletin=fecha, estado="borrador")
    db.add(camp)
    db.commit()
    html_text = render_boletin(convs, fecha_boletin=fecha, limite_por_seccion=4, avisos=avisos, navidad=navidad)
    Path("data/email_preview.html").write_text(html_text, encoding="utf-8")
    camp.html_path = "data/email_preview.html"
    db.commit()
    auditar(db, usuario, "crear_campana", f"campaña #{camp.id} {nombre}")
    st.success(f"Campaña #{camp.id} creada. Vista previa en data/email_preview.html")

campanas = db.query(Campana).order_by(Campana.id.desc()).all()
for camp in campanas:
    with st.expander(f"#{camp.id} — {camp.nombre} ({camp.estado})"):
        # La fecha del correo es la del campo de arriba: si se cambia
        # después de crear la campaña, la campaña en borrador/aprobada
        # la sigue (así el asunto y el cuerpo llevan la misma fecha).
        # Una campaña ya enviada conserva su fecha (histórico).
        fecha_camp = fecha
        if camp.estado == "enviada":
            fecha_camp = camp.fecha_boletin or fecha
        elif camp.fecha_boletin != fecha:
            camp.fecha_boletin = fecha
            db.commit()
        html_text = render_boletin(convs, fecha_boletin=fecha_camp, limite_por_seccion=4, avisos=avisos, navidad=navidad)
        col1, col2, col3 = st.columns(3)
        if col1.button("Dry-run (no envía)", key=f"dry{camp.id}"):
            dest = db.query(Destinatario).filter_by(
                activo=True, dado_de_baja=False, seleccionado=True).all()
            # En dry-run se registra 1 envío simulado por destinatario
            # activo y seleccionado; con lista vacía, se simula a la
            # lista de prueba.
            if not dest:
                st.info("Sin destinatarios activos en BD: dry-run con lista de prueba.")
                from src.models import Destinatario as D
                dest = [D(email=e, nombre="Prueba") for e in (config.TEST_RECIPIENTS or ["prueba@example.com"])]
            r = enviar_campana(db, camp, html_text, dest, dry_run=True,
                         render_para=lambda d: render_boletin(convs, fecha_boletin=fecha, destinatario=d, limite_por_seccion=4, avisos=avisos, navidad=navidad))
            auditar(db, usuario, "dry_run", f"campaña #{camp.id}: {r}")
            st.success(f"Dry-run OK: {r}")
        if col2.button("Enviar prueba (TEST_RECIPIENTS)", key=f"test{camp.id}"):
            if not config.BREVO_API_KEY:
                st.error("Sin BREVO_API_KEY: no hay envío real. Configura .env.")
            elif not config.TEST_RECIPIENTS:
                st.error("TEST_RECIPIENTS vacío en .env. No se envía a la lista real.")
            else:
                from src.models import Destinatario as D
                dest = [D(email=e, nombre="Prueba") for e in config.TEST_RECIPIENTS]
                r = enviar_campana(db, camp, html_text, dest, dry_run=False, confirmar=True,
                         render_para=lambda d: render_boletin(convs, fecha_boletin=fecha, destinatario=d, limite_por_seccion=4, avisos=avisos, navidad=navidad))
                camp.estado = "aprobada"
                db.commit()
                auditar(db, usuario, "envio_prueba", f"campaña #{camp.id}: {r}")
                st.success(f"Envío de prueba: {r}")
        if col3.button("ENVIAR A LISTA REAL (confirmar)", key=f"real{camp.id}"):
            st.warning("Esto envía a todos los destinatarios activos y "
                       "seleccionados. "
                       "Confirma en el checkbox de abajo y vuelve a pulsar.")
        confirmar_real = st.checkbox("Confirmo el envío a la lista real", key=f"conf{camp.id}")
        if confirmar_real and st.button("Sí, enviar ahora", key=f"si{camp.id}"):
            if not config.BREVO_API_KEY:
                st.error("Sin BREVO_API_KEY: no hay envío real.")
            else:
                dest = db.query(Destinatario).filter_by(
                    activo=True, dado_de_baja=False, seleccionado=True).all()
                if len(dest) > 300:
                    st.warning("Brevo gratis: 300/día. Esta lista supera el límite; "
                               "el envío se hará en lotes y puede quedar incompleto. "
                               "Usa SES o un plan de pago para 1,100 el mismo día.")
                r = enviar_campana(db, camp, html_text, dest, dry_run=False, confirmar=True,
                         render_para=lambda d: render_boletin(convs, fecha_boletin=fecha, destinatario=d, limite_por_seccion=4, avisos=avisos, navidad=navidad))
                camp.estado = "enviada"
                db.commit()
                for c in convs:
                    c.estado = "enviada"
                db.commit()
                auditar(db, usuario, "envio_real", f"campaña #{camp.id}: {r}")
                st.success(f"Envío real: {r}")
        envios = db.query(Envio).filter_by(campana_id=camp.id).all()
        if envios:
            st.write(f"Envíos registrados: {len(envios)}")
            st.dataframe([{"email": e.email, "estado": e.estado, "error": e.error} for e in envios])
db.close()
