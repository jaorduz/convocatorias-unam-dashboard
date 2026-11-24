import html
import os
from datetime import datetime
from pathlib import Path
from typing import Optional

import altair as alt
import pandas as pd
import streamlit as st
import yaml
from dotenv import load_dotenv

from content_publication import is_published_to

# =========================
# CONFIGURACIÓN INICIAL
# =========================
st.set_page_config(
    page_title="Convocatorias de Financiamiento | FES Acatlán",
    layout="wide",
    initial_sidebar_state="expanded",
)
load_dotenv(override=True)


# =========================
# AUTENTICACIÓN (ON / OFF)
# =========================
def require_password_enabled() -> bool:
    value = os.getenv("REQUIRE_PASSWORD")
    if value is None:
        try:
            value = st.secrets.get("REQUIRE_PASSWORD", "false")
        except Exception:
            value = "false"
    value = str(value).strip().lower()
    return value in {"1", "true", "yes", "on"}


def get_app_password() -> Optional[str]:
    env_value = os.getenv("APP_PASSWORD")
    if env_value:
        return env_value
    try:
        return st.secrets.get("APP_PASSWORD")
    except Exception:
        return None


def check_password() -> bool:
    app_password = get_app_password()

    if not app_password:
        st.error("No se encontró APP_PASSWORD en variables de entorno ni en secrets.")
        return False

    def password_entered():
        if st.session_state["password"] == app_password:
            st.session_state["password_correct"] = True
            del st.session_state["password"]
        else:
            st.session_state["password_correct"] = False

    if "password_correct" not in st.session_state:
        st.text_input(
            "Contraseña institucional",
            type="password",
            key="password",
            on_change=password_entered,
        )
        return False

    if not st.session_state["password_correct"]:
        st.text_input(
            "Contraseña institucional",
            type="password",
            key="password",
            on_change=password_entered,
        )
        st.error("Contraseña incorrecta")
        return False

    return True


if require_password_enabled():
    if not check_password():
        st.stop()

# =========================
# SISTEMA DE DISEÑO
# =========================
UNAM_BLUE = "#002855"
UNAM_GOLD = "#B38E2D"
TEAL = "#1F5F6B"
BG_SOFT = "#F3F5F8"
CARD_BG = "#FFFFFF"
LINE = "#D9DFE7"
TEXT_MAIN = "#1B2A3B"
TEXT_MUTED = "#5B6877"

FONT_BODY = "'Public Sans', Arial, sans-serif"
FONT_SERIF = "'Source Serif 4', Georgia, serif"

# Colores semánticos por estado (los mismos en todas las gráficas)
ESTADO_ORDER = ["Abierta", "Cierre próximo", "En curso", "Sin fecha", "Cerrada"]
ESTADO_COLORS = ["#2E7D5B", "#9B3A2A", UNAM_GOLD, "#8A94A6", "#4A5568"]
ESTADO_ICON = {
    "Abierta": "🟢",
    "Cierre próximo": "🔴",
    "En curso": "🟡",
    "Sin fecha": "⚪",
    "Cerrada": "⚫",
}
ESTADO_SCALE = alt.Scale(domain=ESTADO_ORDER, range=ESTADO_COLORS)

MESES_ABR = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]
MESES = [
    "enero", "febrero", "marzo", "abril", "mayo", "junio",
    "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre",
]
IDIOMAS = {"es": "Español", "en": "Inglés", "fr": "Francés", "pt": "Portugués", "de": "Alemán", "unknown": "No detectado"}

