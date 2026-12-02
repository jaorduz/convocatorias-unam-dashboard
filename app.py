import hmac
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import streamlit as st
from sqlalchemy import func

import src.models as modelos
from src.auth import check_password
from src.db import session as new_session
from src.emailer import unsubscribe_token
from src.models import Destinatario, Usuario
from src.ui_theme import aplicar_tema

SESION_MAX_SEG = 8 * 3600
MAX_INTENTOS = 5
BLOQUEO_SEG = 300
Convocatoria = getattr(modelos, "Convocatoria", None)

st.set_page_config(page_title="Boletín de Convocatorias — Panel", layout="wide")
aplicar_tema()


@st.cache_resource
def _registro_intentos() -> dict:
    return {}


def _segundos_bloqueo(clave: str) -> int:
    registro = _registro_intentos()
    intentos, ultimo = registro.get(clave, (0, 0.0))
    if intentos < MAX_INTENTOS:
        return 0
    restante = BLOQUEO_SEG - (time.time() - ultimo)
    if restante > 0:
        return int(restante) + 1
    registro.pop(clave, None)
    return 0


def _registrar_fallo(clave: str):
    registro = _registro_intentos()
    intentos, _ = registro.get(clave, (0, 0.0))
    registro[clave] = (intentos + 1, time.time())


def _usuario_vigente(username: str):
    with new_session() as db:
        u = db.query(Usuario).filter_by(username=username, activo=True).first()
        return (u.username, u.rol) if u else None


def _pantalla_baja(email: str, token: str):
    st.title("Baja del boletín")
    esperado = str(unsubscribe_token(email))
    if not hmac.compare_digest(token.encode("utf-8"), esperado.encode("utf-8")):
        st.error("El enlace de baja no es válido o está incompleto.")
        st.stop()
    correo = email.strip().lower()
    if st.session_state.get("baja_hecha") == correo:
        st.success(f"{correo} ya no recibirá el boletín.")
        st.stop()
    st.write(f"Se dejará de enviar el boletín a **{correo}**.")
    if st.button("Confirmar baja", type="primary"):
        with new_session() as db:
            d = db.query(Destinatario).filter(func.lower(Destinatario.email) == correo).first()
            if d:
                d.dado_de_baja = True
                d.activo = False
                db.commit()
        st.session_state["baja_hecha"] = correo
        st.rerun()
    st.stop()


def _pantalla_login():
    st.title("Boletín de Convocatorias")
    st.caption("Panel local · FES Acatlán – UNAM · Sistema Institucional de Monitoreo de Convocatorias")
    st.subheader("Iniciar sesión")
    if st.session_state.pop("sesion_terminada", False):
        st.warning("Tu sesión terminó. Inicia sesión de nuevo.")
    with st.form("login"):
        username = st.text_input("Usuario")
        password = st.text_input("Contraseña", type="password")
        enviado = st.form_submit_button("Entrar", type="primary")
    if not enviado:
        return
    username = username.strip()
    clave = username.lower()
    espera = _segundos_bloqueo(clave)
    if espera:
        st.error(f"Demasiados intentos fallidos. Intenta de nuevo en {espera} segundos.")
        return
    with new_session() as db:
        u = db.query(Usuario).filter_by(username=username, activo=True).first()
        datos = (u.username, u.rol) if u and check_password(password, u.password_hash) else None
    if datos is None:
        _registrar_fallo(clave)
        st.error("Usuario o contraseña incorrectos.")
        return
    _registro_intentos().pop(clave, None)
    st.session_state["usuario"], st.session_state["rol"] = datos
    st.session_state["inicio"] = time.time()
    st.rerun()


def _resumen():
    if Convocatoria is None:
        return None
    try:
        with new_session() as db:
            filas = db.query(Convocatoria.estado, func.count()).group_by(Convocatoria.estado).all()
            activos = db.query(Destinatario).filter_by(activo=True).count()
        conteos = {getattr(k, "value", k): n for k, n in filas}
        return conteos, activos
    except Exception:
        return None


email_baja = st.query_params.get("baja")
if email_baja:
    _pantalla_baja(email_baja, st.query_params.get("token") or "")

usuario = st.session_state.get("usuario")
if usuario:
    expirada = time.time() - st.session_state.get("inicio", 0) > SESION_MAX_SEG
    vigente = None if expirada else _usuario_vigente(usuario)
    if vigente is None:
        st.session_state.clear()
        st.session_state["sesion_terminada"] = True
        usuario = None
    else:
        st.session_state["rol"] = vigente[1]

if not usuario:
    _pantalla_login()
    st.stop()

rol = st.session_state["rol"]
es_admin = rol == "admin"

col_titulo, col_salir = st.columns([5, 1])
with col_titulo:
    st.title("Boletín de Convocatorias")
    st.caption(f"Sesión de {usuario} ({'administrador' if es_admin else 'colaborador'}) · FES Acatlán – UNAM")
with col_salir:
    st.write("")
    if st.button("Cerrar sesión", use_container_width=True):
        st.session_state.clear()
        st.rerun()

resumen = _resumen()
if resumen:
    conteos, activos = resumen
    por_revisar = conteos.get("detectada", 0) + conteos.get("en_revision", 0)
    listas = conteos.get("aprobada", 0) + conteos.get("en_boletin", 0)
    m1, m2, m3 = st.columns(3)
    m1.metric("Por revisar", por_revisar)
    m2.metric("Aprobadas para el boletín", listas)
    m3.metric("Destinatarios activos", activos)

st.subheader("Flujo de trabajo")
st.markdown(
    "1. **Fuentes**: lanza el scraper y revisa los trabajos.\n"
    "2. **Revisión**: edita, confirma la fecha de cierre y aprueba o descarta.\n"
    "3. **Vista previa**: revisa el boletín con la plantilla real.\n"
    + ("4. **Campañas**: dry-run, prueba y envío real.\n" if es_admin else "")
)
st.markdown(
    "Otras páginas: **Destinatarios** (importar CSV, dar de baja) y "
    + ("**Auditoría** (quién hizo qué)." if es_admin else "**Auditoría**.")
)
st.info("Trabajo secuencial: una persona a la vez. Al terminar, `git add`, `commit` y `push`; "
        "el administrador hace `git pull` en su computadora (ver README.md).")