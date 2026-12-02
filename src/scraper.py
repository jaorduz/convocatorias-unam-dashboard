"""Scraper asíncrono (asyncio + httpx).
- RSS primero si la fuente lo tiene; si no, HTML.
- Límite por dominio, delays, robots.txt, reintentos con backoff.
- Deduplicación por URL y hash de contenido; ETag/Last-Modified cuando
  el servidor los ofrece (se guardan en el trabajo, no se re-procesa
  contenido idéntico).
- NO bloquea la UI: `ejecutar_corrida` crea un TrabajoScraping en BD
  y la UI solo consulta su estado. Se lanza en un hilo desde Streamlit.
"""
import asyncio
import hashlib
import json
import os
import re
import time
from datetime import datetime
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

import feedparser
import httpx
from bs4 import BeautifulSoup

import config
from src.db import session as new_session
from src.models import Convocatoria, TrabajoScraping, normalizar_seccion

USER_AGENT = "BoletinConvocatorias-FES-Acatlan/2.0 (+https://www.acatlan.unam.mx)"
# Paralelismo: hasta 5 peticiones a la vez por dominio (antes 3).
# Más de 5 por dominio ya parece ataque y muchos servidores te
# bloquean (429). El límite global lo pone el número de fuentes:
# con 51 fuentes en dominios distintos, corren muchas a la vez.
MAX_CONCURRENT_PER_DOMAIN = 5
DELAY_S = 0.5
TIMEOUT_S = 12


def _hash(text):
    return hashlib.sha256((text or "").encode("utf-8", "ignore")).hexdigest()


# robots.txt se cachea por dominio y se descarga con httpx (timeout 5 s).
# Antes se descargaba con urllib SIN timeout en cada fuente: si un
# servidor no respondía (Chevening se quedó atascado en 50/51),
# esa fuente no terminaba nunca y la barra se quedaba parada.
_ROBOTS_CACHE = {}


async def _robots_ok(client, url):
    try:
        parsed = urlparse(url)
        key = parsed.netloc
        rp = _ROBOTS_CACHE.get(key)
        if rp is None:
            try:
                resp = await client.get(
                    f"{parsed.scheme}://{key}/robots.txt", timeout=5)
                rp = RobotFileParser()
                rp.parse(resp.text.splitlines() if resp.status_code < 400 else [])
            except Exception:
                rp = RobotFileParser()
                rp.parse([])
            _ROBOTS_CACHE[key] = rp
        return rp.can_fetch(USER_AGENT, url)
    except Exception:
        return True  # Si no se puede leer robots.txt, no bloquear; el delay protege.


async def _fetch(client, url, headers=None):
    # Antes: 3 intentos con esperas de 1, 2 y 4 s (hasta 7 s por
    # fuente que falla, como DGAPA). Ahora: 2 intentos, 1 s de espera.
    for intento in range(2):
        try:
            resp = await client.get(url, headers=headers or {}, timeout=TIMEOUT_S)
            return resp
        except Exception as exc:  # noqa: BLE001 - se guarda la causa para el diagnóstico
            _fetch.last_error = f"{type(exc).__name__}: {exc}"[:300]
            await asyncio.sleep(1)
    return None


_fetch.last_error = ""


def _parse_fecha(valor):
    """'2026-11-20 23:59:00' | '2026-11-03T00:00:12' | '2026-11-03' -> date o None."""
    if not valor:
        return None
    texto = str(valor).strip()[:10]
    try:
        return datetime.strptime(texto, "%Y-%m-%d").date()
    except ValueError:
        return None


# --- Extracción de fecha de cierre del texto de la página ---
# Las fuentes HTML (lista / pagina_unica) antes no sacaban ninguna
# fecha: solo SECIHTI (WP API) traía fecha_cierre. Pero las páginas
# sí la muestran ("Plazo de solicitud: hasta el 30 de noviembre de
# 2026", "Fecha límite: 12/01/2026"...). Se busca en el texto que
# rodea al enlace (lista) o en toda la página (pagina_unica).
# La fecha extraída es CANDIDATA: llega a Revisión como detectada y
# el colaborador la confirma con el fragmento; nunca se auto-aprueba.
_MESES = {"enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5,
          "junio": 6, "julio": 7, "agosto": 8, "septiembre": 9,
          "setiembre": 9, "octubre": 10, "noviembre": 11, "diciembre": 12,
          "january": 1, "february": 2, "march": 3, "april": 4, "may": 5,
          "june": 6, "july": 7, "august": 8, "september": 9,
          "october": 10, "november": 11, "december": 12}