st.markdown(
    f"""
<style>
    @import url('https://fonts.googleapis.com/css2?family=Public+Sans:wght@400;500;600;700&family=Source+Serif+4:opsz,wght@8..60,600;8..60,700&display=swap');

    /* Forzar tema claro: evita texto claro sobre fondo claro */
    :root {{ color-scheme: light; }}
    html, body, .stApp,
    [data-testid="stAppViewContainer"],
    [data-testid="stMain"],
    [data-testid="stMainBlockContainer"] {{
        background-color: {BG_SOFT} !important;
        color: {TEXT_MAIN};
    }}
    [data-testid="stHeader"] {{ background-color: {BG_SOFT} !important; }}
    .stApp, .stMarkdown, label, input, textarea, [data-testid="stMetric"] {{ font-family: {FONT_BODY}; }}
    .block-container {{ padding-top: 1.6rem; max-width: 1280px; }}

    /* Textos generales y de widgets */
    .stApp h1, .stApp h2, .stApp h3, .stApp h4 {{ color: {UNAM_BLUE}; }}
    .stApp [data-testid="stWidgetLabel"] p,
    .stApp [data-testid="stWidgetLabel"] label,
    .stApp [data-testid="stCheckbox"] p,
    .stApp [data-testid="stRadio"] p {{ color: {TEXT_MAIN} !important; }}
    .stApp input, .stApp textarea {{ color: {TEXT_MAIN} !important; background-color: #FFFFFF !important; }}
    .stApp div[data-baseweb="select"] > div {{ background-color: #FFFFFF !important; color: {TEXT_MAIN} !important; }}
    .stApp div[data-baseweb="select"] span {{ color: {TEXT_MAIN} !important; }}

    /* Encabezado institucional */
    .stApp .hero {{
        background: {UNAM_BLUE};
        padding: 28px 34px 26px 34px;
        border-radius: 4px;
        border-bottom: 4px solid {UNAM_GOLD};
        margin-bottom: 22px;
    }}
    .stApp .hero .hero-inst {{ font-size: 13px; letter-spacing: .3px; color: #C9D6E8; margin-bottom: 8px; }}
    .stApp .hero .hero-title {{
        font-family: {FONT_SERIF};
        font-size: 31px; font-weight: 700; line-height: 1.2; margin: 0 0 8px 0; color: #FFFFFF;
    }}
    .stApp .hero .hero-sub {{ font-size: 14.5px; line-height: 1.55; color: #DCE5F1; max-width: 760px; margin: 0; }}

    /* Títulos de sección */
    .sec-title {{
        font-family: {FONT_SERIF};
        font-size: 22px; font-weight: 700; color: {UNAM_BLUE};
        margin: 6px 0 2px 0; padding-bottom: 6px; border-bottom: 1px solid {LINE};
    }}
    .sec-note {{ font-size: 14px; color: {TEXT_MUTED}; margin: 6px 0 14px 0; line-height: 1.5; }}

    /* Paneles de gráficas */
    .panel-title {{ font-family: {FONT_SERIF}; font-size: 17px; font-weight: 700; color: {UNAM_BLUE}; margin: 0 0 2px 0; }}
    .panel-note {{ font-size: 13px; color: {TEXT_MUTED}; margin: 0 0 8px 0; line-height: 1.45; }}
    div[data-testid="stVerticalBlockBorderWrapper"]:has(> div > div[data-testid="stVerticalBlock"] .panel-title) {{
        background: {CARD_BG};
    }}

    /* Resumen ejecutivo */
    .summary {{
        background: {CARD_BG}; border: 1px solid {LINE}; border-left: 4px solid {UNAM_GOLD};
        border-radius: 4px; padding: 14px 18px; font-size: 15px; line-height: 1.6; color: {TEXT_MAIN};
        margin: 0 0 18px 0;
    }}

    /* Indicadores (números siempre visibles) */
    div[data-testid="stMetric"] {{
        background-color: {CARD_BG} !important;
        padding: 14px 16px;
        border: 1px solid {LINE};
        border-left: 4px solid {UNAM_BLUE};
        border-radius: 4px;
    }}
    div[data-testid="stMetricLabel"],
    div[data-testid="stMetricLabel"] * {{ color: {TEXT_MUTED} !important; font-size: 13px; }}
    div[data-testid="stMetricValue"],
    div[data-testid="stMetricValue"] * {{ color: {UNAM_BLUE} !important; font-family: {FONT_SERIF}; font-weight: 700; }}

    /* Pestañas */
    button[data-baseweb="tab"] {{ font-family: {FONT_BODY}; font-weight: 600; font-size: 15px; color: {TEXT_MUTED}; }}
    button[data-baseweb="tab"][aria-selected="true"] {{ color: {UNAM_BLUE}; }}
    div[data-baseweb="tab-highlight"] {{ background-color: {UNAM_GOLD}; }}

    /* Barra lateral */
    section[data-testid="stSidebar"] {{ background-color: #E9EDF3 !important; border-right: 1px solid {LINE}; }}
    section[data-testid="stSidebar"] h2 {{ font-family: {FONT_SERIF}; color: {UNAM_BLUE}; font-size: 19px; }}

    /* Tarjetas de avisos y recursos (estilo original) */
    .editorial-card {{
        min-height: 220px;
        padding: 20px;
        border: 1px solid rgba(0, 40, 85, 0.12);
        border-top: 5px solid var(--editorial-accent);
        border-radius: 16px;
        background: linear-gradient(180deg, var(--editorial-bg) 0%, rgba(255,255,255,0.94) 100%);
        box-shadow: 0 8px 22px rgba(15, 23, 42, 0.08);
        margin-bottom: 14px;
    }}
    .editorial-category {{
        color: var(--editorial-accent);
        font-size: 12px; font-weight: 800; letter-spacing: .2px; text-transform: uppercase;
    }}
    .editorial-title {{
        margin: 8px 0 8px 0; color: #102A43;
        font-size: 18px; font-weight: 800; line-height: 1.3;
    }}
    .editorial-message {{ min-height: 54px; color: #486581; font-size: 14px; line-height: 1.55; }}
    .notice-image {{
        display: block; width: 100%; height: 190px; object-fit: cover;
        margin: 12px 0 10px 0; border-radius: 12px;
        border: 1px solid rgba(0, 40, 85, 0.08);
        box-shadow: 0 10px 18px rgba(15, 23, 42, 0.08);
        background: #edf5ff;
    }}

    .footer {{ margin-top: 34px; padding-top: 14px; border-top: 1px solid {LINE}; font-size: 12.5px; color: {TEXT_MUTED}; line-height: 1.6; }}
</style>
""",
    unsafe_allow_html=True,
)


