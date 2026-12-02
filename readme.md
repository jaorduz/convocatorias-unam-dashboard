# Boletín de Convocatorias v2 — Panel local (Streamlit)

Sistema Institucional de Monitoreo de Convocatorias, FES Acatlán – UNAM.
Servicio social. **Local por ahora, luego escalar.**

- Admin (profesor, dueño final): único que envía el correo.
- Servicio social (3 personas, trabajo secuencial, no paralelo): prueban y mejoran.
- Correo de prueba: **Brevo** (gratis 300/día). En prueba solo lista pequeña,
  **NUNCA a los 1,100 reales**.
- Diseño de correo ya acordado, sin cambios: fondo blanco, encabezado azul
  UNAM `#002855` con franjas doradas, 760px centrado, secciones México
  `#006847/#e2f1e8`, Internacionales `#1f5f6b/#e0efef`, Senior
  `#8a6d1d/#f7ecd0`, Avisos `#9b3a2a/#fbe9e2`.
- Lógica separada de la UI (`src/`) para migrar luego a FastAPI sin reescribir.

## Levantar en local en 5 pasos

1. Clonar / hacer `git pull`:
   ```bash
   git clone <URL-del-repo>
   cd boletin-v2
   ```
2. Crear entorno e instalar:
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate        # Windows: .venv\Scripts\activate
   pip install -r requirements.txt
   ```
3. Configurar:
   ```bash
   cp .env.example .env
   # Edita .env: BREVO_API_KEY (vacío = dry-run), TEST_RECIPIENTS,
   # contraseñas semilla. Sin BREVO_API_KEY no se envía nada.
   ```
4. Crear BD y sembrar (3 convocatorias reales del proyecto viejo):
   ```bash
   python scripts/seed.py
   # Si tienes los archivos legacy, primero cópialos a data/legacy/
   # y corre: python scripts/migrate_legacy.py
   ```
5. Levantar el panel:
   ```bash
   streamlit run app.py
   # Abre http://localhost:8501
   # En la misma red Wi-Fi: streamlit run app.py --server.address 0.0.0.0
   # y abre http://<IP-de-la-computadora>:8501
   ```

Usuarios semilla: `admin` / `admin123` (admin), `colaborador` / `colab123`.
**Cambiar en el primer arranque.** Ver `docs/TRASPASO.md`.

## En Windows / WSL-Debian

El flujo es el mismo; en WSL usa la terminal de Debian. Los archivos de
Windows están en `/mnt/c/Users/<usuario>/` y la home de WSL desde Windows
en `\\wsl$\Debian\home\<usuario>\`. Si `git` no funciona en un lado,
copia la carpeta directamente (como en ProyectoFinal_Paradigmas).

## Verificación

```bash
python scripts/verify.py
# py_compile, seed en BD temporal, vista previa con las 3 semilla
# (cada una 1 vez, sin placeholders), dry-run de Brevo, regex de fechas.
```

## Estructura

```
app.py                    Panel principal + login
pages/                    Revisión, Vista previa, Campañas, Destinatarios,
                          Fuentes, Auditoría
src/
  models.py               SQLAlchemy: convocatorias, destinatarios, áreas,
                          divisiones, descripciones, tarjetas, recursos,
                          usuarios, campañas, envíos, auditoría, trabajos
  db.py / auth.py         Sesión + auditoría / bcrypt
  scraper.py              asyncio + httpx, RSS primero, robots, backoff,
                          deduplicación por URL, trabajos en BD
  pdf_dates.py            PyMuPDF/pdfplumber, OCR solo si no hay texto,
                          regex de fechas en español + confianza
  render.py               Plantilla real + contenido (2 destacadas/sección)
  emailer.py              Brevo API, dry-run, lotes, baja por destinatario
  seed.py                 3 descripciones reales del proyecto viejo
scripts/
  seed.py / migrate_legacy.py / verify.py
config/sources.yaml       Fuentes de scraping (SECIHTI, ERC de ejemplo)
templates/boletin_template_email.html   Plantilla del proyecto viejo
docs/TRASPASO.md          Checklist de traspaso al profesor
data/legacy/              Archivos legacy para migrar (no en git)
```

## Qué NO está en git

`.env`, `*.db`, claves de Brevo, contraseñas. Ver `.gitignore`.

## Pendiente (no inventado)

- `BREVO_API_KEY` real y remitente verificado en Brevo.
- Archivos legacy reales (`data/legacy/` está vacío en esta entrega).
- Credenciales del admin y 2FA del profesor (ver `docs/TRASPASO.md`).
- Tesseract instalado solo si hay PDFs escaneados (si no, el extractor
  avisa `sin_texto` y la fecha queda en revisión).
