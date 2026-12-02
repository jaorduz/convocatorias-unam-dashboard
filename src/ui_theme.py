"""Tema UNAM para el panel Streamlit. Sin emojis.

Azul UNAM #002855, dorado #b38e2d / #e3c46d, fondo blanco, texto #102a43.
Se llama con aplicar_tema() después de st.set_page_config en app.py
y en cada página, porque Streamlit no comparte el CSS entre páginas.
"""
import streamlit as st

AZUL = "#002855"
DORADO = "#b38e2d"
DORADO_CLARO = "#e3c46d"


def aplicar_tema():
    st.markdown(
        f"""
        <style>
        /* Franja dorada bajo el encabezado de Streamlit */
        header[data-testid="stHeader"] {{
            background: {AZUL};
            border-bottom: 4px solid {DORADO};
        }}
        header[data-testid="stHeader"] * {{ color: #ffffff !important; }}
        /* Sidebar azul UNAM con texto blanco */
        section[data-testid="stSidebar"] {{
            background: {AZUL};
            border-right: 4px solid {DORADO};
        }}
        section[data-testid="stSidebar"] * {{ color: #ffffff !important; }}
        section[data-testid="stSidebar"] a {{ color: {DORADO_CLARO} !important; }}
        /* Títulos en azul UNAM */
        h1, h2, h3 {{ color: {AZUL} !important; }}
        /* Botones principales: azul con borde dorado */
        button[kind="primary"], .stButton > button {{
            background: {AZUL} !important;
            color: #ffffff !important;
            border: 2px solid {DORADO} !important;
            border-radius: 8px !important;
        }}
        .stButton > button:hover {{
            background: {DORADO} !important;
            color: {AZUL} !important;
        }}
        /* Enlaces en azul UNAM */
        a {{ color: {AZUL} !important; }}
        </style>
        <div style="background:{AZUL};border-bottom:4px solid {DORADO};
                    padding:12px 16px;border-radius:8px;margin-bottom:12px;">
          <div style="color:{DORADO_CLARO};font-weight:800;letter-spacing:1px;
                      font-size:14px;">FES ACATLÁN – UNAM</div>
          <div style="color:#ffffff;font-weight:700;font-size:18px;">
            Sistema Institucional de Monitoreo de Convocatorias</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
