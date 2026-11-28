"""Descarga desde la API pública de CPIC los datos crudos de la colección farmacogenes.

El script obtiene los genes con pares gen-fármaco del nivel de evidencia indicado (por defecto, nivel A) y, para esos genes, descarga las tablas de CPIC necesarias
para construir después los documentos de la colección farmacogenes:

- gene: datos generales del gen (cromosoma, HGNC, Ensembl, secuencias de referencia).
- allele: alelos estrella con su función clínica y frecuencias resumidas.
- allele_definition: definición de cada alelo (enlace con sus variantes).
- allele_location_value: base alternativa de cada alelo en cada posición.
- sequence_location: variantes (rsID, posición y notación HGVS genómica).
- diplotype: tabla de traducción de diplotipo a fenotipo.
- population_frequency_view: frecuencias alélicas por grupo poblacional.

Los ficheros se guardan sin transformar (datos crudos) en la carpeta de salida, que por defecto es data/raw/cpic/ y está excluida de Git en el .gitignore.

Ejemplo de uso:
    python src/t1/descargar_farmacogenes_cpic.py
    python src/t1/descargar_farmacogenes_cpic.py --genes CYP2C19 DPYD
"""

import argparse
import json
import sys
import time
from datetime import date
from pathlib import Path

import requests

URL_BASE_CPIC = "https://api.cpicpgx.org/v1"

# Tablas de CPIC que se filtran por el símbolo del gen y nombre del campo de filtro
TABLAS_POR_GEN = {
    "gene": "symbol",
    "allele": "genesymbol",
    "allele_definition": "genesymbol",
    "sequence_location": "genesymbol",
    "diplotype": "genesymbol",
    "population_frequency_view": "genesymbol",
}


class ErrorDescarga(Exception):
    """Error controlado durante la descarga de datos desde la API de CPIC."""


def analizar_argumentos():
    """Define y lee los argumentos por línea de comandos."""
    parser = argparse.ArgumentParser(
        description=(
            "Descarga desde la API de CPIC los datos crudos de los farmacogenes (genes, alelos, variantes, diplotipos y frecuencias por población)."
        )
    )
    parser.add_argument(
        "--salida",
        type=Path,
        default=Path("data/raw/cpic"),
        help="Carpeta donde se guardan los JSON crudos (por defecto data/raw/cpic).",
    )
    parser.add_argument(
        "--nivel",
        default="A",
        help="Nivel de evidencia CPIC de los pares gen-fármaco (por defecto A).",
    )
    parser.add_argument(
        "--genes",
        nargs="+",
        help=(
            "Lista opcional de símbolos de genes. Si no se indica, se usan todos "
            "los genes con pares del nivel elegido."
        ),
    )
    parser.add_argument(
        "--tamano-pagina",
        type=int,
        default=1000,
        help="Número de filas que se piden en cada petición (por defecto 1000).",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=60,
        help="Tiempo máximo de espera de cada petición en segundos (por defecto 60).",
    )
    parser.add_argument(
        "--reintentos",
        type=int,
        default=3,
        help="Número de reintentos si una petición falla (por defecto 3).",
    )
    return parser.parse_args()


def filtro_lista(valores):
    """Construye un filtro PostgREST del tipo in.("A","B") para una lista de valores.

    Los valores van entre comillas dobles para admitir símbolos con guion o coma, como HLA-B.
    """
    return "in.(" + ",".join(f'"{valor}"' for valor in valores) + ")"


def pedir_pagina(sesion, tabla, parametros, timeout, reintentos):
    """Hace una petición GET a una tabla de CPIC y devuelve la lista de filas.

    Si la petición falla por un problema de red o un error 5xx del servidor, se reintenta con una espera creciente. Un error 4xx (petición mal formada) no se
    reintenta porque repetirla daría el mismo resultado.
    """
    url = f"{URL_BASE_CPIC}/{tabla}"
    for intento in range(1, reintentos + 1):
        try:
            respuesta = sesion.get(url, params=parametros, timeout=timeout)
        except requests.exceptions.RequestException as error:
            motivo = f"error de conexión ({error})"
        else:
            if respuesta.status_code == 200:
                try:
                    datos = respuesta.json()
                except ValueError as error:
                    raise ErrorDescarga(
                        f"La tabla {tabla} no ha devuelto un JSON válido: {error}"
                    ) from error
                if not isinstance(datos, list):
                    raise ErrorDescarga(
                        f"La tabla {tabla} ha devuelto un formato inesperado."
                    )
                return datos
            if 400 <= respuesta.status_code < 500:
                raise ErrorDescarga(
                    f"La API ha rechazado la petición a {tabla} "
                    f"(código {respuesta.status_code}): {respuesta.text[:300]}"
                )
            motivo = f"código HTTP {respuesta.status_code}"
        if intento < reintentos:
            espera = 2**intento
            print(
                f"  Aviso: fallo en {tabla} ({motivo}). "
                f"Reintento {intento} de {reintentos - 1} en {espera} s."
            )
            time.sleep(espera)
    raise ErrorDescarga(
        f"No se ha podido descargar {tabla} tras {reintentos} intentos ({motivo})."
    )


