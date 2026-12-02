"""Verificación obligatoria de la v1.
Uso: python scripts/verify.py
Comprueba: py_compile, seed+migración en BD temporal, vista previa con
las 3 convocatorias semilla (cada una 1 vez, sin placeholders),
dry-run de Brevo, y extracción de fechas de un texto de ejemplo.
El smoke test de Streamlit se hace aparte (ver README).
"""
import compileall
import os
import re
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ["DATABASE_URL"] = f"sqlite:///{tempfile.mktemp(suffix='.db')}"
os.environ.pop("BREVO_API_KEY", None)

import config  # noqa: E402
from src.db import session as new_session  # noqa: E402
from src.models import Aviso, Convocatoria  # noqa: E402
from src.pdf_dates import extraer_fechas_texto  # noqa: E402
from src.render import build_avisos, check_no_placeholders, render_boletin  # noqa: E402
from src.seed import seed  # noqa: E402
from scripts.migrate_legacy import migrate  # noqa: E402

fallos = []


def check(nombre, cond, detalle=""):
    print(f"{'OK ' if cond else 'FALLO'} {nombre} {detalle}")
    if not cond:
        fallos.append(nombre)


ok_compile = compileall.compile_dir(str(ROOT / "src"), quiet=1, force=True)
ok_compile = ok_compile and compileall.compile_file(str(ROOT / "app.py"), quiet=1, force=True)
ok_compile = ok_compile and compileall.compile_file(str(ROOT / "dashboard_publico.py"), quiet=1, force=True)
ok_compile = ok_compile and compileall.compile_dir(str(ROOT / "pages"), quiet=1, force=True)
ok_compile = ok_compile and compileall.compile_dir(str(ROOT / "scripts"), quiet=1, force=True)
check("py_compile src/app/pages/scripts", bool(ok_compile))

res = seed(new_session())
check("seed convocatorias==3", res["convocatorias"] == 3, str(res))
check("seed descripciones==3", res["descripciones"] == 3, str(res))
check("seed usuarios==2", res["usuarios"] == 2, str(res))

mig = migrate()
check("migrate_legacy sin archivos no falla", isinstance(mig, dict), str(mig))

db = new_session()
convs = db.query(Convocatoria).filter(Convocatoria.estado == "aprobada").all()
html_text = render_boletin(convs, fecha_boletin="28 de noviembre de 2026")
out = ROOT / "data" / "email_preview.html"
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text(html_text, encoding="utf-8")
for c in convs:
    n = html_text.count(c.titulo)
    check(f"preview: '{c.titulo[:40]}...' aparece 1 vez", n == 1, f"veces={n}")
check("preview sin placeholders", check_no_placeholders(html_text) == [],
      str(check_no_placeholders(html_text)))
check("preview contiene diseño acordado",
      "#002855" in html_text and "#006847" in html_text and "760" in html_text)
# Diseño de tarjetas grandes (restaurado 2026-12-01 desde 94e7a58, el
# de la captura de Alex): hero "Boletín Semanal de Convocatorias",
# pills con conteos reales, encabezado de sección con su color y su
# conteo, tarjetas blancas en rejilla de 2 columnas con botón
# VER CONVOCATORIA. No es el diseño de filas ("Convocatorias de la
# semana") ni el compacto de cuadritos.
check("preview diseño tarjetas grandes",
      "Boletín Semanal" in html_text
      and "Resumen semanal — Convocatorias seleccionadas" in html_text
      and "Ver convocatoria &rarr;" in html_text
      and "Convocatorias<br>de la semana" not in html_text
      and "Más en México" not in html_text)
# Encabezado a tamaño NORMAL: padding 26px, franjas 8px, título 28px,
# subtítulo 17px, etiquetas 11px, intro 16px, botón 15px.
_tpl = (ROOT / "templates" / "boletin_template_email.html").read_text(encoding="utf-8")
check("encabezado normal: padding 26px y título 28px",
      "padding:26px 28px" in _tpl and "font-size:28px" in _tpl
      and "font-size:17px" in _tpl and "border-top:8px" in _tpl)
check("encabezado normal: sin medidas reducidas",
      "padding:13px 14px" not in _tpl and "border-top:4px" not in _tpl
      and "font-size:14px;font-weight:700;line-height:1.25" not in _tpl
      and "font-size:9px;line-height:1.35" not in _tpl)
# CERO emojis en el correo: ni pictogramas ni banderas (regionales) ni
# dingbats. La flecha "→" (U+2192, "Ver →") sí está permitida.
_EMOJI = re.compile(
    r"[\U0001F000-\U0001FAFF\U00002600-\U000027BF\U00002B00-\U00002BFF"
    r"\U0001F1E6-\U0001F1FF\u203C\u2049\uFE0F\u200D"
    r"\U00002190-\U00002191\U00002193-\U00002199\U00002B05-\U00002B07"
    r"\U00002934-\U00002935\U00002194-\U00002199]")
check("correo: cero emojis", not _EMOJI.findall(html_text),
      f"encontrados: {_EMOJI.findall(html_text)[:5]}")
# Las banderas SÍ van en este diseño (son la captura de Alex):
# imágenes flagcdn en el encabezado de sección y en las pills.
check("correo: banderas flagcdn en encabezado de sección",
      "flagcdn.com/w80/mx.png" in html_text)
# Banner navideño (solo este boletín): con navidad=True aparece,
# con navidad=False no, y nunca quedan placeholders.
html_navidad = render_boletin(convs, fecha_boletin="28 de noviembre de 2026",
                              navidad=True)
check("navidad: banner con el mensaje de Alex",
      "¡Felices fiestas!" in html_navidad
      and "último boletín de este año" in html_navidad
      and "regresa con nuevas convocatorias" in html_navidad
      and check_no_placeholders(html_navidad) == [])
check("navidad: sin navidad no hay banner",
      "¡Felices fiestas!" not in html_text)
# Contacto enmascarado: se ve "Boletín UIM", el mailto apunta a la
# dirección real de .env y la dirección nunca se muestra como texto.
import config as _config  # noqa: E402
_contacto_orig = _config.CONTACTO_REUNION_EMAIL
_config.CONTACTO_REUNION_EMAIL = "secretaria.academica.uima@acatlan.unam.mx"
html_contacto = render_boletin(convs, fecha_boletin="28 de noviembre de 2026")
_config.CONTACTO_REUNION_EMAIL = _contacto_orig
check("contacto: se muestra 'Boletín UIM', no el correo",
      "Boletín UIM" in html_contacto
      and ">secretaria.academica.uima@acatlan.unam.mx<" not in html_contacto
      and "uimaeost" not in html_contacto)
check("contacto: el mailto apunta a la dirección real",
      "mailto:secretaria.academica.uima@acatlan.unam.mx" in html_contacto)