_PATRON_FECHA_TEXTO = re.compile(
    r"(\d{1,2})\s+de\s+([a-záéíóú]+)\s+de\s+(\d{4})|"
    r"(\d{1,2})\s+([a-záéíóú]+)\s+(\d{4})", re.IGNORECASE)
_PATRON_FECHA_NUM = re.compile(r"(\d{1,2})[/-](\d{1,2})[/-](\d{4})")
_PATRON_FECHA_ISO = re.compile(r"(\d{4})-(\d{2})-(\d{2})")
_PALABRAS_CIERRE = ("cierre", "plazo", "fecha límite", "fecha limite",
                    "deadline", "cierra", "vencimiento",
                    "solicitudes hasta", "presentación de solicitudes",
                    "presentacion de solicitudes", "inscripción hasta",
                    "inscripcion hasta", "recepción hasta", "recepcion hasta")
# "hasta el" solo NO va: una exposición "que puede visitarse hasta el
# 16 de enero de 2027" no es un cierre de convocatoria. Con "plazo"
# o "cierre" delante sí se caza ("Plazo de solicitud: hasta el...").


def _fecha_desde_texto(texto):
    """Busca una fecha en `texto`. Devuelve (date, fragmento) o (None, '').
    Primero busca fechas junto a una palabra de cierre (plazo, hasta
    el, fecha límite...); si no hay, acepta cualquier fecha del texto
    con confianza menor (el fragmento deja ver el contexto en Revisión).
    """
    from datetime import date as _date
    if not texto:
        return None, ""
    limpio = re.sub(r"\s+", " ", texto).strip()
    bajo = limpio.lower()

    def _buscar(fragmento):
        # Rango "del 12 de enero al 2 de marzo de 2026": el cierre es
        # la SEGUNDA fecha, no la de apertura.
        m_rango = re.search(
            r"del\s+(\d{1,2}\s+de\s+[a-záéíóú]+\s+de\s+\d{4}|\d{1,2}[/-]\d{1,2}[/-]\d{4})"
            r"\s+al\s+(\d{1,2}\s+de\s+[a-záéíóú]+\s+de\s+\d{4}|\d{1,2}[/-]\d{1,2}[/-]\d{4})",
            fragmento, re.IGNORECASE)
        if m_rango:
            fecha, frag = _buscar(m_rango.group(2))
            if fecha:
                return fecha, m_rango.group(0)
        m = _PATRON_FECHA_TEXTO.search(fragmento)
        if m:
            grupos = [g for g in m.groups() if g]
            dia, mes_txt, anio = int(grupos[0]), grupos[1].lower(), int(grupos[2])
            mes = _MESES.get(mes_txt)
            if mes:
                try:
                    return _date(anio, mes, dia), m.group(0)
                except ValueError:
                    pass
        m = _PATRON_FECHA_ISO.search(fragmento)
        if m:
            try:
                return _date(int(m.group(1)), int(m.group(2)), int(m.group(3))), m.group(0)
            except ValueError:
                pass
        m = _PATRON_FECHA_NUM.search(fragmento)
        if m:
            dia, mes, anio = int(m.group(1)), int(m.group(2)), int(m.group(3))
            try:
                return _date(anio, mes, dia), m.group(0)
            except ValueError:
                pass
        return None, ""

    # 1) Ventana de 150 caracteres tras una palabra de cierre.
    for palabra in _PALABRAS_CIERRE:
        pos = bajo.find(palabra)
        while pos != -1:
            fecha, frag = _buscar(limpio[pos:pos + 150])
            if fecha:
                inicio = max(0, pos - 20)
                return fecha, limpio[inicio:pos + 150].strip()
            pos = bajo.find(palabra, pos + 1)
    # 2) Cualquier fecha del texto, solo si el texto habla de un
    # cierre (plazo/cierre/deadline): si no, una fecha de exposición
    # o de publicación se colaría como fecha de cierre.
    if any(p in bajo for p in ("plazo", "cierre", "fecha límite",
                               "fecha limite", "deadline", "vencimiento")):
        fecha, frag = _buscar(limpio)
        if fecha:
            return fecha, frag
    return None, ""


