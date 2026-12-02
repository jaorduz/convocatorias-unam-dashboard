"""Medición de ruido por fuente (harness, no toca la BD real).

Corre _scrapear_fuente por cada fuente de config/sources.yaml contra
una BD temporal vacía y muestra por fuente: nº de ítems, diagnóstico,
tiempo y muestra de títulos. Sirve para decidir qué fuentes aportan
convocatorias reales y cuáles solo traen navegación.
Uso: python scripts/medir_ruido.py   (escribe /tmp/ruido.json)
"""
import asyncio
import json
import os
import sys
import time
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ["DATABASE_URL"] = "sqlite:////tmp/ruido.db"
Path("/tmp/ruido.db").unlink(missing_ok=True)

import config  # noqa: E402
from src.models import get_session  # noqa: E402
from src.scraper import MAX_CONCURRENT_PER_DOMAIN, _get_client, _scrapear_fuente, cargar_fuentes  # noqa: E402

get_session(config.DATABASE_URL)  # crea tablas en la BD temporal


async def main():
    fuentes = cargar_fuentes()
    print(f"fuentes: {len(fuentes)}")
    semaforos = {}
    resultados = {}

    async def una(fuente):
        dominio = urlparse(fuente["url"]).netloc
        semaforos.setdefault(dominio, asyncio.Semaphore(MAX_CONCURRENT_PER_DOMAIN))
        t0 = time.time()
        try:
            items, error = await _scrapear_fuente(client, fuente, semaforos[dominio])
        except Exception as exc:  # noqa: BLE001
            items, error = [], f"EXCEPCION: {type(exc).__name__}: {exc}"
        nombre = fuente.get("nombre") or fuente.get("name") or fuente["url"]
        resultados[nombre] = {
            "tipo": fuente.get("tipo") or fuente.get("type"),
            "url": fuente["url"],
            "items": len(items),
            "error": error,
            "segundos": round(time.time() - t0, 1),
            "titulos": [it["titulo"][:90] for it in items[:12]],
            "urls": [it["url"][:110] for it in items[:12]],
        }

    async with _get_client() as client:
        await asyncio.gather(*(una(f) for f in fuentes))

    Path("/tmp/ruido.json").write_text(json.dumps(resultados, ensure_ascii=False, indent=1), encoding="utf-8")
    total = sum(r["items"] for r in resultados.values())
    print(f"TOTAL items: {total}")
    for nombre, r in sorted(resultados.items(), key=lambda kv: -kv[1]["items"]):
        print(f"{r['items']:4d}  {r['segundos']:5.1f}s  {nombre}  {r['error'][:80]}")


asyncio.run(main())