# =========================
# UTILIDADES
# =========================
def section_header(title: str, note: str = "") -> None:
    st.markdown(f'<div class="sec-title">{title}</div>', unsafe_allow_html=True)
    if note:
        st.markdown(f'<div class="sec-note">{note}</div>', unsafe_allow_html=True)


def panel_header(title: str, note: str = "") -> None:
    st.markdown(
        f'<div class="panel-title">{title}</div><div class="panel-note">{note}</div>',
        unsafe_allow_html=True,
    )


def style_chart(chart: alt.Chart, height: int = 300) -> alt.Chart:
    return (
        chart.properties(height=height)
        .configure(font="Public Sans", background="#FFFFFF")
        .configure_view(strokeWidth=0)
        .configure_axis(
            labelColor=TEXT_MUTED,
            titleColor=TEXT_MAIN,
            titleFontWeight=600,
            labelFontSize=12,
            titleFontSize=12,
            gridColor="#E6EAF0",
            domainColor="#C5CDD8",
            tickColor="#C5CDD8",
        )
        .configure_legend(
            orient="bottom",
            labelColor=TEXT_MUTED,
            titleColor=TEXT_MAIN,
            labelFontSize=12,
            title=None,
            symbolType="square",
        )
    )


def show_chart(chart: alt.Chart) -> None:
    try:
        st.altair_chart(chart, width="stretch")
    except TypeError:  # versiones antiguas de Streamlit
        st.altair_chart(chart, use_container_width=True)


def fecha_es(fecha: datetime) -> str:
    return f"{fecha.day} de {MESES[fecha.month - 1]} de {fecha.year}"


def wrap_text(text, width=40):
    words = str(text).split()
    lines, line = [], ""
    for w in words:
        if len(line) + len(w) + (1 if line else 0) <= width:
            line += (" " + w) if line else w
        else:
            if line:
                lines.append(line)
            line = w
    if line:
        lines.append(line)
    return "\n".join(lines)


# =========================
# CARGAR DATOS
# =========================
DATA_PATH = Path("data/calls.csv")

if not DATA_PATH.exists():
    st.warning("No hay datos disponibles todavía. Ejecuta primero el agente para generar data/calls.csv.")
    st.stop()

df = pd.read_csv(DATA_PATH)

