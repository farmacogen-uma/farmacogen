"""Descarga CPIC y medicamentos CIMA para transformar la colección farmacos.

No modifica MongoDB. Conserva las respuestas de origen en data/raw/farmacos/.
"""

import argparse
import json
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import requests
from descargar_farmacogenes_cpic import ErrorDescarga, descargar_tabla, filtro_lista

URL_CIMA = "https://cima.aemps.es/cima/rest/medicamentos"


def guardar_json(datos, ruta):
    """Guarda una respuesta o sus metadatos sin transformar los campos."""
    ruta.write_text(json.dumps(datos, ensure_ascii=False, indent=2), encoding="utf-8")


def pedir_cima(sesion, parametros, args):
    """Obtiene una página CIMA con reintentos limitados de errores transitorios."""
    for intento in range(args.reintentos):
        try:
            respuesta = sesion.get(URL_CIMA, params=parametros, timeout=args.timeout)
            respuesta.raise_for_status()
            datos = respuesta.json()
            if not isinstance(datos, dict) or not isinstance(
                datos.get("resultados"), list
            ):
                raise ErrorDescarga("CIMA no ha devuelto una página de medicamentos.")
            return datos
        except (requests.RequestException, ValueError) as exc:
            if (
                isinstance(exc, requests.HTTPError)
                and 400 <= exc.response.status_code < 500
                and exc.response.status_code != 429
            ):
                raise ErrorDescarga(f"CIMA ha rechazado la petición: {exc}") from exc
            if intento + 1 == args.reintentos:
                raise ErrorDescarga(f"No se ha podido consultar CIMA: {exc}") from exc
            time.sleep(2**intento)


def descargar_cima(sesion, codigo, args):
    """Consulta medicamentos comercializados de un solo principio activo por ATC."""
    filas = []
    vistos = set()
    pagina = 1
    while True:
        datos = pedir_cima(
            sesion, {"atc": codigo, "comerc": 1, "npactiv": 1, "pagina": pagina}, args
        )
        lote = datos["resultados"]
        total = datos.get("totalFilas")
        if not isinstance(total, int) or total < 0:
            raise ErrorDescarga(f"CIMA no devuelve un total válido para {codigo}.")
        if not lote:
            if len(filas) < total:
                raise ErrorDescarga(f"Descarga incompleta de CIMA para {codigo}.")
            return filas
        nuevos = [fila for fila in lote if fila.get("nregistro") not in vistos]
        if not nuevos:
            raise ErrorDescarga(f"CIMA repite la página {pagina} de {codigo}.")
        filas.extend(nuevos)
        vistos.update(fila.get("nregistro") for fila in nuevos)
        if len(filas) >= total:
            return filas
        pagina += 1


def main():
    """Descarga las tablas necesarias y registra el alcance y la fecha reales."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--salida", type=Path, default=Path("data/raw/farmacos"))
    parser.add_argument(
        "--farmacos",
        nargs="+",
        help="IDs CPIC opcionales para una prueba parcial, por ejemplo RxNorm:32968.",
    )
    parser.add_argument("--timeout", type=int, default=45)
    parser.add_argument("--reintentos", type=int, default=3)
    parser.add_argument("--tamano-pagina", type=int, default=500)
    args = parser.parse_args()
    if min(args.timeout, args.reintentos, args.tamano_pagina) < 1:
        parser.error("Los parámetros de conexión y paginación deben ser positivos.")
    args.salida.mkdir(parents=True, exist_ok=True)
    meta = {
        "completa": False,
        "inicio_utc": datetime.now(timezone.utc).isoformat(),
        "nivel_cpic": "A",
        "filtro_farmacos": args.farmacos,
        "cpic": "https://api.cpicpgx.org/v1/",
        "cima": URL_CIMA,
        "filtro_cima": {"comerc": 1, "npactiv": 1},
        "filas": {},
    }
    guardar_json(meta, args.salida / "metadatos.json")
    try:
        with requests.Session() as sesion:
            filtros = {"cpiclevel": "eq.A", "order": "pairid"}
            if args.farmacos:
                filtros["drugid"] = filtro_lista(args.farmacos)
            pares = descargar_tabla(sesion, "pair_view", filtros, args)
            if not pares:
                raise ErrorDescarga(
                    "CPIC no devuelve pares de nivel A para la selección."
                )
            ids = sorted({fila["drugid"] for fila in pares})
            if args.farmacos and set(args.farmacos) != set(ids):
                raise ErrorDescarga(
                    "Algún fármaco solicitado no tiene pares CPIC de nivel A."
                )
            genes = sorted({fila["genesymbol"] for fila in pares})
            guardar_json(pares, args.salida / "pair_view.json")
            meta["filas"]["pair_view"] = len(pares)
            print(
                f"CPIC: {len(pares)} pares de nivel A, {len(ids)} fármacos.", flush=True
            )
            tablas = {}
            for tabla, filtro, orden in [
                ("drug", {"drugid": filtro_lista(ids)}, "drugid"),
                ("gene", {"symbol": filtro_lista(genes)}, "symbol"),
                ("recommendation", {"drugid": filtro_lista(ids)}, "id"),
                ("guideline", {}, "id"),
            ]:
                filas = descargar_tabla(sesion, tabla, {**filtro, "order": orden}, args)
                tablas[tabla] = filas
                guardar_json(filas, args.salida / f"{tabla}.json")
                meta["filas"][tabla] = len(filas)
                print(f"  {tabla}: {len(filas)} filas.", flush=True)
            codigos = sorted(
                {
                    codigo
                    for farmaco in tablas["drug"]
                    for codigo in (farmaco.get("atcid") or [])
                    if re.fullmatch(r"[A-Z][0-9]{2}[A-Z]{2}[0-9]{2}", codigo)
                }
            )
            medicamentos = {}
            for numero, codigo in enumerate(codigos, 1):
                medicamentos[codigo] = descargar_cima(sesion, codigo, args)
                print(
                    f"CIMA [{numero}/{len(codigos)}] {codigo}: {len(medicamentos[codigo])} medicamentos.",
                    flush=True,
                )
            guardar_json(medicamentos, args.salida / "cima_por_atc.json")
            meta["filas"]["cima_por_atc"] = {
                codigo: len(filas) for codigo, filas in medicamentos.items()
            }
        meta["fin_utc"] = datetime.now(timezone.utc).isoformat()
        meta["fecha_descarga"] = meta["inicio_utc"][:10]
        meta["completa"] = True
        guardar_json(meta, args.salida / "metadatos.json")
        print(f"Descarga completa en {args.salida}.")
        return 0
    except (ErrorDescarga, OSError, KeyError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