# La fecha del boletín sí sale adentro del correo ({{FECHA_BOLETIN}}).
check("correo: la fecha del boletín aparece adentro",
      "28 de noviembre de 2026" in html_text)
# Pills de arriba: solo nombre y conteo, sin banderas, y saltan a su
# sección abajo en el mismo correo (#mexico...), no al dashboard.
_pill_mx = re.search(r'<a href="#mexico".*?</a>', html_text)
check("correo: pills sin banderas, solo nombre y conteo",
      _pill_mx is not None and "flagcdn" not in _pill_mx.group(0)
      and "México" in _pill_mx.group(0) and ">2<" in _pill_mx.group(0))
check("correo: pills apuntan a su sección abajo",
      'href="#mexico"' in html_text and 'href="#internacionales"' in html_text
      and "dashboard" not in (_pill_mx.group(0) if _pill_mx else ""))
check("correo: destinos de salto con id y name",
      '<a id="mexico" name="mexico"></a>' in html_text
      and '<a id="internacionales" name="internacionales"></a>' in html_text)
# Banner navideño aunque la plantilla sea vieja (sin el placeholder)
# y aunque no exista la plantilla navideña: cae a la normal.
_tpl_sin_banner = _tpl.replace("{{BANNER_NAVIDAD}}", "")
_ruta_vieja = Path(tempfile.mktemp(suffix=".html"))
_ruta_vieja.write_text(_tpl_sin_banner, encoding="utf-8")
_tpl_orig = _config.TEMPLATE_PATH
_tpl_nav_orig = _config.TEMPLATE_NAVIDAD_PATH
_config.TEMPLATE_PATH = _ruta_vieja
_config.TEMPLATE_NAVIDAD_PATH = Path(tempfile.mktemp(suffix=".html"))
html_navidad_vieja = render_boletin(convs, fecha_boletin="28 de noviembre de 2026",
                                     navidad=True)
_config.TEMPLATE_PATH = _tpl_orig
_config.TEMPLATE_NAVIDAD_PATH = _tpl_nav_orig
check("navidad: sale aunque la plantilla sea vieja",
      "¡Felices fiestas!" in html_navidad_vieja)

# Avisos editoriales: 3 casos (con imagen, sin imagen, sin fecha) + 1 inactivo.
from datetime import date as _date  # noqa: E402
avisos_prueba = [
    Aviso(titulo="Aviso con imagen", descripcion="Descripción del aviso",
          imagen_url="https://example.com/img.png",
          fecha_cierre=_date(2026, 12, 20), activo=True),
    Aviso(titulo="Aviso sin imagen", descripcion="Sin imagen ni fecha",
          imagen_url="", fecha_cierre=None, activo=True),
    Aviso(titulo="Aviso inactivo", descripcion="No debe salir",
          imagen_url="", fecha_cierre=None, activo=False),
]
db.add_all(avisos_prueba)
db.commit()
html_avisos = render_boletin(convs, fecha_boletin="28 de noviembre de 2026",
                             avisos=db.query(Aviso).all())
check("avisos: con imagen aparece", "Aviso con imagen" in html_avisos
      and "https://example.com/img.png" in html_avisos)
check("avisos: sin imagen y sin fecha aparece", "Aviso sin imagen" in html_avisos)
check("avisos: inactivo NO aparece", "Aviso inactivo" not in html_avisos)
check("avisos: sin placeholders", check_no_placeholders(html_avisos) == [])
check("avisos: sección propia", ">Avisos<" in html_avisos)
check("avisos: ancla id para saltar desde su pill",
      '<a id="avisos" name="avisos"></a>' in html_avisos)
# Sección de sugerencias en el correo: solo con SUGERENCIAS_FORM_URL.
_sug_orig = _config.SUGERENCIAS_FORM_URL
_config.SUGERENCIAS_FORM_URL = "https://forms.google.com/ejemplo-form"
html_sug = render_boletin(convs, fecha_boletin="28 de noviembre de 2026", navidad=False)
check("sugerencias: la sección sale en el correo con el Form",
      "¿Tienes una convocatoria nueva?" in html_sug
      and "https://forms.google.com/ejemplo-form" in html_sug)
_config.SUGERENCIAS_FORM_URL = ""
html_sin_sug = render_boletin(convs, fecha_boletin="28 de noviembre de 2026", navidad=False)
check("sugerencias: sin URL del Form no sale la sección",
      "¿Tienes una convocatoria nueva?" not in html_sin_sug)
_config.SUGERENCIAS_FORM_URL = _sug_orig
check("avisos: tarjeta blanca en rejilla",
      "Aviso con imagen" in html_avisos
      and "border:1px solid #e3e6ea" in html_avisos)
check("avisos: fecha larga",
      "Fecha límite:" in html_avisos and "20 de diciembre de 2026" in html_avisos)
# Desactivar: deja de aparecer.
avisos_prueba[0].activo = False
db.commit()
html_avisos2 = render_boletin(convs, fecha_boletin="28 de noviembre de 2026",
                              avisos=db.query(Aviso).filter_by(activo=True).all())
check("avisos: desactivado desaparece", "Aviso con imagen" not in html_avisos2)
# Export público con avisos (rutas temporales, no toca data/ real).
# Historial: 1 descartada y 1 detectada (sin revisar) antes de
# exportar, para probar qué entra y qué no.
db.add(Convocatoria(url="https://example.com/descartada-1", titulo="Descartada uno",
                    fuente="X", seccion="México", estado="descartada"))
db.add(Convocatoria(url="https://example.com/detectada-1", titulo="Detectada sin revisar",
                    fuente="X", seccion="México", estado="detectada"))
db.commit()
import scripts.exportar_publico as _exp  # noqa: E402
_exp.SALIDA = Path(tempfile.mktemp(suffix=".csv"))
_exp.SALIDA_AVISOS = Path(tempfile.mktemp(suffix=".csv"))
_exp.SALIDA_HISTORIAL = Path(tempfile.mktemp(suffix=".csv"))
n_c, n_a, n_h = _exp.main()
check("export: convocatorias==3, avisos activos==1 e historial==4",
      (n_c, n_a, n_h) == (3, 1, 4), f"{n_c},{n_a},{n_h}")
check("export: avisos.csv tiene al activo",
      "Aviso sin imagen" in _exp.SALIDA_AVISOS.read_text(encoding="utf-8-sig"))
_hist_txt = _exp.SALIDA_HISTORIAL.read_text(encoding="utf-8-sig")
check("export: historial.csv tiene descartada con estado",
      "Descartada uno" in _hist_txt and "descartada" in _hist_txt
      and "estado" in _hist_txt)