for col, default in {
    "detected_status": "unknown",
    "detected_language": "unknown",
    "title": "",
    "snippet": "",
    "source": "",
    "url": "",
    "detected_deadline": None,
}.items():
    if col not in df.columns:
        df[col] = default

updated_at = fecha_es(datetime.fromtimestamp(DATA_PATH.stat().st_mtime))

st.markdown(
    f"""
<div class="hero">
    <div class="hero-inst">Facultad de Estudios Superiores Acatlán, UNAM</div>
    <div class="hero-title">Sistema Institucional de Monitoreo de Convocatorias</div>
    <p class="hero-sub">Inteligencia estratégica para la investigación: seguimiento de financiamiento,
    becas y programas abiertos a la comunidad académica. Datos actualizados el {updated_at}.</p>
</div>
""",
    unsafe_allow_html=True,
)

# =========================
# AVISOS E INFORMACIÓN Y RECURSOS (como en el dashboard original)
# =========================
try:
    with open("data/editorial_cards.yaml", "r", encoding="utf-8") as file:
        editorial_cards = yaml.safe_load(file).get("cards", [])
except (FileNotFoundError, AttributeError):
    editorial_cards = []

try:
    with open("data/recursos.yaml", "r", encoding="utf-8") as file:
        resources = yaml.safe_load(file).get("resources", [])
except (FileNotFoundError, AttributeError):
    resources = []

all_items = []
for card in editorial_cards:
    if not is_published_to(card, "dashboard"):
        continue
    card_copy = dict(card)
    card_copy["item_type"] = "aviso"
    all_items.append(card_copy)

for resource in resources:
    if not is_published_to(resource, "dashboard"):
        continue
    resource_copy = dict(resource)
    resource_copy["item_type"] = "recurso"
    all_items.append(resource_copy)

visible_items = []
for item in all_items:
    link = str(item.get("link", "")).strip()
    poster = str(item.get("poster", "") or item.get("image", "") or item.get("poster_url", "")).strip()
    if link.startswith(("http://", "https://")) or poster.startswith(("http://", "https://")):
        visible_items.append((item, link, poster))

if visible_items:
    section_header(
        "Avisos e Información y Recursos",
        "Comunicados, recordatorios, materiales y recursos relevantes para la comunidad académica.",
    )
    card_columns = st.columns(min(len(visible_items), 2))
    for index, (item, link, poster) in enumerate(visible_items):
        item_type = item.get("item_type", "aviso")

        if item_type == "recurso":
            accent = "#6366F1"
            card_background = "#E0E7FF"
            type_label = "RECURSO"
        else:
            is_recognition = "reconocimiento" in str(item.get("category", "")).lower()
            accent = UNAM_GOLD if is_recognition else "#1F5F6B"
            card_background = "#F8F1D8" if is_recognition else "#E5F2F3"
            type_label = html.escape(str(item.get("category", "Aviso")))

        title = html.escape(str(item.get("title", "Aviso")))
        message = item.get("message", "")
        source = html.escape(str(item.get("source", "Fuente oficial")))
        label = html.escape(str(item.get("label", "Ver" if item_type == "recurso" else "Ver aviso")))
        details = str(item.get("details", "")).strip()
        details_html = (
            f'<div style="margin-top:10px;color:#374151;font-size:13px;line-height:1.6;">{details}</div>'
            if details
            else ""
        )
        poster_html = (
            f'<div style="margin:12px 0 10px 0;"><img src="{html.escape(poster)}" alt="{title}" class="notice-image" /></div>'
            if poster.startswith(("http://", "https://"))
            else ""
        )
        primary_link = link if link.startswith(("http://", "https://")) else poster
        convocatoria = str(item.get("convocatoria", "")).strip()
        convocatoria_link = (
            f'<a href="{html.escape(convocatoria)}" target="_blank" rel="noopener noreferrer" '
            'style="display:inline-block;padding:9px 13px;border-radius:9px;background:#E6EEF8;'
            'color:#002855;text-decoration:none;font-size:13px;font-weight:700;">convocatoria</a>'
            if convocatoria.startswith(("http://", "https://"))
            else ""
        )
        with card_columns[index % len(card_columns)]:
            st.html(
                f"""
                <div class="editorial-card" style="--editorial-accent:{accent};--editorial-bg:{card_background};">
                    <div class="editorial-category">{type_label}</div>
                    <div class="editorial-title">{title}</div>
                    <div class="editorial-message">{message}</div>
                    {poster_html}
                    {details_html}
                    <div style="margin-top:10px;color:#64748B;font-size:12px;">{source}</div>
                    <div style="margin-top:12px;">
                        <a href="{html.escape(primary_link)}" target="_blank" rel="noopener noreferrer" style="display:inline-block;margin-right:8px;padding:9px 13px;border-radius:9px;background:{accent};color:#ffffff;text-decoration:none;font-size:13px;font-weight:700;">{label}</a>
                        {convocatoria_link}
                    </div>
                </div>
                """,
            )