def _texto_limpio(html):
    if not html:
        return ""
    return re.sub(r"\s+", " ", BeautifulSoup(str(html), "html.parser").get_text(" ")).strip()


def _parse_wp_json(texto, nombre, seccion):
    """SECIHTI expone su tipo 'convocatoria' por WP REST API.

    Cada ítem trae título, link, fecha de publicación y, en acf.fechas,
    publicacion/conclusion (fecha de cierre) y en acf.docs_convocatoria
    el PDF oficial. Esa fecha de cierre es autoritativa: no hace falta
    sacarla del PDF con OCR. Devuelve [] si el texto no es JSON válido.
    """
    try:
        datos = json.loads(texto)
    except (ValueError, TypeError):
        return [], "respuesta no es JSON válido"
    if isinstance(datos, dict):
        datos = datos.get("items", []) or []
    resultados = []
    for it in datos:
        if not isinstance(it, dict) or it.get("status") not in (None, "publish"):
            continue
        # SECIHTI marca el estatus en class_list: solo abiertas.
        # Sin este filtro entran convocatorias ya cerradas de meses atrás.
        clases = it.get("class_list") or []
        if clases and not any("abierta" in str(c) for c in clases):
            continue
        link = it.get("link") or ""
        titulo = _texto_limpio((it.get("title") or {}).get("rendered", ""))
        if not link or not titulo:
            continue
        acf = it.get("acf") or {}
        fechas = acf.get("fechas") or {}
        resultados.append({
            "url": link, "titulo": titulo, "fuente": nombre, "seccion": seccion,
            "fecha_publicacion": _parse_fecha(it.get("date")),
            "fecha_cierre": _parse_fecha(fechas.get("conclusion")),
            "fuente_fecha": "web" if fechas.get("conclusion") else "",
            "confianza_fecha": 0.95 if fechas.get("conclusion") else None,
            "fragmento_fecha": "acf.fechas.conclusion (WP REST API)" if fechas.get("conclusion") else "",
            "pdf_url": acf.get("docs_convocatoria") or "",
        })
    return resultados, ""


# Filtro anti-ruido para las listas HTML (medido 2026-11-30: una corrida
# de las 51 fuentes traía 642 ítems, la mayoría menús y secciones del
# sitio, no convocatorias). Dos niveles:
# - FUERTES: palabras que por sí solas señalan una convocatoria
#   (en la URL o en el título).
# - El resto de palabras del YAML son débiles: solo cuentan si el
#   título además trae una palabra fuerte o un año 2025-2028.
#   Así "research"/"program"/"funding" ya no meten el menú entero.
# Además se descartan: enlaces a la propia página de la fuente,
# secciones de archivo (/category/, /tag/, /page/), prensa/noticias,
# redes sociales, selectores de idioma y textos de enlace genéricos
# ("Más información", "Research", "Programs", "English"...).
FUERTES_URL = ("convocatoria", "beca", "scholarship", "fellowship",
               "grant", "call", "deadline", "premio", "concurso",
               "apoyo", "funding", "award", "application", "apply",
               "bourse", "stipendium", "burs", "programm")
# "fund" NO va aquí: es subcadena de "fundación" y metía todas las
# páginas institucionales ("Dirección de la Fundación Carolina"...).
# "funding"/"funded" ya vienen en FUERTES_URL.
FUERTES_TITULO = FUERTES_URL + ("funded", "plazo", "vencimiento",
                                "cierre", "open call", "call for")
_PATRON_ANIO = re.compile(r"\b202[5-9]\b")
_URL_RUIDO = ("/category/", "/convocatoria_categoria/", "/tag/",
              "/tags/", "/author/", "/page/", "/feed",
              "changeculture", "culturename=", "safelinks.protection.outlook.com",
              "facebook.com", "twitter.com", "instagram.com",
              "youtube.com", "linkedin.com", "/wp-admin", "/search", "?s=",
              "/login", "/articulos/", "/prensa/", "/galerias/", "/news/")