check("export: historial.csv NO lleva sin revisar",
      "Detectada sin revisar" not in _hist_txt)
check("export: aprobadas.csv NO lleva descartada",
      "Descartada uno" not in _exp.SALIDA.read_text(encoding="utf-8-sig"))
check("export: aprobadas.csv lleva imagen_url",
      "imagen_url" in _exp.SALIDA.read_text(encoding="utf-8-sig"))

# Límite 4 por sección en el correo (diseño de tarjetas grandes:
# rejilla de 2 columnas, 2x2 simétrico por sección). El encabezado
# muestra el conteo TOTAL y hay enlace "Ver las N convocatorias".
for i in range(5):
    db.add(Convocatoria(url=f"https://example.com/extra-{i}", titulo=f"Extra México {i}",
                        fuente="SECIHTI", seccion="México", estado="aprobada"))
db.commit()
convs7 = db.query(Convocatoria).filter(Convocatoria.estado == "aprobada").all()
html_limite = render_boletin(convs7, fecha_boletin="28 de noviembre de 2026",
                             limite_por_seccion=4)
check("correo: 4 por sección (simetría 2x2)",
      html_limite.count("Ver convocatoria &rarr;") == 5,
      f"botones Ver={html_limite.count('Ver convocatoria &rarr;')}")
check("correo: 4ª de México sí aparece", "Extra México 1" in html_limite)
check("correo: 5ª de México NO aparece", "Extra México 2" not in html_limite)
check("correo: encabezado sección con conteo total",
      "7 Convocatorias" in html_limite)
check("correo: enlace ver todas las de la sección",
      "Ver las 7 convocatorias de esta sección" in html_limite)
check("correo con límite sin placeholders", check_no_placeholders(html_limite) == [])
check("correo con límite: cero emojis", not _EMOJI.findall(html_limite))
# Fecha de cierre en formato largo "Fecha límite: 20 de noviembre
# de 2026" (diseño de tarjetas grandes, no el corto "Cierre: 20 nov").
# En Senior (sin otras) para que quede visible.
db.add(Convocatoria(url="https://example.com/con-fecha", titulo="Con fecha corta",
                    fuente="ERC", seccion="Investigadores senior",
                    fecha_cierre=_date(2026, 11, 20), estado="aprobada"))
db.commit()
convs_fecha = db.query(Convocatoria).filter(Convocatoria.estado == "aprobada").all()
html_fecha = render_boletin(convs_fecha, fecha_boletin="28 de noviembre de 2026",
                            limite_por_seccion=4)
check("correo: fecha larga 'Fecha límite: 20 de noviembre de 2026'",
      "Fecha límite:" in html_fecha and "20 de noviembre de 2026" in html_fecha)
check("correo: sin fecha corta en tarjetas",
      "Cierre: 20 nov" not in html_fecha)

# Dry-run Brevo (sin API key): no envía, genera preview.
from src.emailer import enviar_campana  # noqa: E402
from src.models import Campana, Destinatario  # noqa: E402
camp = Campana(nombre="Prueba verify", fecha_boletin="28 de noviembre de 2026")
db.add(camp)
db.commit()
db.add(Destinatario(email="prueba@example.com", nombre="Prueba", activo=True))
db.commit()
dest = db.query(Destinatario).all()
r = enviar_campana(db, camp, html_text, dest, dry_run=True)
check("dry-run Brevo no envía", r["dry_run"] and r["enviados"] == 1, str(r))
check("dry-run genera data/email_preview.html", out.exists())

# Fechas PDF (texto, no PDF real): "fecha límite: 12 de marzo de 2027"
hall = extraer_fechas_texto("La fecha límite para participar es el 12 de marzo de 2027.")
check("regex fecha español", bool(hall) and str(hall[0][0]) == "2027-03-12"
      and hall[0][1] >= 0.9, str(hall))

# Botones de borrado en Revisión (BD temporal).
from src.db import eliminar_aprobadas, eliminar_todas_convocatorias  # noqa: E402
from src.models import Auditoria  # noqa: E402
_revision_src = (ROOT / "pages" / "01_Revision.py").read_text(encoding="utf-8")
check("revisión: botón eliminar aprobadas",
      "Eliminar todas las aprobadas" in _revision_src)
check("revisión: botón eliminar todo el scraping",
      "Eliminar todo lo encontrado por el scraping" in _revision_src)
check("revisión: confirmación en dos pasos",
      "confirmar_eliminar_aprobadas" in _revision_src
      and "confirmar_eliminar_todas" in _revision_src
      and "Sí, eliminar" in _revision_src)
# Eliminar aprobadas: solo 'aprobada' y 'en_boletin'.
_aprob_antes = db.query(Convocatoria).filter(
    Convocatoria.estado.in_(["aprobada", "en_boletin"])).count()
db.add_all([
    Convocatoria(url="https://example.com/del-ap1", titulo="Borrar ap1",
                 fuente="X", seccion="México", estado="aprobada"),
    Convocatoria(url="https://example.com/del-ap2", titulo="Borrar ap2",
                 fuente="X", seccion="México", estado="aprobada"),
    Convocatoria(url="https://example.com/del-eb1", titulo="Borrar en_boletin",
                 fuente="X", seccion="México", estado="en_boletin"),
    Convocatoria(url="https://example.com/del-det", titulo="Queda detectada",
                 fuente="X", seccion="México", estado="detectada"),
    Convocatoria(url="https://example.com/del-env", titulo="Queda enviada",
                 fuente="X", seccion="México", estado="enviada"),
])
db.commit()
n_del = eliminar_aprobadas(db, "prueba")
check("borrado aprobadas: n correcto", n_del == _aprob_antes + 3, f"n={n_del}")
check("borrado aprobadas: detectada intacta",
      db.query(Convocatoria).filter_by(titulo="Queda detectada").count() == 1)
check("borrado aprobadas: enviada intacta",
      db.query(Convocatoria).filter_by(titulo="Queda enviada").count() == 1)
check("borrado aprobadas: queda en auditoría",
      db.query(Auditoria).filter_by(accion="eliminar_aprobadas").count() == 1)
# Eliminar todo: toda la tabla de convocatorias, nada más.
_avisos_antes = db.query(Aviso).count()
_dest_antes = db.query(Destinatario).count()
_total_antes = db.query(Convocatoria).count()
n_todo = eliminar_todas_convocatorias(db, "prueba")
check("borrado total: n correcto", n_todo == _total_antes, f"n={n_todo}")
check("borrado total: 0 convocatorias",
      db.query(Convocatoria).count() == 0)
check("borrado total: avisos intactos",
      db.query(Aviso).count() == _avisos_antes)
check("borrado total: destinatarios intactos",
      db.query(Destinatario).count() == _dest_antes)
