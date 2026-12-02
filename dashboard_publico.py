"""Dashboard público (sin login) para Streamlit Community Cloud.

Lee data/aprobadas.csv, data/historial.csv y data/avisos.csv (los
genera scripts/exportar_publico.py). La nube no puede leer la BD
local, así que el flujo es: aprobar en Revisión -> "Publicar en el
dashboard público" en Vista previa -> git push -> Cloud redespliega.

Diseño según la imagen de Alex (2026-11-30): barra lateral azul
oscuro con navegación (Dashboard / Convocatorias / Historial),
tarjetas de conteo por sección con conteos REALES del CSV,
gráficas por fuente y evolución temporal, y lista de últimas
convocatorias. Secciones solo: México, Internacionales,
Investigadores senior y Avisos (solo esas 4 secciones). Sin emojis.
La vista Historial lee historial.csv (publicadas + descartadas, con
estado) y marca las descartadas; si ese archivo aún no existe, usa
aprobadas.csv como fallback.
"""
import html
import os
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent))

import pandas as pd
import streamlit as st

from src.render import formatear_fecha_es

st.set_page_config(page_title="Convocatorias | FES Acatlán UNAM",
                   layout="wide", initial_sidebar_state="expanded")

AZUL = "#002855"
DORADO = "#B38E2D"
COLORES = {"México": "#006847", "Internacionales": "#1f5f6b",
           "Investigadores senior": "#8a6d1d", "Avisos": "#9b3a2a"}
TINTES = {"México": "#e2f1e8", "Internacionales": "#e0efef",
          "Investigadores senior": "#f7ecd0", "Avisos": "#fbe9e2"}
MESES = ["ene", "feb", "mar", "abr", "may", "jun",
         "jul", "ago", "sep", "oct", "nov", "dic"]
PASO = 12
CSV_PATH = Path(__file__).resolve().parent / "data" / "aprobadas.csv"
HISTORIAL_CSV = Path(__file__).resolve().parent / "data" / "historial.csv"
AVISOS_CSV = Path(__file__).resolve().parent / "data" / "avisos.csv"