def descargar_tabla(sesion, tabla, filtros, args):
    """Descarga todas las filas de una tabla recorriendo las páginas de resultados.

    La API de CPIC (PostgREST) admite los parámetros limit y offset. Se piden páginas de tamaño fijo hasta recibir una página incompleta, que indica que ya no quedan más filas.
    """
    filas = []
    desplazamiento = 0
    while True:
        parametros = dict(filtros)
        parametros["limit"] = args.tamano_pagina
        parametros["offset"] = desplazamiento
        pagina = pedir_pagina(sesion, tabla, parametros, args.timeout, args.reintentos)
        filas.extend(pagina)
        if len(pagina) < args.tamano_pagina:
            return filas
        desplazamiento += args.tamano_pagina


def obtener_genes_del_nivel(sesion, args):
    """Devuelve la lista ordenada de genes con pares gen-fármaco del nivel indicado."""
    pares = descargar_tabla(
        sesion,
        "pair_view",
        {"cpiclevel": f"eq.{args.nivel}"},
        args,
    )
    if not pares:
        raise ErrorDescarga(f"CPIC no devuelve ningún par de nivel {args.nivel}.")
    genes = sorted({par["genesymbol"] for par in pares if par.get("genesymbol")})
    return pares, genes


def descargar_valores_de_alelos(sesion, definiciones, args):
    """Descarga allele_location_value para las definiciones de alelos indicadas.

    Esta tabla no tiene el símbolo del gen, así que se filtra por el identificador de la definición del alelo. Los identificadores se envían en bloques de 100 para que la URL no sea demasiado larga.
    """
    identificadores = sorted({fila["id"] for fila in definiciones})
    valores = []
    for inicio in range(0, len(identificadores), 100):
        bloque = identificadores[inicio : inicio + 100]
        filtro = {"alleledefinitionid": "in.(" + ",".join(map(str, bloque)) + ")"}
        valores.extend(descargar_tabla(sesion, "allele_location_value", filtro, args))
    return valores


def guardar_json(datos, ruta):
    """Guarda un objeto en formato JSON legible con codificación UTF-8."""
    try:
        with ruta.open("w", encoding="utf-8") as fichero:
            json.dump(datos, fichero, ensure_ascii=False, indent=2)
    except OSError as error:
        raise ErrorDescarga(f"No se ha podido escribir {ruta}: {error}") from error


def main():
    """Ejecuta la descarga completa y guarda los JSON crudos y sus metadatos."""
    args = analizar_argumentos()
    if args.tamano_pagina < 1 or args.timeout < 1 or args.reintentos < 1:
        print(
            "Error: --tamano-pagina, --timeout y --reintentos deben ser mayores que 0."
        )
        return 1

    try:
        args.salida.mkdir(parents=True, exist_ok=True)
    except OSError as error:
        print(f"Error: no se ha podido crear la carpeta {args.salida}: {error}")
        return 1

    conteos = {}
    with requests.Session() as sesion:
        sesion.headers.update({"Accept": "application/json"})
        try:
            print(f"Consultando los pares gen-fármaco de nivel {args.nivel}...")
            pares, genes_nivel = obtener_genes_del_nivel(sesion, args)
            guardar_json(pares, args.salida / "pair_view.json")
            conteos["pair_view"] = len(pares)

            if args.genes:
                genes = sorted(set(args.genes))
                fuera = [gen for gen in genes if gen not in genes_nivel]
                if fuera:
                    print(
                        f"  Aviso: estos genes no tienen pares de nivel {args.nivel}: "
                        + ", ".join(fuera)
                    )
            else:
                genes = genes_nivel
            print(f"Genes seleccionados ({len(genes)}): {', '.join(genes)}")
            guardar_json(genes, args.salida / "genes.json")

            definiciones = []
            simbolos_con_ficha = set()
            for tabla, campo in TABLAS_POR_GEN.items():
                print(f"Descargando {tabla}...")
                filas = descargar_tabla(
                    sesion, tabla, {campo: filtro_lista(genes)}, args
                )
                guardar_json(filas, args.salida / f"{tabla}.json")
                conteos[tabla] = len(filas)
                if tabla == "allele_definition":
                    definiciones = filas
                if tabla == "gene":
                    simbolos_con_ficha = {fila["symbol"] for fila in filas}

            print("Descargando allele_location_value...")
            valores = descargar_valores_de_alelos(sesion, definiciones, args)
            guardar_json(valores, args.salida / "allele_location_value.json")
            conteos["allele_location_value"] = len(valores)
        except ErrorDescarga as error:
            print(f"Error: {error}")
            return 1

    genes_sin_datos = sorted(set(genes) - simbolos_con_ficha)
    metadatos = {
        "fuente": "CPIC (Clinical Pharmacogenetics Implementation Consortium)",
        "url": f"{URL_BASE_CPIC}/",
        "fecha_descarga": date.today().isoformat(),
        "nivel_cpic": args.nivel,
        "genes": genes,
        "genes_sin_ficha_en_cpic": genes_sin_datos,
        "filas_por_tabla": conteos,
    }
    try:
        guardar_json(metadatos, args.salida / "metadatos.json")
    except ErrorDescarga as error:
        print(f"Error: {error}")
        return 1

    print("\nResumen de la descarga:")
    for tabla, total in conteos.items():
        print(f"  {tabla}: {total} filas")
    if genes_sin_datos:
        print(
            "  Aviso: genes sin ficha en la tabla gene: " + ", ".join(genes_sin_datos)
        )
    print(f"Ficheros guardados en {args.salida}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