check("borrado total: queda en auditoría",
      db.query(Auditoria).filter_by(accion="eliminar_todas_convocatorias").count() == 1)

# Borrado total: lo pueden hacer AMBOS roles (decisión de Alex
# 2026-11-30). La página de Revisión solo exige login
# (require_login), sin require_admin; la función recibe el usuario
# que lo ejecuta y lo deja en auditoría.
from src.models import Usuario  # noqa: E402
_admin_u = db.query(Usuario).filter_by(rol="admin").first()
_colab_u = db.query(Usuario).filter_by(rol="colaborador").first()
check("roles: semilla trae admin y colaborador",
      _admin_u is not None and _colab_u is not None,
      f"admin={_admin_u.username if _admin_u else None} "
      f"colab={_colab_u.username if _colab_u else None}")
check("revisión: borrado total sin gating de rol",
      "require_admin(" not in _revision_src
      and "import require_admin" not in _revision_src)
db.add_all([
    Convocatoria(url="https://example.com/rol-1", titulo="Rol uno",
                 fuente="X", seccion="México", estado="aprobada"),
    Convocatoria(url="https://example.com/rol-2", titulo="Rol dos",
                 fuente="X", seccion="México", estado="descartada"),
])
db.commit()
n_rol = eliminar_todas_convocatorias(db, _colab_u.username)
check("borrado total como colaborador: borra todo",
      n_rol == 2 and db.query(Convocatoria).count() == 0, f"n={n_rol}")
check("borrado total como colaborador: queda en auditoría con su usuario",
      db.query(Auditoria).filter_by(
          accion="eliminar_todas_convocatorias",
          usuario=_colab_u.username).count() == 1)

# Dashboard público rediseñado (imagen de Alex, 2026-11-30): sidebar
# con navegación, tarjetas de conteo, gráficas y lista. Solo
# revisiones de código fuente: el render se prueba con smoke test.
_dash_src = (ROOT / "dashboard_publico.py").read_text(encoding="utf-8")
check("dashboard: sidebar con navegación",
      "st.sidebar" in _dash_src and '"Dashboard"' in _dash_src
      and '"Convocatorias"' in _dash_src and '"Historial"' in _dash_src)
check("dashboard: sidebar ya no se oculta",
      "stSidebarNav" not in _dash_src
      and 'section[data-testid="stSidebar"]' not in _dash_src)
check("dashboard: tarjetas de conteo por sección",
      "tarjeta" in _dash_src and "convocatorias" in _dash_src)
check("dashboard: gráficas por fuente y temporal",
      "Convocatorias por fuente" in _dash_src
      and "Evolución temporal de convocatorias" in _dash_src
      and "st.bar_chart" in _dash_src and "st.line_chart" in _dash_src)
check("dashboard: filtros en sidebar",
      "Buscar convocatorias" in _dash_src and "Categoría" in _dash_src
      and "Fuente" in _dash_src and "Cierre desde" in _dash_src)
check("dashboard: sin sección Tecnología", "Tecnología" not in _dash_src)
check("dashboard: cero emojis", not _EMOJI.findall(_dash_src),
      f"encontrados: {_EMOJI.findall(_dash_src)[:5]}")
check("dashboard: sin banderas flagcdn", "flagcdn" not in _dash_src)
check("dashboard: sigue leyendo aprobadas.csv y avisos.csv",
      "aprobadas.csv" in _dash_src and "avisos.csv" in _dash_src)
check("dashboard: Historial lee historial.csv con fallback",
      "HISTORIAL_CSV" in _dash_src and "historial.csv" in _dash_src
      and "df_hist" in _dash_src and "fallback" in _dash_src)
check("dashboard: descartadas marcadas en Historial",
      "Descartada" in _dash_src and 'class="descartada"' in _dash_src
      and "descartada" in _dash_src)
check("dashboard: aviso de cerradas ocultas por defecto",
      "Incluir ya cerradas" in _dash_src)

# Destinatarios con el formato de los CSV de Alex (2026-11-30):
# role, gender, firstName, lastName, email, emailStatus, selected, notes.
# emailStatus se ignora; selected vacío = sí; role vacío en externos.
import pandas as _pd  # noqa: E402
from src.destinatarios_io import (  # noqa: E402
    COLUMNAS_CSV, destinatarios_para_envio, exportar_destinatarios,
    historial_destinatario, importar_destinatarios)
from src.models import Campana as _Campana, Envio as _Envio  # noqa: E402
_df_ext = _pd.DataFrame([
    {"role": "", "gender": "F", "firstName": "Ana", "lastName": "López",
     "email": "ana@externo.org", "emailStatus": "pendiente",
     "selected": "true", "notes": "externa"},
    {"role": "", "gender": "M", "firstName": "Luis", "lastName": "Pérez",
     "email": "luis@externo.org", "emailStatus": "enviado",
     "selected": "false", "notes": ""},
    {"role": "", "gender": "", "firstName": "Sin", "lastName": "Correo",
     "email": "", "emailStatus": "", "selected": "true", "notes": ""},
    {"role": "", "gender": "F", "firstName": "Marta", "lastName": "Ruiz",
     "email": "marta@externo.org", "emailStatus": "",
     "selected": "", "notes": ""},
])
_res_ext = importar_destinatarios(db, _df_ext)
check("destinatarios: externos 3 nuevos, 1 sin email, 1 selected=no, "
      "1 selected vacío",
      (_res_ext["nuevos"], _res_ext["sin_email"],
       _res_ext["seleccionados_no"], _res_ext["seleccionados_vacios"])
      == (3, 1, 1, 1), str(_res_ext))
_df_int = _pd.DataFrame([
    {"role": "Docente", "gender": "F", "firstName": "Ana", "lastName": "López",
     "email": "ana@externo.org", "emailStatus": "x",
     "selected": "true", "notes": "ahora interna"},
])
_res_int = importar_destinatarios(db, _df_int)
check("destinatarios: mismo email actualiza, no duplica",
      (_res_int["nuevos"], _res_int["actualizados"]) == (0, 1),
      str(_res_int))
_ana = db.query(Destinatario).filter_by(email="ana@externo.org").first()
check("destinatarios: rol actualizado a Docente, emailStatus ignorado",
      _ana is not None and _ana.rol == "Docente"
      and _ana.nombre == "Ana López" and _ana.seleccionado is True)
_para_envio = destinatarios_para_envio(db)
_emails_envio = {d.email for d in _para_envio}
check("destinatarios: lista de envío excluye selected=no",
      "ana@externo.org" in _emails_envio
      and "marta@externo.org" in _emails_envio
      and "luis@externo.org" not in _emails_envio,
      str(sorted(_emails_envio)))
_camp_hist = _Campana(nombre="Historial verify",
                     fecha_boletin="30 de noviembre de 2026")
