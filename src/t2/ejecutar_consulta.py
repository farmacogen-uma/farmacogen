"""Ejecuta consultas en MongoDB desde ficheros .txt y genera las vistas HTML con XSLT.

Carga credenciales desde .env, lee la consulta (colección y pipeline JSON),
conecta a MongoDB Atlas con control de errores y transforma el resultado a HTML.

Uso habitual:
    python src/t2/ejecutar_consulta.py --consulta consultas/q1.txt --xslt xslt/q1.xsl --salida dist/q1.html
    python src/t2/ejecutar_consulta.py -c consultas/q2.txt -x xslt/q2.xsl -o dist/q2.html --env .env.local
"""

import argparse
import datetime
import json
import os
from pathlib import Path

from bson import ObjectId
from dotenv import load_dotenv
from lxml import etree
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


def dict_to_xml(data: list | dict, root_tag: str = "resultados") -> etree._Element:
    """Convierte listas/diccionarios de Python (procedentes de MongoDB)
    a un árbol XML de lxml serializando tipos especiales (ObjectId, datetime, listas).
    """
    root = etree.Element(root_tag)

    def _build_xml(parent: etree._Element, elem_data):
        if isinstance(elem_data, dict):
            for key, val in elem_data.items():
                # Evitar etiquetas XML inválidas si empiezan por '_'
                tag_name = (
                    str(key).lstrip("_") if str(key).startswith("_") else str(key)
                )
                sub_elem = etree.SubElement(parent, tag_name)
                _build_xml(sub_elem, val)

        elif isinstance(elem_data, list):
            for item in elem_data:
                sub_elem = etree.SubElement(parent, "item")
                _build_xml(sub_elem, item)

        else:
            # Tratamiento de tipos especiales de MongoDB y Python
            if isinstance(elem_data, ObjectId):
                parent.text = str(elem_data)
            elif isinstance(elem_data, (datetime.datetime, datetime.date)):
                parent.text = elem_data.isoformat()
            elif elem_data is None:
                parent.text = ""
            elif isinstance(elem_data, bool):
                parent.text = "true" if elem_data else "false"
            else:
                parent.text = str(elem_data)

    _build_xml(root, data)
    return root


def aplicar_xslt(xml_doc: etree._Element, xslt_path: Path) -> str:
    """Carga y aplica una plantilla XSLT sobre el árbol XML en memoria."""
    if not xslt_path.is_file():
        raise FileNotFoundError(
            f"No se encontró la plantilla XSLT: {xslt_path.resolve()}"
        )

    try:
        xslt_tree = etree.parse(str(xslt_path))
        transform = etree.XSLT(xslt_tree)
        resultado_tree = transform(xml_doc)
        return str(resultado_tree)
    except etree.LxmlError as err:
        raise RuntimeError(
            f"Error al procesar la plantilla XSLT ({xslt_path}): {err}"
        ) from err


def guardar_html(contenido_html: str, salida_path: Path) -> None:
    """Guarda el resultado HTML asegurando que la carpeta de destino exista."""
    salida_path.parent.mkdir(parents=True, exist_ok=True)
    with open(salida_path, "w", encoding="utf-8") as f:
        f.write(contenido_html)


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
        db = client.get_database("farmacogen")

        print(f"--> Ejecutando agregación en '{coleccion_nombre}'...")
        resultados = list(db[coleccion_nombre].aggregate(pipeline))
        print(f"Documentos obtenidos: {len(resultados)}")

        print("--> Convirtiendo resultados JSON/BSON a XML...")
        xml_doc = dict_to_xml(resultados, root_tag="respuesta")

        print(f"--> Aplicando plantilla XSLT ({args.xslt})...")
        html_salida = aplicar_xslt(xml_doc, args.xslt)

        print(f"--> Guardando vista HTML en: {args.salida}")
        guardar_html(html_salida, args.salida)

        print("Proceso completado con éxito")
        client.close()

    except Exception as e:
        print(f"Error durante la ejecución: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
