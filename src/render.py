"""Render del boletín con la plantilla real del proyecto viejo.
Diseño de tarjetas grandes de Alex (restaurado 2026-12-01 desde el
commit 94e7a58, el de la captura: encabezado de sección con su color
y su conteo, tarjetas blancas en rejilla de 2 columnas con botón VER
CONVOCATORIA). El correo lleva como máximo 4 por sección (2x2,
simétrico); Vista previa muestra todas. Las pills de arriba solo
llevan nombre y conteo (sin banderas) y saltan a su sección abajo
en el mismo correo (#mexico...), no al dashboard: el destino es un
<a> vacío con id y name antes de cada encabezado (así lo piden los
clientes que sí soportan saltos). Ojo: Gmail (web y app) NO soporta
saltos dentro del mismo correo: ahí la pill no hace nada, y eso le
pasa a cualquier boletín; en Apple Mail y Outlook sí saltan.
Sección "Avisos" editorial aparte, después de las convocatorias,
y sección "¿Tienes una convocatoria nueva?" con el botón al Form
(solo si SUGERENCIAS_FORM_URL está en .env). Diseño navideño
completo (navidad=True, el mock de Fin de Año de Alex): plantilla
navideña (encabezado "Edición Especial de Fin de Año", fondo
crema, botón rojo), encabezados con franja bastón de caramelo,
tarjetas con marco rojo + dorado, tag con arbolito y botón rojo.
Banner navideño (el mensaje de felices fiestas) va dentro de la
plantilla navideña; si la plantilla navideña no existe en la
copia, se usa la normal + el banner. El correo de contacto se
muestra enmascarado como "Boletín UIM": la dirección real solo
va en el mailto (CONTACTO_REUNION_EMAIL en .env). Tablas y
estilos inline solamente (Gmail/Outlook).
html_escape se define localmente con str.replace (regla del proyecto viejo).
"""
import re
from datetime import datetime

import config
from src.models import normalizar_seccion