db.add(_camp_hist)
db.commit()
db.add(_Envio(campana_id=_camp_hist.id, email="ana@externo.org",
              estado="enviado"))
db.commit()
_hist = historial_destinatario(db, "ana@externo.org")
check("destinatarios: historial por persona trae la campaña",
      len(_hist) == 1 and _hist[0]["estado"] == "enviado"
      and _hist[0]["campana"] == "Historial verify", str(_hist))
_df_out = exportar_destinatarios(db)
check("destinatarios: export trae las 8 columnas del CSV",
      list(_df_out.columns) == list(COLUMNAS_CSV), str(list(_df_out.columns)))
check("destinatarios: export emailStatus deriva del último envío",
      _df_out.set_index("email").loc["ana@externo.org", "emailStatus"]
      == "enviado"
      and _df_out.set_index("email").loc["marta@externo.org", "emailStatus"]
      == "pendiente")

# Descripción solo en las aprobadas (las que van para el correo):
# Revisión ya no trae text_area de descripción en el formulario de
# pendientes; hay uno solo, en la sección de aprobadas, con su botón.
_rev_src = (ROOT / "pages" / "01_Revision.py").read_text(encoding="utf-8")
check("revision: un solo text_area de descripción",
      _rev_src.count('st.text_area("Descripción"') == 1,
      f"veces={_rev_src.count(chr(34) + 'Descripción' + chr(34))}")
check("revision: descripción después de 'Convocatorias aprobadas' "
      "y antes del formulario de pendientes",
      _rev_src.index("Convocatorias aprobadas")
      < _rev_src.index('st.text_area("Descripción"')
      < _rev_src.rindex("for c in pendientes:"))
check("revision: pendientes ya no guardan descripción al aprobar",
      "c.descripcion = descripcion" not in _rev_src)
check("revision: aprobadas tienen botón Guardar descripción",
      "Guardar descripción" in _rev_src
      and "editar_descripcion" in _rev_src)

# Cambio de contraseña: la semilla de .env solo crea el usuario si no
# existe; cambiar .env no cambia el hash. scripts/cambiar_password.py
# actualiza el hash en la BD y lo verifica.
from scripts.cambiar_password import cambiar as _cambiar  # noqa: E402
from src.auth import check_password as _check_pw  # noqa: E402
_admin = db.query(Usuario).filter_by(username="admin").first()
check("password: usuario admin existe en BD temporal", _admin is not None)
if _admin is not None:
    _viejo_ok = _check_pw("admin123", _admin.password_hash)
    check("password: cambiar actualiza el hash y la nueva funciona",
          _cambiar(db, "admin", "nueva-segura-2026") and _check_pw(
              "nueva-segura-2026",
              db.query(Usuario).filter_by(username="admin").first().password_hash))
    check("password: la vieja ya no funciona",
          not _check_pw("admin123",
                        db.query(Usuario).filter_by(username="admin").first().password_hash)
          if _viejo_ok else True)
    check("password: usuario inexistente devuelve False",
          _cambiar(db, "nadie", "x" * 8) is False)

# Destinatarios: dos campos separados, internos y externos, no uno solo.
_dest_src = (ROOT / "pages" / "04_Destinatarios.py").read_text(encoding="utf-8")
check("destinatarios: campo separado de internos",
      'key="csv_internos"' in _dest_src
      and "CSV de internos" in _dest_src
      and "Internos (FES Acatlán)" in _dest_src)
check("destinatarios: campo separado de externos",
      'key="csv_externos"' in _dest_src
      and "CSV de externos" in _dest_src
      and "Externos (fuera de FES)" in _dest_src)
check("destinatarios: ya no hay un solo campo genérico",
      'st.file_uploader("Importar CSV"' not in _dest_src)
check("destinatarios: aviso si el archivo va en el campo equivocado",
      "¿No es el de internos?" in _dest_src
      and "¿No es el de externos?" in _dest_src)

# Sugerencias: crear a mano, aprobar (crea el Aviso sin
# duplicar), descartar, importar del CSV del Form (con sus 7
# columnas exactas) y páginas del panel.
from src.sugerencias_io import (  # noqa: E402
    aprobar_sugerencia, crear_sugerencia, descartar_sugerencia,
    importar_sugerencias_sheet)
from src.models import Sugerencia as _Sug  # noqa: E402
_sug = crear_sugerencia(db, "Ana Pérez", "ana@example.com",
                        "Beca de prueba", "Descripción de prueba",
                        _date(2027, 1, 15),
                        "https://example.com/img.png",
                        "https://example.com/beca-prueba")
check("sugerencias: crear guarda pendiente",
      _sug.id is not None and _sug.estado == "pendiente"
      and _sug.titulo == "Beca de prueba")
_av_sug = aprobar_sugerencia(db, "admin", _sug)
check("sugerencias: aprobar crea el aviso",
      _av_sug is not None and _av_sug.activo is True
      and _av_sug.titulo == "Beca de prueba"
      and _av_sug.imagen_url == "https://example.com/img.png"
      and db.query(_Sug).filter_by(id=_sug.id).first().estado == "aprobada"
      and db.query(Convocatoria).filter_by(
          url="https://example.com/beca-prueba").count() == 0)
_av_sug2 = aprobar_sugerencia(db, "admin", _sug)
check("sugerencias: aprobar dos veces no duplica el aviso",
      _av_sug2.id == _av_sug.id
      and db.query(Aviso).filter_by(
          titulo="Beca de prueba").count() == 1)
_sug2 = crear_sugerencia(db, "Luis", "luis@example.com", "Otra beca",
                         "", None, "", "https://example.com/otra")
descartar_sugerencia(db, "admin", _sug2)
check("sugerencias: descartar marca descartada",
      db.query(_Sug).filter_by(id=_sug2.id).first().estado == "descartada")
_csv_sug = Path(tempfile.mktemp(suffix=".csv"))
_csv_sug.write_text(
    "Nombre de la persona,Correo,Nombre de la convocatoria,Descripción,"
    "Fecha de cierre,Imagen (URL),URL de la convocatoria original\n"
    "María,maria@example.com,Beca del Form,Descripción del form,"
    "15/02/2027,https://example.com/f.png,https://example.com/beca-form\n"
    "Sin URL,sinurl@example.com,Beca sin URL,Sin URL,01/03/2027,,"
    "\n", encoding="utf-8-sig")
_res_sug = importar_sugerencias_sheet(db, str(_csv_sug))
check("sugerencias: import del Form crea la pendiente",
      _res_sug == {"nuevas": 1, "ya_existian": 0, "sin_url": 1},
      str(_res_sug))
