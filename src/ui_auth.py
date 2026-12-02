"""Helper de auth para las páginas de Streamlit."""
import streamlit as st


def require_login():
    if "usuario" not in st.session_state:
        st.warning("Inicia sesión en la página principal.")
        st.stop()
    return st.session_state["usuario"], st.session_state.get("rol", "colaborador")


def require_admin(rol):
    if rol != "admin":
        st.error("Solo el admin puede hacer esto.")
        st.stop()