MESES_ES = ["enero", "febrero", "marzo", "abril", "mayo", "junio",
            "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]


def html_escape(text) -> str:
    return (str(text or "")
            .replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace('"', "&quot;").replace("'", "&#x27;"))


def formatear_fecha_es(fecha) -> str:
    if isinstance(fecha, str):
        return fecha
    if fecha is None:
        return ""
    return f"{fecha.day} de {MESES_ES[fecha.month - 1]} de {fecha.year}"


SECTION_CONFIG = {
    "México": {"id": "mexico", "color": "#006847", "bg": "#e2f1e8",
               "sec_icon": '<img src="https://flagcdn.com/w80/mx.png" alt="" width="32" style="display:block;width:32px;height:auto;border-radius:4px;border:1px solid #ffffff;">',
               "chip_icon": '<img src="https://flagcdn.com/w80/mx.png" alt="" width="22" style="display:block;width:22px;height:auto;border-radius:3px;border:1px solid #e3e6ea;">',
               "desc": "Convocatorias nacionales: direcciones de centros públicos, becas, estancias y apoyos a la publicación científica.",
               "count_suffix": "convocatorias · SECIHTI", "more_label": "Más en México"},
    "Internacionales": {"id": "internacionales", "color": "#1f5f6b", "bg": "#e0efef",
               "sec_icon": '<img src="https://flagcdn.com/w80/un.png" alt="" width="32" style="display:block;width:32px;height:auto;border-radius:4px;border:1px solid #ffffff;">',
               "chip_icon": '<img src="https://flagcdn.com/w80/un.png" alt="" width="22" style="display:block;width:22px;height:auto;border-radius:3px;border:1px solid #e3e6ea;">',
               "desc": "Programas de la Unión Europea, fundaciones y organismos internacionales abiertos a perfiles de México.",
               "count_suffix": "convocatorias y programas", "more_label": "Más internacionales"},
    "Investigadores senior": {"id": "senior", "color": "#8a6d1d", "bg": "#f7ecd0",
               "sec_icon": '<img src="https://flagcdn.com/w80/eu.png" alt="" width="32" style="display:block;width:32px;height:auto;border-radius:4px;border:1px solid #ffffff;">',
               "chip_icon": '<img src="https://flagcdn.com/w80/eu.png" alt="" width="22" style="display:block;width:22px;height:auto;border-radius:3px;border:1px solid #e3e6ea;">',
               "desc": "Financiamiento europeo de frontera para trayectorias consolidadas y para quienes están formando su propio grupo.",
               "count_suffix": "convocatorias · ERC", "more_label": "Otras modalidades del ERC"},
    "Avisos": {"id": "avisos", "color": "#9b3a2a", "bg": "#fbe9e2",
               "sec_icon": '<span style="display:inline-block;width:32px;height:24px;border-radius:4px;background:#ffffff;color:#9b3a2a;text-align:center;font-size:16px;font-weight:800;line-height:24px;">!</span>',
               "chip_icon": '<span style="display:inline-block;width:22px;height:17px;border-radius:3px;background:#fbe9e2;color:#9b3a2a;text-align:center;font-size:12px;font-weight:800;line-height:17px;">!</span>',
               "desc": "Convocatorias internas, exámenes internacionales y herramientas útiles para investigar y comunicar ciencia.",
               "count_suffix": "avisos", "more_label": "Recursos para investigar y comunicar"},
}

ORDER = ["México", "Internacionales", "Investigadores senior", "Avisos"]


def _card(item, cfg, navidad=False):
    color, bg = cfg["color"], cfg["bg"]
    titulo = item.titulo
    fuente = item.fuente or ""
    link = item.url or "#"
    if not link.startswith(("http://", "https://", "mailto:")):
        link = "#"
    fecha = formatear_fecha_es(item.fecha_cierre) if item.fecha_cierre else "Sin fecha"
    desc = (item.descripcion or "").strip()
    if navidad:
        # Tarjeta grande en modo navideño: marco rojo y botón rojo.
        color = "#a31621"
    return (
        f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="border-collapse:separate;background:{bg};border:2px solid {color};border-top:8px solid {color};border-radius:16px;margin:0 0 14px 0;">'
        f'<tr><td style="padding:22px;text-align:left;">'
        f'<div style="font-family:Georgia,\'Times New Roman\',Times,serif;font-size:20px;font-weight:800;color:{color};line-height:1.3;margin:0 0 6px 0;">{html_escape(titulo)}</div>'
        + (f'<p style="margin:0 0 10px 0;font-size:13px;line-height:1.5;color:#7a8a99;">{html_escape(fuente)}</p>' if fuente else "")
        + (f'<p style="margin:0 0 14px 0;font-size:15px;line-height:1.65;color:#243b53;">{html_escape(desc)}</p>' if desc else "")
        + f'<div style="margin:0 0 16px 0;font-size:13px;color:#52606d;line-height:1.5;">Fuente: <b style="color:#102a43;">{html_escape(fuente)}</b>&nbsp;&nbsp;Fecha límite: <b style="color:#102a43;">{html_escape(fecha)}</b></div>'
        f'<a href="{html_escape(link)}" style="display:inline-block;background:{color};color:#ffffff;text-decoration:none;padding:10px 18px;border-radius:999px;font-size:13px;font-weight:800;letter-spacing:1px;text-transform:uppercase;line-height:1.4;">Ver convocatoria &rarr;</a>'
        f'</td></tr></table>'
    )


def _compact(item, cfg, navidad=False):
    color, bg = cfg["color"], cfg["bg"]
    link = item.url or "#"
    if not link.startswith(("http://", "https://", "mailto:")):
        link = "#"
    fuente = (item.fuente or "").strip()
    fuente_td = (f'<td valign="middle" align="right" style="font-family:Arial,Helvetica,sans-serif;font-size:12.5px;font-weight:600;color:#7a8a99;white-space:nowrap;padding-left:12px;">{html_escape(fuente)}</td>'
                 if fuente else "")
    if navidad:
        # Tarjetita compacta en modo navideño: fondo crema y borde dorado.
        bg = "#fdf8ec"
        borde = "border:2px solid #b38e2d;"
    else:
        borde = f"border:2px solid {color};"
    return (
        f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="border-collapse:separate;background:{bg};{borde}border-radius:12px;margin:0 0 8px 0;">'
        f'<tr><td style="padding:12px 16px;text-align:left;">'
        f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="border-collapse:collapse;"><tr>'
        f'<td valign="middle" style="font-family:Arial,Helvetica,sans-serif;font-size:15px;font-weight:600;line-height:1.45;color:#102a43;"><a href="{html_escape(link)}" style="color:#102a43;text-decoration:none;font-family:Arial,Helvetica,sans-serif;font-size:15px;font-weight:600;line-height:1.45;">{html_escape(item.titulo)}</a></td>'
        f'{fuente_td}'
        f'<td valign="middle" align="right" style="padding-left:12px;"><a href="{html_escape(link)}" style="color:{color};text-decoration:none;font-family:Arial,Helvetica,sans-serif;font-size:17px;font-weight:800;line-height:1;">&#8250;</a></td>'
        f'</tr></table></td></tr></table>'
    )


def _card_grid(item, cfg, navidad=False, nombre_seccion=None):
    """Tarjeta blanca de la rejilla (2 columnas), estilo del mock de Alex.

    Tag de sección, título, "Fecha límite: ...", fuente y botón
    "VER CONVOCATORIA" del color de la sección. Tablas + inline.
    En modo navideño (el mock de Fin de Año): marco rojo + marco
    dorado interior, tag con arbolito, acebo arriba a la derecha,
    copo abajo y botón rojo.
    nombre_seccion: nombre canónico de la sección para el tag (el
    de build_content); si no se pasa, se usa item.seccion.
    """
    color = cfg["color"]
    titulo = item.titulo
    fuente = (item.fuente or "").strip()
    link = item.url or "#"
    if not link.startswith(("http://", "https://", "mailto:")):
        link = "#"
    fecha = formatear_fecha_es(item.fecha_cierre) if item.fecha_cierre else "Sin fecha"
    desc = (item.descripcion or "").strip()
    if navidad:
        borde = "border:2px solid #a31621;"
        relleno = "6px"
        marco = '<div style="border:1px solid #b38e2d;border-radius:8px;padding:12px;">'
        cierre_marco = "</div>"
        tag = (f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="border-collapse:collapse;"><tr>'
               f'<td valign="middle" style="text-align:left;"><span style="display:inline-block;background:{cfg["bg"]};color:{color};border:1px solid {color};border-radius:999px;padding:2px 10px;font-size:12px;font-weight:700;">🎄 {html_escape(nombre_seccion or item.seccion or "")}</span></td>'
               f'<td valign="middle" align="right" style="font-size:16px;">🎄</td>'
               f'</tr></table>')
        btn_bg = "#a31621"
        nieve = '<div style="text-align:right;font-size:14px;color:#b38e2d;margin-top:8px;">❄</div>'
    else:
        borde = "border:1px solid #e3e6ea;"
        relleno = "16px"
        marco = ""
        cierre_marco = ""
        tag = (f'<span style="display:inline-block;background:{cfg["bg"]};color:{color};border:1px solid {color};border-radius:999px;padding:2px 10px;font-size:12px;font-weight:700;">{html_escape(nombre_seccion or item.seccion or "")}</span>')
        btn_bg = color
        nieve = ""
    return (
        f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="border-collapse:separate;background:#ffffff;{borde}border-radius:12px;">'
        f'<tr><td style="padding:{relleno};text-align:left;">'
        f'{marco}{tag}'
        f'<div style="font-size:17px;font-weight:800;color:#102a43;line-height:1.3;margin:10px 0 8px 0;"><a href="{html_escape(link)}" style="color:#102a43;text-decoration:none;">{html_escape(titulo)}</a></div>'
        + (f'<p style="margin:0 0 10px 0;font-size:14px;line-height:1.55;color:#33414f;">{html_escape(desc)}</p>' if desc else "")
        + f'<div style="font-size:13px;color:#52606d;line-height:1.6;">Fecha límite: <b style="color:#102a43;">{html_escape(fecha)}</b>'
        + (f'<br>Fuente: <b style="color:#102a43;">{html_escape(fuente)}</b>' if fuente else "")
        + f'</div>'
        f'<div style="margin-top:12px;"><a href="{html_escape(link)}" style="display:inline-block;background:{btn_bg};color:#ffffff;text-decoration:none;padding:9px 16px;border-radius:999px;font-size:12px;font-weight:800;letter-spacing:1px;text-transform:uppercase;">Ver convocatoria &rarr;</a></div>'
        f'{nieve}{cierre_marco}'
        f'</td></tr></table>'
    )


def _grid(tarjetas):
    """Rejilla de 2 columnas con tablas (lo que respeta el correo)."""
    if not tarjetas:
        return ""
    filas = []
    for i in range(0, len(tarjetas), 2):
        par = tarjetas[i:i + 2]
        celdas = "".join(
            f'<td class="stack-column" width="50%" valign="top" style="padding:0 6px 12px 6px;">{t}</td>'
            for t in par)
        if len(par) == 1:
            celdas += '<td class="stack-column" width="50%" valign="top" style="padding:0 6px 12px 6px;"></td>'
        filas.append(f"<tr>{celdas}</tr>")
    return ('<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" '
            'style="border-collapse:collapse;margin:0 -6px 6px -6px;">' + "".join(filas) + "</table>")


def _aviso_card(aviso, cfg, navidad=False):
    """Tarjeta de aviso editorial: imagen (si hay URL pública), título,
    descripción y fecha de cierre si hay. Sin enlace: los avisos no
    tienen URL propia. En modo navideño: marco rojo + dorado y tag
    con arbolito, como las tarjetas del mock de Fin de Año."""
    color = cfg["color"]
    titulo = aviso.titulo
    desc = (aviso.descripcion or "").strip()
    fecha = formatear_fecha_es(aviso.fecha_cierre) if aviso.fecha_cierre else ""
    imagen = (aviso.imagen_url or "").strip()
    img_html = ""
    if imagen.startswith(("http://", "https://")):
        img_html = (f'<img src="{html_escape(imagen)}" alt="" width="600" '
                    f'style="display:block;width:100%;max-width:600px;height:auto;border:0;border-radius:8px;margin-bottom:12px;">')
    if navidad:
        borde = "border:2px solid #a31621;"
        relleno = "6px"
        marco = '<div style="border:1px solid #b38e2d;border-radius:8px;padding:12px;">'
        cierre_marco = "</div>"
        tag = "🎄 Aviso"
    else:
        borde = "border:1px solid #e3e6ea;"
        relleno = "16px"
        marco = ""
        cierre_marco = ""
        tag = "Aviso"
    return (
        f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="border-collapse:separate;background:#ffffff;{borde}border-radius:12px;">'
        f'<tr><td style="padding:{relleno};text-align:left;">'
        f'{marco}<span style="display:inline-block;background:{cfg["bg"]};color:{color};border:1px solid {color};border-radius:999px;padding:2px 10px;font-size:12px;font-weight:700;">{tag}</span>'
        f'<div style="font-size:17px;font-weight:800;color:#102a43;line-height:1.3;margin:10px 0 8px 0;">{html_escape(titulo)}</div>'
        + img_html
        + (f'<p style="margin:0 0 10px 0;font-size:14px;line-height:1.55;color:#33414f;">{html_escape(desc)}</p>' if desc else "")
        + (f'<div style="font-size:13px;color:#52606d;line-height:1.6;">Fecha límite: <b style="color:#102a43;">{html_escape(fecha)}</b></div>' if fecha else "")
        + f'{cierre_marco}</td></tr></table>'
    )


def _encabezado_seccion(cfg, titulo, conteo, navidad=False):
    """Encabezado de sección: ancla vacía (id + name, destino de las
    pills) + franja bastón de caramelo en modo navideño + barra con
    el color de la sección, su icono, su título y su conteo.
    La franja lleva background-color rojo sólido de respaldo: en
    clientes sin gradiente (Outlook) se ve la franja roja."""
    franja = ""
    margen = "34px 0 6px 0"
    radio = "border-radius:10px;"
    if navidad:
        franja = ('<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="border-collapse:collapse;margin:34px 0 0 0;">'
                  '<tr><td style="background-color:#a31621;background:repeating-linear-gradient(45deg,#a31621 0 12px,#ffffff 12px 24px);height:8px;border-radius:10px 10px 0 0;font-size:0;line-height:0;">&nbsp;</td></tr></table>')
        margen = "0 0 6px 0"
        radio = "border-radius:0 0 10px 10px;"
    copo = '<td valign="middle" align="right" style="font-size:18px;color:#e3c46d;padding-left:8px;">❄</td>' if navidad else ""
    return (
        f'<a id="{cfg["id"]}" name="{cfg["id"]}"></a>'
        f'{franja}'
        f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="border-collapse:collapse;background:{cfg["color"]};{radio}margin:{margen};">'
        f'<tr><td style="padding:12px 16px;text-align:left;"><table role="presentation" cellpadding="0" cellspacing="0" border="0" style="border-collapse:collapse;"><tr>'
        f'<td valign="middle" style="padding-right:10px;">{cfg["sec_icon"]}</td>'
        f'<td valign="middle" style="font-size:22px;font-weight:800;color:#ffffff;line-height:1.25;">{titulo}</td>'
        f'<td valign="middle" align="right" style="font-size:13px;font-weight:700;color:#ffffff;line-height:1.4;padding-left:12px;white-space:nowrap;">{conteo}</td>'
        f'{copo}'
        f'</tr></table></td></tr></table>'
    )


def build_avisos(avisos, navidad=False):
    """Sección "Avisos" editorial, aparte de las convocatorias.

    Solo avisos activos (la página de Avisos y el export ya filtran,
    pero aquí se vuelve a filtrar por seguridad). Si no hay ninguno,
    devuelve ''.
    """
    activos = [a for a in (avisos or []) if getattr(a, "activo", True)]
    if not activos:
        return ""
    cfg = SECTION_CONFIG["Avisos"]
    color, bg = cfg["color"], cfg["bg"]
    parts = [
        _encabezado_seccion(cfg, "Avisos", f"{len(activos)} avisos", navidad),
        f'<p style="margin:8px 0 16px 0;font-size:15px;color:#52606d;line-height:1.6;">{html_escape(cfg["desc"])}</p>',
        _grid([_aviso_card(a, cfg, navidad) for a in activos]),
    ]
    return "\n".join(parts)


def build_content(convocatorias, dashboard_url="", limite_por_seccion=None, navidad=False):
    """CONTENT de la plantilla, a partir de objetos Convocatoria.

    Diseño del mock de Alex: pills con el conteo REAL por sección
    (total de aprobadas en ese envío, antes del límite de 5),
    encabezado de sección con su color y su conteo, y tarjetas
    blancas en rejilla de 2 columnas con botón VER CONVOCATORIA.
    limite_por_seccion: si es un número, cada sección muestra como
    máximo esa cantidad de tarjetas (en el correo: 4 por sección).
    Si es None, se muestran todas (Vista previa / dashboard).
    En modo navideño: pills crema con borde rojo, encabezados con
    franja bastón de caramelo y copos, tarjetas con marco rojo +
    dorado, tag con arbolito y botón rojo (el mock de Fin de Año).
    """
    por_seccion = {s: [] for s in ORDER}
    for c in convocatorias:
        # La sección se normaliza al agrupar ("Senior" o
        # "Investigadores Senior" van a "Investigadores senior"):
        # antes, una convocatoria con la sección escrita distinto
        # no salía en el correo y no había ningún aviso.
        por_seccion.setdefault(normalizar_seccion(c.seccion), []).append(c)
    totales = {s: len(items) for s, items in por_seccion.items()}
    if limite_por_seccion:
        por_seccion = {s: items[:limite_por_seccion] for s, items in por_seccion.items()}
    parts = []
    visibles = [s for s in ORDER if totales.get(s)]
    if visibles:
        fondo_pills = "#fdf8ec" if navidad else "#ffffff"
        borde_pills = "#a31621" if navidad else "#e3e6ea"
        parts.append(f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="border-collapse:collapse;background:{fondo_pills};border:1px solid {borde_pills};border-radius:14px;margin:0 0 18px 0;"><tr><td align="center" style="padding:14px;text-align:center;">')
        for s in visibles:
            cfg = SECTION_CONFIG[s]
            n = totales[s]
            # La pill salta a su sección ABAJO en el mismo correo
            # (#mexico, #internacionales...), no al dashboard.
            href = f"#{cfg['id']}"
            nombre_pill = "México" if s == "México" else s
            parts.append(f'<a href="{html_escape(href)}" style="display:inline-block;margin:0 4px 8px 4px;padding:8px 14px;background:{cfg["bg"]};border:1px solid {cfg["color"]};border-radius:999px;color:{cfg["color"]};text-decoration:none;font-size:14px;font-weight:700;">{html_escape(nombre_pill)}&nbsp;<span style="background:#ffffff;color:{cfg["color"]};border-radius:999px;padding:1px 8px;font-size:12px;font-weight:800;">{n}</span></a>')
        parts.append('</td></tr></table>')
    for s in ORDER:
        items = por_seccion.get(s) or []
        if not items:
            continue
        cfg = SECTION_CONFIG[s]
        color, bg = cfg["color"], cfg["bg"]
        total = totales[s]
        parts.append(_encabezado_seccion(cfg, html_escape(s), f"{total} Convocatorias", navidad))
        parts.append(f'<p style="margin:8px 0 16px 0;font-size:15px;color:#52606d;line-height:1.6;">{html_escape(cfg["desc"])}</p>')
        parts.append(_grid([_card_grid(it, cfg, navidad, nombre_seccion=s) for it in items]))
        if total > len(items):
            href = dashboard_url or f"#{cfg['id']}"
            parts.append(f'<p style="margin:4px 0 8px 0;text-align:center;"><a href="{html_escape(href)}" style="display:inline-block;background:#eef0f2;color:#102a43;text-decoration:none;font-size:14px;font-weight:700;padding:9px 18px;border-radius:999px;">Ver las {total} convocatorias de esta sección &darr;</a></p>')
    return "\n".join(parts) if parts else '<p style="margin:0;color:#52606d;line-height:1.6;font-size:15px;">No hay convocatorias para mostrar.</p>'


def _es_para_ti(item, destinatario):
    """True si la convocatoria coincide con el perfil del destinatario.

    Coincide por área (item.area.nombre == destinatario.area) o por
    licenciatura: la palabra del perfil aparece en título/descripción/
    fuente, con sinónimos básicos (Derecho/Abogado, Ciencia de Datos).
    Si el destinatario no tiene perfil ni área, no hay "Para ti".
    """
    if destinatario is None:
        return False
    lic = (getattr(destinatario, "licenciatura", "") or "").strip().lower()
    area_d = (getattr(destinatario, "area", "") or "").strip().lower()
    if area_d and getattr(item, "area", None) and (item.area.nombre or "").lower() == area_d:
        return True
    if not lic:
        return False
    texto = f"{item.titulo} {item.descripcion or ''} {item.fuente or ''}".lower()
    claves = [lic]
    if "derecho" in lic or "abogad" in lic:
        claves += ["abogado", "derecho", "jurídico", "legal"]
    if "datos" in lic:
        claves += ["datos", "ciencia de datos"]
    if "medic" in lic:
        claves += ["medicina", "salud"]
    return any(k in texto for k in claves if len(k) >= 4)


def build_para_ti(convocatorias, destinatario, limite=5, navidad=False):
    """Sección 'Para ti' al inicio del boletín, solo si hay coincidencias.

    Encabezado azul UNAM #002855 con franja dorada. Si no hay ninguna
    convocatoria para ese perfil, devuelve '' (no se inventa nada).
    En el correo se muestran como máximo `limite` (5 por defecto).
    """
    if destinatario is None:
        return ""
    para_ti = [c for c in convocatorias if _es_para_ti(c, destinatario)]
    if not para_ti:
        return ""
    if limite:
        para_ti = para_ti[:limite]
    perfil = (getattr(destinatario, "licenciatura", "") or "").strip()
    area = (getattr(destinatario, "area", "") or "").strip()
    perfil_txt = perfil or area or "tu perfil"
    parts = [
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="border-collapse:collapse;background:#002855;border-radius:10px;margin:0 0 6px 0;">'
        '<tr><td style="padding:12px 16px;text-align:left;border-bottom:4px solid #b38e2d;">'
        '<div style="font-size:22px;font-weight:800;color:#ffffff;line-height:1.25;">Para ti tenemos estas convocatorias</div>'
        f'<div style="font-size:14px;color:#e3c46d;line-height:1.5;margin-top:4px;">Seleccionadas según tu perfil: {html_escape(perfil_txt)}</div>'
        '</td></tr></table>',
    ]
    for it in para_ti:
        cfg = SECTION_CONFIG.get(it.seccion, SECTION_CONFIG["México"])
        parts.append(_compact(it, cfg, navidad))
    return "\n".join(parts)


def build_banner_navidad():
    """Banner navideño, solo para el último boletín del año.

    El mensaje es el de Alex: último boletín del año, vacaciones,
    reencuentro en 2027 y la Secretaría Académica de
    Investigación-UIMA. Cada párrafo es un <p> propio: los saltos
    de línea dentro de un <p> no se ven en HTML (se colapsan a un
    espacio) y por eso el texto largo salía como un solo bloque.
    El texto largo va alineado a la izquierda; solo el título y el
    cierre van centrados. El saludo "¡Felices fiestas!" sale una
    vez como título y una vez en el cierre, no tres veces.
    En modo navideño todo el correo ya es navideño (plantilla de
    Fin de Año), así que el banner va en crema con marco rojo y
    estrellas doradas.
    """
    return (
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="border-collapse:separate;background:#fdf8ec;border:2px solid #a31621;border-radius:12px;margin:0 0 18px 0;">'
        '<tr><td style="padding:18px 20px;text-align:center;">'
        '<div style="color:#b38e2d;font-size:14px;letter-spacing:6px;line-height:1;">★&nbsp;★&nbsp;★</div>'
        '<div style="font-family:Georgia,\'Times New Roman\',Times,serif;font-size:24px;font-weight:700;color:#a31621;line-height:1.3;margin-top:8px;">¡Felices fiestas!</div>'
        '<p style="margin:8px 0 0 0;font-size:15px;line-height:1.6;color:#243b53;">Este es el último boletín de este año. El siguiente boletín regresa con nuevas convocatorias.</p>'
        '<div style="color:#b38e2d;font-size:14px;line-height:1;margin:14px 0 0 0;">❄</div>'
        '<div style="text-align:left;">'
        '<p style="margin:12px 0 0 0;font-size:15px;line-height:1.6;color:#243b53;">Les deseamos unas excelentes vacaciones, una temporada llena de alegría, descanso y buenos momentos. Esperamos reencontrarnos en 2027, con nuevos proyectos, grandes ideas y una participación activa en las convocatorias nacionales e internacionales.</p>'
        '<p style="margin:12px 0 0 0;font-size:15px;line-height:1.6;color:#243b53;">Desde la Secretaría Académica de Investigación-UIMA, seguiremos trabajando para acercarles nuevas oportunidades de financiamiento, investigación y colaboración académica.</p>'
        '<p style="margin:12px 0 0 0;font-size:15px;line-height:1.6;color:#243b53;">¡Estén atentos! El próximo año tendremos más información, nuevas iniciativas y muchas sorpresas.</p>'
        '</div>'
        '<p style="margin:16px 0 0 0;font-size:17px;font-weight:700;line-height:1.5;color:#a31621;">¡Felices fiestas y un 2027 lleno de éxitos!</p>'
        '</td></tr></table>'
    )


def build_sugerencias():
    """Sección "¿Tienes una convocatoria nueva?" al final del correo,
    con el botón al Google Form público.

    Solo sale si SUGERENCIAS_FORM_URL está en .env; si no está, no
    sale nada (el Form lo crea Alex en su cuenta de Google)."""
    url = (config.SUGERENCIAS_FORM_URL or "").strip()
    if not url:
        return ""
    return (
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="border-collapse:collapse;background:#f7ecd0;border:1px solid #b38e2d;border-radius:10px;margin:34px 0 6px 0;">'
        '<tr><td style="padding:20px;text-align:center;">'
        '<div style="font-size:20px;font-weight:800;color:#102a43;">¿Tienes una convocatoria nueva?</div>'
        '<div style="font-size:14px;color:#243b53;margin:8px 0 14px 0;">Si conoces una convocatoria que no está en este boletín, propónla y la revisamos.</div>'
        f'<a href="{html_escape(url)}" style="display:inline-block;padding:10px 22px;background:#002855;color:#ffffff;border-radius:999px;text-decoration:none;font-size:14px;font-weight:700;">Proponer una convocatoria</a>'
        '</td></tr></table>'
    )


def build_contacto():
    """Bloque final: dudas de cómo aplicar -> correo para una reunión.

    Solo aparece si CONTACTO_REUNION_EMAIL está en .env. Si está vacío,
    no se inventa ningún correo. La dirección NO se muestra: el texto
    visible es "Boletín UIM" y el mailto apunta a la dirección real
    de .env (secretaria.academica.uima@acatlan.unam.mx).
    """
    email = (config.CONTACTO_REUNION_EMAIL or "").strip()
    if not email:
        return ""
    return (
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="border-collapse:separate;background:#fdf6dd;border:2px solid #8a6d1d;border-top:8px solid #b38e2d;border-radius:12px;margin:24px 0 0 0;">'
        '<tr><td style="padding:16px;text-align:left;">'
        '<div style="font-size:16px;font-weight:800;color:#002855;line-height:1.4;margin-bottom:6px;">¿Dudas sobre cómo aplicar?</div>'
        f'<p style="margin:0;font-size:15px;line-height:1.6;color:#243b53;">Escríbenos a <a href="mailto:{html_escape(email)}" style="color:#002855;font-weight:700;">Boletín UIM</a> para agendar una reunión y te ayudamos con tu aplicación.</p>'
        '</td></tr></table>'
    )


def render_boletin(convocatorias, fecha_boletin="", dashboard_url=None, share_link="", destinatario=None, limite_por_seccion=None, avisos=None, navidad=False):
    fecha = fecha_boletin or formatear_fecha_es(datetime.now())
    # Plantilla navideña (Fin de Año) cuando navidad=True y el
    # archivo existe en esta copia; si no existe, la plantilla
    # normal + el banner (el banner se antepone al contenido si la
    # plantilla vieja no trae el placeholder).
    tpl_path = config.TEMPLATE_PATH
    if navidad and config.TEMPLATE_NAVIDAD_PATH.exists():
        tpl_path = config.TEMPLATE_NAVIDAD_PATH
    template = tpl_path.read_text(encoding="utf-8")
    contenido = build_content(convocatorias, dashboard_url or config.DASHBOARD_URL,
                              limite_por_seccion=limite_por_seccion, navidad=navidad)
    para_ti = build_para_ti(convocatorias, destinatario,
                            limite=limite_por_seccion if limite_por_seccion else None,
                            navidad=navidad)
    if para_ti:
        contenido = para_ti + "\n" + contenido
    # Avisos editoriales: aparte de las convocatorias, después de las
    # secciones y antes del bloque de contacto.
    avisos_html = build_avisos(avisos, navidad)
    if avisos_html:
        contenido = contenido + "\n" + avisos_html
    # Sugerencias: invitación al Form público, después de Avisos y
    # antes del contacto. Solo sale si SUGERENCIAS_FORM_URL está en .env.
    sugerencias_html = build_sugerencias()
    if sugerencias_html:
        contenido = contenido + "\n" + sugerencias_html
    contacto = build_contacto()
    if contacto:
        contenido = contenido + "\n" + contacto
    # Banner navideño: si la plantilla trae {{BANNER_NAVIDAD}} se
    # sustituye ahí; si es una plantilla vieja sin ese placeholder,
    # se pone al inicio del contenido para que el banner salga igual.
    banner = build_banner_navidad() if navidad else ""
    if banner and "{{BANNER_NAVIDAD}}" not in template:
        contenido = banner + "\n" + contenido
    # Reemplazar solo después de </head>: el comentario inicial lista los
    # placeholders y NO debe recibir el contenido.
    head, sep, body = template.partition("</head>")
    body = (body
        .replace("{{FECHA_BOLETIN}}", fecha)
        .replace("{{BANNER_NAVIDAD}}", banner)
        .replace("{{DASHBOARD_URL}}", dashboard_url or config.DASHBOARD_URL)
        .replace("{{SHARE_LINK}}", share_link or (dashboard_url or config.DASHBOARD_URL))
        .replace("{{CONTENT}}", contenido)
        .replace("{{SIGNATURE_NAME}}", config.SIGNATURE_NAME)
        .replace("{{SIGNATURE_JO}}", config.SIGNATURE_JO)
        .replace("{{SIGNATURE_INSTITUTION}}", config.SIGNATURE_INSTITUTION)
        .replace("{{SIGNATURE_CONTACT}}", config.SIGNATURE_CONTACT))
    return head + sep + body


def check_no_placeholders(html_text):
    """Devuelve los placeholders {{...}} que queden sin sustituir."""
    return sorted(set(re.findall(r"\{\{[A-Z_]+\}\}", html_text)))