st.markdown(
    f"""
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Fraunces:opsz,wght@9..144,600;9..144,700&family=Public+Sans:wght@400;500;600;700&display=swap');
    #MainMenu, footer {{ display: none !important; }}
    html, body, [class*="css"], .stApp {{ font-family: 'Public Sans', sans-serif; }}
    .stApp {{ background: #f6f7f9; }}
    [data-testid="stSidebar"] {{ background: {AZUL}; }}
    [data-testid="stSidebar"] .stMarkdown p,
    [data-testid="stSidebar"] label p,
    [data-testid="stSidebar"] [data-testid="stWidgetLabel"] p {{ color: #fff !important; }}
    [data-testid="stSidebar"] [role="radiogroup"] label p {{ color: #e8eef5 !important; }}
    [data-testid="stSidebar"] [data-testid="stWidgetLabel"] p {{ font-weight: 600; }}
    .side-titulo {{ padding: 6px 2px 18px; border-bottom: 1px solid #33517a; margin-bottom: 14px; }}
    .side-titulo .inst {{ font-size: 13px; font-weight: 700; color: #d9c58a; margin: 0 0 6px; }}
    .side-titulo .nombre {{ font-family: 'Fraunces', Georgia, serif; font-size: 21px;
                            font-weight: 700; color: #fff; line-height: 1.2; margin: 0; }}
    .block-container {{ max-width: 1040px; padding-top: 1.2rem; padding-bottom: 3rem; }}
    .hero {{ background: {AZUL}; color: #fff; border-radius: 14px; padding: 34px 38px 30px;
            border-bottom: 6px solid {DORADO}; margin-bottom: 22px; }}
    .hero .inst {{ font-size: 14px; font-weight: 600; color: #d9c58a; margin: 0 0 10px; }}
    .hero h1 {{ font-family: 'Fraunces', Georgia, serif; font-weight: 700; font-size: 44px;
               line-height: 1.08; color: #fff !important; margin: 0 0 14px; padding: 0; }}
    .hero .dato {{ font-size: 18px; line-height: 1.45; color: #e8eef5; margin: 0; max-width: 640px; }}
    .hero .dato b {{ color: #fff; }}
    .tarjeta {{ border-radius: 10px; padding: 16px 18px 14px; border: 1px solid #e3e6ea;
               border-top: 5px solid var(--c); margin-bottom: 6px; }}
    .tarjeta .nombre {{ font-size: 15px; font-weight: 700; color: var(--c); }}
    .tarjeta .num {{ font-family: 'Fraunces', Georgia, serif; font-size: 40px; font-weight: 700;
                    color: {AZUL}; line-height: 1.15; }}
    .tarjeta .sub {{ font-size: 13px; color: #5a6b7d; font-weight: 500; }}
    h2.seccion-titulo {{ font-family: 'Fraunces', Georgia, serif; color: {AZUL};
                        margin: 30px 0 14px; }}
    .fila {{ display: grid; grid-template-columns: 92px 1fr auto; gap: 22px; align-items: start;
            background: #fff; border: 1px solid #e3e6ea; border-left: 5px solid var(--c);
            border-radius: 10px; padding: 18px 22px 18px 18px; margin: 0 0 12px; }}
    .fecha {{ text-align: center; border-radius: 8px; padding: 10px 4px 9px; line-height: 1; }}
    .fecha b {{ display: block; font-family: 'Fraunces', Georgia, serif; font-size: 34px; font-weight: 700; }}
    .fecha span {{ display: block; font-size: 12.5px; font-weight: 600; margin-top: 6px; }}
    .fecha.rojo {{ background: #fbe9e6; color: #9b2c1f; }}
    .fecha.ambar {{ background: #fbf1d9; color: #7a5a06; }}
    .fecha.azul {{ background: #e6edf5; color: {AZUL}; }}
    .fecha.gris {{ background: #eef0f2; color: #5a6b7d; }}
    .fecha.gris span {{ margin-top: 0; font-size: 13px; line-height: 1.25; padding: 8px 2px; }}
    .cuerpo .seccion {{ font-size: 13.5px; font-weight: 700; color: var(--c); margin-bottom: 4px; }}
    .descartada {{ background: #fbe9e2; color: #9b3a2a; font-size: 12px; font-weight: 700;
                   padding: 2px 9px; border-radius: 20px; white-space: nowrap; }}
    .cuerpo a.titulo, .cuerpo span.titulo {{ font-family: 'Fraunces', Georgia, serif; font-size: 21px; font-weight: 600;
                       line-height: 1.25; color: {AZUL}; text-decoration: none; }}
    .cuerpo a.titulo:hover {{ text-decoration: underline; text-decoration-color: {DORADO};
                             text-underline-offset: 4px; text-decoration-thickness: 2px; }}
    .cuerpo p {{ font-size: 15px; line-height: 1.55; color: #33414f; margin: 8px 0 8px; max-width: 62ch; }}
    .cuerpo .pie {{ font-size: 13.5px; color: #5a6b7d; font-weight: 500; }}
    .cuerpo .pie .plazo {{ font-weight: 700; }}
    .plazo.rojo {{ color: #9b2c1f; }}
    .plazo.ambar {{ color: #7a5a06; }}
    a.btn {{ background: {AZUL}; color: #fff !important; text-decoration: none; font-weight: 600;
            font-size: 14.5px; padding: 11px 18px; border-radius: 8px; white-space: nowrap;
            border-bottom: 3px solid {DORADO}; }}
    a.btn:hover {{ background: #00386f; }}
    a:focus-visible, button:focus-visible {{ outline: 3px solid {DORADO}; outline-offset: 2px; }}
    .vacio {{ background: #fff; border: 1px dashed #c4cbd3; border-radius: 10px; padding: 28px;
             text-align: center; color: #33414f; font-size: 16px; }}
    .contacto {{ margin-top: 26px; background: #fff; border: 1px solid #e3e6ea; border-top: 4px solid {DORADO};
                border-radius: 10px; padding: 18px 22px; color: #33414f; font-size: 15.5px; }}
    .contacto b {{ color: {AZUL}; }}
    .stButton > button {{ background: {DORADO}; color: #14100a; border: 0; font-weight: 700;
                         border-radius: 8px; padding: 0.55rem 1.4rem; }}
    .stButton > button:hover {{ background: #a07f24; color: #fff; }}
    label, .stTextInput label p, .stMultiSelect label p, .stSelectbox label p {{ color: {AZUL} !important; font-weight: 600; }}
    @media (max-width: 720px) {{
        .hero {{ padding: 26px 22px 24px; }}
        .hero h1 {{ font-size: 32px; }}
        .fila {{ grid-template-columns: 70px 1fr; gap: 14px; }}
        .fila a.btn {{ grid-column: 1 / -1; text-align: center; }}
        .fecha b {{ font-size: 27px; }}
    }}
    </style>
    """,
    unsafe_allow_html=True,
)


