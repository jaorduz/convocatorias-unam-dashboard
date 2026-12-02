"""Extracción de fechas de PDF.
NUNCA auto-publica una fecha incierta: devuelve fecha + confianza +
fragmento y la convocatoria queda en revisión hasta que un colaborador
la confirme en el panel.
"""
import re
from datetime import date
from pathlib import Path

MESES = {"enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5,
         "junio": 6, "julio": 7, "agosto": 8, "septiembre": 9, "setiembre": 9,
         "octubre": 10, "noviembre": 11, "diciembre": 12}

_PATRONES = [
    # 12 de marzo de 2027
    re.compile(r"(\d{1,2})\s+de\s+([a-záéíóú]+)\s+de\s+(\d{4})", re.I),
    # 12/03/2027 o 12-03-2027
    re.compile(r"(\d{1,2})[/-](\d{1,2})[/-](\d{4})"),
    # 2027-03-12
    re.compile(r"(\d{4})-(\d{1,2})-(\d{1,2})"),
]
_CLAVES = ("fecha límite", "fecha limite", "cierre", "vencimiento",
           "plazo", "hasta el", "deadline")


def extraer_fechas_texto(texto):
    """Devuelve lista de (fecha, confianza, fragmento)."""
    texto = texto or ""
    hallazgos = []
    for patron in _PATRONES:
        for m in patron.finditer(texto):
            try:
                if patron is _PATRONES[0]:
                    dia, mes_txt, anio = int(m.group(1)), m.group(2).lower(), int(m.group(3))
                    mes = MESES.get(mes_txt)
                    if not mes:
                        continue
                elif patron is _PATRONES[1]:
                    dia, mes, anio = int(m.group(1)), int(m.group(2)), int(m.group(3))
                else:
                    anio, mes, dia = int(m.group(1)), int(m.group(2)), int(m.group(3))
                fecha = date(anio, mes, dia)
            except ValueError:
                continue
            inicio = max(0, m.start() - 120)
            fragmento = " ".join(texto[inicio:m.end() + 40].split())
            contexto = texto[inicio:m.end()].lower()
            confianza = 0.9 if any(c in contexto for c in _CLAVES) else 0.55
            hallazgos.append((fecha, confianza, fragmento))
    # Sin duplicados, la de mayor confianza primero.
    unicos = {}
    for fecha, conf, frag in hallazgos:
        if fecha not in unicos or conf > unicos[fecha][0]:
            unicos[fecha] = (conf, frag)
    return sorted(((f, c, fr) for f, (c, fr) in unicos.items()),
                  key=lambda x: -x[1])


def texto_de_pdf(ruta_pdf):
    """Texto con PyMuPDF; si no hay texto (escaneado), OCR con Tesseract
    si está instalado; si no, devuelve ('', 'sin_texto')."""
    ruta = Path(ruta_pdf)
    texto = ""
    try:
        import fitz  # PyMuPDF
        with fitz.open(ruta) as doc:
            texto = "\n".join(pagina.get_text() or "" for pagina in doc)
    except Exception:
        texto = ""
    if len(texto.strip()) < 50:
        try:
            import pdfplumber
            with pdfplumber.open(ruta) as pdf:
                texto = "\n".join((p.extract_text() or "") for p in pdf.pages)
        except Exception:
            pass
    if len(texto.strip()) < 50:
        try:
            import shutil, subprocess
            if shutil.which("tesseract"):
                out = subprocess.run(["tesseract", str(ruta), "stdout", "-l", "spa"],
                                     capture_output=True, text=True, timeout=120)
                texto = out.stdout or ""
                return texto, "ocr"
        except Exception:
            pass
        return texto, "sin_texto"
    return texto, "texto"


def analizar_pdf(ruta_pdf):
    """-> dict(fecha, confianza, fragmento, metodo) o None si no hay fecha."""
    texto, metodo = texto_de_pdf(ruta_pdf)
    hallazgos = extraer_fechas_texto(texto)
    if not hallazgos:
        return {"fecha": None, "confianza": 0.0, "fragmento": "", "metodo": metodo}
    fecha, conf, frag = hallazgos[0]
    return {"fecha": fecha, "confianza": conf, "fragmento": frag, "metodo": metodo}