_TITULO_RUIDO = {
    "home", "inicio", "contact", "contacto", "about us", "acerca de",
    "who we are", "our impact", "our history", "careers", "donate",
    "sign up", "get updates", "english", "español", "français",
    "francais", "türkçe", "turkce", "deutsch", "português", "portugues",
    "italiano", "research", "programs", "programmes", "program",
    "programas", "presentation", "presentación", "presentacion",
    "news", "noticias", "events", "eventos", "menu", "search", "buscar",
    "login", "register", "regístrate", "registrate", "more information",
    "más información", "mas informacion", "leer más", "leer mas",
    "read more", "ver más", "ver mas", "click here", "click aquí",
    "clic aquí", "haz clic aquí", "aquí", "aqui",
    "training", "resources", "recursos", "support", "connexion",
    "conoce más", "conoce mas", "know more", "learn more",
}
# Subcadenas en el título que señalan noticias de resultados, no una
# convocatoria abierta: ganadores, resultados, Premio Nobel.
_TITULO_SUB_RUIDO = ("ganador", "ganadora", "resultados", "nobel",
                     "winners")


def _es_ruido(href, texto_a, base):
    """True si el enlace es navegación, no una convocatoria."""
    if href.rstrip("/") == base.rstrip("/"):
        return True  # enlace a la propia página de la fuente
    href_l = href.lower()
    if any(p in href_l for p in _URL_RUIDO):
        return True
    titulo_l = re.sub(r"\s+", " ", (texto_a or "").strip().lower()).strip(" .·—-")
    if titulo_l in _TITULO_RUIDO:
        return True
    if any(s in titulo_l for s in _TITULO_SUB_RUIDO):
        return True
    if len(titulo_l.split()) < 2:
        return True  # una sola palabra ("Research", "Becas") es menú, no convocatoria
    return False


def _pasa_filtro(href, texto_a, claves):
    """True si el enlace parece una convocatoria real.

    Las palabras se buscan en la RUTA de la URL (path + query), no en
    el dominio: "turkiyeburslari.gov.tr" contiene "burs" y
    "becas.unam.mx" contiene "beca", y antes eso hacía pasar todos
    los enlaces de esos sitios.
    """
    ruta = (urlparse(href).path + "?" + urlparse(href).query).lower()
    titulo_l = (texto_a or "").lower()
    if any(f in ruta for f in FUERTES_URL):
        return True
    if any(f in titulo_l for f in FUERTES_TITULO):
        return True
    # Palabra débil del YAML + año en el título (p. ej. "Residency 2027").
    if _PATRON_ANIO.search(titulo_l) and any(c in ruta for c in claves):
        return True
    return False