_res_sug2 = importar_sugerencias_sheet(db, str(_csv_sug))
check("sugerencias: segundo import no duplica",
      _res_sug2 == {"nuevas": 0, "ya_existian": 1, "sin_url": 1},
      str(_res_sug2))
_csv_malo = Path(tempfile.mktemp(suffix=".csv"))
_csv_malo.write_text("nombre,correo\nAna,ana@example.com\n",
                     encoding="utf-8-sig")
try:
    importar_sugerencias_sheet(db, str(_csv_malo))
    check("sugerencias: CSV con columnas distintas avisa", False)
except ValueError as _exc:
    check("sugerencias: CSV con columnas distintas avisa",
          "Nombre de la persona" in str(_exc), str(_exc))
_pag_sug = (ROOT / "pages" / "09_Sugerencias.py").read_text(encoding="utf-8")
check("sugerencias: página con los 7 campos en orden",
      _pag_sug.index('st.text_input("Nombre de la persona")')
      < _pag_sug.index('st.text_input("Correo")')
      < _pag_sug.index('st.text_input("Nombre de la convocatoria")')
      < _pag_sug.index('st.text_area("Descripción")')
      < _pag_sug.index('st.date_input("Fecha de cierre"')
      < _pag_sug.index('st.text_input("Imagen (URL')
      < _pag_sug.index('st.text_input("URL de la convocatoria original"'))
check("sugerencias: página importa del Form y aprueba/descarta",
      "Importar respuestas del Form" in _pag_sug
      and "aprobar_sugerencia" in _pag_sug
      and "descartar_sugerencia" in _pag_sug)
_dash_src2 = (ROOT / "dashboard_publico.py").read_text(encoding="utf-8")
check("dashboard: sección '¿Tienes una convocatoria nueva?'",
      "¿Tienes una convocatoria nueva?" in _dash_src2
      and "Proponer una convocatoria" in _dash_src2)
check("dashboard: contacto enmascarado como Boletín UIM",
      "Boletín UIM" in _dash_src2)
check("dashboard: fila muestra la imagen de la convocatoria",
      'r.get("imagen_url"' in _dash_src2)

# Reinicio del sistema (SOLO ADMIN): va AL FINAL porque vacía la BD
# temporal. Con datos de prueba: vacía contenido, deja usuarios y
# auditoría, guarda respaldo y lo registra.
from src.db import reiniciar_sistema as _reiniciar  # noqa: E402
from src.models import Auditoria as _Aud  # noqa: E402
db.add(Convocatoria(url="https://example.com/reinicio-1",
                    titulo="Para reiniciar", fuente="X", seccion="México",
                    estado="aprobada"))
db.add(Destinatario(email="reinicio@example.com", nombre="R"))
db.add(Aviso(titulo="Aviso reinicio", activo=True))
db.commit()
_antes_usuarios = db.query(Usuario).count()
_respaldo_dir = Path(tempfile.mkdtemp(prefix="respaldo-verify-"))
_res = _reiniciar(db, "admin", respaldo_dir=_respaldo_dir)
check("reinicio: vacía convocatorias, destinatarios y avisos",
      db.query(Convocatoria).count() == 0
      and db.query(Destinatario).count() == 0
      and db.query(Aviso).count() == 0
      and db.query(_Sug).count() == 0)
check("reinicio: deja usuarios y contraseñas",
      db.query(Usuario).count() == _antes_usuarios
      and db.query(Usuario).filter_by(username="admin").first() is not None)
check("reinicio: queda registrado en auditoría",
      db.query(_Aud).filter_by(accion="reiniciar_sistema").count() >= 1)
check("reinicio: respaldo con CSV por tabla",
      (_respaldo_dir / "convocatorias.csv").exists()
      and (_respaldo_dir / "destinatarios.csv").exists()
      and "Para reiniciar" in (_respaldo_dir / "convocatorias.csv")
      .read_text(encoding="utf-8-sig"))
_pag_reinicio = (ROOT / "pages" / "08_Reinicio.py").read_text(encoding="utf-8")
check("reinicio: página solo admin con confirmación en dos pasos",
      "require_admin" in _pag_reinicio
      and "confirmar_reinicio" in _pag_reinicio
      and "reiniciar_sistema" in _pag_reinicio)
check("reinicio: página dice qué no toca",
      "contraseñas" in _pag_reinicio and ".env" in _pag_reinicio)

# Fecha del correo: Campañas y Vista previa usan la fecha de hoy por
# defecto (no la fija "28 de noviembre") y la campaña en borrador
# sigue la fecha del campo de arriba (así asunto y cuerpo coinciden).
_camp_src = (ROOT / "pages" / "03_Campanas.py").read_text(encoding="utf-8")
_vp_src = (ROOT / "pages" / "02_Vista_previa.py").read_text(encoding="utf-8")
check("fechas: fecha de hoy por defecto, no la fija de noviembre",
      "formatear_fecha_es(datetime.now())" in _camp_src
      and "formatear_fecha_es(datetime.now())" in _vp_src
      and "28 de noviembre de 2026" not in _camp_src
      and "28 de noviembre de 2026" not in _vp_src)
check("fechas: la campaña sigue la fecha del campo de arriba",
      "camp.fecha_boletin = fecha" in _camp_src
      and "fecha_camp" in _camp_src
      and 'if camp.estado == "enviada"' in _camp_src)
# Contacto: el valor por defecto ya es la dirección nueva y Vista
# previa muestra cuál está activa (para verlo sin abrir el .env).
_config_src = (ROOT / "config.py").read_text(encoding="utf-8")
check("contacto: valor por defecto es la dirección nueva",
      "secretaria.academica.uima@acatlan.unam.mx" in _config_src)
check("contacto: Vista previa muestra la dirección activa",
      "Contacto del boletín" in _vp_src
      and "reinicia Streamlit" in _vp_src)

# Sugerencias: el import acepta el ID suelto, el enlace de la hoja
# o el CSV publicado (el error de Alex era pegar solo el ID).
from src.sugerencias_io import _resolver_csv_url  # noqa: E402
check("sugerencias: ID suelto se vuelve enlace CSV",
      _resolver_csv_url("ABC123xyz") ==
      "https://docs.google.com/spreadsheets/d/ABC123xyz/export?format=csv")
check("sugerencias: enlace de la hoja se vuelve enlace CSV",
      _resolver_csv_url("https://docs.google.com/spreadsheets/d/ABC123xyz/edit?gid=0#gid=0") ==
      "https://docs.google.com/spreadsheets/d/ABC123xyz/export?format=csv")
check("sugerencias: enlace CSV publicado se deja tal cual",
      _resolver_csv_url("https://docs.google.com/spreadsheets/d/ABC123xyz/export?format=csv") ==
      "https://docs.google.com/spreadsheets/d/ABC123xyz/export?format=csv")