def esc(valor) -> str:
    return html.escape(str(valor or ""), quote=True).replace("$", "&#36;")


def recortar(texto, limite=240) -> str:
    texto = " ".join(str(texto or "").split())
    if len(texto) <= limite:
        return texto
    return texto[:limite].rsplit(" ", 1)[0].rstrip(".,;:") + "…"


def contacto_reunion() -> str:
    try:
        valor = st.secrets.get("CONTACTO_REUNION_EMAIL", "")
        if valor:
            return valor
    except Exception:
        pass
    return os.environ.get("CONTACTO_REUNION_EMAIL", "")


def sugerencias_form_url() -> str:
    """Enlace al Google Form público de sugerencias. Vacío = la
    sección «¿Tienes una convocatoria nueva?» no aparece."""
    try:
        valor = st.secrets.get("SUGERENCIAS_FORM_URL", "")
        if valor:
            return valor
    except Exception:
        pass
    return os.environ.get("SUGERENCIAS_FORM_URL", "")


def estado_fecha(fecha, hoy):
    if pd.isna(fecha):
        return None, "gris", "Sin fecha de cierre"
    dias = (fecha.normalize() - hoy).days
    if dias < 0:
        return dias, "gris", "Cerrada"
    if dias == 0:
        return dias, "rojo", "Cierra hoy"
    if dias == 1:
        return dias, "rojo", "Cierra mañana"
    if dias <= 15:
        return dias, "ambar", f"Cierra en {dias} días"
    return dias, "azul", f"Cierra el {formatear_fecha_es(fecha.date())}"


def fila_html(r, hoy) -> str:
    color = COLORES.get(r["seccion"], AZUL)
    fecha = r["fecha_cierre"]
    _, clase, texto = estado_fecha(fecha, hoy)
    if pd.notna(fecha):
        bloque = f'<div class="fecha {clase}"><b>{fecha.day}</b><span>{MESES[fecha.month - 1]} {fecha.year}</span></div>'
    else:
        bloque = f'<div class="fecha gris"><span>Sin fecha de cierre</span></div>'
    url = str(r["url"]).strip()
    seguro = url.startswith(("http://", "https://"))
    titulo = esc(r["titulo"])
    if seguro:
        titulo_html = f'<a class="titulo" href="{esc(url)}" target="_blank" rel="noopener noreferrer">{titulo}</a>'
        boton = f'<a class="btn" href="{esc(url)}" target="_blank" rel="noopener noreferrer">Ver convocatoria</a>'
    else:
        titulo_html = f'<span class="titulo">{titulo}</span>'
        boton = ""
    descripcion = recortar(r["descripcion"])
    desc_html = f"<p>{esc(descripcion)}</p>" if descripcion else ""
    img = str(r.get("imagen_url", "")).strip()
    img_html = (f'<img src="{esc(img)}" alt="" style="display:block;width:100%;max-width:640px;'
                f'height:auto;border:0;border-radius:8px;margin-bottom:10px;">'
                if img.startswith(("http://", "https://")) else "")
    fuente = esc(r["fuente"])
    pie = f'<div class="pie">{fuente}</div>' if fuente else ""
    if clase in ("rojo", "ambar"):
        pie = f'<div class="pie"><span class="plazo {clase}">{esc(texto)}</span>. {fuente}</div>'
    seccion = esc(r["seccion"])
    estado = str(r.get("estado", "") or "").strip()
    marca = (' <span class="descartada">Descartada</span>'
             if estado == "descartada" else "")
    return (f'<div class="fila" style="--c:{color}">{bloque}'
            f'<div class="cuerpo"><div class="seccion">{seccion}{marca}</div>{titulo_html}{img_html}{desc_html}{pie}</div>'
            f'{boton}</div>')