async def _scrapear_fuente(client, fuente, semaforo):
    """Devuelve (lista de dicts, diagnostico).

    Tipos (fuente['tipo']):
    - 'wp_json': WordPress REST API, JSON con link/title/acf.fechas.
    - 'pagina_unica': la URL misma es la convocatoria (p. ej. una
      página informativa de una grant); se devuelve como un ítem.
    - 'lista' (defecto): HTML, enlaces que parezcan convocatorias.
    El diagnóstico nunca deja un 0 silencioso: incluye HTTP, nº de
    enlaces totales y nº que pasaron el filtro.
    """
    nombre = fuente.get("nombre") or fuente.get("name") or "Fuente"
    # El formato de Alex usa newsletter_section; el interno usa seccion.
    # Se normaliza: "Senior" o "Investigadores Senior" van a la
    # sección canónica "Investigadores senior" (si no, el correo
    # las pierde en silencio porque compara por nombre exacto).
    seccion = normalizar_seccion(
        fuente.get("seccion") or fuente.get("newsletter_section", "México"))
    # El formato de Alex usa `type`; el interno usa `tipo`. Antes solo
    # se leía `tipo`: un `type: pagina_unica` caía en "lista" por el
    # default, y un `type: html` solo "funcionaba" porque el default
    # ya es lista. También `name` no se leía: todas las fuentes en
    # formato de Alex quedaban guardadas con fuente="Fuente".
    tipo = fuente.get("tipo") or fuente.get("type", "lista")
    # type: html es lo mismo que lista (HTML con enlaces).
    if tipo == "html":
        tipo = "lista"
    resultados = []
    async with semaforo:
        if not await _robots_ok(client, fuente["url"]):
            return resultados, "robots.txt no permite esta URL"
        await asyncio.sleep(DELAY_S)
        resp = await _fetch(client, fuente["url"])
        if resp is None or resp.status_code >= 400:
            causa = getattr(_fetch, "last_error", "")
            return resultados, f"HTTP {resp.status_code if resp else 'sin respuesta'}{f' ({causa})' if causa and resp is None else ''}"
        texto = resp.text
        if tipo == "wp_json":
            resultados, error = _parse_wp_json(texto, nombre, seccion)
            diag = f"HTTP {resp.status_code}; wp_json: {len(resultados)} ítems"
            return resultados, (error or diag if not resultados else "")
        if tipo == "pagina_unica":
            soup = BeautifulSoup(texto, "html.parser")
            titulo = fuente.get("titulo") or _texto_limpio(soup.title.string if soup.title else "") or fuente["url"]
            h1 = soup.find("h1")
            if h1 and _texto_limpio(h1.get_text()):
                titulo = _texto_limpio(h1.get_text())
            fecha_cierre, fragmento = _fecha_desde_texto(soup.get_text(" "))
            return [{"url": fuente["url"], "titulo": titulo[:500],
                     "fuente": nombre, "seccion": seccion,
                     "fecha_cierre": fecha_cierre,
                     "fuente_fecha": "web" if fecha_cierre else "",
                     "confianza_fecha": 0.7 if fecha_cierre else None,
                     "fragmento_fecha": fragmento}], ""
        # RSS/Atom primero.
        if fuente.get("rss") or "xml" in resp.headers.get("content-type", "") or texto.lstrip().startswith("<?xml"):
            feed = feedparser.parse(texto)
            for entry in feed.entries:
                link = getattr(entry, "link", "")
                if link:
                    resultados.append({"url": link, "titulo": getattr(entry, "title", link),
                                       "fuente": nombre, "seccion": seccion})
            return resultados, "" if resultados else f"HTTP {resp.status_code}; RSS sin entradas"
        # HTML: enlaces que parezcan convocatorias.
        soup = BeautifulSoup(texto, "html.parser")
        base = fuente["url"]
        # El formato de Alex usa include_if_url_contains; el interno
        # usa palabras_clave_url. Se aceptan ambos.
        claves_raw = (fuente.get("palabras_clave_url")
                      or fuente.get("include_if_url_contains")
                      or ["convocatoria", "convocatorias"])
        claves = [str(c).lower() for c in claves_raw]
        claves_titulo = [c.lower() for c in fuente.get("palabras_clave_titulo", [])]
        vistos = set()
        total_a = 0
        descartados = 0
        for a in soup.find_all("a", href=True):
            total_a += 1
            href = urljoin(base, a["href"])
            texto_a = (a.get_text() or "").strip()
            if href in vistos or not href.startswith("http"):
                continue
            # Ruido de navegación: enlaces a un ancla de la misma página
            # (#content, #main-content) y textos "Skip to content".
            if "#" in href:
                continue
            if texto_a.lower().startswith(("skip", "saltar")):
                continue
            # Filtro anti-ruido (ver _es_ruido/_pasa_filtro arriba):
            # menús, secciones, prensa, redes, selectores de idioma y
            # títulos de una sola palabra no son convocatorias.
            if _es_ruido(href, texto_a, base):
                descartados += 1
                continue
            coincide_titulo = bool(claves_titulo) and any(c in texto_a.lower() for c in claves_titulo)
            if (_pasa_filtro(href, texto_a, claves) or coincide_titulo) and len(texto_a) > 5:
                vistos.add(href)
                # Fecha de cierre en el texto que rodea al enlace:
                # el padre del <a> suele traer el plazo ("Plazo de
                # solicitud: hasta el 30 de noviembre de 2026").
                contexto = texto_a
                padre = a.parent
                if padre is not None:
                    contexto = _texto_limpio(padre.get_text(" ")) or texto_a
                fecha_cierre, fragmento = _fecha_desde_texto(contexto)
                resultados.append({"url": href, "titulo": texto_a, "fuente": nombre, "seccion": seccion,
                                   "fecha_cierre": fecha_cierre,
                                   "fuente_fecha": "web" if fecha_cierre else "",
                                   "confianza_fecha": 0.7 if fecha_cierre else None,
                                   "fragmento_fecha": fragmento})
            else:
                descartados += 1
        # Segunda pasada: las fechas de cierre casi nunca están en la
        # lista, sino en la página de cada convocatoria ("Plazos de
        # presentación de solicitudes: del 12 de enero al 2 de marzo").
        # Se visita la página de cada ítem sin fecha (mismo cliente y
        # semáforo por dominio; si falla, el ítem queda sin fecha).
        async def _detalle(it):
            if it.get("fecha_cierre"):
                return
            try:
                # El semáforo por dominio limita a 5 páginas a la vez;
                # sin él, las 13+ páginas de una fuente se pedirían
                # todas juntas y el servidor responde 429.
                async with semaforo:
                    resp = await _fetch(client, it["url"])
                if resp is None or resp.status_code >= 400:
                    return
                if "text/html" not in resp.headers.get("content-type", ""):
                    return
                soup_det = BeautifulSoup(resp.text, "html.parser")
                fecha, frag = _fecha_desde_texto(soup_det.get_text(" "))
                if fecha:
                    it["fecha_cierre"] = fecha
                    it["fuente_fecha"] = "web"
                    it["confianza_fecha"] = 0.7
                    it["fragmento_fecha"] = frag[:300]
            except Exception:
                return
        if resultados:
            await asyncio.gather(*[_detalle(it) for it in resultados])
            return resultados, ""
        return resultados, (f"HTTP {resp.status_code}; HTML: {total_a} enlaces <a>, "
                            f"{descartados} descartados como ruido, 0 pasaron el filtro "
                            f"url={claves} titulo={claves_titulo or '—'}")
        # PDF enlazado en la página de la convocatoria (se detecta luego).


