"""Revisión: cola detectada/en_revision. Asignar área/división,
confirmar fecha PDF con fragmento, aprobar/descartar. La descripción
solo se edita en las convocatorias que van para el correo: las 4
primeras aprobadas por sección (por id, el mismo orden del correo).
Las aprobadas que quedan fuera de esas 4 no llevan descripción
porque su texto no sale en el correo.
Una fecha PDF incierta NUNCA se auto-publica: queda aquí hasta confirmar."""
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import streamlit as st

from src.db import (auditar, eliminar_aprobadas,
                    eliminar_todas_convocatorias, session as new_session)
from src.models import (AreaEstrategica, Convocatoria, DivisionAcademica,
                        normalizar_seccion)
from src.ui_theme import aplicar_tema
from src.ui_auth import require_login

st.set_page_config(page_title="Revisión", layout="wide")
aplicar_tema()
usuario, rol = require_login()
st.title("Revisión de convocatorias")

db = new_session()
pendientes = (db.query(Convocatoria)
              .filter(Convocatoria.estado.in_(["detectada", "en_revision"]))
              .order_by(Convocatoria.id).all())
st.write(f"Pendientes: **{len(pendientes)}**")
if pendientes:
    con_fecha = [c for c in pendientes if c.fecha_cierre]
    col_a, col_b = st.columns(2)
    if col_a.button(f"Aprobar todas ({len(pendientes)})"):
        for c in pendientes:
            c.estado = "aprobada"
        db.commit()
        auditar(db, usuario, "aprobar_todas", f"{len(pendientes)} convocatorias")
        st.success(f"Aprobadas: {len(pendientes)}.")
        st.rerun()
    if col_b.button(f"Aprobar solo las que tienen fecha ({len(con_fecha)})"):
        for c in con_fecha:
            c.estado = "aprobada"
        db.commit()
        auditar(db, usuario, "aprobar_con_fecha", f"{len(con_fecha)} convocatorias")
        st.success(f"Aprobadas: {len(con_fecha)} con fecha. "
                   f"Quedan pendientes: {len(pendientes) - len(con_fecha)} sin fecha.")
        st.rerun()
    # Limpieza en lote: con el ruido del scraper viejo hay cientos de
    # pendientes; descartar una por una no es viable.
    vencidas = [c for c in pendientes
                if c.fecha_cierre and c.fecha_cierre < date.today()]
    col_c, col_d = st.columns(2)
    if col_c.button(f"Descartar vencidas ({len(vencidas)})"):
        for c in vencidas:
            c.estado = "descartada"
        db.commit()
        auditar(db, usuario, "descartar_vencidas", f"{len(vencidas)} convocatorias")
        st.success(f"Descartadas: {len(vencidas)} vencidas (fecha de cierre anterior a hoy).")
        st.rerun()
    fuentes_pend = sorted({c.fuente for c in pendientes if c.fuente})
    fuente_elegida = col_d.selectbox("Descartar en lote por fuente", ["—"] + fuentes_pend)
    if fuente_elegida != "—":
        n_fuente = sum(1 for c in pendientes if c.fuente == fuente_elegida)
        if col_d.button(f"Descartar las {n_fuente} de {fuente_elegida}"):
            for c in pendientes:
                if c.fuente == fuente_elegida:
                    c.estado = "descartada"
            db.commit()
            auditar(db, usuario, "descartar_fuente", f"{n_fuente} de {fuente_elegida}")
            st.success(f"Descartadas: {n_fuente} de {fuente_elegida}.")
            st.rerun()
if not pendientes:
    st.info("No hay convocatorias pendientes. Las 3 semilla ya están aprobadas; "
            "usa Fuentes para lanzar una corrida de scraping.")
# Eliminar todas las aprobadas: borrado definitivo (sin papelera),
# con confirmación en dos pasos. El primer clic solo arma la
# confirmación; sin el segundo clic no se borra nada. Cubre el mismo
# grupo que exporta el dashboard: 'aprobada' y 'en_boletin'.
aprobadas = (db.query(Convocatoria)
             .filter(Convocatoria.estado.in_(["aprobada", "en_boletin"]))
             .order_by(Convocatoria.id).all())
# Solo las 4 por sección que salen en el correo llevan descripción:
# el correo toma las 4 primeras aprobadas por sección (por id, el
# mismo orden de Vista previa y Campañas). El resto de aprobadas no
# sale en el correo, así que su descripción no se usaría.
_por_seccion = {}
for _c in aprobadas:
    _por_seccion.setdefault(normalizar_seccion(_c.seccion), []).append(_c)