# =========================
# FECHAS Y ESTADO
# =========================
df = df.copy()
df["detected_deadline"] = pd.to_datetime(df["detected_deadline"], errors="coerce")
today = pd.Timestamp.today().normalize()
df["days_remaining"] = (df["detected_deadline"] - today).dt.days
df["Fecha límite"] = df["detected_deadline"].dt.strftime("%Y-%m-%d").fillna("—")
df["source"] = df["source"].fillna("—")
df["Idioma"] = df["detected_language"].fillna("unknown").astype(str).str.lower().map(
    lambda c: IDIOMAS.get(c, c.upper())
)


def calcular_estado(row) -> str:
    status = str(row.get("detected_status", "unknown")).lower()
    dias = row.get("days_remaining")

    if status == "closed":
        return "Cerrada"
    if pd.notna(dias) and dias < 0:
        return "Cerrada"
    if status == "open":
        if pd.notna(dias) and dias <= 14:
            return "Cierre próximo"
        return "Abierta"
    if pd.isna(dias):
        return "Sin fecha"
    if dias <= 14:
        return "Cierre próximo"
    return "En curso"


df["Estado_txt"] = df.apply(calcular_estado, axis=1)
df["Estado"] = df["Estado_txt"].map(lambda e: f"{ESTADO_ICON[e]} {e}")

# =========================
# FILTROS (BARRA LATERAL)
# =========================
with st.sidebar:
    st.header("Filtros")
    q = st.text_input("Buscar por título, descripción o entidad").strip().lower()
    sources = st.multiselect("Entidad convocante", sorted(df["source"].unique().tolist()))
    langs = st.multiselect("Idioma", sorted(df["Idioma"].unique().tolist()))
    st.divider()
    timeframe = st.radio("Plazo de cierre", ("Todos", "Próximos 7 días", "Próximos 30 días"))
    show_only_with_date = st.checkbox("Solo con fecha límite conocida", value=False)

if q:
    mask = (
        df["title"].fillna("").str.lower().str.contains(q, regex=False)
        | df["snippet"].fillna("").str.lower().str.contains(q, regex=False)
        | df["source"].fillna("").str.lower().str.contains(q, regex=False)
    )
    df = df[mask]
if sources:
    df = df[df["source"].isin(sources)]
if langs:
    df = df[df["Idioma"].isin(langs)]

df_main = df[df["Estado_txt"] != "Cerrada"].copy()
df_closed = df[df["Estado_txt"] == "Cerrada"].copy()

df_main_filtered = df_main.copy()
if timeframe == "Próximos 7 días":
    df_main_filtered = df_main_filtered[df_main_filtered["days_remaining"].between(0, 7)]
elif timeframe == "Próximos 30 días":
    df_main_filtered = df_main_filtered[df_main_filtered["days_remaining"].between(0, 30)]
if show_only_with_date:
    df_main_filtered = df_main_filtered[df_main_filtered["detected_deadline"].notna()]

# =========================
# INDICADORES Y RESUMEN
# =========================
n_vigentes = len(df_main_filtered)
n_proximas = int((df_main_filtered["Estado_txt"] == "Cierre próximo").sum())
n_abiertas = int((df_main_filtered["Estado_txt"] == "Abierta").sum())
n_sin_fecha = int(df_main_filtered["detected_deadline"].isna().sum())
n_entidades = int(df_main_filtered["source"].nunique())
n_cerradas = len(df_closed)