def _get_client():
    """httpx sin leer NO_PROXY del entorno.

    Causa real del 0 anterior: httpx al crear AsyncClient parsea
    NO_PROXY y revienta con `Invalid port: ':1]'` por las entradas
    IPv6 `[::1]` / `[fd8b:...]` de esta VM (trabajos #1 y #2 quedaron
    en estado 'error' con ese mensaje, no 'terminado sin errores').
    Con trust_env=False no parsea NO_PROXY; el proxy se pasa
    explícito si existe en el entorno, y None en la compu del admin.
    verify: en esta VM el proxy de salida re-firma TLS con su propia
    CA (/run/hatch/egress-tls/ca-bundle.pem, vía SSL_CERT_FILE);
    httpx usa certifi por defecto y la rechazaría con
    CERTIFICATE_VERIFY_FAILED. Si ese archivo existe se usa como
    CA; en la compu del admin no existe y se usa la verificación
    normal (True).
    """
    proxy = os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy") or None
    ca = os.environ.get("SSL_CERT_FILE") or os.environ.get("REQUESTS_CA_BUNDLE") or ""
    verify = ca if ca and os.path.exists(ca) else True
    return httpx.AsyncClient(headers={"User-Agent": USER_AGENT},
                             follow_redirects=True, trust_env=False,
                             proxy=proxy, verify=verify)