check("sugerencias: archivo local se deja tal cual",
      _resolver_csv_url(str(_csv_sug)) == str(_csv_sug))

# Revisión: descripción solo en las 4 por sección que van al correo.
_rev_src = (ROOT / "pages" / "01_Revision.py").read_text(encoding="utf-8")
check("revision: descripción solo en las 4 por sección del correo",
      "en_correo" in _rev_src and "_items[:4]" in _rev_src
      and "if c.id not in en_correo" in _rev_src)
check("revision: fuera de las 4 se avisa sin descripción",
      "No sale en el correo" in _rev_src)

# Campañas: los 3 envíos (dry-run, prueba, real) pasan navidad al
# render; antes la lambda no lo pasaba y el correo enviado salía
# sin banner aunque en Vista previa sí se veía.
check("campañas: los 3 envíos pasan navidad al render",
      _camp_src.count("navidad=navidad") == 5)
# El envío usa el mismo render que la vista previa: la lambda de
# Campañas con navidad=True lleva el banner.
# Ojo: la prueba de reinicio (arriba) borró la BD temporal, así
# que los objetos `convs` ya no existen: se usan objetos nuevos.
from datetime import date as _date  # noqa: E402
from src.models import Destinatario as _DEnvio  # noqa: E402
_convs_envio = [
    Convocatoria(url="https://example.com/mx-1", titulo="Prueba México 1",
                 fuente="SECIHTI", seccion="México",
                 fecha_cierre=_date(2026, 12, 15), estado="aprobada",
                 descripcion="Descripción de prueba."),
    Convocatoria(url="https://example.com/mx-2", titulo="Prueba México 2",
                 fuente="ANUIES", seccion="México", fecha_cierre=None,
                 estado="aprobada", descripcion=""),
    Convocatoria(url="https://example.com/int-1", titulo="Prueba Internacional 1",
                 fuente="ERC", seccion="Internacionales",
                 fecha_cierre=_date(2026, 12, 20), estado="aprobada",
                 descripcion="Descripción de prueba."),
]
_d_envio = _DEnvio(email="prueba@example.com", nombre="Prueba",
                   licenciatura="Matemáticas")
html_envio = render_boletin(_convs_envio, fecha_boletin="1 de diciembre de 2026",
                            destinatario=_d_envio, limite_por_seccion=4,
                            navidad=True)
html_envio_sin = render_boletin(_convs_envio, fecha_boletin="1 de diciembre de 2026",
                                destinatario=_d_envio, limite_por_seccion=4,
                                navidad=False)
check("envío: el correo enviado lleva el banner navideño",
      "¡Felices fiestas!" in html_envio)
check("envío: sin navidad no lleva banner",
      "¡Felices fiestas!" not in html_envio_sin)

# Vista previa: como se envía (4 por sección) y editor de
# descripción ahí mismo, solo de las 4 del correo.
check("vista previa: muestra las 4 por sección como se envía",
      "limite_por_seccion=limite" in _vp_src
      and "limite = None if ver_todas else 4" in _vp_src)
check("vista previa: editor de descripción de las 4 del correo",
      "Descripciones de las tarjetas del correo" in _vp_src
      and "en_correo" in _vp_src
      and "Guardar descripción" in _vp_src)
check("vista previa: avisa si falta la URL del Form",
      "SUGERENCIAS_FORM_URL" in _vp_src
      and "¿Tienes una convocatoria nueva?" in _vp_src)

# Destinatarios: dar de alta revierte una baja.
_dest_src = (ROOT / "pages" / "04_Destinatarios.py").read_text(encoding="utf-8")
check("destinatarios: existe dar de alta",
      "Dar de alta" in _dest_src
      and "dado_de_baja = False" in _dest_src
      and "activo = True" in _dest_src
      and '"alta"' in _dest_src)

# Secciones: una convocatoria con la sección escrita distinto
# ("Senior", "Investigadores Senior") salía del correo en silencio.
from src.models import normalizar_seccion as _norm  # noqa: E402
check("seccion: normaliza variantes conocidas",
      _norm("Senior") == "Investigadores senior"
      and _norm("Investigadores Senior") == "Investigadores senior"
      and _norm("ERC") == "Investigadores senior"
      and _norm("mexico") == "México"
      and _norm("Internacional") == "Internacionales"
      and _norm("Aviso") == "Avisos"
      and _norm("Becas") == "Becas")
from datetime import date as _date  # noqa: E402
_convs_sec = [
    Convocatoria(url="https://example.com/s1", titulo="Senior Mayuscula",
                 fuente="ERC", seccion="Investigadores Senior",
                 fecha_cierre=_date(2026, 12, 15), estado="aprobada"),
    Convocatoria(url="https://example.com/s2", titulo="Senior Corto",
                 fuente="ERC", seccion="Senior",
                 fecha_cierre=_date(2026, 12, 15), estado="aprobada"),
    Convocatoria(url="https://example.com/s3", titulo="Senior ERC",
                 fuente="ERC", seccion="ERC",
                 fecha_cierre=_date(2026, 12, 15), estado="aprobada"),
    Convocatoria(url="https://example.com/b1", titulo="Beca Rara",
                 fuente="Prueba", seccion="Becas",
                 fecha_cierre=_date(2026, 12, 15), estado="aprobada"),
]
html_sec = render_boletin(_convs_sec, fecha_boletin="1 de diciembre de 2026",
                          limite_por_seccion=4, navidad=False)
check("seccion: variantes de Senior salen en el correo",
      "Senior Mayuscula" in html_sec
      and "Senior Corto" in html_sec
      and "Senior ERC" in html_sec
      and "Investigadores senior" in html_sec)
check("seccion: una sección desconocida sigue sin salir",
      "Beca Rara" not in html_sec)
_scrap_src = (ROOT / "src" / "scraper.py").read_text(encoding="utf-8")
_mig_src = (ROOT / "scripts" / "migrate_legacy.py").read_text(encoding="utf-8")
check("seccion: scraper, migración y Revisión normalizan",
      "normalizar_seccion(" in _scrap_src
      and "normalizar_seccion(" in _mig_src
      and "normalizar_seccion(" in _rev_src)
check("seccion: Vista previa avisa de secciones desconocidas",
      "sección desconocida" in _vp_src)

# Imágenes de avisos: el enlace del visor de imagetourls es una
# página HTML, no la imagen; se extrae la URL directa del parámetro u.
from src.models import extraer_url_imagen as _img  # noqa: E402
check("imagen: extrae la directa del visor de imagetourls",
      _img("https://imagetourls.com/es/v?u=https%3A%2F%2Fcdn.imagetourls.com%2Fuploads%2FtyImg%2Fk4Mqkas0.jpg")
      == "https://cdn.imagetourls.com/uploads/tyImg/k4Mqkas0.jpg"
      and _img("https://cdn.imagetourls.com/uploads/tyImg/k4Mqkas0.jpg")
      == "https://cdn.imagetourls.com/uploads/tyImg/k4Mqkas0.jpg"
      and _img("") == ""
      and _img("https://example.com/foto.png") == "https://example.com/foto.png")