def aviso_html(r, hoy) -> str:
    """Tarjeta de aviso editorial: imagen si hay URL, título,
    descripción y fecha de cierre si hay."""
    fecha = r["fecha_cierre"]
    _, clase, texto = estado_fecha(fecha, hoy)
    if pd.notna(fecha):
        bloque = f'<div class="fecha {clase}"><b>{fecha.day}</b><span>{MESES[fecha.month - 1]} {fecha.year}</span></div>'
    else:
        bloque = '<div class="fecha gris"><span>Sin fecha de cierre</span></div>'
    img = str(r.get("imagen_url", "")).strip()
    img_html = (f'<img src="{esc(img)}" alt="" style="display:block;width:100%;max-width:640px;'
                f'height:auto;border:0;border-radius:8px;margin-bottom:10px;">'
                if img.startswith(("http://", "https://")) else "")
    descripcion = recortar(r.get("descripcion", ""))
    desc_html = f"<p>{esc(descripcion)}</p>" if descripcion else ""
    pie = f'<div class="pie"><span class="plazo {clase}">{esc(texto)}</span></div>' if clase in ("rojo", "ambar") else ""
    return (f'<div class="fila" style="--c:#9b3a2a">{bloque}'
            f'<div class="cuerpo"><div class="seccion">Avisos</div>'
            f'<span class="titulo">{esc(r["titulo"])}</span>{img_html}{desc_html}{pie}</div>'
            f'</div>')


def mostrar_lista(vista_df, hoy, clave, firma):
    """Lista paginada de convocatorias con botón Mostrar más."""
    if st.session_state.get("firma_" + clave) != firma:
        st.session_state["firma_" + clave] = firma
        st.session_state["visibles_" + clave] = PASO
    visibles = st.session_state.get("visibles_" + clave, PASO)
    total = len(vista_df)
    st.markdown(f"**{total}** {'convocatoria' if total == 1 else 'convocatorias'} con estos filtros")
    if total == 0:
        st.markdown('<div class="vacio">No hay convocatorias con estos filtros. '
                    'Prueba con otra palabra o quita alguna sección.</div>', unsafe_allow_html=True)
        return
    st.markdown("".join(fila_html(r, hoy) for _, r in vista_df.head(visibles).iterrows()),
                unsafe_allow_html=True)
    if total > visibles:
        if st.button(f"Mostrar más convocatorias ({total - visibles} restantes)",
                     key="mas_" + clave):
            st.session_state["visibles_" + clave] = visibles + PASO
            st.rerun()


hoy = pd.Timestamp(datetime.now(ZoneInfo("America/Mexico_City")).date())

if not CSV_PATH.exists():
    df = pd.DataFrame()
else:
    df = pd.read_csv(CSV_PATH, dtype=str, keep_default_na=False, encoding="utf-8-sig")

if not df.empty:
    for columna in ("titulo", "url", "fuente", "seccion", "descripcion", "fecha_cierre"):
        if columna not in df.columns:
            df[columna] = ""
    df["fecha_cierre"] = pd.to_datetime(df["fecha_cierre"], errors="coerce")

# Historial: data/historial.csv (publicadas + descartadas, con
# columna "estado"). Si aún no existe (no se ha vuelto a publicar
# desde que se añadió), se usa aprobadas.csv como fallback para no
# romper la vista.
if HISTORIAL_CSV.exists():
    df_hist = pd.read_csv(HISTORIAL_CSV, dtype=str, keep_default_na=False, encoding="utf-8-sig")
else:
    df_hist = df.copy()
if not df_hist.empty:
    for columna in ("titulo", "url", "fuente", "seccion", "descripcion",
                    "fecha_cierre", "estado"):
        if columna not in df_hist.columns:
            df_hist[columna] = ""
    df_hist["fecha_cierre"] = pd.to_datetime(df_hist["fecha_cierre"], errors="coerce")

# --- Barra lateral: título, navegación y filtros. ---
with st.sidebar:
    st.markdown(
        '<div class="side-titulo"><p class="inst">FES Acatlán – UNAM</p>'
        '<p class="nombre">Sistema Institucional de Monitoreo de Convocatorias</p></div>',
        unsafe_allow_html=True)
    vista = st.radio("Navegación", ["Dashboard", "Convocatorias", "Historial"])
    # Filtros sobre la base de la vista activa: Historial usa el
    # historial (con descartadas); las demás, solo publicadas.
    base_filtros = df_hist if vista == "Historial" else df
    busqueda = ""
    cat_elegidas = []
    fuente_elegida = "Todas"
    desde = hasta = None
    con_cerradas = False
    if not base_filtros.empty:
        busqueda = st.text_input("Buscar convocatorias...",
                                 placeholder="Palabra en título, descripción o fuente")
        categorias = [s for s in COLORES if s in set(base_filtros["seccion"])]
        cat_elegidas = st.multiselect("Categoría", categorias, default=categorias)
        fuentes = sorted({f for f in base_filtros["fuente"] if f})
        fuente_elegida = st.selectbox("Fuente", ["Todas"] + fuentes)
        fechas_validas = base_filtros["fecha_cierre"].dropna()
        if not fechas_validas.empty:
            fmin = fechas_validas.min().date()
            fmax = fechas_validas.max().date()
            desde = st.date_input("Cierre desde", value=fmin, min_value=fmin, max_value=fmax)
            hasta = st.date_input("Cierre hasta", value=fmax, min_value=fmin, max_value=fmax)
        if vista != "Historial":
            con_cerradas = st.checkbox("Incluir ya cerradas")

