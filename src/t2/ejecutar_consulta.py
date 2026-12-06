"""Ejecuta consultas en MongoDB desde ficheros .txt (base del script genérico de T2).

Carga credenciales desde .env, lee la consulta (colección y pipeline JSON)
y conecta a MongoDB con control de errores. La conversión de los resultados
a XML y la aplicación de la plantilla XSLT se añaden en la parte 2 (Issue #31).

Uso habitual:
    python src/t2/ejecutar_consulta.py --consulta consultas/q1.txt --xslt xslt/q1.xsl --salida dist/q1.html
    python src/t2/ejecutar_consulta.py -c consultas/q2.txt -x xslt/q2.xsl -o dist/q2.html --bd farmacogen --env .env
"""

import argparse
import json
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from pymongo import MongoClient
from pymongo.errors import ConfigurationError, PyMongoError


def parse_args():
    """Define y analiza los argumentos de línea de comandos."""
    parser = argparse.ArgumentParser(
        description=(
            "Ejecuta consultas en MongoDB desde un archivo TXT y las "
            "transforma con XSLT."
        )
    )
    parser.add_argument(
        "-c",
        "--consulta",
        required=True,
        type=Path,
        help="Ruta al archivo .txt con la consulta (ej. consultas/q1.txt)",
    )
    parser.add_argument(
        "-x",
        "--xslt",
        required=True,
        type=Path,
        help="Ruta a la plantilla XSLT (ej. xslt/q1.xsl)",
    )
    parser.add_argument(
        "-o",
        "--salida",
        required=True,
        type=Path,
        help="Ruta del HTML de salida (ej. dist/q1.html)",
    )
    parser.add_argument(
        "--bd",
        default=None,
        help=(
            "Nombre de la base de datos a consultar. Si se omite, se usa la "
            "base de datos incluida en MONGODB_URI o 'farmacogen'."
        ),
    )
    parser.add_argument(
        "--env",
        type=Path,
        default=Path(".env"),
        help="Ruta al archivo .env con credenciales (por defecto .env)",
    )
    return parser.parse_args()


def conectar_db(env_path: Path) -> MongoClient:
    """Carga MONGODB_URI desde .env o el entorno y verifica la conexión."""
    if env_path.exists():
        load_dotenv(dotenv_path=env_path)

    uri = os.getenv("MONGODB_URI", "").strip()
    if not uri:
        raise ValueError(
            f"No se encontró la variable MONGODB_URI en {env_path} ni en el entorno."
        )

    try:
        client = MongoClient(uri, serverSelectionTimeoutMS=5000)
        # Ping de prueba para confirmar conexión activa
        client.admin.command("ping")
        return client
    except PyMongoError as err:
        raise RuntimeError(f"Error al conectar con MongoDB: {err}") from err


def obtener_db(client: MongoClient, nombre_bd: str | None):
    """Devuelve la base de datos usando --bd, la URI o el valor por defecto."""
    if nombre_bd:
        return client[nombre_bd]
    try:
        return client.get_default_database()
    except ConfigurationError:
        return client["farmacogen"]


def cargar_consulta(txt_path: Path) -> tuple[str, list[dict]]:
    """Lee el fichero .txt en formato JSON y valida coleccion y pipeline."""
    if not txt_path.is_file():
        raise FileNotFoundError(
            f"El archivo de consulta no existe: {txt_path.resolve()}"
        )

    try:
        with open(txt_path, "r", encoding="utf-8") as f:
            contenido = json.load(f)
    except json.JSONDecodeError as err:
        raise ValueError(
            f"El archivo {txt_path} no contiene un JSON/pipeline válido: {err}"
        ) from err

    if not isinstance(contenido, dict):
        raise ValueError(
            "El fichero .txt debe contener un objeto JSON con 'coleccion' y 'pipeline'."
        )

    coleccion = contenido.get("coleccion")
    pipeline = contenido.get("pipeline")

    if not isinstance(coleccion, str) or not coleccion.strip():
        raise ValueError("El campo 'coleccion' debe ser una cadena de texto no vacía.")

    if not isinstance(pipeline, list):
        raise ValueError(
            "El campo 'pipeline' debe ser una lista de etapas de agregación."
        )

    for indice, etapa in enumerate(pipeline):
        if not isinstance(etapa, dict):
            raise ValueError(
                f"La etapa {indice} del campo 'pipeline' debe ser un objeto JSON."
            )

    return coleccion.strip(), pipeline


def main():
    """Punto de entrada principal del script."""
    client = None
    try:
        args = parse_args()

        # Validar existencia de archivos de entrada
        if not args.xslt.is_file():
            raise FileNotFoundError(f"El archivo XSLT no existe: {args.xslt.resolve()}")

        print(f"Cargando consulta desde: {args.consulta}")
        coleccion_nombre, pipeline = cargar_consulta(args.consulta)

        print("Conectando a MongoDB...")
        client = conectar_db(args.env)
        db = obtener_db(client, args.bd)

        print(f"Ejecutando consulta en '{db.name}.{coleccion_nombre}'...")
        coleccion = db[coleccion_nombre]
        resultados = list(coleccion.aggregate(pipeline))

        print(f"Consulta ejecutada con éxito. Documentos devueltos: {len(resultados)}")

    except Exception as e:
        print(f"Error durante la ejecución: {e}", file=sys.stderr)
        sys.exit(1)
    finally:
        if client is not None:
            client.close()


if __name__ == "__main__":
    main()