en_correo = {_c.id for _items in _por_seccion.values() for _c in _items[:4]}
if aprobadas:
    st.subheader("Convocatorias aprobadas")
    st.write(f"Aprobadas (incluidas las ya publicadas en boletín): **{len(aprobadas)}**")
    if st.session_state.get("confirmar_eliminar_aprobadas"):
        st.warning(f"Vas a eliminar definitivamente **{len(aprobadas)}** convocatorias "
                   "aprobadas. Esta acción no se puede deshacer. El dashboard público "
                   "solo se actualiza al pulsar «Publicar en el dashboard público» "
                   "en Vista previa.")
        col_si, col_no = st.columns(2)
        if col_si.button(f"Sí, eliminar {len(aprobadas)} aprobadas"):
            n = eliminar_aprobadas(db, usuario)
            st.session_state.pop("confirmar_eliminar_aprobadas", None)
            st.success(f"Eliminadas: {n} convocatorias aprobadas. Recuerda pulsar "
                       "«Publicar en el dashboard público» en Vista previa para "
                       "actualizar el dashboard.")
            st.rerun()
        if col_no.button("Cancelar"):
            st.session_state.pop("confirmar_eliminar_aprobadas", None)
            st.rerun()
    elif st.button(f"Eliminar todas las aprobadas ({len(aprobadas)})"):
        st.session_state["confirmar_eliminar_aprobadas"] = True
        st.rerun()
    # Descripción: solo en las 4 por sección que van para el correo.
    # En las pendientes no se edita (pueden descartarse) y en las
    # aprobadas fuera de esas 4 tampoco (su texto no sale en el correo).
    st.caption("Descripción: solo en las 4 por sección que salen en el "
               "correo. Es el texto que sale en la tarjeta.")
    for c in aprobadas:
        with st.expander(f"#{c.id} — {c.titulo} ({c.estado})"):
            st.write(f"**Fuente:** {c.fuente} · **URL:** {c.url}")
            if c.id not in en_correo:
                st.caption("No sale en el correo (solo van 4 por sección): "
                           "sin descripción.")
                continue
            nueva_desc = st.text_area("Descripción",
                                      value=c.descripcion or "",
                                      key=f"desc_ap{c.id}")
            if st.button("Guardar descripción", key=f"gd{c.id}"):
                c.descripcion = nueva_desc.strip()
                db.commit()
                auditar(db, usuario, "editar_descripcion",
                        f"convocatoria #{c.id}")
                st.success("Descripción guardada.")
                st.rerun()
# Eliminar TODO lo encontrado por el scraping: borra todas las filas
# de convocatorias en cualquier estado (detectadas, pendientes,
# aprobadas, en_boletin, enviadas, descartadas), incluidas las 3
# semilla. Para empezar de cero tras corridas ruidosas. No toca
# Avisos, destinatarios, usuarios, fuentes ni auditoría.
# Decisión de Alex (2026-11-30): lo pueden hacer AMBOS roles, admin y
# colaborador. La página solo exige login (require_login), sin
# require_admin: no poner gating de rol en este bloque.
total_convs = db.query(Convocatoria).count()
if total_convs:
    st.subheader("Empezar de cero")
    st.write(f"Convocatorias en la base de datos (todos los estados): **{total_convs}**")
    if st.session_state.get("confirmar_eliminar_todas"):
        st.warning(f"Vas a eliminar definitivamente **{total_convs}** convocatorias, "
                   "TODAS las de la tabla, incluidas las 3 semilla. Esta acción no se "
                   "puede deshacer. No se tocan los Avisos, los destinatarios, los "
                   "usuarios ni el historial de auditoría. El dashboard público solo "
                   "se actualiza al pulsar «Publicar en el dashboard público» en "
                   "Vista previa.")
        col_si2, col_no2 = st.columns(2)
        if col_si2.button(f"Sí, eliminar las {total_convs} convocatorias"):
            n = eliminar_todas_convocatorias(db, usuario)
            st.session_state.pop("confirmar_eliminar_todas", None)
            st.success(f"Eliminadas: {n} convocatorias. La tabla quedó vacía. Recuerda "
                       "pulsar «Publicar en el dashboard público» en Vista previa para "
                       "actualizar el dashboard.")
            st.rerun()
        if col_no2.button("Cancelar", key="cancelar_eliminar_todas"):
            st.session_state.pop("confirmar_eliminar_todas", None)
            st.rerun()
    elif st.button("Eliminar todo lo encontrado por el scraping"):
        st.session_state["confirmar_eliminar_todas"] = True
        st.rerun()
areas = {a.nombre: a.id for a in db.query(AreaEstrategica).all()}
divs = {d.nombre: d.id for d in db.query(DivisionAcademica).all()}

for c in pendientes:
    with st.expander(f"#{c.id} — {c.titulo} [{c.seccion}] ({c.estado})"):
        st.write(f"**Fuente:** {c.fuente} · **URL:** {c.url}")
        if c.fragmento_fecha:
            st.warning(f"Fecha candidata del PDF ({c.fuente_fecha}, "
                       f"confianza {c.confianza_fecha}): {c.fecha_cierre} — "
                       f"fragmento: «{c.fragmento_fecha}»")
            st.caption("Confírmala abajo solo si el fragmento la respalda. "
                       "Si no, deja la fecha vacía (Sin fecha).")
        with st.form(f"rev_{c.id}"):
            seccion = st.selectbox("Sección", ["México", "Internacionales", "Investigadores senior", "Avisos"],
                                   index=["México", "Internacionales", "Investigadores senior", "Avisos"].index(c.seccion or "México"))
            area = st.selectbox("Área estratégica", ["—"] + list(areas), key=f"a{c.id}")
            division = st.selectbox("División académica", ["—"] + list(divs), key=f"v{c.id}")
            fecha = st.date_input("Fecha de cierre (vacía = Sin fecha)", value=c.fecha_cierre, key=f"f{c.id}")
            confirmar_fecha = st.checkbox("Confirmo la fecha (web/PDF/manual)", value=bool(c.fecha_cierre))
            col1, col2 = st.columns(2)
            aprobar = col1.form_submit_button("Aprobar")
            descartar = col2.form_submit_button("Descartar")
        if aprobar or descartar:
            c.seccion = seccion
            c.area_id = areas.get(area) if area != "—" else None
            c.division_id = divs.get(division) if division != "—" else None
            if confirmar_fecha and fecha:
                c.fecha_cierre = fecha
                if not c.fuente_fecha:
                    c.fuente_fecha = "manual"
            c.estado = "aprobada" if aprobar else "descartada"
            db.commit()
            auditar(db, usuario, "aprobar" if aprobar else "descartar",
                    f"convocatoria #{c.id} {c.url}")
            st.success("Guardado.")
            st.rerun()
db.close()