if df.empty and df_hist.empty:
    st.markdown(
        '<div class="hero"><p class="inst">FES Acatlán – UNAM</p><h1>Convocatorias</h1>'
        '<p class="dato">Todavía no hay convocatorias publicadas. Vuelve pronto.</p></div>',
        unsafe_allow_html=True)
    st.stop()


def aplicar_filtros(base, vista, busqueda, cat_elegidas, fuente_elegida,
                    desde, hasta, con_cerradas):
    v = base.copy()
    # Historial incluye siempre las cerradas; en las demás vistas solo
    # si se marca la casilla.
    if vista != "Historial" and not con_cerradas:
        v = v[v["fecha_cierre"].isna() | (v["fecha_cierre"].dt.normalize() >= hoy)]
    if busqueda:
        b = busqueda.lower()
        v = v[v.apply(
            lambda r: b in str(r["titulo"]).lower()
            or b in str(r["descripcion"]).lower()
            or b in str(r["fuente"]).lower(), axis=1)]
    if cat_elegidas:
        v = v[v["seccion"].isin(cat_elegidas)]
    if fuente_elegida != "Todas":
        v = v[v["fuente"] == fuente_elegida]
    if desde is not None and hasta is not None:
        # Sin fecha de cierre no se puede ubicar en el rango: se queda.
        # Comparar con Timestamp: .dt.date contra date rompe en
        # pandas ("Invalid comparison between dtype=datetime64 and date").
        v = v[v["fecha_cierre"].isna()
              | ((v["fecha_cierre"].dt.normalize() >= pd.Timestamp(desde))
                 & (v["fecha_cierre"].dt.normalize() <= pd.Timestamp(hasta)))]
    return v


base_vista = df_hist if vista == "Historial" else df
vista_df = aplicar_filtros(base_vista, vista, busqueda, cat_elegidas, fuente_elegida,
                           desde, hasta, con_cerradas)
firma = (vista, busqueda, tuple(cat_elegidas), fuente_elegida,
         str(desde), str(hasta), con_cerradas)

if vista == "Dashboard":
    abiertas = df[df["fecha_cierre"].isna() | (df["fecha_cierre"].dt.normalize() >= hoy)]
    urgentes = abiertas[abiertas["fecha_cierre"].notna()
                        & (abiertas["fecha_cierre"].dt.normalize() <= hoy + pd.Timedelta(days=15))]
    frase = f"<b>{len(abiertas)}</b> convocatorias abiertas"
    if len(urgentes):
        frase += f". <b>{len(urgentes)}</b> cierran en los próximos 15 días"
    st.markdown(
        f'<div class="hero"><p class="inst">FES Acatlán – UNAM</p>'
        f'<h1>Sistema Institucional de Monitoreo de Convocatorias</h1>'
        f'<p class="dato">{frase}.</p></div>',
        unsafe_allow_html=True)

    # Tarjetas de conteo por sección (totales del CSV, sin filtros).
    cols = st.columns(4)
    for (sec, color), col in zip(COLORES.items(), cols):
        n = int((df["seccion"] == sec).sum())
        with col:
            st.markdown(
                f'<div class="tarjeta" style="--c:{color};background:{TINTES[sec]}">'
                f'<div class="nombre">{esc(sec)}</div>'
                f'<div class="num">{n}</div>'
                f'<div class="sub">convocatorias</div></div>',
                unsafe_allow_html=True)

    col_g1, col_g2 = st.columns(2)
    with col_g1:
        st.markdown('<h2 class="seccion-titulo">Convocatorias por fuente</h2>',
                    unsafe_allow_html=True)
        top = vista_df["fuente"].replace("", "Sin fuente").value_counts().head(10)
        if top.empty:
            st.info("Sin datos con estos filtros.")
        else:
            st.bar_chart(pd.DataFrame({"Convocatorias": top.values}, index=top.index),
                         horizontal=True)
    with col_g2:
        st.markdown('<h2 class="seccion-titulo">Evolución temporal de convocatorias</h2>',
                    unsafe_allow_html=True)
        con_fecha = vista_df[vista_df["fecha_cierre"].notna()].copy()
        if con_fecha.empty:
            st.info("Sin fechas de cierre para graficar.")
        else:
            con_fecha["mes"] = con_fecha["fecha_cierre"].dt.to_period("M").dt.to_timestamp()
            serie = con_fecha.groupby("mes").size()
            serie = serie.reindex(
                pd.date_range(serie.index.min(), serie.index.max(), freq="MS"),
                fill_value=0)
            st.line_chart(pd.DataFrame({"Convocatorias": serie}))
            st.caption("Agrupadas por mes de fecha de cierre: el CSV no trae "
                       "fecha de detección.")

    st.markdown('<h2 class="seccion-titulo">Últimas convocatorias</h2>',
                unsafe_allow_html=True)
    ultimas = vista_df.sort_values("fecha_cierre", na_position="last").head(8)
    if ultimas.empty:
        st.markdown('<div class="vacio">No hay convocatorias con estos filtros.</div>',
                    unsafe_allow_html=True)
    else:
        st.markdown("".join(fila_html(r, hoy) for _, r in ultimas.iterrows()),
                    unsafe_allow_html=True)