_avisos_src = (ROOT / "pages" / "07_Avisos.py").read_text(encoding="utf-8")
_sug_page_src = (ROOT / "pages" / "09_Sugerencias.py").read_text(encoding="utf-8")
check("imagen: Avisos y Sugerencias usan la URL directa y previsualizan",
      "extraer_url_imagen(" in _avisos_src
      and "extraer_url_imagen(" in _sug_page_src
      and "st.image(aviso.imagen_url" in _avisos_src
      and "Imagen actual" in _avisos_src)

# Sugerencias: al aprobar se crea el Aviso (ya no la Convocatoria).
# La sugerencia aprobada se publica en la sección Avisos y se
# gestiona en la página Avisos (activar/desactivar/editar).
from src.models import Sugerencia as _Sug  # noqa: E402
from src.sugerencias_io import (  # noqa: E402
    aprobar_sugerencia as _aprobar,
    pasar_sugerencia_a_aviso as _pasar,
)
from datetime import date as _date2  # noqa: E402
_db2 = new_session()
_s_new = _Sug(nombre_persona="Ana", correo_persona="ana@example.com",
              titulo="Beca nueva", descripcion="Desc",
              fecha_cierre=_date2(2026, 12, 20),
              imagen_url="https://example.com/foto.jpg",
              url="https://example.com/nueva", estado="pendiente")
_db2.add(_s_new)
_db2.commit()
_av_new = _aprobar(_db2, "admin", _s_new)
check("sugerencia: aprobar crea el Aviso (no la Convocatoria)",
      _av_new.titulo == "Beca nueva"
      and _av_new.descripcion == "Desc"
      and _av_new.imagen_url == "https://example.com/foto.jpg"
      and _av_new.fecha_cierre == _date2(2026, 12, 20)
      and _av_new.activo is True
      and _s_new.estado == "aprobada"
      and _s_new.aviso_id == _av_new.id
      and _db2.query(Convocatoria).filter_by(
          url="https://example.com/nueva").count() == 0)
_c_det = Convocatoria(url="https://example.com/dup",
                      titulo="Convocatoria duplicada",
                      fuente="SECIHTI", seccion="México", estado="detectada")
_db2.add(_c_det)
_db2.commit()
_s_dup = _Sug(nombre_persona="Ana", correo_persona="ana@example.com",
              titulo="Convocatoria duplicada", descripcion="Desc",
              url="https://example.com/dup", estado="pendiente")
_db2.add(_s_dup)
_db2.commit()
_av_dup = _aprobar(_db2, "admin", _s_dup)
check("sugerencia: aprobar con URL duplicada descarta la tarjeta",
      _av_dup.titulo == "Convocatoria duplicada"
      and _c_det.estado == "descartada"
      and _db2.query(Convocatoria).filter_by(
          url="https://example.com/dup").count() == 1)
_s_old = _Sug(nombre_persona="Ana", correo_persona="ana@example.com",
              titulo="Aprobada vieja", url="https://example.com/vieja",
              estado="aprobada")
_db2.add(_s_old)
_db2.commit()
_av_old = _pasar(_db2, "admin", _s_old)
_av_old2 = _pasar(_db2, "admin", _s_old)
check("sugerencia: pasar una aprobada vieja a Avisos es idempotente",
      _av_old.id == _av_old2.id
      and _s_old.aviso_id == _av_old.id
      and _db2.query(Aviso).filter_by(
          titulo="Aprobada vieja").count() == 1)
_db2.close()
check("sugerencias: página con Pasar a Avisos y sin selector de sección",
      "Pasar a Avisos" in _sug_page_src
      and "Sección al aprobar" not in _sug_page_src
      and "pasar_sugerencia_a_aviso" in _sug_page_src)
check("avisos: historial y desactivar todos",
      "Historial de avisos" in _avisos_src
      and "Desactivar todos" in _avisos_src
      and "desactivar_todos_avisos" in _avisos_src
      and "Auditoria" in _avisos_src)

# Diseño navideño completo (mock de Fin de Año): plantilla
# navideña + franja bastón de caramelo + tarjetas con marco
# rojo/dorado, tag con arbolito y botón rojo.
_tpl_nav = (ROOT / "templates" / "boletin_template_navidad.html").read_text(encoding="utf-8")
check("navidad: existe la plantilla navideña",
      "Edición Especial" in _tpl_nav
      and "BOLETÍN NAVIDEÑO" in _tpl_nav.upper()
      and "Ver dashboard completo" in _tpl_nav
      and "{{BANNER_NAVIDAD}}" in _tpl_nav
      and "{{CONTENT}}" in _tpl_nav)
html_navidad = render_boletin(_convs_envio, fecha_boletin="1 de diciembre de 2026",
                              limite_por_seccion=4, navidad=True)
check("navidad: el render usa la plantilla navideña",
      "Edición Especial" in html_navidad
      and "BOLETÍN NAVIDEÑO" in html_navidad.upper()
      and "Ver dashboard completo" in html_navidad
      and "#fdf8ec" in html_navidad)
check("navidad: encabezado con franja bastón de caramelo",
      "repeating-linear-gradient(45deg,#a31621 0 12px,#ffffff 12px 24px)" in html_navidad)
check("navidad: tarjetas con marco rojo/dorado y tag con arbolito",
      "border:2px solid #a31621" in html_navidad
      and "border:1px solid #b38e2d" in html_navidad
      and "🎄 México" in html_navidad)
check("navidad: botón rojo en las tarjetas",
      "background:#a31621" in html_navidad)
check("navidad: sin navidad no hay diseño navideño",
      "Edición Especial" not in html_envio_sin
      and "🎄 México" not in html_envio_sin
      and "repeating-linear-gradient" not in html_envio_sin)
check("navidad: el banner es carta con párrafos separados",
      html_navidad.count("¡Felices fiestas!") == 1
      and "Este es el último boletín de este año." in html_navidad
      and "Les deseamos unas excelentes vacaciones" in html_navidad
      and "Desde la Secretaría Académica de Investigación-UIMA" in html_navidad
      and "¡Estén atentos!" in html_navidad
      and "¡Felices fiestas y un 2027 lleno de éxitos!" in html_navidad)

print()
if fallos:
    print("VERIFICACIÓN FALLIDA:", fallos)
    sys.exit(1)
print("VERIFICACIÓN OK")
