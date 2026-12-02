"""Importar/exportar destinatarios con el formato de los CSV de Alex.

Columnas del CSV (las mismas en los dos archivos, internos y externos):
    role, gender, firstName, lastName, email, emailStatus, selected, notes

Reglas acordadas con Alex (2026-11-30):
- emailStatus NO se usa: el estado de envío vive en la tabla envios,
  un registro por (campaña, email) con fecha y estado. Se ignora al
  importar; al exportar se deriva del último envío (o "pendiente").
- selected = sí recibe el boletín o no. Valores aceptados: true/false,
  1/0, sí/si/no, yes/no, x (vacío = True, se reporta cuántos venían vacíos).
- role en externos viene vacío y se deja vacío; en internos trae el rol.
- El email es único: si ya existe se actualiza (upsert), no se duplica.

Solo usa pandas (permitida). No importa el módulo csv.
"""
import pandas as pd

from src.models import Campana, Destinatario, Envio

COLUMNAS_CSV = ["role", "gender", "firstName", "lastName",
                "email", "emailStatus", "selected", "notes"]

_VERDADERO = {"true", "1", "sí", "si", "yes", "y", "x", "verdadero"}
_FALSO = {"false", "0", "no", "falso"}


def parse_seleccionado(valor):
    """True/False según selected. Vacío o irreconocible = True."""
    if valor is None:
        return True, True
    texto = str(valor).strip().lower()
    if texto == "":
        return True, True
    if texto in _VERDADERO:
        return True, False
    if texto in _FALSO:
        return False, False
    return True, False


def _cols(df):
    """Mapa nombre normalizado -> nombre real de columna."""
    return {str(c).strip().lower(): c for c in df.columns}


def _celda(row, cols, *nombres):
    for nombre in nombres:
        col = cols.get(nombre)
        if col is not None:
            valor = row[col]
            if valor is None:
                return ""
            texto = str(valor).strip()
            if texto.lower() == "nan":
                return ""
            return texto
    return ""


def importar_destinatarios(db, df):
    """Importa un DataFrame con las columnas del CSV. Upsert por email.

    Devuelve resumen: nuevos, actualizados, sin_email, seleccionados_no,
    seleccionados_vacios.
    """
    cols = _cols(df)
    email_col = cols.get("email") or cols.get("correo")
    if email_col is None:
        raise ValueError("El CSV necesita una columna email (o correo).")
    resumen = {"nuevos": 0, "actualizados": 0, "sin_email": 0,
               "seleccionados_no": 0, "seleccionados_vacios": 0}
    for _, row in df.iterrows():
        email = str(row[email_col]).strip().lower() if row[email_col] is not None else ""
        if not email or "@" not in email:
            resumen["sin_email"] += 1
            continue
        # Nombre: firstName + lastName; si el CSV trae 'nombre', se usa.
        nombre = _celda(row, cols, "nombre")
        if not nombre:
            nombre = " ".join(p for p in (
                _celda(row, cols, "firstname", "first_name", "first name"),
                _celda(row, cols, "lastname", "last_name", "last name")) if p).strip()
        seleccionado, vacio = parse_seleccionado(
            row[cols["selected"]] if "selected" in cols else None)
        if vacio:
            resumen["seleccionados_vacios"] += 1
        if not seleccionado:
            resumen["seleccionados_no"] += 1
        existente = db.query(Destinatario).filter_by(email=email).first()
        datos = {
            "nombre": nombre,
            "rol": _celda(row, cols, "role", "rol"),
            "genero": _celda(row, cols, "gender", "genero"),
            "notas": _celda(row, cols, "notes", "notas"),
            "area": _celda(row, cols, "area"),
            "licenciatura": _celda(row, cols, "licenciatura", "perfil", "carrera"),
            "seleccionado": seleccionado,
        }
        if existente is None:
            db.add(Destinatario(email=email, activo=True,
                                consentimiento=True, **datos))
            resumen["nuevos"] += 1
        else:
            for campo, valor in datos.items():
                setattr(existente, campo, valor)
            resumen["actualizados"] += 1
    db.commit()
    return resumen


def historial_destinatario(db, email):
    """Historial de envíos de un destinatario: una fila por campaña.

    Devuelve lista de dicts: campana, fecha_boletin, estado,
    enviado_en, error. Orden: más reciente primero.
    """
    email = email.strip().lower()
    envios = (db.query(Envio).filter_by(email=email)
              .order_by(Envio.id.desc()).all())
    campanas = {c.id: c for c in db.query(Campana).all()}
    historial = []
    for envio in envios:
        camp = campanas.get(envio.campana_id)
        historial.append({
            "campana": camp.nombre if camp else f"#{envio.campana_id}",
            "fecha_boletin": camp.fecha_boletin if camp else "",
            "estado": envio.estado,
            "enviado_en": (envio.enviado_en.isoformat(timespec="minutes")
                           if envio.enviado_en else ""),
            "error": envio.error or "",
        })
    return historial


def exportar_destinatarios(db):
    """DataFrame con las columnas del CSV, listo para descargar.

    emailStatus se deriva del último envío de cada destinatario
    (enviado/rebotado/error/dry_run) o "pendiente" si nunca se le envió.
    firstName/lastName se parten del nombre (primer token / resto).
    """
    dest = db.query(Destinatario).order_by(Destinatario.email).all()
    filas = []
    for d in dest:
        ultimo = (db.query(Envio).filter_by(email=d.email)
                  .order_by(Envio.id.desc()).first())
        email_status = ultimo.estado if ultimo else "pendiente"
        partes = (d.nombre or "").split(None, 1)
        filas.append({
            "role": d.rol or "",
            "gender": d.genero or "",
            "firstName": partes[0] if partes else "",
            "lastName": partes[1] if len(partes) > 1 else "",
            "email": d.email,
            "emailStatus": email_status,
            "selected": "true" if d.seleccionado else "false",
            "notes": d.notas or "",
        })
    return pd.DataFrame(filas, columns=COLUMNAS_CSV)


def destinatarios_para_envio(db):
    """Lista real de envío: activos, sin baja y seleccionados."""
    return (db.query(Destinatario)
            .filter_by(activo=True, dado_de_baja=False, seleccionado=True)
            .all())
