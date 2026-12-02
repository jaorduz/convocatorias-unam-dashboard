"""Envío con Brevo (API v3). Dry-run por defecto: sin BREVO_API_KEY no se
envía nada, solo se genera el HTML en data/email_preview.html.
Envío real solo con confirmación explícita del admin y, por defecto,
a la lista de prueba (TEST_RECIPIENTS). Lotes con throttling y registro
por destinatario en la tabla envios."""
import hashlib
import time
from datetime import datetime
from pathlib import Path

import requests

import config
from src.models import Envio

BREVO_URL = "https://api.brevo.com/v3/smtp/email"


def unsubscribe_token(email: str) -> str:
    return hashlib.sha256(f"{email}|{config.UNSUBSCRIBE_SECRET}".encode()).hexdigest()[:20]


def unsubscribe_link(email: str) -> str:
    return f"{config.BASE_URL}/?baja={email}&token={unsubscribe_token(email)}"


def send_brevo(to_email, subject, html_content, sender_email=None, sender_name=None):
    """Un correo vía Brevo. Devuelve (ok, error)."""
    if not config.BREVO_API_KEY:
        return False, "sin BREVO_API_KEY (dry-run)"
    headers = {"api-key": config.BREVO_API_KEY, "Content-Type": "application/json"}
    payload = {
        "sender": {"email": sender_email or config.BREVO_SENDER_EMAIL,
                   "name": sender_name or config.BREVO_SENDER_NAME},
        "to": [{"email": to_email}],
        "subject": subject,
        "htmlContent": html_content,
        "headers": {"List-Unsubscribe": f"<mailto:{sender_email or config.BREVO_SENDER_EMAIL}?subject=baja>"},
    }
    try:
        resp = requests.post(BREVO_URL, json=payload, headers=headers, timeout=30)
    except Exception as exc:  # noqa: BLE001 - error de red, se registra
        return False, str(exc)
    if resp.status_code in (200, 201):
        return True, ""
    return False, f"Brevo HTTP {resp.status_code}: {resp.text[:300]}"


def enviar_campana(db, campana, html_content, destinatarios, dry_run=True,
                   batch_size=50, delay_s=0.5, confirmar=False, render_para=None):
    """Envía (o simula) una campaña. En modo real exige confirmar=True.
    render_para: opcional, callable(destinatario) -> html personalizado
    (sección 'Para ti' según su licenciatura/área). Si no se pasa,
    todos reciben el mismo html_content.
    Devuelve dict con enviados/fallidos/dry_run."""
    if not dry_run and not confirmar:
        raise ValueError("El envío real exige confirmar=True (aprobación explícita del admin).")
    if not dry_run and not config.BREVO_API_KEY:
        raise ValueError("Sin BREVO_API_KEY no hay envío real; usa dry-run.")
    subject = f"Boletín de Convocatorias — {campana.fecha_boletin or campana.nombre}"
    enviados = fallidos = 0
    for i, dest in enumerate(destinatarios):
        email = dest.email if hasattr(dest, "email") else str(dest)
        base_html = render_para(dest) if render_para else html_content
        html_personal = base_html.replace(
            "{{UNSUBSCRIBE_LINK}}", unsubscribe_link(email))
        # Pie de baja por destinatario (si la plantilla no lo trae, se añade).
        if "darte de baja" not in html_personal:
            html_personal += (
                f'<p style="font-size:12px;color:#7a8a99;text-align:center;">'
                f'Si no deseas recibir este boletín, <a href="{unsubscribe_link(email)}">date de baja aquí</a>.</p>')
        # Idempotencia: envios tiene UNIQUE(campana_id, email). Un dry-run
        # previo y luego el envío real (o pulsar dos veces el botón)
        # intentaban INSERTar el mismo par y reventaban con
        # IntegrityError UNIQUE constraint failed: envios.campana_id,
        # envios.email — después de que Brevo ya había enviado el correo.
        # Ahora se actualiza el registro existente en vez de duplicarlo,
        # y un correo ya marcado 'enviado' en esta campaña no se
        # vuelve a mandar.
        existente = db.query(Envio).filter_by(campana_id=campana.id, email=email).first()
        if not dry_run and existente and existente.estado == "enviado":
            enviados += 1
            continue
        if dry_run:
            estado, error = "dry_run", ""
            enviados += 1
        else:
            ok, error = send_brevo(email, subject, html_personal)
            estado = "enviado" if ok else "error"
            if ok:
                enviados += 1
            else:
                fallidos += 1
        if existente:
            existente.destinatario_id = getattr(dest, "id", None)
            existente.estado = estado
            existente.error = error
            existente.enviado_en = None if dry_run else datetime.utcnow()
        else:
            db.add(Envio(campana_id=campana.id,
                         destinatario_id=getattr(dest, "id", None),
                         email=email, estado=estado, error=error,
                         enviado_en=None if dry_run else datetime.utcnow()))
        if (i + 1) % batch_size == 0:
            db.commit()
            if not dry_run:
                time.sleep(delay_s)
    db.commit()
    if dry_run:
        out = Path(config.DATA_DIR) / "email_preview.html"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(html_content, encoding="utf-8")
    return {"enviados": enviados, "fallidos": fallidos, "dry_run": dry_run,
            "total": len(destinatarios)}
