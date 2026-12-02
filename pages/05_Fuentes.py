"""Fuentes / Scraper: lanzar corrida en segundo plano, ver trabajos.
La UI solo consulta el estado; el scraping no bloquea el panel."""
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import streamlit as st

from src.db import session as new_session
from src.models import TrabajoScraping
from src.scraper import cargar_fuentes, ejecutar_corrida
from src.ui_theme import aplicar_tema
from src.ui_auth import require_login

st.set_page_config(page_title="Fuentes y scraper", layout="wide")
aplicar_tema()
require_login()
st.title("Fuentes y scraper")

fuentes = cargar_fuentes()
st.write(f"Fuentes configuradas en `config/sources.yaml`: **{len(fuentes)}**")
st.dataframe([{"nombre": f.get("nombre") or f.get("name"),
               "url": f.get("url"),
               "sección": f.get("seccion") or f.get("newsletter_section")} for f in fuentes])

db = new_session()
trabajos = db.query(TrabajoScraping).order_by(TrabajoScraping.id.desc()).limit(20).all()
ultimo = trabajos[0] if trabajos else None
en_curso = [t for t in trabajos if t.estado == "ejecutando"]

# No lanzar otra corrida mientras hay una en curso: las solapadas se
# estorban y dejan trabajos zombie en 'ejecutando' que nunca terminan.
if en_curso:
    st.warning(f"Ya hay una corrida en curso (trabajo #{en_curso[0].id}). "
               "Espera a que termine o párala antes de lanzar otra.")
if st.button("Lanzar corrida de scraping", disabled=bool(en_curso)):
    def _run():
        ejecutar_corrida(fuentes)
    threading.Thread(target=_run, daemon=True).start()
    st.success("Corrida lanzada en segundo plano. La barra de abajo avanza sola.")
    st.rerun()

if en_curso:
    if st.button("Parar web scraping"):
        # Cancela TODAS las que estén ejecutando, no solo la última:
        # con las corridas solapadas de antes quedaron varias zombie.
        for t in en_curso:
            t.cancelado = True
        db.commit()
        st.warning("Parando la corrida: termina la fuente en curso y ya no revisa las demás.")
        st.rerun()

if ultimo:
    st.subheader("Progreso de la última corrida")
    total = ultimo.total_fuentes or 0
    hechas = ultimo.fuentes_completadas or 0
    if total:
        st.progress(hechas / total if total else 0)
    st.write(f"**{hechas} de {total}** fuentes revisadas · "
             f"estado: {ultimo.estado}"
             + (f" — ahora: {ultimo.fuente_actual}" if ultimo.estado == "ejecutando" and ultimo.fuente_actual else "")
             + f" · encontradas: {ultimo.encontradas}, nuevas: {ultimo.nuevas}")
    if ultimo.error:
        st.caption(f"Diagnóstico: {ultimo.error[:500]}")

st.subheader("Trabajos recientes")
if trabajos:
    st.dataframe([{"id": t.id, "fuente": t.fuente, "estado": t.estado,
                   "encontradas": t.encontradas, "nuevas": t.nuevas,
                   "error": (t.error or "")[:200],
                   "iniciado": str(t.iniciado_en), "terminado": str(t.terminado_en)} for t in trabajos])
else:
    st.info("Todavía no hay trabajos de scraping. Lanza una corrida para ver el historial aquí.")
db.close()
st.caption("El scraper respeta robots.txt, espera 0.5 s entre peticiones por "
           "dominio, reintenta 2 veces y deduplica por URL.")

# Auto-actualización AL FINAL: antes el st.rerun() estaba antes de la
# tabla y, mientras una corrida corría, la página se recargaba en bucle
# y el historial nunca se llegaba a dibujar. Ahora primero se dibuja
# todo y solo al final se recarga, cada 3 s, si sigue corriendo.
if ultimo and ultimo.estado == "ejecutando":
    time.sleep(3)
    st.rerun()