k1, k2, k3, k4, k5 = st.columns(5)
k1.metric("Convocatorias vigentes", n_vigentes)
k2.metric("Cierran en 14 días o menos", n_proximas)
k3.metric("Abiertas", n_abiertas)
k4.metric("Sin fecha límite", n_sin_fecha)
k5.metric("Entidades convocantes", n_entidades)

if n_vigentes:
    top_entity = df_main_filtered["source"].value_counts().idxmax()
    top_n = int(df_main_filtered["source"].value_counts().max())
    next_row = df_main_filtered[df_main_filtered["days_remaining"] >= 0].sort_values("days_remaining").head(1)
    next_txt = ""
    if not next_row.empty:
        r = next_row.iloc[0]
        dias = int(r["days_remaining"])
        next_txt = (
            f" La próxima fecha de cierre es el {r['Fecha límite']} "
            f"({'hoy' if dias == 0 else f'en {dias} día' + ('s' if dias != 1 else '')}), "
            f"de {html.escape(str(r['source']))}."
        )
    st.markdown(
        f"""<div class="summary" style="margin-top:16px;">
        Con los filtros actuales hay <b>{n_vigentes}</b> convocatorias vigentes de <b>{n_entidades}</b> entidades;
        <b>{n_proximas}</b> cierran en los próximos 14 días y <b>{n_sin_fecha}</b> no publican fecha límite.
        La entidad con más convocatorias es <b>{html.escape(str(top_entity))}</b> ({top_n}).{next_txt}
        </div>""",
        unsafe_allow_html=True,
    )
else:
    st.markdown(
        '<div class="summary" style="margin-top:16px;">No hay convocatorias vigentes con los filtros seleccionados.</div>',
        unsafe_allow_html=True,
    )

# =========================
# TABLA DE CONVOCATORIAS (formato del código anterior)
# =========================
section_header("Convocatorias", "Resultados según los filtros de la barra lateral.")

df_main_filtered = df_main_filtered.copy()
df_main_filtered["Título"] = df_main_filtered["title"].fillna("").apply(lambda x: wrap_text(x, 45))
df_main_filtered["Descripción"] = df_main_filtered["snippet"].fillna("").apply(lambda x: wrap_text(str(x)[:200], 55))

df_visual = df_main_filtered.rename(
    columns={
        "source": "Entidad convocante",
        "url": "Enlace",
    }
)

st.dataframe(
    df_visual[
        [
            "Estado",
            "Fecha límite",
            "Entidad convocante",
            "Título",
            "Descripción",
            "Enlace",
        ]
    ],
    column_config={
        "Estado": st.column_config.TextColumn("Estado", width="small"),
        "Fecha límite": st.column_config.TextColumn("Fecha límite", width="small"),
        "Entidad convocante": st.column_config.TextColumn("Entidad convocante", width="medium"),
        "Título": st.column_config.TextColumn("Título", width="medium"),
        "Descripción": st.column_config.TextColumn("Descripción", width="medium"),
        "Enlace": st.column_config.LinkColumn(
            "Convocatoria",
            display_text="🔗 Ver",
        ),
    },
    hide_index=True,
    width="stretch",
)

csv_bytes = (
    df_visual[["Estado_txt", "Fecha límite", "Entidad convocante", "title", "snippet", "Enlace"]]
    .rename(columns={"Estado_txt": "Estado", "title": "Título", "snippet": "Descripción"})
    .to_csv(index=False)
    .encode("utf-8-sig")
)
st.download_button(
    "Descargar CSV (filtrado)",
    data=csv_bytes,
    file_name="convocatorias_filtradas.csv",
    mime="text/csv",
)

st.markdown("<div style='height:18px'></div>", unsafe_allow_html=True)

tab_resumen, tab_historico = st.tabs(["Panorama", "Histórico"])