elif vista == "Convocatorias":
    st.markdown('<h1 style="font-family:Fraunces,Georgia,serif;color:#002855;">'
                'Convocatorias</h1>', unsafe_allow_html=True)
    ordenada = vista_df.sort_values("fecha_cierre", na_position="last")
    mostrar_lista(ordenada, hoy, "convocatorias", firma)

else:  # Historial: publicadas y descartadas, incluidas las ya cerradas/vencidas.
    st.markdown('<h1 style="font-family:Fraunces,Georgia,serif;color:#002855;">'
                'Historial</h1>', unsafe_allow_html=True)
    st.write("Todas las convocatorias publicadas y las descartadas, incluidas "
             "las ya cerradas o vencidas, de la más reciente a la más antigua "
             "por fecha de cierre. Las descartadas llevan la marca «Descartada».")
    ordenada = vista_df.sort_values("fecha_cierre", ascending=False, na_position="last")
    mostrar_lista(ordenada, hoy, "historial", firma)

# Sección Avisos (editorial, aparte de las convocatorias).
if AVISOS_CSV.exists():
    df_avisos = pd.read_csv(AVISOS_CSV, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    if not df_avisos.empty:
        for columna in ("titulo", "descripcion", "imagen_url", "fecha_cierre"):
            if columna not in df_avisos.columns:
                df_avisos[columna] = ""
        df_avisos["fecha_cierre"] = pd.to_datetime(df_avisos["fecha_cierre"], errors="coerce")
        df_avisos = df_avisos.sort_values("fecha_cierre", na_position="last")
        st.markdown(
            f'<h2 style="font-family:Fraunces,Georgia,serif;color:#9b3a2a;margin:34px 0 14px;">'
            f'Avisos — {len(df_avisos)}</h2>',
            unsafe_allow_html=True)
        st.markdown("".join(aviso_html(r, hoy) for _, r in df_avisos.iterrows()),
                    unsafe_allow_html=True)

# Sección "¿Tienes una convocatoria nueva?" (formulario público).
# Solo aparece si SUGERENCIAS_FORM_URL está configurado (secrets o .env).
form_url = sugerencias_form_url()
if form_url:
    st.markdown(
        '<h2 style="font-family:Fraunces,Georgia,serif;color:#002855;margin:34px 0 8px;">'
        '¿Tienes una convocatoria nueva?</h2>'
        '<p style="color:#52606d;">Si conoces una convocatoria que debería '
        'aparecer en el boletín, compártela con nosotros.</p>'
        f'<a href="{esc(form_url)}" target="_blank" rel="noopener noreferrer" '
        'style="display:inline-block;background:#002855;color:#ffffff;'
        'padding:10px 18px;border-radius:10px;text-decoration:none;'
        'font-weight:700;">Proponer una convocatoria</a>',
        unsafe_allow_html=True)

# Contacto: el correo NO se muestra; el texto es "Boletín UIM" y el
# mailto apunta a la dirección real (CONTACTO_REUNION_EMAIL).
contacto = contacto_reunion()
destino = (f'<a href="mailto:{esc(contacto)}" style="color:#002855;font-weight:700;">Boletín UIM</a>'
           if contacto else "el correo de contacto del boletín")
st.markdown(
    f'<div class="contacto"><b>¿Dudas sobre cómo aplicar?</b> Escríbenos a {destino} para agendar una reunión.</div>',
    unsafe_allow_html=True)
