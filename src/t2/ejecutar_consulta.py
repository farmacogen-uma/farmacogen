"""Ejecuta consultas en MongoDB desde ficheros .txt y genera las vistas HTML con XSLT.

Carga credenciales desde .env, lee la consulta (colección y pipeline JSON),
conecta a MongoDB Atlas con control de errores y transforma el resultado a HTML.

Uso habitual:
    python src/t2/ejecutar_consulta.py --consulta consultas/q1.txt --xslt xslt/q1.xsl --salida dist/q1.html
    python src/t2/ejecutar_consulta.py -c consultas/q2.txt -x xslt/q2.xsl -o dist/q2.html --env .env.local
"""

import argparse
import json
import os
from pathlib import Path

from dotenv import load_dotenv
from pymongo import MongoClient
from pymongo.errors import PyMongoError


def parse_args():
    parser = argparse.ArgumentParser(
        description=(
            "Ejecuta consultas en MongoDB desde un TXT y las transforma con" " XSLT."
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
        "--env",
        type=Path,
        default=Path(".env"),
        help="Ruta al archivo .env con credenciales (por defecto .env)",
    )
    return parser.parse_args()


def conectar_db(env_path: Path) -> MongoClient:
    if env_path.exists():
        load_dotenv(dotenv_path=env_path)

    uri = os.getenv("MONGODB_URI")
    if not uri:
        raise ValueError(
            f"No se encontró la variable MONGODB_URI en {env_path} ni en el" " entorno."
        )

    try:
        client = MongoClient(uri, serverSelectionTimeoutMS=5000)
        # Ping de prueba para confirmar conexión activa
        client.admin.command("ping")
        return client
    except PyMongoError as err:
        raise RuntimeError(f"Error al conectar con MongoDB Atlas: {err}") from err


def cargar_consulta(txt_path: Path) -> tuple[str, list[dict]]:
    if not txt_path.is_file():
        raise FileNotFoundError(
            f"El archivo de consulta no existe: {txt_path.resolve()}"
        )

    try:
        with open(txt_path, "r", encoding="utf-8") as f:
            contenido = json.load(f)

        coleccion = contenido.get("coleccion")
        pipeline = contenido.get("pipeline")

        if not coleccion or pipeline is None:
            raise ValueError(
                "El fichero .txt debe incluir los campos 'coleccion' y 'pipeline'."
            )

        return coleccion, pipeline
    except json.JSONDecodeError as err:
        raise ValueError(
            f"El archivo {txt_path} no contiene un JSON/pipeline válido: {err}"
        ) from err


import sys


def main():
    try:
        args = parse_args()

        # Validar existencia de archivos de entrada
        if not args.xslt.is_file():
            raise FileNotFoundError(f"El archivo XSLT no existe: {args.xslt.resolve()}")

        print(f"--> Cargando consulta desde: {args.consulta}")
        coleccion_nombre, pipeline = cargar_consulta(args.consulta)

        print("--> Conectando a MongoDB Atlas...")
        client = conectar_db(args.env)
        db = client.get_database("farmacogen")  # Nombre de la BD del proyecto

        print(f"--> Ejecutando consulta en la colección '{coleccion_nombre}'...")
        coleccion = db[coleccion_nombre]
        resultados = list(coleccion.aggregate(pipeline))

        print(
            f"Consulta ejecutada con éxito. Documentos devueltos:"
            f" {len(resultados)}"
        )

        client.close()

    except Exception as e:
        print(f"Error durante la ejecución: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