# =========================
# PESTAÑA 1: PANORAMA (GRÁFICAS)
# =========================
with tab_resumen:
    if df_main_filtered.empty:
        st.info("No hay datos para mostrar en el rango seleccionado.")
    else:
        c1, c2 = st.columns([1, 1.4])

        # Estado
        with c1:
            with st.container(border=True):
                panel_header("Situación de las convocatorias", "Proporción por estado, según fecha límite y estatus detectado.")
                est = df_main_filtered["Estado_txt"].value_counts().reset_index()
                est.columns = ["Estado", "Convocatorias"]
                donut = (
                    alt.Chart(est)
                    .mark_arc(innerRadius=62, outerRadius=108, stroke="#FFFFFF", strokeWidth=2)
                    .encode(
                        theta=alt.Theta("Convocatorias:Q"),
                        color=alt.Color("Estado:N", scale=ESTADO_SCALE, sort=ESTADO_ORDER),
                        tooltip=["Estado:N", "Convocatorias:Q"],
                    )
                )
                show_chart(style_chart(donut, 300))

        # Urgencia
        with c2:
            with st.container(border=True):
                panel_header("Tiempo restante para postular", "Convocatorias vigentes agrupadas por días hasta el cierre.")
                bucket_order = ["0 a 7 días", "8 a 14 días", "15 a 30 días", "31 a 60 días", "Más de 60 días", "Sin fecha"]

                def bucket(d):
                    if pd.isna(d):
                        return "Sin fecha"
                    if d <= 7:
                        return bucket_order[0]
                    if d <= 14:
                        return bucket_order[1]
                    if d <= 30:
                        return bucket_order[2]
                    if d <= 60:
                        return bucket_order[3]
                    return bucket_order[4]

                b = df_main_filtered["days_remaining"].map(bucket).value_counts().reindex(bucket_order, fill_value=0).reset_index()
                b.columns = ["Plazo", "Convocatorias"]
                base = alt.Chart(b).encode(
                    x=alt.X("Plazo:N", sort=bucket_order, title=None, axis=alt.Axis(labelAngle=0)),
                    y=alt.Y("Convocatorias:Q", title="Convocatorias", axis=alt.Axis(tickMinStep=1)),
                    tooltip=["Plazo:N", "Convocatorias:Q"],
                )
                bars = base.mark_bar(color=UNAM_BLUE, size=44)
                labels = base.mark_text(dy=-8, color=TEXT_MAIN, fontWeight=600).encode(text="Convocatorias:Q")
                show_chart(style_chart(bars + labels, 300))

        c3, c4 = st.columns([1.4, 1])

        # Calendario de cierres
        with c3:
            with st.container(border=True):
                panel_header("Calendario de cierres", "Número de convocatorias que cierran cada mes, por estado.")
                dated = df_main_filtered[df_main_filtered["detected_deadline"].notna()].copy()
                if dated.empty:
                    st.info("Ninguna convocatoria tiene fecha límite conocida.")
                else:
                    dated["Mes"] = dated["detected_deadline"].dt.to_period("M").dt.to_timestamp()
                    dated["Mes_label"] = dated["Mes"].map(lambda m: f"{MESES_ABR[m.month - 1]} {m.year}")
                    month_order = dated.sort_values("Mes")["Mes_label"].drop_duplicates().tolist()
                    m = dated.groupby(["Mes_label", "Estado_txt"]).size().reset_index(name="Convocatorias")
                    m = m.rename(columns={"Estado_txt": "Estado"})
                    cal = (
                        alt.Chart(m)
                        .mark_bar()
                        .encode(
                            x=alt.X("Mes_label:N", sort=month_order, title=None, axis=alt.Axis(labelAngle=-30)),
                            y=alt.Y("Convocatorias:Q", title="Convocatorias", axis=alt.Axis(tickMinStep=1)),
                            color=alt.Color("Estado:N", scale=ESTADO_SCALE, sort=ESTADO_ORDER),
                            tooltip=[alt.Tooltip("Mes_label:N", title="Mes"), "Estado:N", "Convocatorias:Q"],
                        )
                    )
                    show_chart(style_chart(cal, 300))

        # Idioma
        with c4:
            with st.container(border=True):
                panel_header("Idioma de la convocatoria", "Útil para planear apoyo de traducción o redacción.")
                lang = df_main_filtered["Idioma"].value_counts().reset_index()
                lang.columns = ["Idioma", "Convocatorias"]
                lang_order = lang["Idioma"].tolist()
                base = alt.Chart(lang).encode(
                    y=alt.Y("Idioma:N", sort=lang_order, title=None),
                    x=alt.X("Convocatorias:Q", title="Convocatorias", axis=alt.Axis(tickMinStep=1)),
                    tooltip=["Idioma:N", "Convocatorias:Q"],
                )
                bars = base.mark_bar(color=TEAL, size=26)
                labels = base.mark_text(align="left", dx=5, color=TEXT_MAIN, fontWeight=600).encode(text="Convocatorias:Q")
                show_chart(style_chart(bars + labels, 300))

        # Entidades
        with st.container(border=True):
            panel_header(
                "Entidades con mayor número de convocatorias",
                "Las 12 entidades con más convocatorias vigentes, desglosadas por estado.",
            )
            top_sources = df_main_filtered["source"].value_counts().head(12).index.tolist()
            ent = (
                df_main_filtered[df_main_filtered["source"].isin(top_sources)]
                .groupby(["source", "Estado_txt"])
                .size()
                .reset_index(name="Convocatorias")
                .rename(columns={"source": "Entidad convocante", "Estado_txt": "Estado"})
            )
            ent_chart = (
                alt.Chart(ent)
                .mark_bar()
                .encode(
                    y=alt.Y("Entidad convocante:N", sort=top_sources, title=None, axis=alt.Axis(labelLimit=320)),
                    x=alt.X("Convocatorias:Q", title="Número de convocatorias", axis=alt.Axis(tickMinStep=1)),
                    color=alt.Color("Estado:N", scale=ESTADO_SCALE, sort=ESTADO_ORDER),
                    tooltip=["Entidad convocante:N", "Estado:N", "Convocatorias:Q"],
                )
            )
            show_chart(style_chart(ent_chart, max(240, 32 * len(top_sources) + 60)))

        # Próximos cierres
        with st.container(border=True):
            panel_header("Próximos cierres", "Las ocho convocatorias con fecha límite más cercana.")
            prox = (
                df_main_filtered[df_main_filtered["days_remaining"] >= 0]
                .sort_values("days_remaining")
                .head(8)
                .rename(columns={"source": "Entidad convocante", "title": "Título_corto", "url": "Enlace", "days_remaining": "Días restantes"})
            )
            if prox.empty:
                st.info("No hay convocatorias con fecha límite próxima.")
            else:
                st.dataframe(
                    prox[["Fecha límite", "Días restantes", "Entidad convocante", "Título_corto", "Enlace"]],
                    column_config={
                        "Fecha límite": st.column_config.TextColumn(width="small"),
                        "Días restantes": st.column_config.NumberColumn(width="small", format="%d"),
                        "Entidad convocante": st.column_config.TextColumn(width="medium"),
                        "Título_corto": st.column_config.TextColumn("Título", width="large"),
                        "Enlace": st.column_config.LinkColumn("Convocatoria", display_text="🔗 Ver"),
                    },
                    hide_index=True,
                    width="stretch",
                )

# =========================
# PESTAÑA 2: HISTÓRICO
# =========================
with tab_historico:
    section_header(
        "Convocatorias cerradas",
        f"{n_cerradas} convocatorias cerradas con los filtros de búsqueda, entidad e idioma.",
    )
    if df_closed.empty:
        st.info("No hay convocatorias cerradas para mostrar.")
    else:
        df_closed_visual = df_closed.rename(columns={"source": "Entidad convocante", "url": "Enlace", "title": "Título"})
        df_closed_visual = df_closed_visual.loc[:, ~df_closed_visual.columns.duplicated()]
        st.dataframe(
            df_closed_visual[["Fecha límite", "Entidad convocante", "Título", "Enlace"]],
            column_config={"Enlace": st.column_config.LinkColumn("Convocatoria", display_text="🔗 Ver")},
            hide_index=True,
            width="stretch",
        )

st.markdown(
    f"""<div class="footer">
    Sistema Institucional de Monitoreo de Convocatorias, Secretaría Académica de Investigación, FES Acatlán, UNAM.
    Las fechas y estados se detectan automáticamente de las fuentes oficiales; confirma siempre en el enlace de la convocatoria.
    Datos al {updated_at}.
    </div>""",
    unsafe_allow_html=True,
)