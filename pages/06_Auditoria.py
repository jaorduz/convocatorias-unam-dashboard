"""Auditoría: quién hizo qué, cuándo."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import streamlit as st

from src.db import session as new_session
from src.models import Auditoria
from src.ui_theme import aplicar_tema
from src.ui_auth import require_login

st.set_page_config(page_title="Auditoría", layout="wide")
aplicar_tema()
require_login()
st.title("Auditoría")

db = new_session()
rows = db.query(Auditoria).order_by(Auditoria.id.desc()).limit(200).all()
st.dataframe([{"fecha": str(r.fecha), "usuario": r.usuario,
               "acción": r.accion, "detalle": r.detalle} for r in rows])
db.close()
