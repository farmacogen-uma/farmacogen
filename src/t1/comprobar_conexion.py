"""Comprueba la conexión con la base de datos MongoDB configurada en el archivo .env.

Uso habitual:
    python src/t1/comprobar_conexion.py
    python src/t1/comprobar_conexion.py --env .env --bd farmacogen --timeout 8000
"""

import argparse
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from pymongo import MongoClient
from pymongo.errors import (
    ConfigurationError,
    OperationFailure,
    PyMongoError,
    ServerSelectionTimeoutError,
)


def analizar_argumentos():
    """Define y analiza los parámetros de línea de comandos."""
    parser = argparse.ArgumentParser(
        description=(
            "Verifica que la cadena MONGODB_URI del archivo .env conecta "
            "correctamente con MongoDB y muestra el estado de las colecciones."
        )
    )
    parser.add_argument(
        "--env",
        default=".env",
        help="Ruta al archivo de variables de entorno (por defecto: .env).",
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
        "--timeout",
        type=int,
        default=8000,
        help="Tiempo máximo de espera en milisegundos (por defecto: 8000).",
    )
    return parser.parse_args()


def obtener_base_de_datos(cliente, nombre_bd):
    """Devuelve el objeto Database usando el argumento explícito o la URI."""
    if nombre_bd:
        return cliente[nombre_bd]
    try:
        return cliente.get_default_database()
    except ConfigurationError:
        return cliente["farmacogen"]


def main():
    """Carga las credenciales, comprueba el ping y resume las colecciones."""
    args = analizar_argumentos()
    ruta_env = Path(args.env)

    if not ruta_env.exists():
        print(
            f"Error: no se ha encontrado el archivo '{ruta_env}'. "
            "Copia '.env.example' a '.env' y rellena MONGODB_URI.",
            file=sys.stderr,
        )
        return 1

    load_dotenv(dotenv_path=ruta_env)
    uri = os.environ.get("MONGODB_URI", "").strip()
    if not uri:
        print(
            f"Error: la variable MONGODB_URI está vacía en '{ruta_env}'.",
            file=sys.stderr,
        )
        return 1

    cliente = None
    try:
        cliente = MongoClient(uri, serverSelectionTimeoutMS=args.timeout)
        respuesta_ping = cliente.admin.command("ping")
        bd = obtener_base_de_datos(cliente, args.bd)
        colecciones = sorted(bd.list_collection_names())

        print("Conexión a MongoDB: OK")
        print(f"Respuesta ping: {respuesta_ping}")
        print(f"Base de datos: {bd.name}")

        if not colecciones:
            print("Colecciones encontradas: 0 (base de datos aún vacía).")
        else:
            print(f"Colecciones encontradas ({len(colecciones)}):")
            for nombre_col in colecciones:
                conteo = bd[nombre_col].count_documents({})
                print(f"  - {nombre_col}: {conteo} documentos")
        return 0

    except OperationFailure as exc:
        print(
            "Error de autenticación o permisos en MongoDB. "
            f"Revisa el usuario y la contraseña de MONGODB_URI. Detalle: {exc}",
            file=sys.stderr,
        )
        return 1
    except ServerSelectionTimeoutError as exc:
        print(
            "Error de conexión o tiempo de espera agotado al contactar con MongoDB. "
            "Comprueba tu conexión a internet y la lista de acceso de red (Network Access). "
            f"Detalle: {exc}",
            file=sys.stderr,
        )
        return 1
    except ConfigurationError as exc:
        print(
            "Error en el formato de MONGODB_URI o al resolver el nombre del servidor. "
            f"Revisa el archivo '{ruta_env}'. Detalle: {exc}",
            file=sys.stderr,
        )
        return 1
    except PyMongoError as exc:
        print(f"Error inesperado de MongoDB: {exc}", file=sys.stderr)
        return 1
    finally:
        if cliente is not None:
            cliente.close()


if __name__ == "__main__":
    sys.exit(main())
