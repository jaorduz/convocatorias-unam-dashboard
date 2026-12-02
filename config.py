"""Configuración por variables de entorno. Nada hardcodeado a localhost
ni a credenciales: todo sale de .env (ver .env.example)."""
import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

DATABASE_URL = os.environ.get("DATABASE_URL", "sqlite:///./data/boletin.db")
BASE_URL = os.environ.get("BASE_URL", "http://localhost:8501")
DASHBOARD_URL = os.environ.get("DASHBOARD_URL", BASE_URL)
BREVO_API_KEY = os.environ.get("BREVO_API_KEY", "")
BREVO_SENDER_EMAIL = os.environ.get("BREVO_SENDER_EMAIL", "boletin@example.com")
BREVO_SENDER_NAME = os.environ.get("BREVO_SENDER_NAME", "Boletín de Convocatorias — FES Acatlán")
TEST_RECIPIENTS = [e.strip() for e in os.environ.get("TEST_RECIPIENTS", "").split(",") if e.strip()]
ADMIN_USERNAME = os.environ.get("ADMIN_USERNAME", "admin")
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "admin123")
COLAB_USERNAME = os.environ.get("COLAB_USERNAME", "colaborador")
COLAB_PASSWORD = os.environ.get("COLAB_PASSWORD", "colab123")
SIGNATURE_NAME = os.environ.get("SIGNATURE_NAME", "Secretaría Académica de Investigación — UIMA")
SIGNATURE_JO = os.environ.get("SIGNATURE_JO", "Dr. Javier Orduz")
SIGNATURE_INSTITUTION = os.environ.get("SIGNATURE_INSTITUTION", "FES Acatlán – UNAM")
SIGNATURE_CONTACT = os.environ.get("SIGNATURE_CONTACT", "Teléfono: (+52) 55 5623 1750 · Ext. 38903")
UNSUBSCRIBE_SECRET = os.environ.get("UNSUBSCRIBE_SECRET", "cambia-este-secreto-en-produccion")
# Correo para agendar una reunión si tienen dudas de cómo aplicar.
# Si está vacío, el bloque de contacto no aparece en el boletín.
# Dirección actual (puesta por Alex 2026-12-01):
# secretaria.academica.uima@acatlan.unam.mx. En el boletín y el
# dashboard se muestra enmascarada como "Boletín UIM"; el mailto
# apunta a esta dirección. El .env del admin manda: si ahí sigue la
# vieja (uimaeost@gmail.com), el correo apunta a la vieja. Cambiar
# el .env exige reiniciar Streamlit: el .env solo se lee al arrancar.
CONTACTO_REUNION_EMAIL = os.environ.get(
    "CONTACTO_REUNION_EMAIL", "secretaria.academica.uima@acatlan.unam.mx")
# Formulario público de sugerencias ("¿Tienes una convocatoria
# nueva?"): enlace al Google Form y enlace CSV publicado de su
# hoja de respuestas. Vacíos = la sección no aparece / no se importa.
SUGERENCIAS_FORM_URL = os.environ.get("SUGERENCIAS_FORM_URL", "")
SUGERENCIAS_SHEET_CSV_URL = os.environ.get("SUGERENCIAS_SHEET_CSV_URL", "")
TEMPLATE_PATH = BASE_DIR / "templates" / "boletin_template_email.html"
# Plantilla navideña (solo el último boletín del año): mismo diseño
# base con encabezado de Fin de Año, fondo crema y franjas rojo/dorado.
# Si el archivo no existe en la copia del admin, el render usa la
# plantilla normal + el banner navideño.
TEMPLATE_NAVIDAD_PATH = BASE_DIR / "templates" / "boletin_template_navidad.html"
SOURCES_PATH = BASE_DIR / "config" / "sources.yaml"
DATA_DIR = BASE_DIR / "data"