async def _correr_async(fuentes, trabajo_id):
    db = new_session()
    trabajo = db.get(TrabajoScraping, trabajo_id)
    encontradas = nuevas = 0
    errores = []
    try:
        trabajo.estado = "ejecutando"
        trabajo.total_fuentes = len(fuentes)
        trabajo.fuentes_completadas = 0
        trabajo.fuente_actual = ""
        db.commit()
        semaforos = {}
        async with _get_client() as client:
            async def _una(fuente):
                dominio = urlparse(fuente["url"]).netloc
                semaforos.setdefault(dominio, asyncio.Semaphore(MAX_CONCURRENT_PER_DOMAIN))
                items, error = await _scrapear_fuente(client, fuente, semaforos[dominio])
                return fuente.get("nombre") or fuente.get("name") or fuente["url"], items, error
            tareas = [asyncio.create_task(_una(f)) for f in fuentes]
            for coro in asyncio.as_completed(tareas):
                try:
                    nombre_fuente, items, error = await coro
                except asyncio.CancelledError:
                    continue
                # Parar: Fuentes pone cancelado=True en la BD. Se revisa
                # al terminar cada fuente; las que ya corren terminan,
                # las pendientes se cancelan.
                db.refresh(trabajo)
                if trabajo.cancelado:
                    for t in tareas:
                        t.cancel()
                    trabajo.estado = "cancelado"
                    trabajo.error = "Cancelado por el usuario."
                    break
                # Progreso: se actualiza al terminar cada fuente, para
                # que la barra de Fuentes avance en vivo.
                trabajo.fuentes_completadas = (trabajo.fuentes_completadas or 0) + 1
                trabajo.fuente_actual = nombre_fuente
                if error:
                    errores.append(f"{nombre_fuente}: {error}")
                encontradas += len(items)
                for it in items:
                    existente = db.query(Convocatoria).filter_by(url=it["url"]).first()
                    if existente:
                        # Completa fechas/PDF que faltaban sin tocar lo revisado.
                        if not existente.fecha_cierre and it.get("fecha_cierre"):
                            existente.fecha_cierre = it["fecha_cierre"]
                            existente.fuente_fecha = it.get("fuente_fecha", "")
                            existente.confianza_fecha = it.get("confianza_fecha")
                            existente.fragmento_fecha = it.get("fragmento_fecha", "")
                        if not existente.pdf_url and it.get("pdf_url"):
                            existente.pdf_url = it["pdf_url"]
                        if not existente.fecha_publicacion and it.get("fecha_publicacion"):
                            existente.fecha_publicacion = it["fecha_publicacion"]
                        continue
                    db.add(Convocatoria(url=it["url"], titulo=it["titulo"][:500],
                                        fuente=it["fuente"], seccion=it["seccion"],
                                        estado="detectada",
                                        fecha_cierre=it.get("fecha_cierre"),
                                        fecha_publicacion=it.get("fecha_publicacion"),
                                        fuente_fecha=it.get("fuente_fecha", ""),
                                        confianza_fecha=it.get("confianza_fecha"),
                                        fragmento_fecha=it.get("fragmento_fecha", ""),
                                        pdf_url=it.get("pdf_url", ""),
                                        content_hash=_hash(it["titulo"] + it["url"])))
                    nuevas += 1
                trabajo.encontradas = encontradas
                trabajo.nuevas = nuevas
                db.commit()
        if not trabajo.cancelado:
            trabajo.estado = "terminado_con_avisos" if errores else "terminado"
            trabajo.error = "; ".join(errores)
    except Exception as exc:  # noqa: BLE001 - se registra en el trabajo
        trabajo.estado = "error"
        trabajo.error = str(exc)
    finally:
        trabajo.encontradas = encontradas
        trabajo.nuevas = nuevas
        trabajo.terminado_en = datetime.utcnow()
        db.commit()
        db.close()
    return {"encontradas": encontradas, "nuevas": nuevas, "errores": errores}


def ejecutar_corrida(fuentes):
    """Síncrono para llamar desde un hilo: crea el trabajo y corre asyncio.

    No se lanza otra corrida si ya hay una en curso: las corridas
    solapadas se estorban (compiten por red y por la BD) y dejan
    trabajos zombie en 'ejecutando' que nunca terminan.
    """
    db = new_session()
    en_curso = db.query(TrabajoScraping).filter_by(estado="ejecutando").first()
    if en_curso:
        db.close()
        return en_curso.id, {"encontradas": 0, "nuevas": 0,
                             "errores": [f"Ya hay una corrida en curso (trabajo #{en_curso.id})."]}
    trabajo = TrabajoScraping(fuente="todas", estado="pendiente")
    db.add(trabajo)
    db.commit()
    trabajo_id = trabajo.id
    db.close()
    return trabajo_id, asyncio.run(_correr_async(fuentes, trabajo_id))


def cargar_fuentes():
    import yaml
    if not config.SOURCES_PATH.exists():
        return []
    with open(config.SOURCES_PATH, encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    return data.get("fuentes", [])
